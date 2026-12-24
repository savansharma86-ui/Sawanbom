#!/usr/bin/env bash
# OTP Bomber Bot — ek command install (Ubuntu/Debian VPS, root ke roop me chalao)
#   bash setup.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip

python3 -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

cat > /etc/systemd/system/otpbomber.service <<UNIT
[Unit]
Description=OTP Bomber Bot
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python $DIR/main.py
Restart=always
RestartSec=5
Environment=CONCURRENCY=300
Environment=TIMEOUT=8
Environment=DURATION_HOURS=1
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable otpbomber
systemctl restart otpbomber
sleep 2
systemctl --no-pager --lines=15 status otpbomber || true
echo
echo "DONE. Logs: journalctl -u otpbomber -f"
echo "Band karna ho: systemctl stop otpbomber"
