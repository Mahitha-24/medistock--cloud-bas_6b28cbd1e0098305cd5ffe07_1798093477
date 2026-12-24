"""Task 5: Automated Low-Stock Email Notification System (Amazon SNS).

Provides:
- Topic setup & email subscription helper (CLI)
- Reusable `send_low_stock_alert(medicine)` called automatically when quantity <= threshold
- Clean logging and graceful fallback when SNS_TOPIC_ARN is not configured locally
"""

import argparse
import logging
import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2")
SNS_TOPIC_NAME = os.getenv("SNS_TOPIC_NAME", "MediStock-LowStock-Alerts")
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN", "")


def get_sns_client():
    """Return a Boto3 SNS client using the EC2 IAM Role or local AWS profile."""
    return boto3.client("sns", region_name=AWS_REGION)


def ensure_topic_and_subscribe(email: str) -> str:
    """Create the SNS alert topic if missing and subscribe an email address."""
    sns = get_sns_client()
    topic_resp = sns.create_topic(Name=SNS_TOPIC_NAME)
    topic_arn = topic_resp["TopicArn"]
    print(f"[OK] SNS Topic ARN: {topic_arn}")

    if email:
        sns.subscribe(
            TopicArn=topic_arn,
            Protocol="email",
            Endpoint=email.strip(),
        )
        print(f"[OK] Subscription request sent to '{email}'. Please confirm via your inbox!")

    return topic_arn


def send_low_stock_alert(medicine: dict) -> bool:
    """Publish a formatted low-stock email alert to Amazon SNS.

    Returns True if published successfully, False if skipped or failed.
    """
    topic_arn = os.getenv("SNS_TOPIC_ARN", SNS_TOPIC_ARN).strip()
    if not topic_arn:
        logger.info("SNS_TOPIC_ARN not set; skipping email alert for %s.", medicine.get("name"))
        return False

    qty = int(medicine.get("quantity", 0))
    threshold = int(medicine.get("threshold", 0))
    status = "OUT OF STOCK" if qty == 0 else "LOW STOCK"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    subject = f"[MediStock {status}] {medicine.get('name', 'Medicine')}"[:100]
    message = (
        f"MediStock Automated Inventory Alert\n"
        f"{'=' * 42}\n"
        f"Status       : {status}\n"
        f"Medicine ID  : {medicine.get('medicine_id', 'N/A')}\n"
        f"Medicine     : {medicine.get('name', 'N/A')}\n"
        f"Category     : {medicine.get('category', 'N/A')}\n"
        f"Batch Number : {medicine.get('batch_number', 'N/A')}\n"
        f"Current Qty  : {qty} {medicine.get('unit', 'units')}\n"
        f"Threshold    : {threshold} {medicine.get('unit', 'units')}\n"
        f"Expiry Date  : {medicine.get('expiry_date', 'N/A')}\n"
        f"Updated By   : {medicine.get('updated_by', 'system')}\n"
        f"Alert Time   : {now}\n\n"
        f"Action Required: Please replenish stock promptly to avoid shortages.\n"
    )

    try:
        resp = get_sns_client().publish(
            TopicArn=topic_arn,
            Subject=subject,
            Message=message,
        )
        logger.info("SNS alert sent (MessageId=%s) for %s.", resp.get("MessageId"), medicine.get("name"))
        return True
    except (ClientError, BotoCoreError) as exc:
        logger.warning("Failed to publish SNS alert for %s: %s", medicine.get("name"), exc)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Setup or test MediStock SNS Low-Stock Alerts.")
    parser.add_argument("--subscribe", help="Email address to subscribe to low-stock alerts.")
    parser.add_argument("--test", action="store_true", help="Send a sample test low-stock email.")
    args = parser.parse_args()

    if args.subscribe:
        arn = ensure_topic_and_subscribe(args.subscribe)
        print(f"Add this to your .env file:\nSNS_TOPIC_ARN={arn}")

    if args.test:
        sample = {
            "medicine_id": "MED-TEST001",
            "name": "Amoxicillin 500mg",
            "category": "Antibiotics",
            "batch_number": "AMX-2026A",
            "quantity": 8,
            "threshold": 30,
            "unit": "Strips",
            "expiry_date": "2027-08-15",
            "updated_by": "test@medistock.ai",
        }
        sent = send_low_stock_alert(sample)
        print("[OK] Test alert sent!" if sent else "[WARN] Set SNS_TOPIC_ARN first before running --test.")
