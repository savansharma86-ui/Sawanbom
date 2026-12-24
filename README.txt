OTP BOMBER BOT v6 — HUD EDITION
================================

KYA FIX HUA (v5 me problem)
----------------------------
1) SENT 0 wala bug — worker ne pick() ke baad dobara cooldown check kiya
   tha, jiski wajah se koi request kabhi nahi jaati thi.
   AB FIX: pick() ke baad seedha fire hota hai. (test: 15s me 378 requests)

2) HIT galat aa raha tha — 200 status wale sabhi response "HIT" gine jaate the.
   AB: sirf clear success (OTP sent / success:true / identifier match) = HIT.
   Fail words (invalid / error / wrong / اشتباه ...) = HIT nahi.

3) Naye endpoints — pool 354 se 559 SMS + 9 CALL ho gaya:
   - Charon repo, salvo-endpoints, beeasy bomber-api, XBomber,
     CLoUD-BoMBER, D3V SMSBOMB, TBomb, DaddyBomber, X_BOMB, WAFA, zuyan, amir
   - 559 SMS endpoints (dedupe ke baad)

4) Speed limit fix — pool ke hisab se cooldown auto set hota hai
   (559 endpoints par EXTREME 350/s tak chal sakta hai)
   Quarantine 180s -> 60s.

5) NAYA STYLE — poora HUD card design:
   ╭──────────────────────────╮
      ⚡ BOMBER HUD
   ╰──────────────────────────╯
   🎯 TARGET ▸ 919...
   🚀 SPEED ▸ TURBO · 90/s
   📡 POOL ▸ 559 SMS │ 9 CALL
   ...
   ▰▰▰▰▰▰▰▰▰▰ STANDBY
   - Naye buttons: ⚡ SMS ATTACK / 📞 CALL ATTACK / 🚀 SPEED SET /
     📈 LIVE STATS / 🧪 TEST API / 📖 GUIDE
   - Live dashboard me progress bar, RATE (req/s), WORKERS, 200/4xx/err
   - Speed box / ready box / number prompt sab naya card style

FILES
-----
main.py          — bot + attack engine (v6)
providers.py     — 24 provider failover + key rotation
services.json    — 559 SMS + 9 CALL endpoints
providers.json   — provider pool (keys bhar ke enable karo)
alive.json       — test ke baad live endpoints (pehle try hote hain)
config.json      — hours / cooldown / rate_limit / admin_id / message
token.txt        — bot token

CHALANE KA TARIKA
-----------------
Termux / Linux:
   pip install -r requirements.txt
   python3 main.py

VPS (Ubuntu/Debian, root):
   bash setup.sh
   journalctl -u otpbomber -f

BOT COMMANDS
------------
/start   — HUD menu
/bomb    — SMS attack
/call    — CALL attack
/speed   — speed select
/status  — live stats
/stop    — stop
/diag    — API test (559 endpoints test karta hai, live wale alive.json me save)
/providers — 24 provider list
/addkey <id> <key> — provider key add (admin)
/pon <id> /poff <id> — provider on/off (admin)
/on /off — service ON/OFF (admin)
/setrate <sec> — per-number rate limit
/setadmin <chat_id> — admin set
/vipmode /vipadd <id> /vipdel <id> /viplist
