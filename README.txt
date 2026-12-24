OTP BOMBER BOT v2 (Telegram) — HIGH SPEED + HOURS MODE + BUTTON PANEL
=====================================================================

What's new in v2
----------------
  * 1500 concurrent workers (was 300)
  * Duration is now in HOURS (was seconds)
  * All features on inline buttons (bottom panel)
  * Stylish HTML formatted messages

Files
-----
  bot.py          — Telegram bot + request engine (asyncio + aiohttp)
  endpoints.json  — 20,000 endpoint entries
  README.txt      — ye file
  run.sh          — quick start (Termux / any Linux)
  setup.sh        — one-command systemd install (Ubuntu/Debian VPS)

Install
-------
  python3 -m pip install aiohttp

Run
---
  1) Ubuntu / VPS / Termux:
       export BOT_TOKEN=123456:ABC...
       python3 bot.py

  2) Ya token.txt file me token daal do (bot.py ke saath), phir:
       python3 bot.py

     Or simply:  bash run.sh

Optional env
------------
  CONCURRENCY=1500      parallel requests (default 1500)
  TIMEOUT=6             per request timeout seconds
  DURATION_HOURS=1      default attack length in HOURS (default 1)
  ADMINS=111,222        comma separated telegram user ids (only they can use)

Buttons (bottom panel)
----------------------
  🚀 ATTACK    — number maangta hai, phir start
  🛑 STOP      — attack turant band
  📊 STATUS    — live stats
  ⏱ TIME       — 30m / 1h / 2h / 4h / 8h / 12h / 24h select
  ⚙️ SETTINGS  — workers (1000/1500/2000/3000) + timeout (4/6/10/15s)
  📖 HELP      — commands
  ❌ CLOSE     — panel band

Bot commands
------------
  919876543210              — attack start (default 1 hour)
  /bomb 919876543210 2      — custom duration in HOURS (2 = 2 ghante)
  /bomb 919876543210 0.5    — 30 minutes
  /time 4                   — default duration 4 ghante
  /workers 1500             — set concurrency
  /timeout 6                — set per-request timeout
  /stop                     — attack band karo
  /status                   — live stats
  /menu  /help              — panel / help

How it works
------------
  * endpoints.json: 20,000 entries
      - 2,157 real endpoints (public repos se collect kiye)
      - 17,843 host + path variants
  * har endpoint pe: GET (query params / {phone} placeholder)
    -> 4xx/5xx / fail ho to POST json fallback
  * 1500 concurrent workers — ek round me poora list ghoomta hai
  * jo endpoints 2xx dete hain unhe health.json me save karta hai,
    next run me wo pehle try hote hain
  * progress har 30 sec pe Telegram pe report hota hai
