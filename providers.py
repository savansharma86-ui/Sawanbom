#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Provider pool + failover engine (v5 premium)

providers.json se 24+ API providers load karta hai.
- sirf wahi provider use hote hain jo enabled=true hain aur jinki key bhari hui hai
- har key alag-alag threads me rotate hoti hai (key rotation)
- jo provider fail deta hai wo backoff me chala jaata hai, agli baar dusra
  provider try hota hai (failover) — ek provider mar gaya to bomber nahi rukta
- provider health stats.json me save hote hain (ok / fail / last)

Placeholders jo fill hote hain:
  {key} {key2} {key3}  -> keys entry "A|B|C" ke hisse (single key -> {key})
  {basic}              -> base64("A:B") — Basic auth header ke liye
  {target} {intl}      -> number (v4 build_request khud bhar deta hai)
  {message} {sender} {template} {ua}
"""
import base64
import json
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
PROVIDERS_FILE = BASE / "providers.json"
HEALTH_FILE = BASE / "provider_health.json"

PROVIDERS = []
SETTINGS = {}
KEY_IDX = {}          # service id -> rotate counter
HEALTH = {}           # service id -> {"ok":0,"fail":0,"last":0,"backoff":0.0}


def _read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def load():
    """Load providers.json -> {sms:[service], call:[service]} (v4 service format)."""
    global PROVIDERS, SETTINGS, HEALTH
    doc = _read(PROVIDERS_FILE, {})
    PROVIDERS = doc.get("providers") or []
    SETTINGS = doc.get("settings") or {}
    HEALTH = _read(HEALTH_FILE, {})

    out = {"sms": [], "call": []}
    for p in PROVIDERS:
        if not isinstance(p, dict) or not p.get("enabled"):
            continue
        keys = [str(k).strip() for k in (p.get("keys") or []) if str(k).strip()]
        if not keys and not p.get("keyless"):
            continue
        sid = str(p.get("id") or p.get("name"))
        svc = {
            "name": p.get("name") or sid,
            "method": (p.get("method") or "POST").upper(),
            "url": p.get("url") or "",
            "params": p.get("params") or {},
            "data": p.get("data") or {},
            "headers": p.get("headers") or {},
            "cookies": {},
            "identifier": p.get("identifier") or "",
            "phone_format": p.get("phone_format") or "raw",
            "src": "provider",
            "_pid": sid,
            "_keys": keys,
            "_p": p,
        }
        if not svc["url"]:
            continue
        kk = p.get("kind") or "sms"
        # multi-key: har key ka apna entry => saari keys parallel fire hoti hain
        if len(keys) > 1:
            for k in keys:
                c = dict(svc)
                c["_keys"] = [k]
                c["_key"] = k
                out.setdefault(kk, []).append(c)
            continue
        if len(keys) == 1:
            svc["_key"] = keys[0]
        out.setdefault(kk, []).append(svc)
    return out


def _next_key_part(svc):
    sid = svc["_pid"]
    keys = svc.get("_keys") or []
    if not keys:
        return ""
    i = KEY_IDX.get(sid, 0)
    KEY_IDX[sid] = i + 1
    return keys[i % len(keys)]


def _sub_str(v, mapping):
    for k, val in mapping.items():
        if k in v:
            v = v.replace(k, val)
    return v


def _sub(obj, mapping):
    if isinstance(obj, dict):
        return {k: _sub(x, mapping) for k, x in obj.items()}
    if isinstance(obj, list):
        return [_sub(x, mapping) for x in obj]
    if isinstance(obj, str):
        return _sub_str(obj, mapping)
    return obj


def fill_key(svc, url, params, data, headers):
    """Replace {key}/{key2}/{key3}/{basic}/{message}/{sender}/{template} in request."""
    entry = svc.get("_key") or _next_key_part(svc)
    parts = entry.split("|") if entry else [""]
    d = {
        "{key}": parts[0] if parts else "",
        "{key2}": parts[1] if len(parts) > 1 else "",
        "{key3}": parts[2] if len(parts) > 2 else "",
    }
    if len(parts) >= 2:
        raw = (parts[0] + ":" + parts[1]).encode()
    else:
        raw = (parts[0] + ":").encode()
    d["{basic}"] = base64.b64encode(raw).decode()
    p = svc.get("_p") or {}
    d["{message}"] = str(p.get("message") or SETTINGS.get("message") or "Your code is 123456")
    d["{sender}"] = str(p.get("sender") or SETTINGS.get("sender") or "TEST")
    d["{template}"] = str(p.get("template") or SETTINGS.get("template") or "")

    url = _sub_str(url, d) if isinstance(url, str) else url
    return (_sub(url, {}), _sub(params, d), _sub(data, d), _sub(headers, d))


# ------------------------------------------------------------------ health --
def report(svc, ok, code=0):
    sid = svc.get("_pid")
    if not sid:
        return
    h = HEALTH.setdefault(sid, {"ok": 0, "fail": 0, "last": 0, "backoff": 0.0})
    h["last"] = int(time.time())
    if ok:
        h["ok"] = h.get("ok", 0) + 1
        h["backoff"] = 0.0
    else:
        h["fail"] = h.get("fail", 0) + 1
        h["backoff"] = min(600.0, (h.get("backoff") or 0.0) * 2 + 30.0)
    try:
        HEALTH_FILE.write_text(json.dumps(HEALTH, indent=1), encoding="utf-8")
    except Exception:
        pass


def status_list():
    """[(name, enabled, keys_count, ok, fail)] for /providers command."""
    rows = []
    for p in PROVIDERS:
        sid = str(p.get("id") or p.get("name"))
        keys = [k for k in (p.get("keys") or []) if str(k).strip()]
        h = HEALTH.get(sid) or {}
        rows.append((p.get("name") or sid, bool(p.get("enabled")),
                     len(keys), h.get("ok", 0), h.get("fail", 0)))
    return rows


def save_enabled(sid, on):
    """Turn one provider on/off at runtime and persist providers.json."""
    doc = _read(PROVIDERS_FILE, {})
    for p in doc.get("providers") or []:
        if str(p.get("id") or p.get("name")) == str(sid):
            p["enabled"] = bool(on)
    try:
        PROVIDERS_FILE.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    except Exception:
        pass
    return load()


def add_key(sid, key):
    """Append a key to a provider and enable it (persists providers.json)."""
    doc = _read(PROVIDERS_FILE, {})
    for p in doc.get("providers") or []:
        if str(p.get("id") or p.get("name")) == str(sid):
            keys = [str(k).strip() for k in (p.get("keys") or []) if str(k).strip()]
            if key not in keys:
                keys.append(key)
            p["keys"] = keys
            p["enabled"] = True
            try:
                PROVIDERS_FILE.write_text(json.dumps(doc, indent=1), encoding="utf-8")
            except Exception:
                pass
            return True
    return False
