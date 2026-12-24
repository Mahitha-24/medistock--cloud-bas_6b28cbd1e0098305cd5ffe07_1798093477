"""Task 3: Amazon DynamoDB Inventory Management CRUD API Blueprint.

Supports full lifecycle operations on table `MediStock_Inventory`:
- Add medicine record (`POST /api/v2/inventory`)
- Retrieve all medicines with optional filters (`GET /api/v2/inventory`)
- Retrieve single medicine (`GET /api/v2/inventory/<medicine_id>`)
- Update medicine details (`PUT /api/v2/inventory/<medicine_id>`)
- Reduce stock atomically (`PATCH /api/v2/inventory/<medicine_id>/reduce`)
- Delete medicine record (`DELETE /api/v2/inventory/<medicine_id>`) [admin only]

Required fields maintained:
- medicine_id, name, batch_number, quantity, threshold, category, unit, expiry_date
"""

import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError
from flask import Blueprint, jsonify, request, session

from aws_capstone.task2_auth_rbac.auth_rbac import login_required, roles_required
from aws_capstone.task5_sns_alerts.sns_low_stock_alert import send_low_stock_alert

inventory_bp = Blueprint("dynamodb_inventory", __name__, url_prefix="/api/v2/inventory")

AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2")
INVENTORY_TABLE_NAME = os.getenv("DYNAMODB_INVENTORY_TABLE", "MediStock_Inventory")


def get_inventory_table():
    """Return the Boto3 DynamoDB Table resource for MediStock_Inventory."""
    dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
    return dynamodb.Table(INVENTORY_TABLE_NAME)


def _to_json_safe(item: dict) -> dict:
    """Convert DynamoDB Decimal values to standard Python int/float for JSON serialization."""
    converted = {}
    for k, v in item.items():
        if isinstance(v, Decimal):
            converted[k] = int(v) if v % 1 == 0 else float(v)
        else:
            converted[k] = v

    qty = int(converted.get("quantity", 0))
    threshold = int(converted.get("threshold", 10))
    converted["is_low_stock"] = qty <= threshold
    converted["status"] = (
        "Out of Stock" if qty == 0 else ("Low Stock" if qty <= threshold else "In Stock")
    )
    return converted


def _validate_medicine_fields(data: dict, partial: bool = False) -> tuple[dict | None, str | None]:
    """Validate medicine inventory payload."""
    cleaned = {}

    if not partial or "name" in data:
        name = str(data.get("name", "")).strip()
        if len(name) < 2:
            return None, "Medicine name must be at least 2 characters."
        cleaned["name"] = name[:140]

    if not partial or "batch_number" in data:
        batch = str(data.get("batch_number", "")).strip().upper()
        if not batch:
            return None, "Batch number is required."
        cleaned["batch_number"] = batch[:60]

    if not partial or "quantity" in data:
        try:
            qty = int(data.get("quantity", 0))
            if qty < 0:
                return None, "Quantity cannot be negative."
            cleaned["quantity"] = qty
        except (TypeError, ValueError):
            return None, "Quantity must be a whole number."

    if not partial or "threshold" in data:
        try:
            threshold = int(data.get("threshold", 20))
            if threshold < 0:
                return None, "Low-stock threshold cannot be negative."
            cleaned["threshold"] = threshold
        except (TypeError, ValueError):
            return None, "Threshold must be a whole number."

    if not partial or "category" in data:
        category = str(data.get("category", "Other")).strip() or "Other"
        cleaned["category"] = category[:80]

    if not partial or "unit" in data:
        unit = str(data.get("unit", "Units")).strip() or "Units"
        cleaned["unit"] = unit[:40]

    if not partial or "expiry_date" in data:
        expiry = str(data.get("expiry_date", "")).strip()
        try:
            datetime.strptime(expiry, "%Y-%m-%d")
        except ValueError:
            return None, "expiry_date must use YYYY-MM-DD format."
        cleaned["expiry_date"] = expiry

    return cleaned, None


@inventory_bp.route("", methods=["GET"])
@login_required
def list_inventory():
    """Retrieve all medicines from DynamoDB with optional category/search/low_stock filters."""
    search = str(request.args.get("search", "")).strip().lower()
    category = str(request.args.get("category", "")).strip().lower()
    low_only = str(request.args.get("low_stock", "")).strip().lower() == "true"

    try:
        resp = get_inventory_table().scan()
        items = [_to_json_safe(i) for i in resp.get("Items", [])]
    except ClientError:
        return jsonify({"error": "Failed to retrieve inventory from DynamoDB."}), 503

    if search:
        items = [
            m for m in items
            if search in str(m.get("name", "")).lower()
            or search in str(m.get("batch_number", "")).lower()
            or search in str(m.get("medicine_id", "")).lower()
        ]
    if category and category != "all":
        items = [m for m in items if str(m.get("category", "")).lower() == category]
    if low_only:
        items = [m for m in items if m["is_low_stock"]]

    items.sort(key=lambda m: str(m.get("name", "")).lower())
    return jsonify({"medicines": items, "count": len(items)}), 200


