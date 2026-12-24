# Task 2 — Secure User Authentication & Role-Based Access Control (RBAC)

## Overview
[auth_rbac.py](auth_rbac.py) implements hospital staff authentication and Role-Based Access Control (RBAC) for **MediStock** using **Flask**, **Werkzeug**, and **Amazon DynamoDB (`MediStock_Users`)**.

## Security Features Implemented
1. **Password Hashing:** Salted password hashes using `werkzeug.security.generate_password_hash` and constant-time verification via `check_password_hash`. Plaintext passwords are never stored or returned.
2. **Input Validation:** Strict checks on full name, email format, password length (8+ chars, uppercase + digit), and allowed roles.
3. **Session Management:** Server-side signed session cookies with `HttpOnly=True`, `SameSite=Lax`, configurable expiry (`SESSION_LIFETIME_HOURS`), and `session.clear()` on login to prevent session fixation.
4. **Role-Based Access Control (RBAC):**
   - `@login_required` — Blocks unauthenticated requests (`401 Unauthorized`).
   - `@roles_required("admin")` — Blocks unauthorized roles (`403 Forbidden`).
   - Self-registration safely defaults new users to `pharmacy_staff` so attackers cannot self-assign `admin`.
5. **Duplicate Prevention:** Atomic DynamoDB `ConditionExpression="attribute_not_exists(email)"`.

## Role Permissions Matrix

| Operation | `pharmacy_staff` | `admin` |
| --- | :---: | :---: |
| View inventory (`GET /api/v2/inventory`) | Yes | Yes |
| Register new medicine (`POST /api/v2/inventory`) | Yes | Yes |
| Update / reduce stock (`PUT` / `PATCH`) | Yes | Yes |
| Delete medicine (`DELETE /api/v2/inventory/<id>`) | No (`403`) | Yes |
| View all users (`GET /api/v2/auth/users`) | No (`403`) | Yes |
| Change staff role (`PUT /api/v2/auth/users/<email>/role`) | No (`403`) | Yes |

## API Endpoints
- `POST /api/v2/auth/register` — Register staff account
- `POST /api/v2/auth/login` — Authenticate and create session
- `POST /api/v2/auth/logout` — Destroy session
- `GET /api/v2/auth/session` — Check current logged-in user
- `GET /api/v2/auth/users` — List all users (`admin` only)
- `PUT /api/v2/auth/users/<email>/role` — Update role (`admin` only)

## Verification Test Cases
1. Attempt `GET /api/v2/inventory` before login → returns **`401`**.
2. Register `staff@hospital.example` with password `StaffPass1` → returns **`201`** (role is `pharmacy_staff`, `password_hash` omitted).
3. Login with wrong password → returns **`401`**.
4. As `pharmacy_staff`, attempt `DELETE /api/v2/inventory/MED-001` → returns **`403 Forbidden`**.
5. As `admin`, attempt `GET /api/v2/auth/users` → returns **`200`** with sanitized user list.
