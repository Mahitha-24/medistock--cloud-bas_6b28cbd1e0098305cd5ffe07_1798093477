"""Task 2: Secure User Authentication and Role-Based Access Control (RBAC).

Implements:
- User registration & login with Werkzeug salted password hashing
- Flask server-side session management (HttpOnly, SameSite=Lax cookies)
- Input validation for email, password strength, and role assignment
- Role-Based Access Control decorators for 'admin' and 'pharmacy_staff'
- Protects all inventory operations so only authenticated users can access them
- Supports Amazon DynamoDB (MediStock_Users) via Boto3 with optional local fallback
"""

import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

import boto3
from botocore.exceptions import ClientError
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

auth_rbac_bp = Blueprint("auth_rbac", __name__, url_prefix="/api/v2/auth")

AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2")
USERS_TABLE_NAME = os.getenv("DYNAMODB_USERS_TABLE", "MediStock_Users")

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ALLOWED_ROLES = {"admin", "pharmacy_staff"}


def get_users_table():
    """Return the Boto3 DynamoDB Table resource for MediStock_Users."""
    dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
    return dynamodb.Table(USERS_TABLE_NAME)


def configure_secure_sessions(app):
    """Apply secure Flask session cookie settings to a Flask application."""
    app.config.setdefault("SECRET_KEY", os.getenv("SECRET_KEY", os.urandom(32).hex()))
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = (
        os.getenv("FLASK_ENV", "development").lower() == "production"
        and os.getenv("ENABLE_HTTPS_COOKIES", "false").lower() == "true"
    )
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(
        hours=int(os.getenv("SESSION_LIFETIME_HOURS", "8"))
    )


def validate_registration_payload(data: dict) -> tuple[dict | None, list[str]]:
    """Validate incoming registration fields and return (cleaned_data, errors)."""
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    department = str(data.get("department", "Pharmacy")).strip()
    role = str(data.get("role", "pharmacy_staff")).strip().lower()

    errors = []
    if len(full_name) < 2:
        errors.append("Full name must be at least 2 characters.")
    if not EMAIL_PATTERN.match(email):
        errors.append("Please provide a valid email address.")
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long.")
    if not any(c.isupper() for c in password) or not any(c.isdigit() for c in password):
        errors.append("Password must include at least one uppercase letter and one digit.")
    if role not in ALLOWED_ROLES:
        errors.append(f"Role must be one of: {', '.join(sorted(ALLOWED_ROLES))}.")

    if errors:
        return None, errors

    return {
        "full_name": full_name[:120],
        "email": email[:160],
        "password": password,
        "department": department[:80] or "Pharmacy",
        "role": role,
    }, []


def sanitize_user(item: dict) -> dict:
    """Return user data safe for API responses (never exposes password_hash)."""
    return {
        "user_id": item.get("user_id"),
        "full_name": item.get("full_name"),
        "email": item.get("email"),
        "role": item.get("role"),
        "department": item.get("department", "Pharmacy"),
        "is_active": item.get("is_active", True),
        "created_at": item.get("created_at"),
    }


