"""Task 6: Functional API Test Suite for MediStock (Auth, Inventory CRUD & Stock Rules).

Usage:
    # Against live EC2 deployment (default):
    python aws_capstone/task6_web_deployment_testing/test_api.py

    # Against a custom base URL:
    MEDISTOCK_BASE_URL=http://localhost:5000 python aws_capstone/task6_web_deployment_testing/test_api.py
"""

import json
import os
import sys
import unittest
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta

BASE_URL = os.getenv("MEDISTOCK_BASE_URL", "http://13.238.219.48").rstrip("/")


def http_json(method: str, path: str, body: dict | None = None, token: str | None = None):
    """Send an HTTP JSON request using only Python stdlib (no extra install needed)."""
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"raw": raw}
        return err.code, payload


class MediStockFunctionalTests(unittest.TestCase):
    """End-to-end functional verification against the deployed MediStock server."""

    test_email = f"qa-{uuid.uuid4().hex[:8]}@medistock.example"
    test_password = "QaPassword1"
    token = None
    medicine_id = None

    def test_01_health_check(self):
        status, data = http_json("GET", "/api/health")
        self.assertEqual(status, 200, f"Unexpected health status: {data}")
        self.assertTrue(data.get("database", {}).get("connected"), "Database must be connected.")

    def test_02_unauthenticated_blocked(self):
        status, _ = http_json("GET", "/api/medicines")
        self.assertEqual(status, 401, "Private inventory route must block unauthenticated access.")

    def test_03_register_and_login(self):
        status, reg = http_json("POST", "/api/auth/register", {
            "full_name": "QA Tester",
            "pharmacy_name": "QA Verification Pharmacy",
            "email": self.test_email,
            "password": self.test_password,
        })
        self.assertEqual(status, 201, f"Registration failed: {reg}")
        self.assertNotIn("password_hash", reg.get("user", {}))

        bad_status, _ = http_json("POST", "/api/auth/login", {
            "email": self.test_email,
            "password": "WrongPassword9",
        })
        self.assertEqual(bad_status, 401, "Wrong password must return 401.")

        ok_status, login = http_json("POST", "/api/auth/login", {
            "email": self.test_email,
            "password": self.test_password,
        })
        self.assertEqual(ok_status, 200, f"Login failed: {login}")
        self.__class__.token = login["token"]

    def test_04_add_and_retrieve_medicine(self):
        expiry = (date.today() + timedelta(days=180)).isoformat()
        status, created = http_json("POST", "/api/medicines", {
            "name": "QA Amoxicillin 500mg",
            "generic_name": "Amoxicillin",
            "category": "Antibiotics",
            "batch_number": "QA-BATCH-01",
            "quantity": 25,
            "unit": "Strips",
            "unit_price": 80.0,
            "reorder_level": 30,
            "expiry_date": expiry,
        }, token=self.__class__.token)
        self.assertEqual(status, 201, f"Create medicine failed: {created}")
        self.__class__.medicine_id = created["medicine"]["id"]
        self.assertEqual(created["medicine"]["status"], "Low Stock")

        list_status, listed = http_json("GET", "/api/medicines?status=low", token=self.__class__.token)
        self.assertEqual(list_status, 200)
        ids = [m["id"] for m in listed.get("medicines", [])]
        self.assertIn(self.__class__.medicine_id, ids)

    def test_05_stock_update_and_negative_guard(self):
        # Attempt to dispense more than available (must be rejected with 400)
        bad_status, _ = http_json("POST", "/api/transactions", {
            "medicine_id": self.__class__.medicine_id,
            "type": "out",
            "quantity": 999,
            "reason": "Negative stock test",
        }, token=self.__class__.token)
        self.assertEqual(bad_status, 400, "Negative stock transaction must be rejected.")

        # Valid restock (+40 -> balance becomes 65)
        ok_status, tx = http_json("POST", "/api/transactions", {
            "medicine_id": self.__class__.medicine_id,
            "type": "in",
            "quantity": 40,
            "reason": "QA Restock",
            "reference": "QA-INV-01",
        }, token=self.__class__.token)
        self.assertEqual(ok_status, 201, f"Restock failed: {tx}")
        self.assertEqual(tx.get("new_balance"), 65)

    def test_06_dashboard_summary(self):
        status, summary = http_json("GET", "/api/dashboard/summary", token=self.__class__.token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(summary.get("kpis", {}).get("total_skus", 0), 1)

    def test_07_delete_cleanup(self):
        status, _ = http_json(
            "DELETE", f"/api/medicines/{self.__class__.medicine_id}", token=self.__class__.token
        )
        self.assertEqual(status, 200)


if __name__ == "__main__":
    print(f"Running MediStock functional tests against: {BASE_URL}")
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() else 1)
