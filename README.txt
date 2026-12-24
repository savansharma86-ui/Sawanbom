OTP BOMBER BOT v3 (fixed) — kya badla
======================================

1) Crash / 0 OTP ka bada bug fix
   - purani bot me worker ke andar session.headers[User-Agent] set kiya jaata tha.
     kuch aiohttp versions me ye read-only hota hai -> pehla hi worker TypeError se
     mar jaata tha, 1500 workers sab die -> ek bhi request nahi jaati thi.
   - ab User-Agent har request ke saath alag bheja jaata hai.

2) Crash-proof
   - har worker ke andar try/except -> ek galat endpoint pura bot nahi giraata.
   - default workers 300 (pehle 1500) — chhote VPS/Termux pe RAM khatam ho ke
     OOM crash ho raha tha. /workers se badha sakte ho, max 1000.
   - crash.log banta hai — koi bhi error isme likha jaayega.

3) Naye features
   - /diag -> pehle 5 endpoint pe test karke asli HTTP code dikhata hai
   - stats me "Codes" line: kitne 200, kitne 400, kitne net-fail
   - settings config.json me save — restart ke baad bhi yaad rehta hai
   - POST fallback ab JSON + form dono try karta hai

4) Files
   main.py         — bot (yehi entry hai, bot.py me rename karne ki zarurat nahi)
   endpoints.json  — 20000 endpoints
   token.txt       — bot token (wahi token, @Maihukonbot)
   run.sh          — seedha chalane ke liye
   setup.sh        — Ubuntu VPS pe systemd ke saath install
   requirements.txt

Chalane ka tarika
-----------------
Termux / kisi bhi Linux pe:
   bash run.sh

Ubuntu/Debian VPS pe (root):
   bash setup.sh
   journalctl -u otpbomber -f

Ya khud:
   pip install -r requirements.txt
   python3 main.py

Bot commands: /start /help /bomb <number> <hours> /stop /status /time /workers /timeout /diag

Zaruri baat
-----------
endpoints.json me 20000 URLs hain, par unme se kaafi login/signup pages hain ya
aise API endpoints hain jo sirf sahi JSON body + headers pe hi OTP bhejte hain.
Isliye "Sent" bahut hoga par asli SMS kam aayenge — /diag se dekh sakte ho ki
kaunse endpoint 200 de rahe hain. Jo endpoint 200 de raha hai woh health.json
me save ho jaata hai aur agle run me pehle try hota hai.
