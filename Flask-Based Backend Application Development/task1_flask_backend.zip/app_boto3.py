"""Task 1: Unified Flask + Boto3 Application Entry Point for MediStock (AWS Edition).

Connects:
- Task 2: Secure User Authentication & RBAC (auth_rbac_bp)
- Task 3: Amazon DynamoDB Inventory CRUD (inventory_bp)
- Task 5: Automated Low-Stock Email Notifications (Amazon SNS)

Run locally (with AWS credentials configured or EC2 IAM Role attached):
    python aws_capstone/task1_flask_backend/app_boto3.py
"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from flask import Flask, jsonify

from aws_capstone.task2_auth_rbac.auth_rbac import auth_rbac_bp, configure_secure_sessions
from aws_capstone.task3_dynamodb_inventory.dynamodb_inventory import inventory_bp

load_dotenv(PROJECT_ROOT / ".env")


def create_aws_app() -> Flask:
    app = Flask(__name__)
    configure_secure_sessions(app)

    app.register_blueprint(auth_rbac_bp)
    app.register_blueprint(inventory_bp)

    @app.route("/", methods=["GET"])
    def index():
        return jsonify({
            "service": "MediStock Cloud Backend (Flask + Boto3)",
            "status": "running",
            "modules": {
                "auth_rbac": "/api/v2/auth",
                "inventory": "/api/v2/inventory",
                "health": "/api/v2/health",
            },
        }), 200

    @app.route("/api/v2/health", methods=["GET"])
    def health():
        region = os.getenv("AWS_REGION", "ap-southeast-2")
        users_table = os.getenv("DYNAMODB_USERS_TABLE", "MediStock_Users")
        inv_table = os.getenv("DYNAMODB_INVENTORY_TABLE", "MediStock_Inventory")
        checks = {"region": region, "dynamodb": False, "tables": {}}

        try:
            ddb = boto3.client("dynamodb", region_name=region)
            for name in (users_table, inv_table):
                desc = ddb.describe_table(TableName=name)
                checks["tables"][name] = desc["Table"]["TableStatus"]
            checks["dynamodb"] = True
        except (ClientError, BotoCoreError):
            checks["dynamodb"] = False

        status_code = 200 if checks["dynamodb"] else 503
        return jsonify({
            "status": "healthy" if checks["dynamodb"] else "degraded",
            "aws": checks,
        }), status_code

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Endpoint not found."}), 404

    @app.errorhandler(500)
    def internal_error(_err):
        return jsonify({"error": "Internal server error."}), 500

    return app


app = create_aws_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    debug = os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    print("=" * 60)
    print("  MediStock — AWS Capstone Backend (Flask + Boto3)")
    print(f"  Listening on http://0.0.0.0:{port}")
    print("=" * 60)
    app.run(host="0.0.0.0", port=port, debug=debug)
