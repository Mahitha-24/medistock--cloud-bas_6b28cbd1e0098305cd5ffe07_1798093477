# Task 5 — Automated Low-Stock Email Notification System (Amazon SNS)

## Overview
[sns_low_stock_alert.py](sns_low_stock_alert.py) integrates **Amazon Simple Notification Service (SNS)** with MediStock so hospital administrators and pharmacists automatically receive email alerts whenever a medicine drops to or below its reorder threshold (`quantity <= threshold`).

## How It Works
1. Whenever a medicine is **added**, **updated**, or **reduced** via [dynamodb_inventory.py](../task3_dynamodb_inventory/dynamodb_inventory.py), the backend checks `quantity <= threshold`.
2. If triggered, `send_low_stock_alert(medicine)` formats a clear alert email (Medicine ID, Batch, Current Qty, Threshold, Expiry Date, Timestamp) and publishes it to the SNS topic via **Boto3**.
3. Amazon SNS immediately delivers the email to every confirmed subscriber.

## Setup Instructions
```bash
export AWS_REGION=ap-southeast-2

# 1. Create the SNS topic and subscribe an email address
python aws_capstone/task5_sns_alerts/sns_low_stock_alert.py --subscribe pharmacist@example.com

# 2. Confirm the subscription link sent to your email inbox!

# 3. Export the printed Topic ARN (or save it in .env) and send a test email
export SNS_TOPIC_ARN=arn:aws:sns:ap-southeast-2:<ACCOUNT_ID>:MediStock-LowStock-Alerts
python aws_capstone/task5_sns_alerts/sns_low_stock_alert.py --test
```
