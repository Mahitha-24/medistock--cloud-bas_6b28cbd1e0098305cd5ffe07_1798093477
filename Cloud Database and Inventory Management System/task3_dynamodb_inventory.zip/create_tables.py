"""Task 3: Create Amazon DynamoDB tables for MediStock using Boto3.

Creates:
1. MediStock_Users      (Partition key: email [S])
2. MediStock_Inventory  (Partition key: medicine_id [S])

Usage:
    export AWS_REGION=ap-southeast-2
    python aws_capstone/task3_dynamodb_inventory/create_tables.py
"""

import os
import boto3
from botocore.exceptions import ClientError

AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2")
USERS_TABLE = os.getenv("DYNAMODB_USERS_TABLE", "MediStock_Users")
INVENTORY_TABLE = os.getenv("DYNAMODB_INVENTORY_TABLE", "MediStock_Inventory")


def create_table_if_missing(dynamodb, table_name: str, partition_key: str) -> None:
    """Create an on-demand (PAY_PER_REQUEST) DynamoDB table if it does not exist."""
    try:
        table = dynamodb.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": partition_key, "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": partition_key, "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",  # Serverless pricing, great for free tier / low traffic
            Tags=[
                {"Key": "Project", "Value": "MediStock"},
                {"Key": "Environment", "Value": "production"},
            ],
        )
        print(f"[...] Creating table '{table_name}' (PK: {partition_key})...")
        table.wait_until_exists()
        print(f"[OK] Table '{table_name}' is ACTIVE.")
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code == "ResourceInUseException":
            print(f"[INFO] Table '{table_name}' already exists.")
        else:
            raise


def main():
    dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
    print(f"Target AWS Region: {AWS_REGION}")
    create_table_if_missing(dynamodb, USERS_TABLE, "email")
    create_table_if_missing(dynamodb, INVENTORY_TABLE, "medicine_id")
    print("[DONE] Both DynamoDB tables are ready.")


if __name__ == "__main__":
    main()
