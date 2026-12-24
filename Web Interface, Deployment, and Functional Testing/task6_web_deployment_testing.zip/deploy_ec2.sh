#!/usr/bin/env bash
# Task 6: Automated EC2 Deployment Script for MediStock (Ubuntu + Gunicorn + Nginx)
# Run on an Ubuntu EC2 instance with an attached IAM Role (no hardcoded AWS keys).

set -euo pipefail

APP_DIR="/home/ubuntu/medistock-ai"
REPO_URL="https://github.com/Mahitha-24/https-github.com-Mahitha-24-medistock-ai.git"
SERVICE_NAME="medistock"

echo "[1/5] Installing system packages..."
sudo apt update && sudo apt install -y python3-pip python3-venv git nginx

echo "[2/5] Cloning or updating repository..."
if [ ! -d "$APP_DIR" ]; then
  git clone "$REPO_URL" "$APP_DIR"
else
  cd "$APP_DIR" && git pull origin main
fi

echo "[3/5] Setting up Python virtual environment..."
cd "$APP_DIR"
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "[4/5] Configuring systemd service (Gunicorn on 127.0.0.1:5000)..."
sudo tee "/etc/systemd/system/${SERVICE_NAME}.service" > /dev/null <<EOF
[Unit]
Description=MediStock AI Flask Application (Gunicorn)
After=network.target

[Service]
User=ubuntu
WorkingDirectory=${APP_DIR}
Environment="PATH=${APP_DIR}/venv/bin"
EnvironmentFile=${APP_DIR}/.env
ExecStart=${APP_DIR}/venv/bin/gunicorn backend.app:app --bind 127.0.0.1:5000 --workers 2 --timeout 60
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now "$SERVICE_NAME"

echo "[5/5] Configuring Nginx reverse proxy (Port 80 -> 127.0.0.1:5000)..."
sudo tee "/etc/nginx/sites-available/${SERVICE_NAME}" > /dev/null <<'EOF'
server {
    listen 80;
    server_name _;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF

sudo ln -sf "/etc/nginx/sites-available/${SERVICE_NAME}" "/etc/nginx/sites-enabled/${SERVICE_NAME}"
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo "[DONE] Verify with: curl -s http://127.0.0.1/api/health"
