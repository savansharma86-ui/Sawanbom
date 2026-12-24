HIGH SPEED BOMBER BOT v4  —  provided by SAWAN  (@SAVAN_JOD)
================================================================

FILES (ye 8 files hosting pe upload karni hain, zip nahi):
  main.py           -> bot + bomber engine (entry file)
  services.json     -> 112 SMS + 9 CALL endpoints (structured)
  endpoints.json    -> purani 20000 list (fallback, optional)
  token.txt         -> bot token (pehle se daala hua hai)
  requirements.txt  -> aiohttp
  run.sh            -> ek command se chalane ke liye
  setup.sh          -> VPS pe systemd service install
  config.json       -> hours (duration) + cooldown (per endpoint seconds)

START COMMAND (hosting panel me):
  python3 main.py

Console me ye dikhna chahiye:
  services: sms=112 call=9 | alive_sms=... alive_call=...
  bot started: @Maihukonbot

------------------------------------------------------------------
KAISE CHALTA HAI
------------------------------------------------------------------
1) /start  -> main menu (box panel, neeche buttons)
2) SMS BOMBER ya CALL BOMBER dabao
3) Target number bhejo country code ke sath: 919027947306
4) SPEED box khulega — SLOW / NORMAL / FAST / TURBO / HIGH / EXTREME
   (ek choose karo -> turant ready box aa jayega)
5) START dabao -> live dashboard khul jayega:

   BOMBER ON
   NUMBER : 919027947306
   SPEED  : TURBO (90/s)
   TIME   : 00:12 / 02:00:00
   SENT   : 240
   HIT    : 18
   ALIVE  : 7/112
   2xx ..  4xx/5xx ..  err ..

   Ye message har 3 second me khud update hota hai.
   STOP dabao -> BOMBER STOP likh ke aata hai.

6) SPEED change karna ho to running ke time bhi SPEED dabao
   — sirf speeds ke buttons dikhenge, choose karyega to naya speed lag jayega.
   MAIN MENU pe wapas aao to saare buttons phir se aa jayenge.

COMMANDS
  /start  /menu      main menu
  /bomb              SMS bomber
  /call              CALL bomber
  /speed             speed choose
  /status            live status
  /stop              stop
  /diag              endpoint test (kitne live hain wo check karta hai)
  /help              help

------------------------------------------------------------------
ZARURI BAAT (ye padh lena, warna "sms nahi ja rahe" jaisa lagega)
------------------------------------------------------------------
- 112 SMS + 9 CALL endpoints me se sirf kuch hi live hain.
  Joe dead hain (403 / 404 / timeout) engine khud 3 minute ke liye
  side pe kar deta hai, isliye SENT badhta hoga par HIT /
  "2xx" wale hi asli delivered jaise response hain.
- Bot crawl server se requests jaati hain (hosting ka IP). Kuch
  companies datacenter IP block karti hain -> wo endpoint 403 deta hai.
  Isliye HIT always SENT se kam hoga, ye normal hai.
- /diag chalao to 15-40 sec me pata chal jayega kitne endpoints abhi
  live hain. Diag ke hits alive.json me save ho jate hain aur
  next attack me sabse pehle wahi try hote hain.
- Har endpoint pe cooldown hai (config.json -> cooldown, default 12 sec)
  taaki number/endpoint block na ho. Isliye asli speed = live endpoints
  / cooldown. SPEED box sirf target rate hai (workers + pacing).
- Duration config.json -> hours (default 2 ghante), TIME khatam
  hote hi bot khud stop ho jata hai.
- Koi bhi error aaye to crash.log me sab likha hota hai.

DISCLAIMER: ye tool sirf apne ya authorized number pe testing ke liye hai.
