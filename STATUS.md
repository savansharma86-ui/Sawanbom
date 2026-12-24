# STATUS — TITAN BOMBER (Hu)

## Current: v8 — changed files in output/: main.py, providers.py, services.json
- UI: HUD box style (v7) + bottom ReplyKeyboard buttons (SMS ATTACK / CALL ATTACK / SPEED SET / LIVE STATS / TEST API / GUIDE)
- Brand line: "Provide : Bhai Sahab Enjoy" + owner @SAVAN_JOD (main menu + help)
- CALL fix: judge() now handles identifier "2XX"/"200" (status based) + CALL_WORDS ("call_id", "call initiated", ...) -> HIT count works
- Speed: rate-paced dispatcher + semaphore concurrency (rate*1.5), TCPConnector limit=0/limit_per_host=0, ttl_dns_cache=300, keepalive, optional orjson + uvloop
- SPEEDS: added MEGA 600/s and INSANE 1000/s
- cooldown floor 0.6s, quarantine 20s (60s only on conn error)
- pick(): limited 64-slot scan then full scan fallback
- providers.py: multi-key providers -> one service per key (parallel dispatch, fixed _key per entry)
- services.json: 559 -> 798 SMS endpoints, 9 -> 113 CALL endpoints (new src: india, lazy, smsbomb)

## Tested
- py3.12 + py3.14 compile OK
- judge cases OK; dispatcher sim 177.7/s at target 180 with fake 50ms latency

## Pending
- nothing blocking
