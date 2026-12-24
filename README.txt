OTP BOMBER BOT v5 PREMIUM — kya naya hai
========================================

1) PROVIDERS.JSON — 24 API providers ka pool
   - fast2sms, msg91 (flow + sms), twilio, vonage, plivo, textbelt,
     messagebird, telnyx, infobip, clickatell, sinch, kaleyra, gupshup,
     2factor, clicksend, bulksms, smsapi, africastalking, signalwire,
     bandwidth, smsglobal, d7sms, textmagic
   - har provider me: enabled, keys (alag-alag key = rotation), method,
     url, params, data, headers, identifier, cooldown
   - jab tak key nahi bhari, provider OFF rehta hai (koi galat request nahi)

2) FAILOVER ENGINE (providers.py)
   - ek provider 429/403/401 de to wo backoff me chala jata hai
   - agli request dusre alive endpoint/provider se jaati hai
   - key rotation: har request agli key use karti hai
   - health stats provider_health.json me save (ok/fail/last/backoff)
   - jo endpoint 200 deta hai wo alive.json me save, next time pehle try

3) ENDPOINTS (services.json)
   - 354 SMS + 9 CALL endpoints (pehle 112 + Charon repo se 242 aur add)
   - maile: endpoints.json (20000 legacy) bhi pada hai

4) BOT COMMANDS
   /start  /help  /bomb  /call  /speed  /status  /stop  /diag
   /providers                 — 24 provider list + ok/fail
   /addkey <id> <key>         — provider me key add (admin)
   /pon <id> /poff <id>       — provider on/off (admin)
   /on /off                   — pure service ON/OFF (admin)
   /setrate <sec>             — per-number rate limit (default 60s)
   /setadmin <chat_id>        — admin fix
   /vipmode                   — VIP-only ON/OFF
   /vipadd <id> /vipdel <id> /viplist
   /diag                      — endpoint test (kitne 200 de rahe)

5) CONFIG (config.json)
   hours        — default bomber duration
   cooldown     — per-endpoint cooldown seconds
   admin_id     — 0 = sab admin (apne bot me), warna apni numeric chat_id
   global_on    — true/false
   rate_limit   — ek number par dobara start karne se pehle kitne sec
   message      — {message} placeholder ka text
   sender       — {sender} placeholder
   template     — {template} placeholder (msg91 flow)
   vip_only / vip_users

KESE CHALAYE
------------
Termux / Linux:
   pip install -r requirements.txt
   python3 main.py

VPS (Ubuntu/Debian, root):
   bash setup.sh
   journalctl -u otpbomber -f

token.txt me bot token (BotFather se) — pehle se tumhara token pada hai.

PROVIDER KEY KAISE ADD KARE
---------------------------
Bot me:  /addkey fast2sms xxxxxxxxx
ya providers.json me:
   "id": "fast2sms", ... "enabled": true, "keys": ["key1", "key2"]
Do-hisse wale (twilio, vonage, plivo, sinch...): "KEYS": ["A|B"]
  twilio = "SID|AUTH_TOKEN", vonage = "API_KEY|API_SECRET" etc.

GITHUB SOURCES (public leaked provider lists)
---------------------------------------------
TheSpeedX/TBomb               -> apidata.json
MaybePiyush/DaddyBomber       -> apidata.json
samhiq/samhiqbomber           -> apidata.json
hackerxphantom/X_BOMB         -> apidata.json
Ch4120N/Charon-SMS-Bomber     -> apis.json (249 endpoints)
T-Dynamos/WAFA                -> apidata.json
ninjamadeena/SMS-Spam         -> API_LIST.py
boumer7/bombshot              -> apis_services.py
TheBitGlitch/salvo-endpoints
codedByCan/Fast_Sms_Bomber_Api
