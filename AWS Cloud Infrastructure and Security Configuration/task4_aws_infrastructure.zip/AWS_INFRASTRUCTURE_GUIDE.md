# Task 4 — AWS Cloud Infrastructure & Security Configuration

## Architecture Overview
```text
Internet Users ──(HTTP 80 / HTTPS 443)──► Nginx Reverse Proxy (EC2)
                                                  │
                                          127.0.0.1:5000
                                                  ▼
                                       Gunicorn + Flask App
                                                  │
                          ┌───────────────────────┴───────────────────────┐
                          ▼ (EC2 IAM Role — zero hardcoded keys)          ▼
                   Amazon DynamoDB                                   Amazon SNS
          (MediStock_Users, MediStock_Inventory)             (Low-Stock Email Alerts)
```

## Included Configuration Files
- [iam_trust_policy_ec2.json](iam_trust_policy_ec2.json) — Allows EC2 to assume the IAM role securely.
- [iam_policy_dynamodb_sns.json](iam_policy_dynamodb_sns.json) — Least-privilege policy granting **only** required DynamoDB table actions and SNS publish permission.
- [security_group_rules.json](security_group_rules.json) — Recommended inbound/outbound firewall rules.

## Step-by-Step AWS Setup

### 1. Create IAM Role (No Hardcoded Access Keys)
1. Open **AWS Console → IAM → Roles → Create role**.
2. Trusted entity: **AWS service → EC2**.
3. Create & attach a customer-managed policy using [iam_policy_dynamodb_sns.json](iam_policy_dynamodb_sns.json) (replace `<AWS_REGION>` and `<AWS_ACCOUNT_ID>`).
4. Name the role **`MediStock-EC2-Role`** → click **Create role**.

### 2. Attach IAM Role to EC2 Instance
1. Open **EC2 → Instances** → select **`medistock-ai-server`** (`t3.micro`, Ubuntu LTS, region `ap-southeast-2`).
2. Click **Actions → Security → Modify IAM role**.
3. Select **`MediStock-EC2-Role`** → click **Update IAM role**.
   - Boto3 automatically obtains short-lived rotating credentials via EC2 Instance Metadata (IMDSv2) — **zero AWS access keys stored in code or `.env`!**

### 3. Configure Security Group (Firewall)
Apply the rules from [security_group_rules.json](security_group_rules.json):
- **SSH (`22`):** Restrict source to **`My IP`** (`/32`) after initial setup.
- **HTTP (`80`):** Open (`0.0.0.0/0`) for Nginx reverse proxy.
- **HTTPS (`443`):** Open (`0.0.0.0/0`) for TLS/SSL traffic.
- **Gunicorn (`5000`):** Keep **closed** externally (binds only to `127.0.0.1:5000`).

### 4. EC2 Application Hosting (Deployed & Verified)
- **Server:** AWS EC2 (`t3.micro`, Ubuntu) running **Gunicorn** as a `systemd` service (`medistock.service`).
- **Reverse Proxy:** **Nginx** forwarding public port `80` → `http://127.0.0.1:5000`.
- **Secrets Management:** Production `.env` stored only on EC2 (never committed to GitHub; excluded via `.gitignore`).
- **Live Public Endpoint:** `http://13.238.219.48` (Health check: `http://13.238.219.48/api/health`).

## Security Checklist
- [x] Zero AWS access keys or passwords committed to GitHub.
- [x] Least-privilege IAM policy scoped to exact table & SNS ARNs.
- [x] Gunicorn bound to localhost behind Nginx.
- [x] Passwords hashed with Werkzeug; sensitive values stored in `.env`.
- [ ] Replace HTTP with HTTPS (`certbot --nginx`) once a custom domain is attached.
- [ ] Restrict SSH port `22` to administrator `/32` IP after setup.
