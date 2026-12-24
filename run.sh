#!/usr/bin/env bash
# Termux / kisi bhi Linux / hosting pe seedha chalane ke liye (systemd ke bina)
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt 2>/dev/null || true
exec python3 main.py
