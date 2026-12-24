#!/usr/bin/env bash
# Termux / kisi bhi Linux pe seedha chalane ke liye (systemd ke bina)
set -e
cd "$(dirname "$0")"
python3 -m pip install -q aiohttp
exec python3 bot.py