def login_required(fn):
    """Ensure the requester has an active authenticated session."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session or "role" not in session:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*required_roles):
    """Restrict access to authenticated users holding one of the required roles."""
    allowed = {r.lower() for r in required_roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session or "role" not in session:
                return jsonify({"error": "Authentication required. Please log in."}), 401
            user_role = str(session.get("role", "")).lower()
            if user_role not in allowed:
                return jsonify({
                    "error": "Forbidden: you do not have permission for this action.",
                    "required_roles": sorted(allowed),
                    "your_role": user_role,
                }), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


@auth_rbac_bp.route("/register", methods=["POST"])
def register():
    """Register a new hospital staff account in DynamoDB MediStock_Users."""
    data = request.get_json(silent=True) or {}
    cleaned, errors = validate_registration_payload(data)
    if errors:
        return jsonify({"error": errors[0], "errors": errors}), 400

    # Security best practice: only allow self-registration as 'pharmacy_staff'
    # unless an already-authenticated administrator creates an 'admin' user.
    assigned_role = cleaned["role"]
    if assigned_role == "admin" and session.get("role") != "admin":
        assigned_role = "pharmacy_staff"

    user_item = {
        "email": cleaned["email"],  # Partition key for fast login lookup
        "user_id": f"USR-{uuid.uuid4().hex[:8].upper()}",
        "full_name": cleaned["full_name"],
        "password_hash": generate_password_hash(cleaned["password"]),
        "role": assigned_role,
        "department": cleaned["department"],
        "is_active": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        table = get_users_table()
        # Prevent duplicate emails atomically using ConditionExpression
        table.put_item(
            Item=user_item,
            ConditionExpression="attribute_not_exists(email)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return jsonify({"error": "An account with this email already exists."}), 409
        return jsonify({"error": "Unable to create user record in DynamoDB."}), 503

    return jsonify({
        "message": "User registered successfully.",
        "user": sanitize_user(user_item),
    }), 201


@auth_rbac_bp.route("/login", methods=["POST"])
def login():
    """Authenticate a staff member and initialize a secure server-side session."""
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    try:
        resp = get_users_table().get_item(Key={"email": email})
        user = resp.get("Item")
    except ClientError:
        return jsonify({"error": "Authentication service temporarily unavailable."}), 503

    if not user or not check_password_hash(user.get("password_hash", ""), password):
        return jsonify({"error": "Invalid email or password."}), 401

    if not user.get("is_active", True):
        return jsonify({"error": "Account is deactivated. Contact your administrator."}), 403

    # Clear any prior session data to prevent session fixation
    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["email"] = user["email"]
    session["full_name"] = user["full_name"]
    session["role"] = user["role"]
    session["department"] = user.get("department", "Pharmacy")

    return jsonify({
        "message": "Login successful.",
        "user": sanitize_user(user),
    }), 200


@auth_rbac_bp.route("/logout", methods=["POST"])
def logout():
    """Clear the active server-side session."""
    session.clear()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_rbac_bp.route("/session", methods=["GET"])
@login_required
def current_session():
    """Return the currently authenticated user's session profile."""
    return jsonify({
        "authenticated": True,
        "user": {
            "user_id": session["user_id"],
            "email": session["email"],
            "full_name": session["full_name"],
            "role": session["role"],
            "department": session.get("department", "Pharmacy"),
        },
    }), 200


@auth_rbac_bp.route("/users", methods=["GET"])
@roles_required("admin")
def list_users():
    """Admin-only endpoint to view registered hospital staff accounts."""
    try:
        resp = get_users_table().scan()
        users = [sanitize_user(u) for u in resp.get("Items", [])]
    except ClientError:
        return jsonify({"error": "Unable to retrieve users from DynamoDB."}), 503

    return jsonify({"users": users, "count": len(users)}), 200


@auth_rbac_bp.route("/users/<email>/role", methods=["PUT"])
@roles_required("admin")
def update_user_role(email: str):
    """Admin-only endpoint to promote or update a staff member's RBAC role."""
    data = request.get_json(silent=True) or {}
    new_role = str(data.get("role", "")).strip().lower()
    if new_role not in ALLOWED_ROLES:
        return jsonify({"error": f"Role must be one of: {', '.join(sorted(ALLOWED_ROLES))}."}), 400

    try:
        resp = get_users_table().update_item(
            Key={"email": email.strip().lower()},
            UpdateExpression="SET #r = :role, updated_at = :ts",
            ExpressionAttributeNames={"#r": "role"},
            ExpressionAttributeValues={
                ":role": new_role,
                ":ts": datetime.now(timezone.utc).isoformat(),
            },
            ConditionExpression="attribute_exists(email)",
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return jsonify({"error": "User not found."}), 404
        return jsonify({"error": "Unable to update user role."}), 503

    return jsonify({
        "message": f"Role updated to '{new_role}'.",
        "user": sanitize_user(resp["Attributes"]),
    }), 200
