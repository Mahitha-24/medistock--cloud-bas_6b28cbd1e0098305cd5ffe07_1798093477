# Task 6 — Web Interface, Deployment & Functional Testing Report

## 1. Web Interface Pages Included (`frontend/`)
All pages are responsive across desktop, tablet, and mobile viewports (HTML5 + CSS3 + Vanilla JavaScript):
- **Home / Landing Page** — `frontend/index.html` (navigation, hero, live UI preview, features, tech stack, auth-aware CTA)
- **Registration & Login Page** — `frontend/login.html` (tabbed login/register forms, password toggle, inline validation)
- **Dashboard & Inventory Management** — `frontend/dashboard.html`:
  - **Overview:** 4 KPI cards, 7-day Stock Flow SVG bar chart, Category Value SVG donut chart, top Smart Reorder Insights
  - **Medicines:** Full Add / Edit / Delete, search, category & status filters, sorting, CSV export
  - **Suppliers:** Full CRUD with linked medicine SKU counts
  - **Stock Ledger:** Stock In / Stock Out movements with balance tracking & negative-stock protection
  - **Alerts & AI Insights:** Low-stock, out-of-stock, expiring-soon, and expired watchlists + Quick Restock
  - **Profile & Diagnostics:** User profile editor & live database health check

## 2. Cloud Deployment (AWS EC2)
- **Instance:** `medistock-ai-server` (`t3.micro`, Ubuntu LTS, `ap-southeast-2`)
- **Public URL:** `http://13.238.219.48`
- **Health Endpoint:** `http://13.238.219.48/api/health` → `{"database": {"connected": true, "name": "medistock_ai"}, "status": "healthy"}`
- **Process Manager:** `systemd` (`medistock.service`) running Gunicorn (`127.0.0.1:5000`, 2 workers)
- **Reverse Proxy:** Nginx forwarding public port `80` → `http://127.0.0.1:5000`
- **Automation Script:** [deploy_ec2.sh](deploy_ec2.sh)
- **Source Control:** https://github.com/Mahitha-24/https-github.com-Mahitha-24-medistock-ai

## 3. Functional Testing Matrix

| ID | Feature | Test Case | Expected Result | Status |
| --- | --- | --- | --- | --- |
| T1 | Deployment | `GET /api/health` on EC2 | `200 OK`, `"connected": true` | Verified live on EC2 |
| T2 | Authentication | Register new user account | `201 Created`, password hashed, JWT issued | Implemented & ready in [test_api.py](test_api.py) |
| T3 | Authentication | Login with wrong password | `401 Unauthorized` | Implemented & ready in [test_api.py](test_api.py) |
| T4 | Access Control | Access `/api/medicines` unauthenticated | `401 Unauthorized` | Implemented & ready in [test_api.py](test_api.py) |
| T5 | Medicine CRUD | Add medicine below reorder threshold | `201 Created`, status = `Low Stock` | Implemented & ready in [test_api.py](test_api.py) |
| T6 | Inventory Visibility | Filter `GET /api/medicines?status=low` | Returns low-stock records accurately | Implemented & ready in [test_api.py](test_api.py) |
| T7 | Stock Updates | Dispense `999` units exceeding stock | `400 Bad Request` (prevents negative stock) | Implemented & ready in [test_api.py](test_api.py) |
| T8 | Stock Updates | Restock `+40` units | `201 Created`, balance updates `25 → 65` | Implemented & ready in [test_api.py](test_api.py) |
| T9 | RBAC (DynamoDB) | `pharmacy_staff` attempts `DELETE` | `403 Forbidden` | Covered in [auth_rbac.py](../task2_auth_rbac/auth_rbac.py) |
| T10 | SNS Alerting | Stock falls to or below threshold | SNS email alert published via Boto3 | Covered in [sns_low_stock_alert.py](../task5_sns_alerts/sns_low_stock_alert.py) |

## 4. How to Run the Automated Smoke Test
```bash
python aws_capstone/task6_web_deployment_testing/test_api.py
```
*(Uses only Python's standard library — zero extra packages required!)*
