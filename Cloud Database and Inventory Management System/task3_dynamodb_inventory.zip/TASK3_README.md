# Task 3 — Cloud Database & Inventory Management System (Amazon DynamoDB)

## Files Included
- [create_tables.py](create_tables.py) — Creates both required DynamoDB tables via Boto3 (`PAY_PER_REQUEST`).
- [dynamodb_inventory.py](dynamodb_inventory.py) — Complete Flask REST API Blueprint for adding, retrieving, updating, atomically reducing, and deleting medicine records.

## DynamoDB Table Schemas

### 1. `MediStock_Users`
- **Partition Key:** `email` (`String`)
- **Attributes:** `user_id`, `full_name`, `password_hash`, `role` (`admin` / `pharmacy_staff`), `department`, `is_active`, `created_at`, `updated_at`

### 2. `MediStock_Inventory`
- **Partition Key:** `medicine_id` (`String`, e.g., `MED-A1B2C3D4`)
- **Attributes:**
  - `name` (`String`) — Medicine name
  - `batch_number` (`String`) — Batch identifier
  - `quantity` (`Number`) — Available stock count
  - `threshold` (`Number`) — Reorder / low-stock trigger level
  - `category` (`String`) — Therapeutic category
  - `unit` (`String`) — Strips, Bottles, Vials, etc.
  - `expiry_date` (`String`) — ISO date (`YYYY-MM-DD`)
  - `updated_by`, `created_at`, `updated_at`

## Key Engineering Highlights
- **Atomic Stock Reduction:** Uses DynamoDB `ConditionExpression="attribute_exists(medicine_id) AND quantity >= :amt"` so two simultaneous dispenses can never create negative stock.
- **Automated Low-Stock Trigger:** Automatically calls `send_low_stock_alert()` (Amazon SNS) whenever `quantity <= threshold`.
- **RBAC Protection:** Authenticated staff can view, add, update, and reduce stock; only `admin` users can delete records.

## How to Run Table Creation
```bash
export AWS_REGION=ap-southeast-2
python aws_capstone/task3_dynamodb_inventory/create_tables.py
```

## REST Endpoints
- `GET /api/v2/inventory` — List all medicines (`?search=&category=&low_stock=true`)
- `GET /api/v2/inventory/<medicine_id>` — Retrieve single medicine
- `POST /api/v2/inventory` — Add new medicine
- `PUT /api/v2/inventory/<medicine_id>` — Update medicine record
- `PATCH /api/v2/inventory/<medicine_id>/reduce` — Reduce stock atomically
- `DELETE /api/v2/inventory/<medicine_id>` — Delete medicine (`admin` only)