@inventory_bp.route("/<medicine_id>", methods=["GET"])
@login_required
def get_medicine(medicine_id: str):
    """Retrieve a single medicine record by medicine_id."""
    try:
        resp = get_inventory_table().get_item(Key={"medicine_id": medicine_id})
        item = resp.get("Item")
    except ClientError:
        return jsonify({"error": "Failed to read medicine from DynamoDB."}), 503

    if not item:
        return jsonify({"error": "Medicine record not found."}), 404

    return jsonify({"medicine": _to_json_safe(item)}), 200


@inventory_bp.route("", methods=["POST"])
@login_required
def add_medicine():
    """Add a new medicine record to MediStock_Inventory."""
    data = request.get_json(silent=True) or {}
    cleaned, err = _validate_medicine_fields(data, partial=False)
    if err:
        return jsonify({"error": err}), 400

    medicine_id = str(data.get("medicine_id", "")).strip() or f"MED-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc).isoformat()

    item = {
        "medicine_id": medicine_id,
        **cleaned,
        "updated_by": session.get("email", "system"),
        "created_at": now,
        "updated_at": now,
    }

    try:
        get_inventory_table().put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(medicine_id)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return jsonify({"error": f"Medicine ID '{medicine_id}' already exists."}), 409
        return jsonify({"error": "Failed to add medicine to DynamoDB."}), 503

    # Trigger automated SNS low-stock alert if added below threshold
    alert_sent = False
    if item["quantity"] <= item["threshold"]:
        alert_sent = send_low_stock_alert(item)

    return jsonify({
        "message": "Medicine added to DynamoDB inventory.",
        "medicine": _to_json_safe(item),
        "low_stock_alert_sent": alert_sent,
    }), 201


@inventory_bp.route("/<medicine_id>", methods=["PUT"])
@login_required
def update_medicine(medicine_id: str):
    """Update medicine details in MediStock_Inventory."""
    data = request.get_json(silent=True) or {}
    cleaned, err = _validate_medicine_fields(data, partial=True)
    if err:
        return jsonify({"error": err}), 400
    if not cleaned:
        return jsonify({"error": "No valid fields provided for update."}), 400

    cleaned["updated_by"] = session.get("email", "system")
    cleaned["updated_at"] = datetime.now(timezone.utc).isoformat()

    expr_names = {f"#k{i}": k for i, k in enumerate(cleaned.keys())}
    expr_values = {f":v{i}": v for i, v in enumerate(cleaned.values())}
    update_expr = "SET " + ", ".join(f"#k{i} = :v{i}" for i in range(len(cleaned)))

    try:
        resp = get_inventory_table().update_item(
            Key={"medicine_id": medicine_id},
            UpdateExpression=update_expr,
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
            ConditionExpression="attribute_exists(medicine_id)",
            ReturnValues="ALL_NEW",
        )
        updated = _to_json_safe(resp["Attributes"])
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return jsonify({"error": "Medicine record not found."}), 404
        return jsonify({"error": "Failed to update medicine in DynamoDB."}), 503

    alert_sent = False
    if updated["quantity"] <= updated["threshold"]:
        alert_sent = send_low_stock_alert(updated)

    return jsonify({
        "message": "Medicine updated successfully.",
        "medicine": updated,
        "low_stock_alert_sent": alert_sent,
    }), 200


@inventory_bp.route("/<medicine_id>/reduce", methods=["PATCH"])
@login_required
def reduce_stock(medicine_id: str):
    """Atomically reduce stock quantity and prevent negative inventory."""
    data = request.get_json(silent=True) or {}
    try:
        amount = int(data.get("amount", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Reduction amount must be a whole number."}), 400

    if amount <= 0:
        return jsonify({"error": "Reduction amount must be greater than zero."}), 400

    try:
        resp = get_inventory_table().update_item(
            Key={"medicine_id": medicine_id},
            UpdateExpression="SET quantity = quantity - :amt, updated_at = :ts, updated_by = :user",
            ConditionExpression="attribute_exists(medicine_id) AND quantity >= :amt",
            ExpressionAttributeValues={
                ":amt": amount,
                ":ts": datetime.now(timezone.utc).isoformat(),
                ":user": session.get("email", "system"),
            },
            ReturnValues="ALL_NEW",
        )
        updated = _to_json_safe(resp["Attributes"])
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return jsonify({
                "error": "Insufficient stock or medicine not found. Stock cannot go negative."
            }), 400
        return jsonify({"error": "Failed to reduce stock in DynamoDB."}), 503

    alert_sent = False
    if updated["quantity"] <= updated["threshold"]:
        alert_sent = send_low_stock_alert(updated)

    return jsonify({
        "message": f"Stock reduced by {amount} {updated.get('unit', 'units')}.",
        "medicine": updated,
        "low_stock_alert_sent": alert_sent,
    }), 200


@inventory_bp.route("/<medicine_id>", methods=["DELETE"])
@roles_required("admin")
def delete_medicine(medicine_id: str):
    """Delete a medicine record from DynamoDB (Administrator role required)."""
    try:
        get_inventory_table().delete_item(
            Key={"medicine_id": medicine_id},
            ConditionExpression="attribute_exists(medicine_id)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return jsonify({"error": "Medicine record not found."}), 404
        return jsonify({"error": "Failed to delete medicine from DynamoDB."}), 503

    return jsonify({"message": f"Medicine '{medicine_id}' deleted from DynamoDB."}), 200
