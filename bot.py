#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════╗
║      🛡️ بوت ماتركس الخليجي المطور — حماية وإدارة وترفيه 🇸🇦    ║
║──────────────────────────────────────────────────────────────║
║  المطور : @vuyus  (ID: 9067857838)                           ║
║  القناة : https://t.me/TepthonArab (@TepthonArab)            ║
║  النظام : pyTelegramBotAPI (Bot API 9.4 / 9.5) + SQLite      ║
╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import html
import inspect
import json
import logging
import os
import random
import re
import sqlite3
import sys
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Callable, Optional

import telebot
from telebot import types
from telebot.apihelper import ApiTelegramException

# ==============================================================================
# 1) الإعدادات الأساسية ومعلومات المطور
# ==============================================================================

# تقدر تحط التوكن هنا مباشرة أو في متغير البيئة BOT_TOKEN أو ملف .env
DEFAULT_BOT_TOKEN = "PUT_YOUR_BOT_TOKEN_HERE"

DEV_ID: int = 9067857838
DEV_USERNAME: str = "vuyus"
DEV_CHANNEL: str = "TepthonArab"
DEV_CHANNEL_URL: str = f"https://t.me/{DEV_CHANNEL}"
DEV_ACCOUNT_URL: str = f"https://t.me/{DEV_USERNAME}"

DEFAULT_BOT_NAME: str = "ماتركس"
DB_PATH: str = os.getenv("DB_PATH", "matrix_bot.db")

# مستويات الرتب
RANK_MEMBER = 0
RANK_VIP = 1
RANK_ADMIN = 2
RANK_MANAGER = 3
RANK_MALIK = 4
RANK_GROUP_OWNER = 5
RANK_DEV = 6
RANK_OWNER = 7

RANK_TITLES = {
    RANK_MEMBER: "عضو 👤",
    RANK_VIP: "مميز ⭐",
    RANK_ADMIN: "أدمن 🛡️",
    RANK_MANAGER: "مدير ⚜️",
    RANK_MALIK: "مالك 👑",
    RANK_GROUP_OWNER: "المالك الأساسي 💎",
    RANK_DEV: "مطور ثانوي ⚙️",
    RANK_OWNER: "المطور الأساسي 🔥",
}

# إعداد السجلات (Logging)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("MatrixGulfBot")


def load_dotenv_file(path: str = ".env") -> None:
    """تحميل ملف .env تلقائياً بدون مكتبات خارجية."""
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception as exc:
        logger.warning("تعذر قراءة ملف .env: %s", exc)


# ==============================================================================
# 2) دعم أحدث أزرار وتنسيقات تيليجرام (Bot API 9.4 / 9.5)
# ==============================================================================

_IKB_PARAMS = set(inspect.signature(types.InlineKeyboardButton.__init__).parameters.keys())
SUPPORTS_BTN_STYLE = "style" in _IKB_PARAMS
SUPPORTS_COPY_TEXT = "copy_text" in _IKB_PARAMS and hasattr(types, "CopyTextButton")
SUPPORTS_MEMBER_TAG = hasattr(telebot.TeleBot, "set_chat_member_tag")
SUPPORTS_REACTIONS = hasattr(telebot.TeleBot, "set_message_reaction")


def ikb(
    text: str,
    *,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    copy_text: Optional[str] = None,
    switch_inline_query_current_chat: Optional[str] = None,
    switch_inline_query: Optional[str] = None,
    style: Optional[str] = None,
    icon_custom_emoji_id: Optional[str] = None,
) -> types.InlineKeyboardButton:
    """
    إنشاء زر إنلاين متوافق مع أحدث إصدارات Telegram Bot API (الألوان + النسخ الفوري)
    مع تراجع آمن لو نسخة المكتبة قديمة.
    style: 'primary' (أزرق) | 'success' (أخضر) | 'danger' (أحمر)
    """
    kwargs: dict[str, Any] = {}
    if url is not None:
        kwargs["url"] = url
    elif copy_text is not None:
        if SUPPORTS_COPY_TEXT:
            kwargs["copy_text"] = types.CopyTextButton(text=str(copy_text)[:256])
        else:
            kwargs["callback_data"] = f"copyfb:{str(copy_text)[:55]}"
    elif switch_inline_query_current_chat is not None:
        kwargs["switch_inline_query_current_chat"] = switch_inline_query_current_chat
    elif switch_inline_query is not None:
        kwargs["switch_inline_query"] = switch_inline_query
    elif callback_data is not None:
        kwargs["callback_data"] = callback_data

    if style and SUPPORTS_BTN_STYLE:
        kwargs["style"] = style
    if icon_custom_emoji_id and "icon_custom_emoji_id" in _IKB_PARAMS:
        kwargs["icon_custom_emoji_id"] = icon_custom_emoji_id

    return types.InlineKeyboardButton(text=text, **kwargs)


def strip_markup_styles(markup: Optional[types.InlineKeyboardMarkup]) -> Optional[types.InlineKeyboardMarkup]:
    """إزالة خصائص style من الأزرار كخطة احتياطية إذا رفضها خادم قديم."""
    if not isinstance(markup, types.InlineKeyboardMarkup):
        return markup
    new_markup = types.InlineKeyboardMarkup(row_width=markup.row_width)
    for row in markup.keyboard:
        new_row = []
        for btn in row:
            data = {
                "url": getattr(btn, "url", None),
                "callback_data": getattr(btn, "callback_data", None),
                "switch_inline_query": getattr(btn, "switch_inline_query", None),
                "switch_inline_query_current_chat": getattr(btn, "switch_inline_query_current_chat", None),
                "copy_text": getattr(btn, "copy_text", None),
            }
            clean_data = {k: v for k, v in data.items() if v is not None}
            new_row.append(types.InlineKeyboardButton(text=btn.text, **clean_data))
        new_markup.keyboard.append(new_row)
    return new_markup


# ==============================================================================
# 3) أدوات النصوص العربية واللهجة الخليجية
# ==============================================================================

_AR_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_URL_RE = re.compile(
    r"(?:https?://|www\.|t\.me/|telegram\.me/|telegram\.dog/|[a-zA-Z0-9-]+\.(?:com|net|org|io|me|sa|ae|kw|qa|bh|om|info|xyz|app|dev|tv|gg)(?:/[^\s]*)?)",
    re.IGNORECASE,
)
_USERNAME_RE = re.compile(r"(?<!\S)@[A-Za-z0-9_]{3,32}")

DEFAULT_BAD_WORDS = [
    "كلب", "حمار", "زق", "خرا", "قحب", "شرموط", "منيوك", "كس", "طيز",
    "عاهر", "لواط", "خنزير", "حقير", "سافل", "تافه", "ابن الكلب", "يا حيوان",
]

LOCK_KEYS: dict[str, str] = {
    "links": "الروابط",
    "usernames": "المعرفات",
    "forwards": "التوجيه",
    "forward_channels": "توجيه القنوات",
    "media": "الوسائط",
    "photos": "الصور",
    "videos": "الفيديو",
    "audio": "الصوت",
    "stickers": "الملصقات",
    "gifs": "المتحركات",
    "documents": "الملفات",
    "contacts": "الجهات",
    "locations": "المواقع",
    "polls": "الاستفتاءات",
    "bots": "البوتات",
    "joins": "الدخول",
    "long": "الكلايش",
    "flood": "التكرار",
    "emojis": "الإيموجي الكثيرة",
    "badwords": "السب",
    "inline": "الانلاين",
    "edits": "التعديل",
    "service": "اشعارات الدخول",
    "channels": "القنوات",
    "arabic_only": "العربية فقط",
    "commands": "الاوامر",
    "games": "الالعاب",
    "bank": "البنك",
    "marriage": "الزواج",
    "replies": "الردود",
    "whisper": "الهمسة",
    "chat": "الدردشة",
}

LOCK_ALIASES: dict[str, str] = {
    "الروابط": "links", "روابط": "links", "رابط": "links",
    "المعرفات": "usernames", "معرفات": "usernames", "التاق": "usernames", "التاك": "usernames", "تاق": "usernames",
    "التوجيه": "forwards", "توجيه": "forwards", "إعادة التوجيه": "forwards", "اعاده التوجيه": "forwards",
    "توجيه القنوات": "forward_channels", "قنوات التوجيه": "forward_channels",
    "الوسائط": "media", "وسائط": "media", "ميديا": "media",
    "الصور": "photos", "صور": "photos", "صوره": "photos", "صورة": "photos",
    "الفيديو": "videos", "فيديو": "videos", "فيديوهات": "videos", "المقاطع": "videos",
    "الصوت": "audio", "صوت": "audio", "البصمات": "audio", "بصمات": "audio", "الصوتيات": "audio", "فويس": "audio",
    "الملصقات": "stickers", "ملصقات": "stickers", "استيكر": "stickers", "استيكرات": "stickers",
    "المتحركات": "gifs", "متحركات": "gifs", "جيف": "gifs", "الصور المتحركة": "gifs",
    "الملفات": "documents", "ملفات": "documents", "ملف": "documents", "تطبيقات": "documents",
    "الجهات": "contacts", "جهات": "contacts", "جهات الاتصال": "contacts",
    "المواقع": "locations", "مواقع": "locations", "الموقع": "locations",
    "الاستفتاءات": "polls", "استفتاءات": "polls", "استفتاء": "polls", "التصويت": "polls",
    "البوتات": "bots", "بوتات": "bots",
    "الدخول": "joins", "دخول": "joins", "الاضافة": "joins", "الاضافه": "joins",
    "الكلايش": "long", "كلايش": "long", "الطويل": "long", "الرسائل الطويلة": "long",
    "التكرار": "flood", "تكرار": "flood", "السبام": "flood", "سبام": "flood",
    "الايموجي": "emojis", "الايموجي الكثيرة": "emojis", "الايموجي الكثيره": "emojis", "الفيسات": "emojis",
    "السب": "badwords", "سب": "badwords", "الفشار": "badwords", "الشتم": "badwords", "الكلمات": "badwords",
    "الانلاين": "inline", "انلاين": "inline", "الأزرار": "inline", "الازرار": "inline",
    "التعديل": "edits", "تعديل": "edits",
    "اشعارات الدخول": "service", "الاشعارات": "service", "اشعارات": "service", "الخدمة": "service", "الخدمه": "service",
    "القنوات": "channels", "قنوات": "channels",
    "العربية": "arabic_only", "العربيه": "arabic_only", "العربية فقط": "arabic_only", "العربيه فقط": "arabic_only", "الانجليزي": "arabic_only",
    "الاوامر": "commands", "اوامر": "commands",
    "الالعاب": "games", "العاب": "games",
    "البنك": "bank", "بنك": "bank",
    "الزواج": "marriage", "زواج": "marriage",
    "الردود": "replies", "ردود": "replies",
    "الهمسة": "whisper", "همسة": "whisper", "همسه": "whisper", "الهمسه": "whisper",
    "الدردشة": "chat", "دردشة": "chat", "الدردشه": "chat", "القروب": "chat", "المحادثة": "chat", "المحادثه": "chat", "العام": "chat",
}

DEFAULT_LOCKS: dict[str, bool] = {k: False for k in LOCK_KEYS}
DEFAULT_LOCKS.update({
    "bots": True,
    "flood": True,
    "service": False,
})

ACTION_MODES = {
    "delete": "مسح فقط 🗑️",
    "mute": "مسح + كتم 10 دقائق 🔇",
    "kick": "مسح + طرد 🥾",
    "restrict": "مسح + تقييد ⛓️",
}

FOOTER_SIGN = f"-⛥⤻ القنـاة ↶ @{DEV_CHANNEL}  |  المطـوّر ↶ @{DEV_USERNAME}"


def esc(text: Any) -> str:
    return html.escape(str(text or ""), quote=True)


def fmt_card(
    header: str,
    meta: Optional[list[tuple[str, str]]] = None,
    body: str = "",
    bullets: Optional[list[str]] = None,
    footer: bool = True,
) -> str:
    """تنسيق موحد لجميع رسائل البوت بأسلوب ☆┊ و ↶ و •-⛥⤻."""
    lines: list[str] = [f"☆┊<b>{header}</b>"]
    if meta:
        for label, val in meta:
            lines.append(f"☆┊{label} ↶ {val}")
    if body:
        lines.append("")
        lines.append(body.strip())
    if bullets:
        lines.append("")
        for b in bullets:
            lines.append(f"•-⛥⤻ {b}")
    if footer:
        if not bullets and not body:
            lines.append("")
        lines.append(FOOTER_SIGN)
    return "\n".join(lines)


def fmt_cmd_row(cmd: str, desc: str) -> str:
    return f"•-⛥⤻ <code>{esc(cmd)}</code> ↶ {esc(desc)}"


def norm_ar(text: str) -> str:
    """تطبيع النص العربي ليتطابق بمرونة مع مختلف كتابات الأعضاء."""
    if not text:
        return ""
    t = _AR_DIACRITICS_RE.sub("", text.strip())
    t = (
        t.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ى", "ي")
        .replace("ة", "ه")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
    )
    t = re.sub(r"\s+", " ", t)
    return t.lower().strip()


def mention_html(user_id: int, name: Optional[str] = None) -> str:
    label = esc(name or f"المستخدم {user_id}")
    return f'<a href="tg://user?id={int(user_id)}">{label}</a>'


def format_num(n: int | float) -> str:
    return f"{int(n):,}"


def format_duration_ar(seconds: int) -> str:
    if seconds <= 0:
        return "الآن"
    days, rem = divmod(int(seconds), 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} يوم")
    if hours:
        parts.append(f"{hours} ساعة")
    if mins:
        parts.append(f"{mins} دقيقة")
    if secs and not days and not hours:
        parts.append(f"{secs} ثانية")
    return " و ".join(parts) or "ثوانٍ"


def parse_duration_ar(token: str) -> Optional[int]:
    """تحليل مدة مثل: 10د، 2س، 1ي، 30ث، 10m، 2h، 1d."""
    if not token:
        return None
    m = re.match(r"^(\d+)\s*(ث|د|س|ي|s|m|h|d)$", norm_ar(token))
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    mult = {
        "ث": 1, "s": 1,
        "د": 60, "m": 60,
        "س": 3600, "h": 3600,
        "ي": 86400, "d": 86400,
    }.get(unit, 60)
    return max(30, min(val * mult, 365 * 86400))


def now_ts() -> int:
    return int(time.time())


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


# ==============================================================================
# 4) قاعدة البيانات SQLite المدمجة (Thread-Safe + WAL)
# ==============================================================================

PRESET_GULF_BIOS = [
    "لا تشرح مشاعرك لحد، اللي يحبك يفهمها من عيونك 🤍",
    "هيبة صمتي تغني عن ألف كلمة وكلمة 👑",
    "على قد نيتك يعطيك ربي، خلّك صافي النية ✨",
    "أنا ما تغيرت، بس صرت أعامل كل شخص بمقدار مكانته ⚖️",
    "خلك فخم في حضورك، وراقي في غيابك 🦅",
    "اللي باعنا برخيص، بتراب ينباع ما نلتفت ورا 🏜️",
    "مسير الحي يتلاقى، وتطيب الخواطر بإذن الله 🌙",
    "قمة الفخامة: ابتسامة باردة قدام ناس تنتظر انكسارك ❄️",
    "لا تستعجل على رزقك، المكتوب لك بيجيك لو بين جبلين 🤲",
    "سواليفك تداوي القلب، وبعض الناس وجودهم نعمة 💎",
    "متواضع مع الطيبين، وصعب المنال مع المتكبرين 🔥",
    "كل ما كبرت عرفت إن راحتي في قلة الكلام وكثرة التجاهل ☕",
    "الذيب ما يلتفت لنبح الكلاب، ماشي بدربه واثق الخطى 🐺",
    "من تواضع لله رفعه، ومن تكبر طاح من عين الجميع 🌿",
    "عايش على مبدأ: اضحك للدنيا قبل ما تضحك عليك 😄",
    "ما بين غمضة عين وانتباهتها يبدّل الله من حال إلى حال 🌤️",
    "السعادة قرار، وأنا قررت أروق بالي ولا أشيل هم أحد 🎧",
    "يا رب بارك لنا فيما رزقتنا واصرف عنا كل شر 🕌",
    "ثقيل الطبع ما يهزني هرج العواذل لو طال 🏔️",
    "مكانتي فوق السحاب، واللي ما يطولها لا يتعب نفسه ✈️",
]


class Database:
    def __init__(self, path: str = DB_PATH) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def conn(self):
        with self._lock:
            c = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL;")
            c.execute("PRAGMA foreign_keys=ON;")
            try:
                yield c
                c.commit()
            except Exception:
                c.rollback()
                raise
            finally:
                c.close()

    def _init_schema(self) -> None:
        with self.conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS bot_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );

                CREATE TABLE IF NOT EXISTS groups (
                    chat_id INTEGER PRIMARY KEY,
                    title TEXT DEFAULT '',
                    activated INTEGER DEFAULT 0,
                    bot_name TEXT DEFAULT 'ماتركس',
                    welcome_enabled INTEGER DEFAULT 1,
                    welcome_text TEXT DEFAULT '',
                    rules_text TEXT DEFAULT '',
                    id_enabled INTEGER DEFAULT 1,
                    id_photo_enabled INTEGER DEFAULT 1,
                    id_style INTEGER DEFAULT 1,
                    captcha_enabled INTEGER DEFAULT 0,
                    antinuke_enabled INTEGER DEFAULT 1,
                    lock_action TEXT DEFAULT 'delete',
                    max_warns INTEGER DEFAULT 3,
                    flood_limit INTEGER DEFAULT 5,
                    flood_window INTEGER DEFAULT 5,
                    long_msg_limit INTEGER DEFAULT 450,
                    locks_json TEXT DEFAULT '{}',
                    added_by INTEGER DEFAULT 0,
                    activated_at INTEGER DEFAULT 0,
                    created_at INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    bio TEXT DEFAULT '',
                    last_seen INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS group_users (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    msgs_count INTEGER DEFAULT 0,
                    daily_msgs INTEGER DEFAULT 0,
                    daily_date TEXT DEFAULT '',
                    warns INTEGER DEFAULT 0,
                    muted_until INTEGER DEFAULT 0,
                    restricted INTEGER DEFAULT 0,
                    custom_title TEXT DEFAULT '',
                    joined_at INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS ranks (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    rank_level INTEGER NOT NULL,
                    promoted_by INTEGER DEFAULT 0,
                    created_at INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS global_punishments (
                    user_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    reason TEXT DEFAULT '',
                    by_id INTEGER DEFAULT 0,
                    created_at INTEGER DEFAULT 0,
                    PRIMARY KEY (user_id, kind)
                );

                CREATE TABLE IF NOT EXISTS banned_words (
                    chat_id INTEGER NOT NULL,
                    word TEXT NOT NULL,
                    added_by INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, word)
                );

                CREATE TABLE IF NOT EXISTS custom_replies (
                    chat_id INTEGER NOT NULL,
                    trigger_norm TEXT NOT NULL,
                    trigger_raw TEXT NOT NULL,
                    reply_type TEXT DEFAULT 'text',
                    reply_text TEXT DEFAULT '',
                    file_id TEXT DEFAULT '',
                    created_by INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, trigger_norm)
                );

                CREATE TABLE IF NOT EXISTS bank_accounts (
                    user_id INTEGER PRIMARY KEY,
                    account_no TEXT UNIQUE NOT NULL,
                    bank_name TEXT DEFAULT 'بنك الراجحي 🏦',
                    balance INTEGER DEFAULT 1000,
                    total_earned INTEGER DEFAULT 1000,
                    shield_until INTEGER DEFAULT 0,
                    last_salary INTEGER DEFAULT 0,
                    last_tip INTEGER DEFAULT 0,
                    last_rob INTEGER DEFAULT 0,
                    last_invest INTEGER DEFAULT 0,
                    created_at INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS user_items (
                    user_id INTEGER NOT NULL,
                    item_key TEXT NOT NULL,
                    qty INTEGER DEFAULT 0,
                    PRIMARY KEY (user_id, item_key)
                );

                CREATE TABLE IF NOT EXISTS marriages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    user1_id INTEGER NOT NULL,
                    user2_id INTEGER NOT NULL,
                    dowry INTEGER DEFAULT 0,
                    love_score INTEGER DEFAULT 100,
                    married_at INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS whispers (
                    token TEXT PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    sender_id INTEGER NOT NULL,
                    sender_name TEXT DEFAULT '',
                    target_id INTEGER DEFAULT 0,
                    target_username TEXT DEFAULT '',
                    text TEXT NOT NULL,
                    opened_count INTEGER DEFAULT 0,
                    created_at INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS bios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER DEFAULT 0,
                    text TEXT UNIQUE NOT NULL,
                    likes INTEGER DEFAULT 0,
                    created_at INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS mod_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    actor_id INTEGER DEFAULT 0,
                    target_id INTEGER DEFAULT 0,
                    action TEXT NOT NULL,
                    details TEXT DEFAULT '',
                    created_at INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS pending_captchas (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    msg_id INTEGER DEFAULT 0,
                    expires_at INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS user_states (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    data_json TEXT DEFAULT '{}',
                    expires_at INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS banned_users (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    reason TEXT DEFAULT '',
                    by_id INTEGER DEFAULT 0,
                    banned_at INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS group_notes (
                    chat_id INTEGER NOT NULL,
                    note_norm TEXT NOT NULL,
                    note_raw TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_by INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, note_norm)
                );
                """
            )
            # ترحيل آمن لأعمدة البنك الإضافية إذا كانت القاعدة قديمة
            existing_cols = {
                r["name"] for r in c.execute("PRAGMA table_info(bank_accounts)").fetchall()
            }
            bank_extra_cols = {
                "loan_amount": "INTEGER DEFAULT 0",
                "last_daily": "INTEGER DEFAULT 0",
                "streak": "INTEGER DEFAULT 0",
                "last_work": "INTEGER DEFAULT 0",
                "last_mine": "INTEGER DEFAULT 0",
                "donated_total": "INTEGER DEFAULT 0",
                "rob_wins": "INTEGER DEFAULT 0",
            }
            for col_name, col_def in bank_extra_cols.items():
                if col_name not in existing_cols:
                    c.execute(f"ALTER TABLE bank_accounts ADD COLUMN {col_name} {col_def}")
            # إعداد القيم الافتراضية للبوت
            defaults = {
                "bot_locked": "0",
                "forced_sub": "0",
                "forced_channel": DEV_CHANNEL,
                "bot_name": DEFAULT_BOT_NAME,
                "auto_leave_small": "0",
                "min_members": "10",
            }
            for k, v in defaults.items():
                c.execute("INSERT OR IGNORE INTO bot_settings (key, value) VALUES (?, ?)", (k, v))

            # تعبئة البايو الافتراضي
            ts = now_ts()
            for bio_txt in PRESET_GULF_BIOS:
                c.execute(
                    "INSERT OR IGNORE INTO bios (user_id, text, likes, created_at) VALUES (?, ?, ?, ?)",
                    (DEV_ID, bio_txt, random.randint(5, 45), ts),
                )

    # --- إعدادات البوت العامة ---
    def get_setting(self, key: str, default: str = "") -> str:
        with self.conn() as c:
            row = c.execute("SELECT value FROM bot_settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO bot_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    # --- المجموعات ---
    def ensure_group(self, chat_id: int, title: str = "") -> dict[str, Any]:
        ts = now_ts()
        with self.conn() as c:
            row = c.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,)).fetchone()
            if not row:
                c.execute(
                    "INSERT INTO groups (chat_id, title, bot_name, locks_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (chat_id, title or "", self.get_setting("bot_name", DEFAULT_BOT_NAME), json.dumps(DEFAULT_LOCKS), ts),
                )
                row = c.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,)).fetchone()
            elif title and row["title"] != title:
                c.execute("UPDATE groups SET title = ? WHERE chat_id = ?", (title, chat_id))
                row = c.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,)).fetchone()
        data = dict(row)
        locks = dict(DEFAULT_LOCKS)
        try:
            locks.update(json.loads(data.get("locks_json") or "{}"))
        except Exception:
            pass
        data["locks"] = locks
        return data

    def update_group(self, chat_id: int, **fields: Any) -> None:
        if not fields:
            return
        self.ensure_group(chat_id)
        if "locks" in fields:
            fields["locks_json"] = json.dumps(fields.pop("locks"), ensure_ascii=False)
        cols = ", ".join(f"{k} = ?" for k in fields.keys())
        vals = list(fields.values()) + [chat_id]
        with self.conn() as c:
            c.execute(f"UPDATE groups SET {cols} WHERE chat_id = ?", vals)

    def get_lock(self, chat_id: int, lock_key: str) -> bool:
        grp = self.ensure_group(chat_id)
        return bool(grp["locks"].get(lock_key, False))

    def set_lock(self, chat_id: int, lock_key: str, state: bool) -> dict[str, bool]:
        grp = self.ensure_group(chat_id)
        locks = grp["locks"]
        locks[lock_key] = bool(state)
        self.update_group(chat_id, locks=locks)
        return locks

    # --- المستخدمين والتفاعل ---
    def upsert_user(self, user: types.User) -> None:
        if not user:
            return
        uname = (user.username or "").lower()
        fname = user.first_name or ""
        with self.conn() as c:
            c.execute(
                "INSERT INTO users (user_id, username, first_name, last_seen) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name, last_seen=excluded.last_seen",
                (user.id, uname, fname, now_ts()),
            )

    def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        with self.conn() as c:
            row = c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def find_user_by_username(self, username: str) -> Optional[dict[str, Any]]:
        uname = username.lstrip("@").lower().strip()
        if not uname:
            return None
        with self.conn() as c:
            row = c.execute("SELECT * FROM users WHERE LOWER(username) = ?", (uname,)).fetchone()
            return dict(row) if row else None

    def touch_group_user(self, chat_id: int, user_id: int, inc_msg: bool = True) -> dict[str, Any]:
        td = today_str()
        ts = now_ts()
        with self.conn() as c:
            row = c.execute(
                "SELECT * FROM group_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            if not row:
                c.execute(
                    "INSERT INTO group_users (chat_id, user_id, msgs_count, daily_msgs, daily_date, joined_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (chat_id, user_id, 1 if inc_msg else 0, 1 if inc_msg else 0, td, ts),
                )
            elif inc_msg:
                if row["daily_date"] == td:
                    c.execute(
                        "UPDATE group_users SET msgs_count = msgs_count + 1, daily_msgs = daily_msgs + 1 WHERE chat_id = ? AND user_id = ?",
                        (chat_id, user_id),
                    )
                else:
                    c.execute(
                        "UPDATE group_users SET msgs_count = msgs_count + 1, daily_msgs = 1, daily_date = ? WHERE chat_id = ? AND user_id = ?",
                        (td, chat_id, user_id),
                    )
            row = c.execute(
                "SELECT * FROM group_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            return dict(row)

    def get_group_user(self, chat_id: int, user_id: int) -> dict[str, Any]:
        return self.touch_group_user(chat_id, user_id, inc_msg=False)

    # --- الرتب ---
    def set_rank(self, chat_id: int, user_id: int, level: int, by_id: int = 0) -> None:
        with self.conn() as c:
            if level <= RANK_MEMBER:
                c.execute("DELETE FROM ranks WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            else:
                c.execute(
                    "INSERT INTO ranks (chat_id, user_id, rank_level, promoted_by, created_at) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(chat_id, user_id) DO UPDATE SET rank_level=excluded.rank_level, promoted_by=excluded.promoted_by",
                    (chat_id, user_id, level, by_id, now_ts()),
                )

    def get_db_rank(self, chat_id: int, user_id: int) -> int:
        if user_id == DEV_ID:
            return RANK_OWNER
        with self.conn() as c:
            g_row = c.execute(
                "SELECT rank_level FROM ranks WHERE chat_id = 0 AND user_id = ?", (user_id,)
            ).fetchone()
            if g_row and g_row["rank_level"] >= RANK_DEV:
                return int(g_row["rank_level"])
            l_row = c.execute(
                "SELECT rank_level FROM ranks WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            return int(l_row["rank_level"]) if l_row else RANK_MEMBER

    def get_rank_list(self, chat_id: int, level: int) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT r.user_id, u.first_name, u.username FROM ranks r "
                "LEFT JOIN users u ON r.user_id = u.user_id "
                "WHERE r.chat_id = ? AND r.rank_level = ?",
                (chat_id, level),
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_group_ranks(self, chat_id: int, level: Optional[int] = None) -> int:
        with self.conn() as c:
            if level is None:
                cur = c.execute("DELETE FROM ranks WHERE chat_id = ?", (chat_id,))
            else:
                cur = c.execute("DELETE FROM ranks WHERE chat_id = ? AND rank_level = ?", (chat_id, level))
            return cur.rowcount

    # --- العقوبات العامة والمحلية ---
    def set_global_punishment(self, user_id: int, kind: str, reason: str = "", by_id: int = 0) -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO global_punishments (user_id, kind, reason, by_id, created_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(user_id, kind) DO UPDATE SET reason=excluded.reason, by_id=excluded.by_id",
                (user_id, kind, reason, by_id, now_ts()),
            )

    def remove_global_punishment(self, user_id: int, kind: str) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM global_punishments WHERE user_id = ? AND kind = ?", (user_id, kind))

    def is_globally_punished(self, user_id: int, kind: str) -> bool:
        with self.conn() as c:
            row = c.execute(
                "SELECT 1 FROM global_punishments WHERE user_id = ? AND kind = ?", (user_id, kind)
            ).fetchone()
            return bool(row)

    def list_global_punishments(self, kind: str) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT g.*, u.first_name, u.username FROM global_punishments g "
                "LEFT JOIN users u ON g.user_id = u.user_id WHERE g.kind = ?",
                (kind,),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- التحذيرات والكتم المحلي ---
    def add_warn(self, chat_id: int, user_id: int) -> int:
        self.touch_group_user(chat_id, user_id, inc_msg=False)
        with self.conn() as c:
            c.execute(
                "UPDATE group_users SET warns = warns + 1 WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            row = c.execute(
                "SELECT warns FROM group_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            return int(row["warns"])

    def set_warns(self, chat_id: int, user_id: int, count: int) -> None:
        self.touch_group_user(chat_id, user_id, inc_msg=False)
        with self.conn() as c:
            c.execute(
                "UPDATE group_users SET warns = ? WHERE chat_id = ? AND user_id = ?",
                (max(0, count), chat_id, user_id),
            )

    def set_mute(self, chat_id: int, user_id: int, until_ts: int) -> None:
        """until_ts: -1 = دائم، 0 = غير مكتوم، >0 = timestamp."""
        self.touch_group_user(chat_id, user_id, inc_msg=False)
        with self.conn() as c:
            c.execute(
                "UPDATE group_users SET muted_until = ? WHERE chat_id = ? AND user_id = ?",
                (until_ts, chat_id, user_id),
            )

    def is_muted(self, chat_id: int, user_id: int) -> bool:
        with self.conn() as c:
            row = c.execute(
                "SELECT muted_until FROM group_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            if not row:
                return False
            mu = int(row["muted_until"] or 0)
            if mu == 0:
                return False
            if mu == -1:
                return True
            if mu > now_ts():
                return True
            c.execute(
                "UPDATE group_users SET muted_until = 0 WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            return False

    def set_restricted(self, chat_id: int, user_id: int, flag: bool) -> None:
        self.touch_group_user(chat_id, user_id, inc_msg=False)
        with self.conn() as c:
            c.execute(
                "UPDATE group_users SET restricted = ? WHERE chat_id = ? AND user_id = ?",
                (1 if flag else 0, chat_id, user_id),
            )

    # --- الكلمات الممنوعة ---
    def add_banned_word(self, chat_id: int, word: str, by_id: int = 0) -> None:
        w = norm_ar(word)
        if not w:
            return
        with self.conn() as c:
            c.execute(
                "INSERT OR IGNORE INTO banned_words (chat_id, word, added_by) VALUES (?, ?, ?)",
                (chat_id, w, by_id),
            )

    def remove_banned_word(self, chat_id: int, word: str) -> bool:
        w = norm_ar(word)
        with self.conn() as c:
            cur = c.execute("DELETE FROM banned_words WHERE chat_id = ? AND word = ?", (chat_id, w))
            return cur.rowcount > 0

    def get_banned_words(self, chat_id: int) -> list[str]:
        with self.conn() as c:
            rows = c.execute("SELECT word FROM banned_words WHERE chat_id = ?", (chat_id,)).fetchall()
            return [r["word"] for r in rows]

    # --- الردود المخصصة ---
    def save_reply(
        self,
        chat_id: int,
        trigger_raw: str,
        reply_type: str = "text",
        reply_text: str = "",
        file_id: str = "",
        by_id: int = 0,
    ) -> None:
        tn = norm_ar(trigger_raw)
        if not tn:
            return
        with self.conn() as c:
            c.execute(
                "INSERT INTO custom_replies (chat_id, trigger_norm, trigger_raw, reply_type, reply_text, file_id, created_by) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_id, trigger_norm) DO UPDATE SET "
                "trigger_raw=excluded.trigger_raw, reply_type=excluded.reply_type, reply_text=excluded.reply_text, file_id=excluded.file_id",
                (chat_id, tn, trigger_raw.strip(), reply_type, reply_text, file_id, by_id),
            )

    def delete_reply(self, chat_id: int, trigger_raw: str) -> bool:
        tn = norm_ar(trigger_raw)
        with self.conn() as c:
            cur = c.execute("DELETE FROM custom_replies WHERE chat_id = ? AND trigger_norm = ?", (chat_id, tn))
            return cur.rowcount > 0

    def get_reply(self, chat_id: int, text: str) -> Optional[dict[str, Any]]:
        tn = norm_ar(text)
        if not tn:
            return None
        with self.conn() as c:
            row = c.execute(
                "SELECT * FROM custom_replies WHERE chat_id = ? AND trigger_norm = ?", (chat_id, tn)
            ).fetchone()
            if row:
                return dict(row)
            row = c.execute(
                "SELECT * FROM custom_replies WHERE chat_id = 0 AND trigger_norm = ?", (tn,)
            ).fetchone()
            return dict(row) if row else None

    def list_replies(self, chat_id: int) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute("SELECT * FROM custom_replies WHERE chat_id = ?", (chat_id,)).fetchall()
            return [dict(r) for r in rows]

    # --- سجل الإدارة ---
    def log_mod(self, chat_id: int, actor_id: int, target_id: int, action: str, details: str = "") -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO mod_logs (chat_id, actor_id, target_id, action, details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (chat_id, actor_id, target_id, action, details, now_ts()),
            )

    def get_mod_logs(self, chat_id: int, limit: int = 12) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT * FROM mod_logs WHERE chat_id = ? ORDER BY id DESC LIMIT ?", (chat_id, limit)
            ).fetchall()
            return [dict(r) for r in rows]

    # --- حالات المستخدم متعددة الخطوات ---
    def set_state(self, chat_id: int, user_id: int, state: str, data: Optional[dict[str, Any]] = None, ttl: int = 300) -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO user_states (chat_id, user_id, state, data_json, expires_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET state=excluded.state, data_json=excluded.data_json, expires_at=excluded.expires_at",
                (chat_id, user_id, state, json.dumps(data or {}, ensure_ascii=False), now_ts() + ttl),
            )

    def get_state(self, chat_id: int, user_id: int) -> Optional[dict[str, Any]]:
        with self.conn() as c:
            row = c.execute(
                "SELECT * FROM user_states WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            if not row:
                return None
            if int(row["expires_at"]) < now_ts():
                c.execute("DELETE FROM user_states WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
                return None
            return {"state": row["state"], "data": json.loads(row["data_json"] or "{}")}

    def clear_state(self, chat_id: int, user_id: int) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM user_states WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))

    # --- سجل المحظورين في المجموعة ---
    def add_ban(self, chat_id: int, user_id: int, by_id: int = 0, reason: str = "") -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO banned_users (chat_id, user_id, reason, by_id, banned_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET reason=excluded.reason, by_id=excluded.by_id, banned_at=excluded.banned_at",
                (chat_id, user_id, reason, by_id, now_ts()),
            )

    def remove_ban(self, chat_id: int, user_id: int) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM banned_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))

    def get_bans(self, chat_id: int) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT b.*, u.first_name, u.username FROM banned_users b "
                "LEFT JOIN users u ON b.user_id = u.user_id WHERE b.chat_id = ? ORDER BY b.banned_at DESC",
                (chat_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_bans(self, chat_id: int) -> list[int]:
        with self.conn() as c:
            rows = c.execute("SELECT user_id FROM banned_users WHERE chat_id = ?", (chat_id,)).fetchall()
            c.execute("DELETE FROM banned_users WHERE chat_id = ?", (chat_id,))
            return [int(r["user_id"]) for r in rows]

    # --- ملاحظات القروب (#الملاحظة) ---
    def save_note(self, chat_id: int, note_raw: str, content: str, by_id: int = 0) -> None:
        nn = norm_ar(note_raw.lstrip("#"))
        if not nn:
            return
        with self.conn() as c:
            c.execute(
                "INSERT INTO group_notes (chat_id, note_norm, note_raw, content, created_by) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_id, note_norm) DO UPDATE SET note_raw=excluded.note_raw, content=excluded.content",
                (chat_id, nn, note_raw.lstrip("#").strip(), content.strip(), by_id),
            )

    def get_note(self, chat_id: int, name: str) -> Optional[dict[str, Any]]:
        nn = norm_ar(name.lstrip("#"))
        with self.conn() as c:
            row = c.execute("SELECT * FROM group_notes WHERE chat_id = ? AND note_norm = ?", (chat_id, nn)).fetchone()
            return dict(row) if row else None

    def delete_note(self, chat_id: int, name: str) -> bool:
        nn = norm_ar(name.lstrip("#"))
        with self.conn() as c:
            cur = c.execute("DELETE FROM group_notes WHERE chat_id = ? AND note_norm = ?", (chat_id, nn))
            return cur.rowcount > 0

    def list_notes(self, chat_id: int) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute("SELECT * FROM group_notes WHERE chat_id = ? ORDER BY note_raw", (chat_id,)).fetchall()
            return [dict(r) for r in rows]


# ==============================================================================
# 5) الذاكرة المؤقتة للألعاب والحماية من التكرار والتفليش
# ==============================================================================

FLOOD_TRACKER: dict[tuple[int, int], deque[float]] = defaultdict(deque)
ANTI_NUKE_TRACKER: dict[tuple[int, int], deque[float]] = defaultdict(deque)
ADMIN_CACHE: dict[int, tuple[float, dict[int, str]]] = {}  # chat_id -> (expires, {user_id: status})
ACTIVE_TRIVIA: dict[int, dict[str, Any]] = {}  # chat_id -> {answer_norm, display_answer, reward, kind}
GUESS_GAMES: dict[int, dict[str, Any]] = {}  # chat_id -> {target, attempts, reward}
XO_GAMES: dict[str, dict[str, Any]] = {}
RPS_GAMES: dict[str, dict[str, Any]] = {}
ROULETTE_GAMES: dict[str, dict[str, Any]] = {}
WOULD_YOU_RATHER: dict[str, dict[str, Any]] = {}
TASBIH_COUNTS: dict[str, int] = {}
MEM_LOCK = threading.RLock()
BOT_USERNAME: str = ""
BOT_ID: int = 0
START_TIME: int = now_ts()

db = Database(DB_PATH)
bot: Optional[telebot.TeleBot] = None  # يُهيّأ في الدالة الرئيسية


# ==============================================================================
# 6) دوال آمنة للتعامل مع Telegram Bot API
# ==============================================================================

def safe_send(chat_id: int, text: str, **kwargs: Any) -> Optional[types.Message]:
    assert bot is not None
    kwargs.setdefault("parse_mode", "HTML")
    try:
        return bot.send_message(chat_id, text, **kwargs)
    except ApiTelegramException as exc:
        if "style" in str(exc).lower() or "bad request" in str(exc).lower():
            if "reply_markup" in kwargs and kwargs["reply_markup"] is not None:
                kwargs["reply_markup"] = strip_markup_styles(kwargs["reply_markup"])
                try:
                    return bot.send_message(chat_id, text, **kwargs)
                except Exception as exc2:
                    logger.debug("safe_send fallback error: %s", exc2)
        logger.debug("safe_send error (%s): %s", chat_id, exc)
    except Exception as exc:
        logger.debug("safe_send unexpected error: %s", exc)
    return None


def safe_reply(msg: types.Message, text: str, **kwargs: Any) -> Optional[types.Message]:
    kwargs.setdefault("reply_to_message_id", msg.message_id)
    kwargs.setdefault("allow_sending_without_reply", True)
    return safe_send(msg.chat.id, text, **kwargs)


def safe_edit(
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: Optional[types.InlineKeyboardMarkup] = None,
    parse_mode: str = "HTML",
) -> Optional[types.Message]:
    assert bot is not None
    try:
        return bot.edit_message_text(
            text=text,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )
    except ApiTelegramException as exc:
        low = str(exc).lower()
        if "message is not modified" in low:
            return None
        if ("style" in low or "bad request" in low) and reply_markup is not None:
            try:
                return bot.edit_message_text(
                    text=text,
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=strip_markup_styles(reply_markup),
                    parse_mode=parse_mode,
                )
            except Exception:
                pass
        logger.debug("safe_edit error: %s", exc)
    except Exception as exc:
        logger.debug("safe_edit unexpected error: %s", exc)
    return None


def safe_delete(chat_id: int, message_id: int) -> bool:
    assert bot is not None
    try:
        bot.delete_message(chat_id, message_id)
        return True
    except Exception:
        return False


def safe_answer(cb_id: str, text: str = "", show_alert: bool = False) -> None:
    assert bot is not None
    try:
        bot.answer_callback_query(cb_id, text=text[:200], show_alert=show_alert)
    except Exception:
        pass


def safe_react(chat_id: int, message_id: int, emoji: str = "🔥") -> None:
    assert bot is not None
    if not SUPPORTS_REACTIONS:
        return
    try:
        reaction = [types.ReactionTypeEmoji(emoji)]
        bot.set_message_reaction(chat_id, message_id, reaction=reaction, is_big=False)
    except Exception:
        pass


def get_tg_admins(chat_id: int, force_refresh: bool = False) -> dict[int, str]:
    """جلب مشرفي المجموعة مع كاش سريع (45 ثانية)."""
    assert bot is not None
    now = time.time()
    with MEM_LOCK:
        cached = ADMIN_CACHE.get(chat_id)
        if not force_refresh and cached and cached[0] > now:
            return cached[1]
    result: dict[int, str] = {}
    try:
        admins = bot.get_chat_administrators(chat_id)
        for adm in admins:
            result[adm.user.id] = adm.status  # 'creator' or 'administrator'
            db.upsert_user(adm.user)
    except Exception:
        pass
    with MEM_LOCK:
        ADMIN_CACHE[chat_id] = (now + 45.0, result)
    return result


def get_user_rank(chat_id: int, user_id: int) -> int:
    """الرتبة الفعلية للعضو (تدمج رتب القاعدة مع صلاحيات مشرفي تيليجرام)."""
    if user_id == DEV_ID:
        return RANK_OWNER
    db_rank = db.get_db_rank(chat_id, user_id)
    if db_rank >= RANK_DEV:
        return db_rank
    if chat_id < 0:
        tg_admins = get_tg_admins(chat_id)
        status = tg_admins.get(user_id)
        if status == "creator":
            return max(db_rank, RANK_GROUP_OWNER)
        if status == "administrator":
            return max(db_rank, RANK_ADMIN)
    return db_rank


def rank_title(level: int) -> str:
    return RANK_TITLES.get(level, "عضو 👤")


def is_group(msg: types.Message) -> bool:
    return msg.chat.type in ("group", "supergroup")


def check_forced_sub(user_id: int) -> tuple[bool, str]:
    """التحقق من الاشتراك الإجباري في قناة السورس إذا فعّله المطور."""
    if user_id == DEV_ID or db.get_db_rank(0, user_id) >= RANK_DEV:
        return True, ""
    if db.get_setting("forced_sub", "0") != "1":
        return True, ""
    ch = db.get_setting("forced_channel", DEV_CHANNEL).lstrip("@").strip() or DEV_CHANNEL
    assert bot is not None
    try:
        member = bot.get_chat_member(f"@{ch}", user_id)
        if member.status in ("left", "kicked"):
            return False, ch
    except Exception:
        # في حال البوت مو مشرف في القناة، نتجاوز بسلاسة ما نعطل الأعضاء
        return True, ""
    return True, ""


def forced_sub_markup(channel: str) -> types.InlineKeyboardMarkup:
    mk = types.InlineKeyboardMarkup()
    mk.add(ikb(f"📢 اشترك في القناة @{channel}", url=f"https://t.me/{channel}", style="primary"))
    mk.add(ikb("✅ تم الاشتراك، تحقق الحين", callback_data="check_fsub", style="success"))
    return mk


# ==============================================================================
# 7) تحليل الهدف (بالرد / بالمعرف / بالأيدي) + التحقق من الصلاحيات
# ==============================================================================

def resolve_target(msg: types.Message, arg_text: str = "") -> tuple[Optional[int], str, Optional[str]]:
    """
    إرجاع (user_id, display_name, username) للهدف من:
    1) الرد على رسالة
    2) المنشن المباشر (text_mention)
    3) المعرف @username من النص
    4) الأيدي الرقمي من النص
    """
    if msg.reply_to_message and msg.reply_to_message.from_user:
        u = msg.reply_to_message.from_user
        db.upsert_user(u)
        return u.id, (u.first_name or str(u.id)), u.username

    if msg.entities:
        for ent in msg.entities:
            if ent.type == "text_mention" and ent.user:
                db.upsert_user(ent.user)
                return ent.user.id, (ent.user.first_name or str(ent.user.id)), ent.user.username

    tokens = (arg_text or "").strip().split()
    for tok in tokens:
        if tok.startswith("@") and len(tok) > 3:
            u_row = db.find_user_by_username(tok)
            if u_row:
                return int(u_row["user_id"]), (u_row["first_name"] or tok), u_row["username"]
            # محاولة الاستعلام من تيليجرام
            assert bot is not None
            try:
                ch = bot.get_chat(tok)
                if ch and ch.id > 0:
                    return ch.id, (ch.first_name or tok), ch.username
            except Exception:
                pass
        if re.fullmatch(r"\d{5,15}", tok):
            uid = int(tok)
            u_row = db.get_user(uid)
            if u_row:
                return uid, (u_row["first_name"] or str(uid)), u_row["username"]
            try:
                assert bot is not None
                cm = bot.get_chat_member(msg.chat.id, uid)
                db.upsert_user(cm.user)
                return uid, (cm.user.first_name or str(uid)), cm.user.username
            except Exception:
                return uid, f"المستخدم {uid}", None

    return None, "", None


def can_act_on(actor_id: int, target_id: int, chat_id: int) -> tuple[bool, str]:
    if target_id == BOT_ID:
        return False, "أفا عليك! تبي تطبق الأمر علي أنا؟ 😅"
    if target_id == DEV_ID and actor_id != DEV_ID:
        return False, "وش عندك؟ هذا المطور الأساسي ما ينلمس! 🔥"
    actor_rank = get_user_rank(chat_id, actor_id)
    target_rank = get_user_rank(chat_id, target_id)
    if actor_id != DEV_ID and actor_rank <= target_rank:
        return False, f"ما تقدر تطبق الأمر على {rank_title(target_rank)}، رتبته أعلى منك أو مساوية لك! ✋"
    return True, ""


def apply_chat_mute(chat_id: int, user_id: int, until_ts: int = 0) -> bool:
    """تقييد إرسال الرسائل في تيليجرام مع تسجيل الكتم في القاعدة."""
    assert bot is not None
    db.set_mute(chat_id, user_id, -1 if until_ts == 0 else until_ts)
    try:
        perms = types.ChatPermissions(can_send_messages=False)
        bot.restrict_chat_member(
            chat_id,
            user_id,
            permissions=perms,
            until_date=0 if until_ts == 0 else until_ts,
        )
        return True
    except Exception:
        # حتى لو ما قدر يقيد عبر API، الكتم المحلي بالقاعدة يحذف رسائله تلقائياً
        return False


def lift_chat_mute(chat_id: int, user_id: int) -> bool:
    assert bot is not None
    db.set_mute(chat_id, user_id, 0)
    db.set_restricted(chat_id, user_id, False)
    try:
        perms = types.ChatPermissions(
            can_send_messages=True,
            can_send_audios=True,
            can_send_documents=True,
            can_send_photos=True,
            can_send_videos=True,
            can_send_video_notes=True,
            can_send_voice_notes=True,
            can_send_polls=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_invite_users=True,
        )
        bot.restrict_chat_member(chat_id, user_id, permissions=perms)
        return True
    except Exception:
        return False


# ==============================================================================
# 8) محرك الحماية الذكي (Locks + Anti-Flood + Bad Words + Anti-Raid + Anti-Nuke)
# ==============================================================================

def message_has_link(msg: types.Message) -> bool:
    text = msg.text or msg.caption or ""
    entities = (msg.entities or []) + (msg.caption_entities or [])
    for ent in entities:
        if ent.type in ("url", "text_link"):
            return True
    return bool(_URL_RE.search(text))


def message_has_username(msg: types.Message) -> bool:
    text = msg.text or msg.caption or ""
    entities = (msg.entities or []) + (msg.caption_entities or [])
    for ent in entities:
        if ent.type == "mention":
            return True
    return bool(_USERNAME_RE.search(text))


def message_has_badword(chat_id: int, text: str) -> Optional[str]:
    if not text:
        return None
    normed = norm_ar(text)
    words = db.get_banned_words(chat_id) + [norm_ar(w) for w in DEFAULT_BAD_WORDS]
    for w in words:
        if not w:
            continue
        if re.search(rf"(?:^|\s){re.escape(w)}(?:$|\s)", normed) or (len(w) >= 3 and w in normed.split()):
            return w
    return None


def detect_lock_violation(msg: types.Message, grp: dict[str, Any]) -> Optional[str]:
    """فحص الرسالة ضد جميع أقفال الحماية وإرجاع سبب المخالفة بالعربية."""
    locks = grp["locks"]
    chat_id = msg.chat.id
    text = msg.text or msg.caption or ""

    if locks.get("chat"):
        return "الدردشة مقفلة حالياً 🔒"

    if msg.sender_chat and msg.sender_chat.id != chat_id and locks.get("channels"):
        return "إرسال القنوات مقفل 📢"

    if locks.get("forwards") and (getattr(msg, "forward_date", None) or getattr(msg, "forward_origin", None)):
        return "التوجيه مقفل 🔁"

    if locks.get("forward_channels"):
        fo = getattr(msg, "forward_origin", None)
        fchat = getattr(msg, "forward_from_chat", None)
        if (fo and getattr(fo, "type", "") == "channel") or (fchat and getattr(fchat, "type", "") == "channel"):
            return "توجيه القنوات مقفل 📡"

    if locks.get("inline") and (getattr(msg, "via_bot", None) or getattr(msg, "reply_markup", None)):
        return "الإنلاين والأزرار مقفلة ⚡"

    if locks.get("links") and message_has_link(msg):
        return "الروابط مقفلة 🔗"

    if locks.get("usernames") and message_has_username(msg):
        return "المعرفات والتاق مقفلة 🏷️"

    if locks.get("badwords"):
        bad = message_has_badword(chat_id, text)
        if bad:
            return "الألفاظ المخالفة ممنوعة 🤬"

    if locks.get("long") and len(text) > int(grp.get("long_msg_limit", 450)):
        return "الكلايش والرسائل الطويلة مقفلة 📜"

    if locks.get("emojis") and text:
        emoji_cnt = len(re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", text))
        if emoji_cnt >= 12:
            return "كثرة الإيموجي ممنوعة 😄"

    if locks.get("arabic_only") and text:
        if re.search(r"[A-Za-z]{4,}", text):
            return "الكتابة بغير العربية مقفلة حالياً 🇸🇦"

    ctype = msg.content_type
    if locks.get("media") and ctype in ("photo", "video", "video_note", "audio", "voice", "sticker", "animation", "document"):
        return "الوسائط مقفلة 🖼️"
    if locks.get("photos") and ctype == "photo":
        return "الصور مقفلة 📸"
    if locks.get("videos") and ctype in ("video", "video_note"):
        return "الفيديوهات مقفلة 🎬"
    if locks.get("audio") and ctype in ("audio", "voice"):
        return "الصوتيات والبصمات مقفلة 🎙️"
    if locks.get("stickers") and ctype == "sticker":
        return "الملصقات مقفلة 🧩"
    if locks.get("gifs") and ctype == "animation":
        return "المتحركات مقفلة 🎞️"
    if locks.get("documents") and ctype == "document":
        return "الملفات مقفلة 📁"
    if locks.get("contacts") and ctype == "contact":
        return "جهات الاتصال مقفلة 📞"
    if locks.get("locations") and ctype in ("location", "venue"):
        return "المواقع مقفلة 📍"
    if locks.get("polls") and ctype == "poll":
        return "الاستفتاءات مقفلة 📊"
    if locks.get("games") and ctype in ("dice", "game"):
        return "الألعاب مقفلة 🎲"

    # فحص التكرار (Anti-Flood)
    if locks.get("flood") and msg.from_user:
        key = (chat_id, msg.from_user.id)
        now = time.time()
        limit = int(grp.get("flood_limit", 5))
        win = int(grp.get("flood_window", 5))
        with MEM_LOCK:
            dq = FLOOD_TRACKER[key]
            dq.append(now)
            while dq and now - dq[0] > win:
                dq.popleft()
            if len(dq) > limit:
                dq.clear()
                return "التكرار والسبام ممنوع 🚨"

    return None


def apply_violation_penalty(msg: types.Message, grp: dict[str, Any], reason: str) -> None:
    """تطبيق عقوبة المخالفة (مسح / كتم / طرد / تقييد) بأسلوب خليجي."""
    chat_id = msg.chat.id
    safe_delete(chat_id, msg.message_id)
    mode = grp.get("lock_action", "delete")

    # إذا كانت الرسالة مرسلة باسم قناة، نتعامل مع sender_chat مباشرة
    if msg.sender_chat and msg.sender_chat.id != chat_id:
        if mode == "kick":
            assert bot is not None
            try:
                bot.ban_chat_sender_chat(chat_id, msg.sender_chat.id)
                safe_send(chat_id, f"🚫 <b>تم حظر القناة</b> <code>{esc(msg.sender_chat.title or msg.sender_chat.id)}</code> <b>({esc(reason)})</b>")
            except Exception:
                pass
        return

    if not msg.from_user:
        return
    uid = msg.from_user.id
    u_mention = mention_html(uid, msg.from_user.first_name)

    if mode == "mute" or "التكرار" in reason:
        dur = 120 if "التكرار" in reason else 600
        apply_chat_mute(chat_id, uid, now_ts() + dur)
        safe_send(
            chat_id,
            fmt_card(
                "تنبيـه الحمايـة التلقائـي",
                [("العضـو", u_mention), ("العقوبـة", f"كتم {format_duration_ar(dur)} 🔇"), ("السبـب", esc(reason))],
                footer=False,
            ),
        )
    elif mode == "kick":
        assert bot is not None
        try:
            bot.ban_chat_member(chat_id, uid)
            bot.unban_chat_member(chat_id, uid)
            safe_send(chat_id, f"🥾 <b>تم طرد {u_mention}</b> — <i>{esc(reason)}</i>")
        except Exception:
            pass
    elif mode == "restrict":
        assert bot is not None
        try:
            bot.restrict_chat_member(
                chat_id, uid,
                permissions=types.ChatPermissions(can_send_messages=True, can_send_other_messages=False),
                until_date=now_ts() + 600,
            )
            db.set_restricted(chat_id, uid, True)
            safe_send(chat_id, f"⛓️ <b>تم تقييد وسائط {u_mention} لمدة 10 دقائق</b> — <i>{esc(reason)}</i>")
        except Exception:
            pass
    else:
        if "التعديل" not in reason and "الدردشة" not in reason:
            sent = safe_send(chat_id, f"⚠️ {u_mention} المعذرة، <b>{esc(reason)}</b>")
            if sent:
                threading.Timer(6.0, safe_delete, args=(chat_id, sent.message_id)).start()


def enforce_protection(msg: types.Message) -> bool:
    """
    تشغيل كافة فحوصات الحماية على رسالة القروب.
    ترجع True إذا كانت الرسالة مخالفة وتم التعامل معها (يجب إيقاف المعالجة بعدها).
    """
    if not is_group(msg):
        return False
    chat_id = msg.chat.id
    grp = db.ensure_group(chat_id, msg.chat.title or "")

    # إشعارات الخدمة (دخول/خروج/تثبيت...)
    if msg.content_type in (
        "new_chat_members", "left_chat_member", "new_chat_title",
        "new_chat_photo", "delete_chat_photo", "pinned_message",
    ):
        if grp["locks"].get("service"):
            safe_delete(chat_id, msg.message_id)
        return False

    if not grp.get("activated"):
        return False

    uid = msg.from_user.id if msg.from_user else 0
    if uid:
        db.upsert_user(msg.from_user)
        db.touch_group_user(chat_id, uid, inc_msg=True)

        # 1) فحص الحظر العام والكتم العام
        if db.is_globally_punished(uid, "gban"):
            safe_delete(chat_id, msg.message_id)
            assert bot is not None
            try:
                bot.ban_chat_member(chat_id, uid)
            except Exception:
                pass
            return True
        if db.is_globally_punished(uid, "gmute"):
            safe_delete(chat_id, msg.message_id)
            return True

        # 2) فحص الكتم المحلي
        if get_user_rank(chat_id, uid) < RANK_ADMIN and db.is_muted(chat_id, uid):
            safe_delete(chat_id, msg.message_id)
            return True

        # 3) فحص التحقق (Captcha) المعلق
        with db.conn() as c:
            cap = c.execute(
                "SELECT 1 FROM pending_captchas WHERE chat_id = ? AND user_id = ?", (chat_id, uid)
            ).fetchone()
        if cap:
            safe_delete(chat_id, msg.message_id)
            return True

        # 4) المميز والأدمن وفوق معفيين من الأقفال
        if get_user_rank(chat_id, uid) >= RANK_VIP:
            return False

    # 5) فحص الأقفال
    violation = detect_lock_violation(msg, grp)
    if violation:
        apply_violation_penalty(msg, grp, violation)
        return True

    return False


# ==============================================================================
# 9) أوامر التفعيل، الرتب، الحماية، والإشراف
# ==============================================================================

def cmd_activate_group(msg: types.Message) -> None:
    if not is_group(msg) or not msg.from_user:
        return
    chat_id = msg.chat.id
    uid = msg.from_user.id
    rank = get_user_rank(chat_id, uid)
    if rank < RANK_ADMIN:
        safe_reply(msg, "❌ <b>المعذرة يا الطيب،</b> التفعيل خاص بمشرفي القروب والمالك والمطور بس!")
        return
    grp = db.ensure_group(chat_id, msg.chat.title or "")
    if grp.get("activated"):
        safe_reply(
            msg,
            fmt_card(
                f"القـروب مفعّـل مسبقـاً فـي {esc(grp['bot_name'])}",
                [("بواسطـة", mention_html(uid, msg.from_user.first_name))],
                bullets=[
                    "اكتـب <code>الاعدادات</code> لفتـح لوحـة الأقفـال الملونـة",
                    "اكتـب <code>الاوامر</code> لعـرض دليـل الأوامـر الشامـل",
                ],
            ),
        )
        return

    db.update_group(chat_id, activated=1, added_by=uid, activated_at=now_ts())
    safe_react(chat_id, msg.message_id, "🔥")
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        ikb("⚙️ لوحة الإعدادات", callback_data="panel:main", style="primary"),
        ikb("📚 قائمة الأوامر", callback_data="help:main", style="success"),
    )
    mk.add(ikb(f"📢 قناة السورس @{DEV_CHANNEL}", url=DEV_CHANNEL_URL))
    safe_reply(
        msg,
        fmt_card(
            f"أبشـر بعـزّك! تـم تفعيـل بـوت {esc(grp['bot_name'])}",
            [
                ("القـروب", f"<code>{esc(msg.chat.title)}</code>"),
                ("المُفعّـل", mention_html(uid, msg.from_user.first_name)),
            ],
            "درع الحمايـة اشتغـل الحـين بكامـل طاقتـه،\nوأنظمـة البنـك والـزواج والألعـاب والهمسـة صـارت جاهـزة.",
            [
                "تأكـد مـن إعطـاء البـوت كامـل الصلاحيـات لضمان الحـذف والحظـر",
                "اضغـط علـى الأزرار بالأسـفل لإدارة الأقفـال والأوامـر",
            ],
        ),
        reply_markup=mk,
    )


def cmd_deactivate_group(msg: types.Message) -> None:
    if not is_group(msg) or not msg.from_user:
        return
    chat_id = msg.chat.id
    if get_user_rank(chat_id, msg.from_user.id) < RANK_GROUP_OWNER:
        safe_reply(msg, "❌ <b>التعطيل خاص بالمالك الأساسي أو المطور فقط!</b>")
        return
    db.update_group(chat_id, activated=0)
    safe_reply(
        msg,
        fmt_card(
            "تـم تعطيـل البـوت فـي القـروب",
            [("القـروب", f"<code>{esc(msg.chat.title)}</code>")],
            "أوقفنـا جميـع أوامـر الحمايـة والترفيـه مؤقتـاً.",
            ["لإعـادة التشغيـل بأي وقـت اكتـب <code>تفعيل</code>"],
        ),
    )


def handle_lock_unlock(msg: types.Message, cmd_norm: str) -> bool:
    """معالجة أوامر قفل/فتح للأقفال الفردية أو الكل."""
    if not is_group(msg) or not msg.from_user:
        return False
    m = re.match(r"^(قفل|فتح)\s+(.+)$", cmd_norm)
    if not m:
        return False
    action, raw_target = m.group(1), m.group(2).strip()
    chat_id = msg.chat.id
    if get_user_rank(chat_id, msg.from_user.id) < RANK_ADMIN:
        safe_reply(msg, "❌ <b>هالأمر للمشرفين والمدراء فقط يا غالي!</b>")
        return True

    state = action == "قفل"
    verb = "تم قفل" if state else "تم فتح"
    icon = "🔒" if state else "🔓"

    # قفل / فتح الترحيب أو التحقق أو التفليش أو الايدي
    if raw_target in ("الترحيب", "ترحيب"):
        db.update_group(chat_id, welcome_enabled=0 if state else 1)
        safe_reply(msg, f"{icon} <b>{'تم تعطيل' if state else 'تم تفعيل'} الترحيب بالأعضاء الجدد!</b>")
        return True
    if raw_target in ("التحقق", "تحقق", "الكابتشا"):
        db.update_group(chat_id, captcha_enabled=0 if state else 1)
        safe_reply(msg, f"{icon} <b>{'تم إيقاف' if state else 'تم تفعيل'} التحقق (الكابتشا) للأعضاء الجدد!</b>")
        return True
    if raw_target in ("التصفيه", "التصفية", "التفليش", "حمايه التصفيه"):
        db.update_group(chat_id, antinuke_enabled=0 if state else 1)
        safe_reply(msg, f"{icon} <b>{'تم إيقاف' if state else 'تم تفعيل'} حماية التصفية (مكافحة تهكير المشرفين)!</b>")
        return True
    if raw_target in ("الايدي", "ايدي"):
        db.update_group(chat_id, id_enabled=0 if state else 1)
        safe_reply(msg, f"{icon} <b>{'تم قفل' if state else 'تم فتح'} أمر الأيدي!</b>")
        return True
    if raw_target in ("صوره الايدي", "صورة الايدي"):
        db.update_group(chat_id, id_photo_enabled=0 if state else 1)
        safe_reply(msg, f"{icon} <b>{'تم إخفاء' if state else 'تم إظهار'} صورة البروفايل في الأيدي!</b>")
        return True

    if raw_target in ("الكل", "كل شي", "جميع الاقفال"):
        grp = db.ensure_group(chat_id)
        locks = {k: state for k in grp["locks"].keys()}
        if not state:
            locks["chat"] = False
        db.update_group(chat_id, locks=locks)
        safe_reply(msg, f"{icon} <b>{verb} جميع أقفال الحماية في القروب بنجاح!</b>")
        return True

    lock_key = LOCK_ALIASES.get(raw_target)
    if not lock_key:
        return False

    db.set_lock(chat_id, lock_key, state)
    # إذا كان القفل هو الدردشة، نحدّث صلاحيات القروب في تيليجرام أيضاً
    if lock_key == "chat":
        assert bot is not None
        try:
            bot.set_chat_permissions(
                chat_id,
                types.ChatPermissions(
                    can_send_messages=not state,
                    can_send_audios=not state,
                    can_send_documents=not state,
                    can_send_photos=not state,
                    can_send_videos=not state,
                    can_send_video_notes=not state,
                    can_send_voice_notes=not state,
                    can_send_polls=not state,
                    can_send_other_messages=not state,
                    can_add_web_page_previews=not state,
                ),
            )
        except Exception:
            pass

    db.log_mod(chat_id, msg.from_user.id, 0, f"{action}_{lock_key}", LOCK_KEYS[lock_key])
    safe_reply(
        msg,
        f"{icon} <b>{verb} {LOCK_KEYS[lock_key]} بنجاح!</b>\n"
        f"👤 <b>بواسطة:</b> {mention_html(msg.from_user.id, msg.from_user.first_name)}",
    )
    return True


def handle_rank_commands(msg: types.Message, cmd_norm: str) -> bool:
    """إدارة الرتب: رفع/تنزيل (مطور، مالك، مدير، ادمن، مميز، مشرف) + عرض الرتب + مسحها."""
    if not msg.from_user:
        return False
    chat_id = msg.chat.id
    actor_id = msg.from_user.id
    actor_rank = get_user_rank(chat_id, actor_id)

    # عرض رتبتي
    if cmd_norm in ("رتبتي", "موقعي"):
        safe_reply(
            msg,
            f"🎖️ <b>رتبتك الحالية يا {mention_html(actor_id, msg.from_user.first_name)}:</b>\n"
            f"👈 <b>{rank_title(actor_rank)}</b>",
        )
        return True

    # عرض قوائم الرتب
    list_map = {
        "المطورين": (0, RANK_DEV, "قائمة المطورين الثانويين ⚙️"),
        "المالكين": (chat_id, RANK_MALIK, "قائمة المالكين في القروب 👑"),
        "المدراء": (chat_id, RANK_MANAGER, "قائمة المدراء في القروب ⚜️"),
        "الادمنيه": (chat_id, RANK_ADMIN, "قائمة الأدمنية في القروب 🛡️"),
        "المميزين": (chat_id, RANK_VIP, "قائمة المميزين في القروب ⭐"),
    }
    if cmd_norm in list_map:
        scope_id, lvl, title = list_map[cmd_norm]
        rows = db.get_rank_list(scope_id, lvl)
        if not rows:
            safe_reply(msg, f"📭 <b>{title}</b>\nلا يوجد أحد في هذه القائمة حالياً.")
            return True
        lines = [f"<b>{title}:</b>\n"]
        for idx, r in enumerate(rows, 1):
            uname = f" (@{r['username']})" if r.get("username") else ""
            lines.append(f"{idx}. {mention_html(r['user_id'], r['first_name'])}{esc(uname)}")
        safe_reply(msg, "\n".join(lines))
        return True

    # مسح الرتب
    clear_map = {
        "مسح المطورين": (0, RANK_DEV, RANK_OWNER, "المطورين الثانويين"),
        "مسح المالكين": (chat_id, RANK_MALIK, RANK_GROUP_OWNER, "المالكين"),
        "مسح المدراء": (chat_id, RANK_MANAGER, RANK_MALIK, "المدراء"),
        "مسح الادمنيه": (chat_id, RANK_ADMIN, RANK_MANAGER, "الأدمنية"),
        "مسح المميزين": (chat_id, RANK_VIP, RANK_ADMIN, "المميزين"),
        "مسح الرتب": (chat_id, None, RANK_GROUP_OWNER, "جميع رتب القروب"),
    }
    if cmd_norm in clear_map:
        scope_id, lvl, req_rank, label = clear_map[cmd_norm]
        if actor_rank < req_rank:
            safe_reply(msg, "❌ <b>صلاحياتك ما تسمح بهالأمر يا طويل العمر!</b>")
            return True
        cnt = db.clear_group_ranks(scope_id, lvl)
        safe_reply(msg, f"🗑️ <b>تم مسح {label}</b> (عددهم: <code>{cnt}</code>)")
        return True

    # رفع / تنزيل
    m = re.match(r"^(رفع|تنزيل)\s+(مطور|مالك|مدير|ادمن|مميز|مشرف)(?:\s+(.*))?$", cmd_norm)
    if not m:
        return False
    action, role_word, rest = m.group(1), m.group(2), (m.group(3) or "")
    target_id, target_name, _ = resolve_target(msg, rest)
    if not target_id:
        safe_reply(msg, f"❗ <b>رد على رسالة العضو أو اكتب معرفه/أيديه بعد الأمر:</b>\nمثال: <code>{action} {role_word} @username</code>")
        return True

    if role_word == "مشرف":
        if not is_group(msg):
            return True
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>لازم تكون مدير وفوق عشان ترفع مشرف بتيليجرام!</b>")
            return True
        assert bot is not None
        try:
            promote = action == "رفع"
            bot.promote_chat_member(
                chat_id,
                target_id,
                can_change_info=promote,
                can_delete_messages=promote,
                can_invite_users=promote,
                can_restrict_members=promote,
                can_pin_messages=promote,
                can_manage_video_chats=promote,
                can_promote_members=False,
            )
            ADMIN_CACHE.pop(chat_id, None)
            safe_reply(
                msg,
                f"{'⬆️' if promote else '⬇️'} <b>تم {action} {mention_html(target_id, target_name)} مشرف في تيليجرام!</b>",
            )
        except Exception as exc:
            safe_reply(msg, f"❌ <b>ما قدرت أعدل إشرافه:</b> تأكد أن البوت عنده صلاحية إضافة مشرفين.\n<code>{esc(exc)}</code>")
        return True

    role_cfg = {
        "مطور": (0, RANK_DEV, RANK_OWNER),
        "مالك": (chat_id, RANK_MALIK, RANK_GROUP_OWNER),
        "مدير": (chat_id, RANK_MANAGER, RANK_MALIK),
        "ادمن": (chat_id, RANK_ADMIN, RANK_MANAGER),
        "مميز": (chat_id, RANK_VIP, RANK_ADMIN),
    }
    scope_id, target_level, required_actor_level = role_cfg[role_word]
    if actor_rank < required_actor_level:
        safe_reply(msg, f"❌ <b>تحتاج رتبة {rank_title(required_actor_level)} أو أعلى لتنفيذ هذا الأمر!</b>")
        return True
    if target_id == DEV_ID and action == "تنزيل":
        safe_reply(msg, "🔥 <b>تبي تنزّل المطور الأساسي؟ صعبة شوي! 😂</b>")
        return True

    if action == "رفع":
        db.set_rank(scope_id, target_id, target_level, actor_id)
        db.log_mod(chat_id, actor_id, target_id, f"promote_{role_word}", rank_title(target_level))
        safe_reply(
            msg,
            f"🎖️ <b>كفوو! تم رفع {mention_html(target_id, target_name)}</b>\n"
            f"✨ <b>الرتبة الجديدة:</b> {rank_title(target_level)}",
        )
    else:
        db.set_rank(scope_id, target_id, RANK_MEMBER, actor_id)
        db.log_mod(chat_id, actor_id, target_id, f"demote_{role_word}", "")
        safe_reply(msg, f"⬇️ <b>تم تنزيل {mention_html(target_id, target_name)} من رتبة {role_word} بنجاح.</b>")
    return True


def handle_moderation_commands(msg: types.Message, cmd_norm: str, raw_text: str) -> bool:
    """أوامر الحظر، الطرد، الكتم، التقييد، التحذير، المسح، التثبيت، التاق، الكشف، واللقب."""
    if not is_group(msg) or not msg.from_user:
        return False
    chat_id = msg.chat.id
    actor_id = msg.from_user.id
    actor_rank = get_user_rank(chat_id, actor_id)

    # 1) أوامر العقوبات العامة (للمطور فقط)
    g_match = re.match(r"^(حظر عام|كتم عام|الغاء حظر عام|الغاء كتم عام)(?:\s+(.*))?$", cmd_norm)
    if g_match:
        if actor_rank < RANK_DEV:
            safe_reply(msg, "❌ <b>الأوامر العامة للمطورين فقط!</b>")
            return True
        g_cmd, rest = g_match.group(1), g_match.group(2) or ""
        target_id, target_name, _ = resolve_target(msg, rest)
        if not target_id:
            safe_reply(msg, "❗ <b>رد على الشخص أو اكتب أيديه/معرفه!</b>")
            return True
        if target_id == DEV_ID:
            safe_reply(msg, "🔥 <b>المطور الأساسي محصّن!</b>")
            return True
        kind = "gban" if "حظر" in g_cmd else "gmute"
        if g_cmd.startswith("الغاء"):
            db.remove_global_punishment(target_id, kind)
            safe_reply(msg, f"✅ <b>تم رفع الـ{'حظر' if kind == 'gban' else 'كتم'} العام عن {mention_html(target_id, target_name)}.</b>")
        else:
            db.set_global_punishment(target_id, kind, "قرار إداري عام", actor_id)
            if kind == "gban":
                assert bot is not None
                try:
                    bot.ban_chat_member(chat_id, target_id)
                except Exception:
                    pass
            safe_reply(msg, f"⛔ <b>تم {'حظر' if kind == 'gban' else 'كتم'} {mention_html(target_id, target_name)} عام في كل القروبات!</b>")
        return True

    # 2) مسح الرسائل: مسح / مسح 20 / تنظيف
    m_del = re.match(r"^(?:مسح|تنظيف)(?:\s+(\d+))?$", cmd_norm)
    if m_del:
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>أمر المسح للمشرفين بس!</b>")
            return True
        count = int(m_del.group(1) or 10)
        count = max(1, min(count, 100))
        safe_delete(chat_id, msg.message_id)
        deleted = 0
        if msg.reply_to_message:
            start_id = msg.reply_to_message.message_id
            end_id = msg.message_id
            if end_id - start_id <= 120:
                for mid in range(start_id, end_id):
                    if safe_delete(chat_id, mid):
                        deleted += 1
        else:
            for mid in range(msg.message_id - 1, max(1, msg.message_id - count - 1), -1):
                if safe_delete(chat_id, mid):
                    deleted += 1
        note = safe_send(chat_id, f"🧹 <b>تم مسح</b> <code>{deleted}</code> <b>رسالة بنجاح!</b>")
        if note:
            threading.Timer(4.0, safe_delete, args=(chat_id, note.message_id)).start()
        return True

    # 3) تثبيت / الغاء تثبيت
    if cmd_norm in ("تثبيت", "ثبت") and msg.reply_to_message:
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>التثبيت للمشرفين فقط!</b>")
            return True
        assert bot is not None
        try:
            bot.pin_chat_message(chat_id, msg.reply_to_message.message_id, disable_notification=False)
            safe_reply(msg, "📌 <b>تم تثبيت الرسالة في القروب!</b>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>ما قدرت أثبتها:</b> <code>{esc(exc)}</code>")
        return True

    if cmd_norm in ("الغاء تثبيت", "الغاء التثبيت", "فك التثبيت"):
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>الأمر للمشرفين فقط!</b>")
            return True
        assert bot is not None
        try:
            if msg.reply_to_message:
                bot.unpin_chat_message(chat_id, msg.reply_to_message.message_id)
            else:
                bot.unpin_all_chat_messages(chat_id)
            safe_reply(msg, "📌 <b>تم إلغاء التثبيت بنجاح!</b>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر إلغاء التثبيت:</b> <code>{esc(exc)}</code>")
        return True

    # 4) الرابط / انشاء رابط / تغيير الرابط
    if cmd_norm in ("الرابط", "رابط القروب", "انشاء رابط", "تغيير الرابط"):
        if cmd_norm != "الرابط" and actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>هالأمر للمشرفين بس!</b>")
            return True
        assert bot is not None
        try:
            if cmd_norm == "تغيير الرابط":
                link = bot.export_chat_invite_link(chat_id)
            else:
                link_obj = bot.create_chat_invite_link(chat_id)
                link = link_obj.invite_link
            mk = types.InlineKeyboardMarkup()
            mk.add(ikb("📋 نسخ رابط القروب", copy_text=link, style="primary"))
            safe_reply(msg, f"🔗 <b>رابط القروب الجاهز:</b>\n<code>{esc(link)}</code>", reply_markup=mk)
        except Exception:
            safe_reply(msg, "❌ <b>تأكد أن البوت مشرف وعنده صلاحية دعوة المستخدمين بالروابط!</b>")
        return True

    # 5) التاك / المنشن للكل
    if cmd_norm in ("تاق", "تاك", "تاك للكل", "منشن", "منشن للكل", "نداء"):
        if cmd_norm != "نداء" and actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>التاك الجماعي للمشرفين بس عشان ما يصير إزعاج!</b>")
            return True
        with db.conn() as c:
            rows = c.execute(
                "SELECT gu.user_id, u.first_name FROM group_users gu "
                "JOIN users u ON gu.user_id = u.user_id "
                "WHERE gu.chat_id = ? ORDER BY gu.msgs_count DESC LIMIT 35",
                (chat_id,),
            ).fetchall()
        if not rows:
            safe_reply(msg, "😶 <b>لسه ما سجلت أعضاء نشيطين هنا!</b>")
            return True
        if cmd_norm == "نداء":
            chosen = random.choice(rows)
            safe_reply(msg, f"📣 <b>يا {mention_html(chosen['user_id'], chosen['first_name'])} وينك مختفي؟ القروب يناديك! 👀</b>")
            return True
        hype = ["🔥 هلا بالطيبين!", "📣 صحصحوا يا ربع!", "☕ تعالوا نسولف!", "✨ حضور سريع يا أبطال!"]
        batch = [mention_html(r["user_id"], r["first_name"]) for r in rows]
        for i in range(0, len(batch), 7):
            chunk = " | ".join(batch[i:i + 7])
            safe_send(chat_id, f"<b>{random.choice(hype)}</b>\n{chunk}")
            time.sleep(0.25)
        return True

    # 6) تعيين لقب (Bot API 9.5 Tag / Custom Title)
    m_tag = re.match(r"^(?:تعيين لقب|لقبي)\s+(.+)$", raw_text.strip())
    if m_tag:
        new_tag = m_tag.group(1).strip()[:16]
        target_id = actor_id
        target_name = msg.from_user.first_name
        if msg.reply_to_message and msg.reply_to_message.from_user:
            if actor_rank < RANK_ADMIN:
                safe_reply(msg, "❌ <b>تغيير لقب غيرك للمشرفين فقط!</b>")
                return True
            target_id = msg.reply_to_message.from_user.id
            target_name = msg.reply_to_message.from_user.first_name
        assert bot is not None
        ok_api = False
        if SUPPORTS_MEMBER_TAG:
            try:
                bot.set_chat_member_tag(chat_id, target_id, tag=new_tag)
                ok_api = True
            except Exception:
                pass
        if not ok_api:
            try:
                bot.set_chat_administrator_custom_title(chat_id, target_id, new_tag)
                ok_api = True
            except Exception:
                pass
        with db.conn() as c:
            db.touch_group_user(chat_id, target_id, inc_msg=False)
            c.execute("UPDATE group_users SET custom_title = ? WHERE chat_id = ? AND user_id = ?", (new_tag, chat_id, target_id))
        extra = " (تظهر بجانب الاسم في تيليجرام!)" if ok_api else " (محفوظة في بطاقة الأيدي)"
        safe_reply(msg, f"🏷️ <b>تم تعيين اللقب</b> <code>{esc(new_tag)}</code> لـ {mention_html(target_id, target_name)}{extra}")
        return True

    # 7) سجل الإدارة
    if cmd_norm in ("سجل الاداره", "سجل الادارة", "السجل"):
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>السجل للمشرفين بس!</b>")
            return True
        logs = db.get_mod_logs(chat_id, 12)
        if not logs:
            safe_reply(msg, fmt_card("سجـل الإدارة", body="السجـل فاضـي مـا فيـه أي إجـراء للحـين.", footer=False))
            return True
        bullets = []
        for lg in logs:
            t_str = datetime.fromtimestamp(lg["created_at"]).strftime("%m/%d %H:%M")
            actor_u = db.get_user(lg["actor_id"]) or {}
            a_name = actor_u.get("first_name") or str(lg["actor_id"])
            bullets.append(f"<code>[{t_str}]</code> <b>{esc(lg['action'])}</b> ↶ {esc(a_name)} {esc(lg['details'])}")
        safe_reply(msg, fmt_card("سجـل الإجـراءات الإداريـة", [("القـروب", f"<code>{esc(msg.chat.title)}</code>")], bullets=bullets))
        return True

    # 8) كشف عضو مع أزرار إشراف حديثة
    if cmd_norm == "كشف" or cmd_norm.startswith("كشف "):
        rest = cmd_norm[3:].strip()
        target_id, target_name, uname = resolve_target(msg, rest)
        if not target_id:
            target_id = actor_id
            target_name = msg.from_user.first_name
            uname = msg.from_user.username
        gu = db.get_group_user(chat_id, target_id)
        trank = get_user_rank(chat_id, target_id)
        bank_row = get_bank_account(target_id)
        mar = get_user_marriage(chat_id, target_id)
        muted_txt = "مكتوم 🔇" if db.is_muted(chat_id, target_id) else "نشط ✅"
        partner_txt = "عزابي 🕊️"
        if mar:
            pid = mar["user2_id"] if mar["user1_id"] == target_id else mar["user1_id"]
            pu = db.get_user(pid) or {}
            partner_txt = f"متزوج من {pu.get('first_name', pid)} 💍"

        text = fmt_card(
            "بطاقـة كشـف العضـو الشاملـة",
            [
                ("المستخـدم", mention_html(target_id, target_name)),
                ("الرتبـة", rank_title(trank)),
            ],
            bullets=[
                f"الأيـدي ↶ <code>{target_id}</code>",
                f"المعـرّف ↶ {'@' + esc(uname) if uname else 'لا يوجد'}",
                f"الرسائـل ↶ <code>{format_num(gu['msgs_count'])}</code> (اليوم: {gu['daily_msgs']})",
                f"التحذيـرات ↶ <code>{gu['warns']}</code>",
                f"الحالـة ↶ {muted_txt}",
                f"رصيـد البنـك ↶ <code>{format_num(bank_row['balance']) if bank_row else 'بدون حساب'}</code> ريال",
                f"الارتبـاط ↶ {esc(partner_txt)}",
            ],
        )
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(ikb("📋 نسخ الأيدي", copy_text=str(target_id), style="primary"))
        if actor_rank >= RANK_ADMIN and target_id != actor_id:
            mk.add(
                ikb("🔇 كتم", callback_data=f"mod:mute:{target_id}", style="danger"),
                ikb("⚠️ تحذير", callback_data=f"mod:warn:{target_id}", style="danger"),
                ikb("⭐ رفع مميز", callback_data=f"mod:vip:{target_id}", style="success"),
                ikb("🔓 فك الكتم", callback_data=f"mod:unmute:{target_id}", style="success"),
            )
        safe_reply(msg, text, reply_markup=mk)
        return True

    # 8.5) معلومات القروب والمشرفين والحذف الفردي وإعدادات القروب المباشرة
    if cmd_norm in ("حذف", "احذف") and msg.reply_to_message:
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>الحذف للمشرفين بس!</b>")
            return True
        safe_delete(chat_id, msg.reply_to_message.message_id)
        safe_delete(chat_id, msg.message_id)
        return True

    if cmd_norm in ("معلومات القروب", "القروب", "حاله القروب", "حالة القروب"):
        grp = db.ensure_group(chat_id, msg.chat.title or "")
        assert bot is not None
        try:
            mcount = bot.get_chat_member_count(chat_id)
        except Exception:
            mcount = 0
        tg_adms = get_tg_admins(chat_id)
        locked_cnt = sum(1 for v in grp["locks"].values() if v)
        safe_reply(
            msg,
            fmt_card(
                "بطاقـة معلومـات القـروب",
                [("الاسـم", f"<code>{esc(grp['title'])}</code>"), ("الأيـدي", f"<code>{chat_id}</code>")],
                bullets=[
                    f"اسـم البـوت هنـا ↶ <code>{esc(grp['bot_name'])}</code>",
                    f"عـدد الأعضـاء ↶ <code>{format_num(mcount)}</code>",
                    f"المشرفـون بتيليجـرام ↶ <code>{len(tg_adms)}</code>",
                    f"الأقفـال المفعّلـة ↶ <code>{locked_cnt}/{len(LOCK_KEYS)}</code>",
                    f"عقوبـة المخالفـة ↶ {ACTION_MODES.get(grp.get('lock_action', 'delete'))}",
                    f"حـد التحذيـرات ↶ <code>{grp.get('max_warns', 3)}</code> | التكـرار ↶ <code>{grp.get('flood_limit', 5)}</code>",
                ],
            ),
        )
        return True

    if cmd_norm in ("المشرفين", "قائمه المشرفين", "قائمة المشرفين"):
        assert bot is not None
        try:
            admins = bot.get_chat_administrators(chat_id)
        except Exception:
            admins = []
        if not admins:
            safe_reply(msg, "❌ <b>ما قدرت أجيب قائمة مشرفي القروب!</b>")
            return True
        bullets = []
        for adm in admins[:30]:
            badge = "👑 المالك" if adm.status == "creator" else "🛡️ مشرف"
            uname = f" (@{adm.user.username})" if adm.user.username else ""
            bullets.append(f"{badge} ↶ {mention_html(adm.user.id, adm.user.first_name)}{esc(uname)}")
        safe_reply(msg, fmt_card("قائمـة مشرفـي تيليجـرام", [("العـدد", f"<code>{len(admins)}</code>")], bullets=bullets))
        return True

    if cmd_norm.startswith("تغيير اسم القروب "):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>تغيير اسم القروب للمدراء وفوق!</b>")
            return True
        new_t = re.split(r"\s+", raw_text.strip(), maxsplit=3)[3].strip()[:120]
        assert bot is not None
        try:
            bot.set_chat_title(chat_id, new_t)
            db.update_group(chat_id, title=new_t)
            safe_reply(msg, f"✅ <b>تم تغيير اسم القروب إلى:</b> <code>{esc(new_t)}</code>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تأكد أن البوت عنده صلاحية تغيير معلومات القروب:</b> <code>{esc(exc)}</code>")
        return True

    if cmd_norm.startswith("تغيير وصف القروب "):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>تغيير الوصف للمدراء وفوق!</b>")
            return True
        new_d = re.split(r"\s+", raw_text.strip(), maxsplit=3)[3].strip()[:255]
        assert bot is not None
        try:
            bot.set_chat_description(chat_id, new_d)
            safe_reply(msg, "✅ <b>تم تحديث وصف القروب بنجاح!</b>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر تغيير الوصف:</b> <code>{esc(exc)}</code>")
        return True

    if cmd_norm in ("حذف صوره القروب", "حذف صورة القروب"):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>الأمر للمدراء وفوق!</b>")
            return True
        assert bot is not None
        try:
            bot.delete_chat_photo(chat_id)
            safe_reply(msg, "🗑️ <b>تم حذف صورة القروب!</b>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر حذف الصورة:</b> <code>{esc(exc)}</code>")
        return True

    m_fl = re.match(r"^(?:حد التكرار|تعيين حد التكرار)\s+(\d+)$", cmd_norm)
    if m_fl:
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>الأمر للمدراء وفوق!</b>")
            return True
        val = max(2, min(int(m_fl.group(1)), 25))
        db.update_group(chat_id, flood_limit=val)
        safe_reply(msg, f"🚨 <b>تم ضبط حد التكرار إلى</b> <code>{val}</code> <b>رسائل!</b>")
        return True

    m_ll = re.match(r"^(?:حد الكلايش|تعيين حد الكلايش)\s+(\d+)$", cmd_norm)
    if m_ll:
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>الأمر للمدراء وفوق!</b>")
            return True
        val = max(80, min(int(m_ll.group(1)), 3500))
        db.update_group(chat_id, long_msg_limit=val)
        safe_reply(msg, f"📜 <b>تم ضبط حد طول الرسائل إلى</b> <code>{val}</code> <b>حرف!</b>")
        return True

    m_pen = re.match(r"^(?:عقوبه القفل|عقوبة القفل|تعيين العقوبه|تعيين العقوبة)\s+(مسح|كتم|طرد|تقييد)$", cmd_norm)
    if m_pen:
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>الأمر للمدراء وفوق!</b>")
            return True
        pmap = {"مسح": "delete", "كتم": "mute", "طرد": "kick", "تقييد": "restrict"}
        mode_k = pmap[m_pen.group(1)]
        db.update_group(chat_id, lock_action=mode_k)
        safe_reply(msg, f"⚡ <b>تم ضبط عقوبة الأقفال إلى:</b> {ACTION_MODES[mode_k]}")
        return True

    if cmd_norm in ("تجربه الترحيب", "تجربة الترحيب"):
        grp = db.ensure_group(chat_id)
        cw = grp.get("welcome_text") or "هلا وغلا بـ {الاسم} نورت قروب {القروب} ☕✨"
        uname = f"@{msg.from_user.username}" if msg.from_user.username else "بدون معرف"
        preview = (
            cw.replace("{الاسم}", esc(msg.from_user.first_name))
            .replace("{اليوزر}", esc(uname))
            .replace("{الايدي}", str(actor_id))
            .replace("{القروب}", esc(msg.chat.title or ""))
        )
        safe_reply(msg, fmt_card("معاينـة رسالـة الترحيـب", body=preview, footer=False))
        return True

    # ملاحظات القروب (#الملاحظة)
    if cmd_norm.startswith(("اضف ملاحظه ", "اضف ملاحظة ")):
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>إضافة الملاحظات للمشرفين بس!</b>")
            return True
        body = re.split(r"\s+", raw_text.strip(), maxsplit=2)[2]
        if "|" not in body:
            safe_reply(msg, "❗ <b>الصيغة الصحيحة:</b> <code>اضف ملاحظة اسم_الملاحظة | النص</code>")
            return True
        nname, ntxt = [p.strip() for p in body.split("|", 1)]
        if nname and ntxt:
            db.save_note(chat_id, nname, ntxt, actor_id)
            safe_reply(msg, f"📝 <b>تم حفظ الملاحظة!</b> تقدر تستدعيها بأي وقت عبر <code>#{esc(nname.lstrip('#'))}</code>")
        return True

    if cmd_norm.startswith(("حذف ملاحظه ", "حذف ملاحظة ")):
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>الأمر للمشرفين بس!</b>")
            return True
        nname = re.split(r"\s+", raw_text.strip(), maxsplit=2)[2].strip()
        ok = db.delete_note(chat_id, nname)
        safe_reply(msg, f"{'🗑️ تم حذف الملاحظة' if ok else '❌ الملاحظة غير موجودة'}: <code>{esc(nname)}</code>")
        return True

    if cmd_norm in ("الملاحظات", "قائمه الملاحظات", "قائمة الملاحظات"):
        notes = db.list_notes(chat_id)
        if not notes:
            safe_reply(msg, "📝 <b>لا توجد ملاحظات محفوظة هنا.</b> لإضافة ملاحظة: <code>اضف ملاحظة الاسم | النص</code>")
            return True
        bullets = [f"<code>#{esc(n['note_raw'])}</code>" for n in notes[:35]]
        safe_reply(msg, fmt_card("ملاحظـات القـروب المحفوظـة", bullets=bullets, body="اكتـب اسم الملاحظـة مسبـوقاً بـ <code>#</code> لعرضهـا:"))
        return True

    if raw_text.strip().startswith("#") and len(raw_text.strip()) > 1:
        note = db.get_note(chat_id, raw_text.strip()[1:].split()[0])
        if note:
            safe_reply(msg, fmt_card(f"ملاحظـة #{esc(note['note_raw'])}", body=esc(note["content"]), footer=False))
            return True

    # 9) القوائم والإعدادات النصية: المكتومين / المحظورين / المقيدين / التحذيرات / القوانين / اسم البوت
    if cmd_norm == "المحظورين":
        bans = db.get_bans(chat_id)
        if not bans:
            safe_reply(msg, "✅ <b>قائمة المحظورين المسجلين فاضية حالياً!</b>")
            return True
        bullets = [f"{mention_html(b['user_id'], b.get('first_name') or str(b['user_id']))} (<code>{b['user_id']}</code>)" for b in bans[:35]]
        safe_reply(msg, fmt_card("قائمـة المحظوريـن فـي القـروب", [("العـدد", f"<code>{len(bans)}</code>")], bullets=bullets))
        return True

    if cmd_norm == "مسح المحظورين":
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>هالأمر للمدراء وفوق!</b>")
            return True
        uids = db.clear_bans(chat_id)
        assert bot is not None
        for u in uids:
            try:
                bot.unban_chat_member(chat_id, u, only_if_banned=True)
            except Exception:
                pass
        safe_reply(msg, f"✅ <b>تم مسح قائمة المحظورين وفك الحظر عن</b> <code>{len(uids)}</code> <b>عضو!</b>")
        return True

    if cmd_norm == "المقيدين":
        with db.conn() as c:
            rows = c.execute(
                "SELECT gu.user_id, u.first_name FROM group_users gu LEFT JOIN users u ON gu.user_id = u.user_id "
                "WHERE gu.chat_id = ? AND gu.restricted = 1",
                (chat_id,),
            ).fetchall()
        if not rows:
            safe_reply(msg, "✅ <b>ما فيه أحد مقيد حالياً!</b>")
            return True
        bullets = [f"{mention_html(r['user_id'], r['first_name'])} (<code>{r['user_id']}</code>)" for r in rows[:35]]
        safe_reply(msg, fmt_card("قائمـة المقيّديـن فـي القـروب", bullets=bullets))
        return True

    if cmd_norm == "مسح المقيدين":
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>هالأمر للمدراء وفوق!</b>")
            return True
        with db.conn() as c:
            rows = c.execute("SELECT user_id FROM group_users WHERE chat_id = ? AND restricted = 1", (chat_id,)).fetchall()
        for r in rows:
            lift_chat_mute(chat_id, int(r["user_id"]))
        safe_reply(msg, f"🔓 <b>تم فك التقييد عن</b> <code>{len(rows)}</code> <b>عضو!</b>")
        return True

    if cmd_norm == "المكتومين":
        ts_now = now_ts()
        with db.conn() as c:
            rows = c.execute(
                "SELECT gu.user_id, gu.muted_until, u.first_name FROM group_users gu "
                "LEFT JOIN users u ON gu.user_id = u.user_id "
                "WHERE gu.chat_id = ? AND (gu.muted_until = -1 OR gu.muted_until > ?)",
                (chat_id, ts_now),
            ).fetchall()
        if not rows:
            safe_reply(msg, "🔊 <b>لا يوجد أي عضو مكتوم في القروب حالياً!</b>")
            return True
        bullets = []
        for r in rows:
            dur_s = "مؤبد" if int(r["muted_until"]) == -1 else format_duration_ar(int(r["muted_until"]) - ts_now)
            bullets.append(f"{mention_html(r['user_id'], r['first_name'])} ↶ <i>{dur_s}</i>")
        safe_reply(msg, fmt_card("قائمـة المكتوميـن فـي القـروب", [("العـدد", f"<code>{len(rows)}</code>")], bullets=bullets))
        return True

    if cmd_norm == "مسح المكتومين":
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>هالأمر للمدراء وفوق!</b>")
            return True
        with db.conn() as c:
            rows = c.execute("SELECT user_id FROM group_users WHERE chat_id = ? AND muted_until != 0", (chat_id,)).fetchall()
        for r in rows:
            lift_chat_mute(chat_id, int(r["user_id"]))
        safe_reply(msg, f"🔊 <b>تم فك الكتم عن جميع المكتومين</b> (عددهم: <code>{len(rows)}</code>)")
        return True

    if cmd_norm in ("المحظورين عام", "المكتومين عام"):
        if actor_rank < RANK_DEV:
            safe_reply(msg, "❌ <b>هالقائمة للمطورين فقط!</b>")
            return True
        kind = "gban" if "المحظورين" in cmd_norm else "gmute"
        rows = db.list_global_punishments(kind)
        if not rows:
            safe_reply(msg, f"📭 <b>قائمة {cmd_norm} فاضية حالياً.</b>")
            return True
        bullets = [f"{mention_html(r['user_id'], r.get('first_name') or str(r['user_id']))} (<code>{r['user_id']}</code>)" for r in rows[:40]]
        safe_reply(msg, fmt_card(f"قائمـة {cmd_norm}", bullets=bullets))
        return True

    if cmd_norm in ("التحذيرات", "تحذيراتي") or cmd_norm.startswith("التحذيرات "):
        rest_w = cmd_norm[9:].strip() if cmd_norm.startswith("التحذيرات ") else ""
        tid, tname, _ = resolve_target(msg, rest_w)
        if not tid:
            tid, tname = actor_id, msg.from_user.first_name
        gu = db.get_group_user(chat_id, tid)
        grp = db.ensure_group(chat_id)
        safe_reply(msg, f"⚠️ <b>تحذيرات {mention_html(tid, tname)}:</b> <code>{gu['warns']}/{grp.get('max_warns', 3)}</code>")
        return True

    m_mw = re.match(r"^عدد التحذيرات\s+(\d+)$", cmd_norm)
    if m_mw:
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>الأمر للمدراء وفوق!</b>")
            return True
        val = max(1, min(int(m_mw.group(1)), 20))
        db.update_group(chat_id, max_warns=val)
        safe_reply(msg, f"✅ <b>تم ضبط الحد الأقصى للتحذيرات إلى</b> <code>{val}</code> <b>تحذيرات!</b>")
        return True

    if cmd_norm.startswith("تعيين اسم البوت "):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>تغيير اسم البوت للمدراء وفوق!</b>")
            return True
        bname = re.split(r"\s+", raw_text.strip(), maxsplit=3)[3].strip()[:24]
        if bname:
            db.update_group(chat_id, bot_name=bname)
            safe_reply(msg, f"✅ <b>أبشر! صار اسمي في القروب:</b> <code>{esc(bname)}</code> 🧚‍♀️")
        return True

    if cmd_norm in ("القوانين", "قوانين"):
        grp = db.ensure_group(chat_id)
        rules = grp.get("rules_text") or (
            "1️⃣ الاحترام المتبادل بين جميع الأعضاء.\n"
            "2️⃣ ممنوع السب والشتم أو إثارة الفتن.\n"
            "3️⃣ ممنوع نشر الروابط أو الترويج بدون إذن الإدارة.\n"
            "4️⃣ التزم بتوجيهات المشرفين والمالك."
        )
        safe_reply(msg, fmt_card("قوانيـن القـروب", [("القـروب", f"<code>{esc(msg.chat.title)}</code>")], f"<blockquote expandable>{esc(rules)}</blockquote>"))
        return True

    if cmd_norm.startswith(("تعيين القوانين ", "تعيين قوانين ")):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>تعيين القوانين للمدراء وفوق!</b>")
            return True
        parts_r = re.split(r"\s+", raw_text.strip(), maxsplit=2)
        if len(parts_r) >= 3:
            db.update_group(chat_id, rules_text=parts_r[2].strip())
            safe_reply(msg, "✅ <b>تم حفظ قوانين القروب الجديدة بنجاح!</b>")
        return True

    if cmd_norm.startswith("تعيين الترحيب "):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>تعيين الترحيب للمدراء وفوق!</b>")
            return True
        parts_w = re.split(r"\s+", raw_text.strip(), maxsplit=2)
        if len(parts_w) >= 3:
            db.update_group(chat_id, welcome_text=parts_w[2].strip())
            safe_reply(msg, "✅ <b>تم حفظ رسالة الترحيب!</b>\n•-⛥⤻ المتغيـرات المتاحـة ↶ <code>{الاسم} {اليوزر} {الايدي} {القروب}</code>")
        return True

    # 10) كلمات ممنوعة: منع <كلمة> / سماح <كلمة> / الكلمات الممنوعة
    if cmd_norm.startswith("منع "):
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>الأمر للمشرفين فقط!</b>")
            return True
        word = cmd_norm[4:].strip()
        db.add_banned_word(chat_id, word, actor_id)
        safe_reply(msg, f"🚫 <b>تم إضافة</b> <code>{esc(word)}</code> <b>لقائمة الكلمات الممنوعة!</b>")
        return True
    if cmd_norm.startswith("سماح "):
        if actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>الأمر للمشرفين فقط!</b>")
            return True
        word = cmd_norm[5:].strip()
        ok = db.remove_banned_word(chat_id, word)
        safe_reply(msg, f"{'✅ تم السماح بالكلمة' if ok else '❌ الكلمة غير موجودة في القائمة'}: <code>{esc(word)}</code>")
        return True
    if cmd_norm in ("الكلمات الممنوعه", "الكلمات الممنوعة"):
        words = db.get_banned_words(chat_id)
        safe_reply(
            msg,
            fmt_card(
                "الكلمـات الممنوعـة المخصصـة",
                body=(", ".join(f"<code>{esc(w)}</code>" for w in words) if words else "لا توجـد كلمـات مضافـة يدويـاً (القائمـة الافتراضيـة شغالـة)."),
                footer=False,
            ),
        )
        return True

    # 11) حظر / طرد / كتم / تقييد / تحذير / الغاء ... (مع دعم الصيغ الخليجية والإنجليزية)
    mod_match = re.match(
        r"^(حظر|احظر|ban|طرد|اطرد|kick|كتم|اكتم|mute|تقييد|قيد|restrict|تحذير|حذر|انذار|warn|"
        r"الغاء حظر|فك حظر|unban|الغاء كتم|فك كتم|unmute|الغاء تقييد|فك تقييد|unrestrict|"
        r"حذف تحذير|unwarn|مسح التحذيرات)(?:\s+(.*))?$",
        cmd_norm,
    )
    if not mod_match:
        return False
    if actor_rank < RANK_ADMIN:
        safe_reply(msg, "❌ <b>هالأمر خاص بمشرفي وإدارة القروب فقط!</b>")
        return True

    raw_m_cmd, rest = mod_match.group(1), (mod_match.group(2) or "").strip()
    alias_mod = {
        "احظر": "حظر", "ban": "حظر",
        "اطرد": "طرد", "kick": "طرد",
        "اكتم": "كتم", "mute": "كتم",
        "قيد": "تقييد", "restrict": "تقييد",
        "حذر": "تحذير", "انذار": "تحذير", "warn": "تحذير",
        "فك حظر": "الغاء حظر", "unban": "الغاء حظر",
        "فك كتم": "الغاء كتم", "unmute": "الغاء كتم",
        "فك تقييد": "الغاء تقييد", "unrestrict": "الغاء تقييد",
        "unwarn": "حذف تحذير",
    }
    m_cmd = alias_mod.get(raw_m_cmd, raw_m_cmd)

    target_id, target_name, _ = resolve_target(msg, rest)
    if not target_id:
        safe_reply(msg, f"❗ <b>رد على العضو أو اكتب معرفه/أيديه لتنفيذ أمر ({m_cmd})!</b>")
        return True

    if not m_cmd.startswith(("الغاء", "حذف", "مسح")):
        ok, err = can_act_on(actor_id, target_id, chat_id)
        if not ok:
            safe_reply(msg, err)
            return True

    assert bot is not None
    t_mention = mention_html(target_id, target_name)

    if m_cmd == "حظر":
        try:
            bot.ban_chat_member(chat_id, target_id)
            db.add_ban(chat_id, target_id, actor_id, target_name)
            db.log_mod(chat_id, actor_id, target_id, "ban", target_name)
            safe_reply(msg, fmt_card("تنفيـذ حظـر نهائـي 🚫", [("المعـاقب", t_mention), ("بواسطـة", mention_html(actor_id, msg.from_user.first_name))], footer=False))
        except Exception as exc:
            safe_reply(msg, f"❌ <b>ما قدرت أحظره:</b> <code>{esc(exc)}</code>")
    elif m_cmd == "الغاء حظر":
        try:
            bot.unban_chat_member(chat_id, target_id, only_if_banned=True)
            db.remove_ban(chat_id, target_id)
            db.log_mod(chat_id, actor_id, target_id, "unban", target_name)
            safe_reply(msg, f"✅ <b>تم فك الحظر عن {t_mention}، يقدر يرجع الحين.</b>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر فك الحظر:</b> <code>{esc(exc)}</code>")
    elif m_cmd == "طرد":
        try:
            bot.ban_chat_member(chat_id, target_id)
            bot.unban_chat_member(chat_id, target_id)
            db.log_mod(chat_id, actor_id, target_id, "kick", target_name)
            safe_reply(msg, fmt_card("تنفيـذ طـرد مـن القـروب 🥾", [("المطـرود", t_mention), ("بواسطـة", mention_html(actor_id, msg.from_user.first_name))], footer=False))
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر الطرد:</b> <code>{esc(exc)}</code>")
    elif m_cmd == "كتم":
        dur = None
        for tok in rest.split():
            dur = parse_duration_ar(tok)
            if dur:
                break
        until_ts = now_ts() + dur if dur else 0
        apply_chat_mute(chat_id, target_id, until_ts)
        dur_txt = format_duration_ar(dur) if dur else "مؤبد"
        db.log_mod(chat_id, actor_id, target_id, "mute", dur_txt)
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("🔓 إلغاء الكتم", callback_data=f"mod:unmute:{target_id}", style="success"))
        safe_reply(msg, fmt_card("تنفيـذ كتـم عضـو 🔇", [("المكتـوم", t_mention), ("المـدة", dur_txt)], footer=False), reply_markup=mk)
    elif m_cmd == "الغاء كتم":
        lift_chat_mute(chat_id, target_id)
        db.log_mod(chat_id, actor_id, target_id, "unmute", target_name)
        safe_reply(msg, f"🔊 <b>تم فك الكتم عن {t_mention}، خذ راحتك بالسوالف!</b>")
    elif m_cmd == "تقييد":
        try:
            bot.restrict_chat_member(
                chat_id, target_id,
                permissions=types.ChatPermissions(can_send_messages=True, can_send_other_messages=False),
            )
            db.set_restricted(chat_id, target_id, True)
            db.log_mod(chat_id, actor_id, target_id, "restrict", target_name)
            safe_reply(msg, fmt_card("تقييـد وسائـط عضـو ⛓️", [("المقيّـد", t_mention), ("الصلاحيـة", "نصوص فقط")], footer=False))
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر التقييد:</b> <code>{esc(exc)}</code>")
    elif m_cmd == "الغاء تقييد":
        lift_chat_mute(chat_id, target_id)
        db.log_mod(chat_id, actor_id, target_id, "unrestrict", target_name)
        safe_reply(msg, f"🔓 <b>تم فك التقييد عن {t_mention}!</b>")
    elif m_cmd == "تحذير":
        grp = db.ensure_group(chat_id)
        max_w = int(grp.get("max_warns", 3))
        warns = db.add_warn(chat_id, target_id)
        db.log_mod(chat_id, actor_id, target_id, "warn", f"{warns}/{max_w}")
        if warns >= max_w:
            db.set_warns(chat_id, target_id, 0)
            apply_chat_mute(chat_id, target_id, now_ts() + 3600)
            safe_reply(
                msg,
                fmt_card(
                    "وصـول للحـد الأقصـى مـن التحذيـرات 🚨",
                    [("العضـو", t_mention), ("التحذيـرات", f"<code>{warns}/{max_w}</code>")],
                    "تـم كتمـه تلقائيـاً لمـدة ساعـة كاملـة 🔇.",
                    footer=False,
                ),
            )
        else:
            mk = types.InlineKeyboardMarkup()
            mk.add(ikb("➖ حذف تحذير", callback_data=f"mod:unwarn:{target_id}", style="success"))
            safe_reply(
                msg,
                fmt_card("تحذيـر إداري ⚠️", [("العضـو", t_mention), ("الرصيـد", f"<code>{warns}/{max_w}</code>")], footer=False),
                reply_markup=mk,
            )
    elif m_cmd == "حذف تحذير":
        gu = db.get_group_user(chat_id, target_id)
        new_w = max(0, int(gu["warns"]) - 1)
        db.set_warns(chat_id, target_id, new_w)
        safe_reply(msg, f"✅ <b>تم إنقاص تحذير من {t_mention}</b> (الحالي: <code>{new_w}</code>)")
    elif m_cmd == "مسح التحذيرات":
        db.set_warns(chat_id, target_id, 0)
        safe_reply(msg, f"🧹 <b>تم تصفير تحذيرات {t_mention}!</b>")

    return True


# ==============================================================================
# 10) نظام البنك والاقتصاد الخليجي (بنك ماتركس)
# ==============================================================================

BANK_CHOICES = {
    "rajhi": "بنك الراجحي 🏦",
    "alahli": "البنك الأهلي 🏛️",
    "inma": "مصرف الإنماء 💳",
    "adcb": "بنك أبوظبي 🇦🇪",
    "nbk": "الكويت الوطني 🇰🇼",
}

GULF_JOBS = [
    ("طيار حربي ✈️", 2800, 4500),
    ("مهندس بترول 🛢️", 2400, 4000),
    ("مطور بوتات 💻", 2200, 3800),
    ("وزير السعادة 🎩", 3000, 5000),
    ("تاجر عقار 🏘️", 2000, 3900),
    ("مضارب أسهم 📈", 1800, 3600),
    ("باريستا مختص ☕", 1200, 2100),
    ("شاعر قلطة 🎤", 1500, 2700),
    ("صانع محتوى 🎬", 1700, 3100),
]

SHOP_ITEMS = {
    "shield": {"name": "درع حماية ضد الزرف 🛡️", "price": 1500, "desc": "يحميك من السرقة لمدة 24 ساعة"},
    "ring": {"name": "خاتم ألماس 💍", "price": 5000, "desc": "يكشخ ملفك ويفيدك بالزواج"},
    "car": {"name": "لكزس LX600 🚙", "price": 25000, "desc": "فخامة الخليج في رصيدك"},
    "crown": {"name": "تاج الهيبة 👑", "price": 50000, "desc": "تاج يلمع في بطاقة الأيدي"},
    "palace": {"name": "قصر على البحر 🏰", "price": 150000, "desc": "من كبار هوامير القروب"},
}


def get_bank_account(user_id: int) -> Optional[dict[str, Any]]:
    with db.conn() as c:
        row = c.execute("SELECT * FROM bank_accounts WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_bank_account(user_id: int, bank_name: str) -> dict[str, Any]:
    existing = get_bank_account(user_id)
    if existing:
        return existing
    acc_no = f"4100-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
    ts = now_ts()
    with db.conn() as c:
        c.execute(
            "INSERT INTO bank_accounts (user_id, account_no, bank_name, balance, total_earned, created_at) "
            "VALUES (?, ?, ?, 1500, 1500, ?)",
            (user_id, acc_no, bank_name, ts),
        )
    return get_bank_account(user_id)  # type: ignore[return-value]


def add_balance(user_id: int, delta: int) -> int:
    with db.conn() as c:
        row = c.execute("SELECT balance, total_earned FROM bank_accounts WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return 0
        new_bal = max(0, int(row["balance"]) + int(delta))
        earned = int(row["total_earned"]) + (int(delta) if delta > 0 else 0)
        c.execute(
            "UPDATE bank_accounts SET balance = ?, total_earned = ? WHERE user_id = ?",
            (new_bal, earned, user_id),
        )
        return new_bal


def parse_bet_amount(raw: str, balance: int) -> Optional[int]:
    t = norm_ar(raw)
    if t in ("الكل", "كامل", "فل"):
        return balance if balance > 0 else None
    if t in ("نص", "نصف"):
        return max(1, balance // 2) if balance >= 2 else None
    if t in ("ربع",):
        return max(1, balance // 4) if balance >= 4 else None
    if re.fullmatch(r"\d+", t):
        val = int(t)
        return val if val > 0 else None
    return None


def get_user_marriage(chat_id: int, user_id: int) -> Optional[dict[str, Any]]:
    with db.conn() as c:
        row = c.execute(
            "SELECT * FROM marriages WHERE chat_id = ? AND (user1_id = ? OR user2_id = ?) LIMIT 1",
            (chat_id, user_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def handle_bank_commands(msg: types.Message, cmd_norm: str) -> bool:
    if not msg.from_user:
        return False
    uid = msg.from_user.id
    chat_id = msg.chat.id
    if is_group(msg) and db.get_lock(chat_id, "bank"):
        return False

    # إنشاء حساب بنكي / تغيير البنك
    if cmd_norm in ("انشاء حساب بنكي", "انشاء حساب", "فتح حساب", "حساب بنكي", "تغيير البنك"):
        acc = get_bank_account(uid)
        if acc and cmd_norm != "تغيير البنك":
            safe_reply(
                msg,
                fmt_card(
                    "حسابـك البنكـي مفعّـل مسبقـاً",
                    [("العميـل", mention_html(uid, msg.from_user.first_name))],
                    bullets=[
                        f"المصـرف ↶ {esc(acc['bank_name'])}",
                        f"رقـم الحسـاب ↶ <code>{esc(acc['account_no'])}</code>",
                        f"الرصيـد ↶ <code>{format_num(acc['balance'])}</code> ريال",
                    ],
                ),
            )
            return True
        mk = types.InlineKeyboardMarkup(row_width=2)
        btns = [ikb(label, callback_data=f"bank:create:{uid}:{key}", style="primary") for key, label in BANK_CHOICES.items()]
        mk.add(*btns)
        safe_reply(
            msg,
            fmt_card(
                f"أهـلاً بـك فـي بنـك {esc(DEFAULT_BOT_NAME)}",
                [("العميـل", mention_html(uid, msg.from_user.first_name))],
                "اختـر المصـرف اللـي يناسبـك مـن الأزرار بالأسـفل،\nوللعمـلاء الجـدد هديـة افتتـاح <code>1,500</code> ريـال فوريـة 🎁.",
            ),
            reply_markup=mk,
        )
        return True

    # رصيدي / فلوسي / بنكي
    if cmd_norm in ("رصيدي", "فلوسي", "بنكي", "حسابي", "الرصيد"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>ما عندك حساب بنكي للحين!</b>\n•-⛥⤻ اكتـب <code>انشاء حساب بنكي</code> وافتـح حسابـك بثانيـة.")
            return True
        shield_active = int(acc["shield_until"] or 0) > now_ts()
        loan_amt = int(acc.get("loan_amount") or 0)
        with db.conn() as c:
            items = c.execute("SELECT item_key, qty FROM user_items WHERE user_id = ? AND qty > 0", (uid,)).fetchall()
        items_txt = ", ".join(f"{SHOP_ITEMS[i['item_key']]['name']} ×{i['qty']}" for i in items if i["item_key"] in SHOP_ITEMS)
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("📋 نسخ رقم الحساب", copy_text=acc["account_no"], style="primary"),
            ikb("🛒 المتجر", callback_data=f"shop:open:{uid}", style="success"),
        )
        safe_reply(
            msg,
            fmt_card(
                "كشـف البطاقـة البنكيـة",
                [("العميـل", mention_html(uid, msg.from_user.first_name)), ("المصـرف", esc(acc["bank_name"]))],
                bullets=[
                    f"رقـم الحسـاب ↶ <code>{esc(acc['account_no'])}</code>",
                    f"الرصيـد الحالـي ↶ <code>{format_num(acc['balance'])}</code> ريال",
                    f"مجمـوع الأربـاح ↶ <code>{format_num(acc['total_earned'])}</code> ريال",
                    f"القـرض الحالـي ↶ <code>{format_num(loan_amt)}</code> ريال",
                    f"درع الحمايـة ↶ {'مفعّل ✅' if shield_active else 'غير مفعّل ❌'}",
                    f"الممتلكـات ↶ {esc(items_txt) if items_txt else 'لسه ما شريت شي'}",
                ],
            ),
            reply_markup=mk,
        )
        return True

    # راتب
    if cmd_norm in ("راتب", "الراتب"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً عبر أمر:</b> <code>انشاء حساب بنكي</code>")
            return True
        cd = 600
        rem = int(acc["last_salary"] or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"⏳ <b>توّك مستلم راتبك!</b> ارجع بعد <b>{format_duration_ar(rem)}</b> واطلب الراتب الجديد.")
            return True
        job, low, high = random.choice(GULF_JOBS)
        amt = random.randint(low, high)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_salary = ? WHERE user_id = ?", (now_ts(), uid))
        new_bal = add_balance(uid, amt)
        safe_reply(
            msg,
            fmt_card(
                "إيـداع راتـب جديـد 💼",
                [("الموظـف", mention_html(uid, msg.from_user.first_name))],
                bullets=[
                    f"المسمـى الوظيفـي ↶ {job}",
                    f"المبلـغ المـودع ↶ <code>+{format_num(amt)}</code> ريال",
                    f"رصيـدك الحالـي ↶ <code>{format_num(new_bal)}</code> ريال",
                ],
                footer=False,
            ),
        )
        return True

    # بخشيش
    if cmd_norm in ("بخشيش", "اكراميه", "اكرامية", "عيديه", "عيدية"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً:</b> <code>انشاء حساب بنكي</code>")
            return True
        cd = 300
        rem = int(acc["last_tip"] or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"⏳ <b>اصبر شوي!</b> تقدر تاخذ بخشيش ثاني بعد <b>{format_duration_ar(rem)}</b>.")
            return True
        amt = random.randint(200, 900)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_tip = ? WHERE user_id = ?", (now_ts(), uid))
        new_bal = add_balance(uid, amt)
        safe_reply(msg, f"🎁 <b>تستاهل البخشيش يا الذيب!</b>\n•-⛥⤻ المبلـغ ↶ <code>+{format_num(amt)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    # هدية يومية (ستريك يومي)
    if cmd_norm in ("هديه يوميه", "هدية يومية", "يوميه", "يومية", "مكافاه", "مكافأة"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً:</b> <code>انشاء حساب بنكي</code>")
            return True
        cd = 86400
        rem = int(acc.get("last_daily") or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"⏳ <b>أخذت هديتك اليومية خلاص!</b> الجاية بعد <b>{format_duration_ar(rem)}</b>.")
            return True
        streak = int(acc.get("streak") or 0) + 1
        if int(acc.get("last_daily") or 0) and now_ts() - int(acc.get("last_daily") or 0) > 172800:
            streak = 1
        amt = min(5000, 800 + (streak - 1) * 300)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_daily = ?, streak = ? WHERE user_id = ?", (now_ts(), streak, uid))
        new_bal = add_balance(uid, amt)
        safe_reply(
            msg,
            fmt_card(
                "المكافـأة اليوميـة 🎁",
                [("المستلـم", mention_html(uid, msg.from_user.first_name))],
                bullets=[
                    f"السلسلـة المتواصلـة ↶ <code>{streak}</code> يوم",
                    f"الهديـة ↶ <code>+{format_num(amt)}</code> ريال",
                    f"رصيـدك ↶ <code>{format_num(new_bal)}</code> ريال",
                ],
                footer=False,
            ),
        )
        return True

    # عمل / شغل سريع
    if cmd_norm in ("عمل", "شغل", "دوام"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً:</b> <code>انشاء حساب بنكي</code>")
            return True
        cd = 180
        rem = int(acc.get("last_work") or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"⏳ <b>توّك مخلص شغلتك!</b> ارتاح وارجع بعد <b>{format_duration_ar(rem)}</b>.")
            return True
        tasks = [
            "صممت شعار لمتجر سعودي فخم 🎨",
            "بعت دلال قهوة وتمور فاخرة ☕",
            "وصّلت طلبات سريعة قبل الزحمة 🛵",
            "سوّيت صيانة سيرفر لبوت تيليجرام 💻",
            "أدرت مزاد سيارات كلاسيكية 🚘",
        ]
        amt = random.randint(250, 850)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_work = ? WHERE user_id = ?", (now_ts(), uid))
        new_bal = add_balance(uid, amt)
        safe_reply(msg, f"🛠️ <b>{random.choice(tasks)}</b>\n•-⛥⤻ أرباحـك ↶ <code>+{format_num(amt)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    # تعدين / استخراج ذهب وكريبتو
    if cmd_norm in ("تعدين", "استخراج", "منجم"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً:</b> <code>انشاء حساب بنكي</code>")
            return True
        cd = 240
        rem = int(acc.get("last_mine") or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"⛏️ <b>أجهزة التعدين تبرد شوي!</b> جرب بعد <b>{format_duration_ar(rem)}</b>.")
            return True
        finds = [
            ("سبيكة ذهب خالص 🥇", 900, 1800),
            ("أحجار ألماس نادرة 💎", 1200, 2400),
            ("عملات بيتكوين مشفرة 🪙", 600, 1400),
            ("نحاس وفضة خام 🪨", 250, 600),
        ]
        loot, lo, hi = random.choice(finds)
        amt = random.randint(lo, hi)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_mine = ? WHERE user_id = ?", (now_ts(), uid))
        new_bal = add_balance(uid, amt)
        safe_reply(msg, f"⛏️ <b>لقيت في المنجم: {loot}</b>\n•-⛥⤻ بعتهـا بـ ↶ <code>+{format_num(amt)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    # قرض / سداد القرض / قرضي
    if cmd_norm == "قرضي":
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً!</b>")
            return True
        loan_amt = int(acc.get("loan_amount") or 0)
        safe_reply(msg, f"🏦 <b>رصيد القرض اللي عليك:</b> <code>{format_num(loan_amt)}</code> ريال." + ("\n•-⛥⤻ للسـداد اكتـب ↶ <code>سداد القرض</code>" if loan_amt else ""))
        return True

    m_loan = re.match(r"^قرض\s+(\d+)$", cmd_norm)
    if m_loan:
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً!</b>")
            return True
        if int(acc.get("loan_amount") or 0) > 0:
            safe_reply(msg, f"⚠️ <b>عليك قرض قديم ({format_num(acc['loan_amount'])} ريال)!</b> سدده أول عبر <code>سداد القرض</code>.")
            return True
        req = int(m_loan.group(1))
        if req < 100 or req > 5000:
            safe_reply(msg, "❗ <b>مسموح لك بقرض من 100 إلى 5,000 ريال فقط!</b>")
            return True
        repay = int(req * 1.1)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET loan_amount = ? WHERE user_id = ?", (repay, uid))
        new_bal = add_balance(uid, req)
        safe_reply(
            msg,
            fmt_card(
                "الموافقـة علـى القـرض البنكـي 🏦",
                [("العميـل", mention_html(uid, msg.from_user.first_name))],
                bullets=[
                    f"المبلـغ المستلـم ↶ <code>+{format_num(req)}</code> ريال",
                    f"المطلـوب للسـداد ↶ <code>{format_num(repay)}</code> ريال (فائدة 10%)",
                    f"رصيـدك الحـين ↶ <code>{format_num(new_bal)}</code> ريال",
                ],
                footer=False,
            ),
        )
        return True

    if cmd_norm in ("سداد القرض", "سداد قرض", "تسديد القرض"):
        acc = get_bank_account(uid)
        if not acc:
            return True
        loan_amt = int(acc.get("loan_amount") or 0)
        if loan_amt <= 0:
            safe_reply(msg, "✅ <b>ما عليك أي قروض يا الذيب!</b>")
            return True
        if int(acc["balance"]) < loan_amt:
            safe_reply(msg, f"😅 <b>رصيدك ما يكفي للسداد!</b> المطلوب <code>{format_num(loan_amt)}</code> ريال.")
            return True
        new_bal = add_balance(uid, -loan_amt)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET loan_amount = 0 WHERE user_id = ?", (uid,))
        safe_reply(msg, f"✅ <b>كفو! تم سداد قرضك بالكامل ({format_num(loan_amt)} ريال).</b>\n•-⛥⤻ رصيـدك الباقـي ↶ <code>{format_num(new_bal)}</code> ريال")
        return True

    # تبرع <مبلغ>
    m_don = re.match(r"^تبرع\s+(\d+)$", cmd_norm)
    if m_don:
        amt = int(m_don.group(1))
        acc = get_bank_account(uid)
        if not acc or amt < 50 or amt > int(acc["balance"]):
            safe_reply(msg, "❗ <b>تأكد من رصيدك (أقل تبرع 50 ريال)!</b>")
            return True
        new_bal = add_balance(uid, -amt)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET donated_total = donated_total + ? WHERE user_id = ?", (amt, uid))
        safe_reply(msg, f"🤲 <b>جزاك الله خير! تبرعت بـ <code>{format_num(amt)}</code> ريال في سجل الكرماء ❤️</b>\n•-⛥⤻ رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    # رهان / حظ <مبلغ>
    m_bet = re.match(r"^(?:رهان|حظ)\s+(.+)$", cmd_norm)
    if m_bet:
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً!</b>")
            return True
        amt = parse_bet_amount(m_bet.group(1), int(acc["balance"]))
        if not amt or amt < 50 or amt > int(acc["balance"]):
            safe_reply(msg, "❗ <b>أدخل مبلغ رهان صحيح (50 ريال فأكثر ومتوفر برصيدك)!</b>")
            return True
        if random.random() < 0.48:
            new_bal = add_balance(uid, amt)
            safe_reply(msg, f"🎰 <b>يا حظك يا كفو! تدبّل رهانك 2x 🔥</b>\n•-⛥⤻ الربـح ↶ <code>+{format_num(amt)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        else:
            new_bal = add_balance(uid, -amt)
            safe_reply(msg, f"💨 <b>ما حالفك الحظ هالمرة!</b>\n•-⛥⤻ الخسـارة ↶ <code>-{format_num(amt)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    # استثمار / مضاربة
    m_inv = re.match(r"^(استثمار|مضاربه|مضاربة|اسهم)\s+(.+)$", cmd_norm)
    if m_inv:
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً:</b> <code>انشاء حساب بنكي</code>")
            return True
        cd = 120
        rem = int(acc["last_invest"] or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"⏳ <b>السوق يرتاح شوي!</b> جرب بعد <b>{format_duration_ar(rem)}</b>.")
            return True
        amt = parse_bet_amount(m_inv.group(2), int(acc["balance"]))
        if not amt or amt < 100:
            safe_reply(msg, "❗ <b>أقل مبلغ للاستثمار 100 ريال!</b> مثال: <code>استثمار 500</code> أو <code>استثمار نص</code>")
            return True
        if amt > int(acc["balance"]):
            safe_reply(msg, f"😅 <b>ما معك هالمبلغ!</b> رصيدك الحالي: <code>{format_num(acc['balance'])}</code> ريال")
            return True
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_invest = ? WHERE user_id = ?", (now_ts(), uid))
        win = random.random() < (0.58 if m_inv.group(1) == "استثمار" else 0.50)
        if win:
            pct = random.randint(25, 95) if m_inv.group(1) == "استثمار" else random.randint(50, 150)
            profit = max(50, (amt * pct) // 100)
            new_bal = add_balance(uid, profit)
            safe_reply(
                msg,
                fmt_card(
                    f"صـفقـة رابحـة +{pct}% 📈",
                    bullets=[f"الربـح الصافـي ↶ <code>+{format_num(profit)}</code> ريال", f"رصيـدك الحـين ↶ <code>{format_num(new_bal)}</code> ريال"],
                    footer=False,
                ),
            )
        else:
            pct = random.randint(20, 65)
            loss = max(50, (amt * pct) // 100)
            new_bal = add_balance(uid, -loss)
            safe_reply(
                msg,
                fmt_card(
                    f"هبـوط بالسـوق -{pct}% 📉",
                    bullets=[f"الخسـارة ↶ <code>-{format_num(loss)}</code> ريال", f"رصيـدك الحـين ↶ <code>{format_num(new_bal)}</code> ريال"],
                    footer=False,
                ),
            )
        return True

    # تحويل <مبلغ>
    m_tr = re.match(r"^تحويل\s+(\d+)(?:\s+(.*))?$", cmd_norm)
    if m_tr:
        amt = int(m_tr.group(1))
        rest = m_tr.group(2) or ""
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>ما عندك حساب بنكي!</b>")
            return True
        if amt < 50:
            safe_reply(msg, "❗ <b>أقل مبلغ للتحويل 50 ريال!</b>")
            return True
        if amt > int(acc["balance"]):
            safe_reply(msg, f"😅 <b>رصيدك ما يكفي!</b> معك <code>{format_num(acc['balance'])}</code> ريال بس.")
            return True
        target_id, target_name, _ = resolve_target(msg, rest)
        if not target_id or target_id == uid:
            safe_reply(msg, "❗ <b>رد على الشخص اللي تبي تحوله أو اكتب معرفه بعد المبلغ!</b>")
            return True
        t_acc = get_bank_account(target_id)
        if not t_acc:
            safe_reply(msg, f"❌ <b>{mention_html(target_id, target_name)} ما عنده حساب بنكي للحين!</b>")
            return True
        fee = max(1, int(amt * 0.02))
        net = amt - fee
        add_balance(uid, -amt)
        t_new = add_balance(target_id, net)
        safe_reply(
            msg,
            fmt_card(
                "إشعـار حوالـة بنكيـة 💸",
                [("المُرسـل", mention_html(uid, msg.from_user.first_name)), ("المُستلـم", mention_html(target_id, target_name))],
                bullets=[f"المبلـغ الصافـي ↶ <code>{format_num(net)}</code> ريال (عمولة {fee})", f"رصيـد المستلـم ↶ <code>{format_num(t_new)}</code> ريال"],
                footer=False,
            ),
        )
        return True

    # زرف / سرقة
    if cmd_norm == "زرف" or cmd_norm.startswith("زرف ") or cmd_norm in ("اسرق", "سرقه", "سرقة"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً!</b>")
            return True
        cd = 420
        rem = int(acc["last_rob"] or 0) + cd - now_ts()
        if rem > 0:
            safe_reply(msg, f"🚓 <b>الشرطة تراقبك للحين!</b> اهدا وجرب بعد <b>{format_duration_ar(rem)}</b>.")
            return True
        rest = cmd_norm.split(" ", 1)[1] if " " in cmd_norm else ""
        target_id, target_name, _ = resolve_target(msg, rest)
        if not target_id or target_id == uid:
            safe_reply(msg, "🕵️ <b>رد على الضحية اللي تبي تزرفها!</b>")
            return True
        t_acc = get_bank_account(target_id)
        if not t_acc or int(t_acc["balance"]) < 200:
            safe_reply(msg, f"😅 <b>{mention_html(target_id, target_name)} مطفّر ما عنده شي ينزرف!</b>")
            return True
        if int(t_acc["shield_until"] or 0) > now_ts():
            safe_reply(msg, f"🛡️ <b>ما تقدر تزرف {mention_html(target_id, target_name)}!</b> مفعل درع الحماية البنكي.")
            return True
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET last_rob = ? WHERE user_id = ?", (now_ts(), uid))
        if random.random() < 0.45:
            steal = min(int(t_acc["balance"] * 0.25), random.randint(250, 2200))
            add_balance(target_id, -steal)
            new_bal = add_balance(uid, steal)
            with db.conn() as c:
                c.execute("UPDATE bank_accounts SET rob_wins = rob_wins + 1 WHERE user_id = ?", (uid,))
            safe_reply(
                msg,
                fmt_card(
                    "عمليـة زرف ناجحـة 🥷",
                    [("الضحيـة", mention_html(target_id, target_name))],
                    bullets=[f"الغنيمـة ↶ <code>+{format_num(steal)}</code> ريال", f"رصيـدك ↶ <code>{format_num(new_bal)}</code> ريال"],
                    footer=False,
                ),
            )
        else:
            fine = min(int(acc["balance"]), random.randint(200, 700))
            new_bal = add_balance(uid, -fine)
            safe_reply(
                msg,
                f"🚨 <b>قفطتك الدوريات وأنت تحاول تزرف {mention_html(target_id, target_name)}!</b>\n"
                f"•-⛥⤻ مخالفـة ↶ <code>-{format_num(fine)}</code> ريال (رصيدك: <code>{format_num(new_bal)}</code>)",
            )
        return True

    # المتجر / الممتلكات / بيع غرض / درع
    if cmd_norm in ("المتجر", "متجر", "السوق"):
        bullets = [f"<b>{item['name']}</b> ↶ <code>{format_num(item['price'])}</code> ريال (<i>{item['desc']}</i>)" for item in SHOP_ITEMS.values()]
        mk = types.InlineKeyboardMarkup(row_width=1)
        for key, item in SHOP_ITEMS.items():
            mk.add(ikb(f"🛍️ شراء {item['name']} ({format_num(item['price'])})", callback_data=f"shop:buy:{uid}:{key}", style="primary"))
        safe_reply(msg, fmt_card(f"متجـر {esc(DEFAULT_BOT_NAME)} الفاخـر 🛒", bullets=bullets), reply_markup=mk)
        return True

    if cmd_norm in ("ممتلكاتي", "حقيبتي", "اغراضي"):
        with db.conn() as c:
            items = c.execute("SELECT item_key, qty FROM user_items WHERE user_id = ? AND qty > 0", (uid,)).fetchall()
        if not items:
            safe_reply(msg, "🎒 <b>حقيبتك فاضية!</b> افتح <code>المتجر</code> واكشخ بأغراضك.")
            return True
        bullets = [
            f"{SHOP_ITEMS[i['item_key']]['name']} ×<code>{i['qty']}</code> (سعر البيع: <code>{format_num(int(SHOP_ITEMS[i['item_key']]['price'] * 0.7))}</code>)"
            for i in items if i["item_key"] in SHOP_ITEMS
        ]
        safe_reply(msg, fmt_card("ممتلكاتـك المحفوظـة 🎒", [("المالـك", mention_html(uid, msg.from_user.first_name))], bullets=bullets))
        return True

    if cmd_norm.startswith("بيع "):
        acc = get_bank_account(uid)
        if not acc:
            return True
        qname = norm_ar(cmd_norm[4:].strip())
        matched_key = None
        for k, it in SHOP_ITEMS.items():
            if qname in norm_ar(it["name"]) or qname == k:
                matched_key = k
                break
        if not matched_key:
            safe_reply(msg, "❗ <b>اكتب اسم الغرض صح!</b> مثال: <code>بيع خاتم</code> أو <code>بيع لكزس</code>")
            return True
        with db.conn() as c:
            row = c.execute("SELECT qty FROM user_items WHERE user_id = ? AND item_key = ?", (uid, matched_key)).fetchone()
            if not row or int(row["qty"]) <= 0:
                safe_reply(msg, "❌ <b>ما تملك هالغرض أصلاً!</b>")
                return True
            c.execute("UPDATE user_items SET qty = qty - 1 WHERE user_id = ? AND item_key = ?", (uid, matched_key))
        refund = int(SHOP_ITEMS[matched_key]["price"] * 0.7)
        new_bal = add_balance(uid, refund)
        safe_reply(msg, f"💵 <b>تم بيع {SHOP_ITEMS[matched_key]['name']} بـ</b> <code>+{format_num(refund)}</code> <b>ريال!</b>\n•-⛥⤻ رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    if cmd_norm in ("حمايه", "حماية", "شراء درع"):
        acc = get_bank_account(uid)
        if not acc:
            safe_reply(msg, "❌ <b>افتح حساب بنكي أولاً!</b>")
            return True
        price = SHOP_ITEMS["shield"]["price"]
        if int(acc["balance"]) < price:
            safe_reply(msg, f"😅 <b>رصيدك ما يكفي للدرع!</b> سعره <code>{format_num(price)}</code> ريال.")
            return True
        add_balance(uid, -price)
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET shield_until = ? WHERE user_id = ?", (now_ts() + 86400, uid))
        safe_reply(msg, "🛡️ <b>تم تفعيل درع الحماية ضد الزرف لمدة 24 ساعة!</b>")
        return True

    # قوائم التوب المتنوعة
    if cmd_norm in ("توب الفلوس", "الهوامير", "اغنى ناس", "الاغنياء"):
        with db.conn() as c:
            rows = c.execute(
                "SELECT b.user_id, b.balance, u.first_name FROM bank_accounts b "
                "LEFT JOIN users u ON b.user_id = u.user_id ORDER BY b.balance DESC LIMIT 10"
            ).fetchall()
        if not rows:
            safe_reply(msg, "🏦 <b>ما فيه حسابات بنكية للحين!</b>")
            return True
        medals = ["🥇", "🥈", "🥉"]
        bullets = [f"{medals[i] if i < 3 else f'{i+1}.'} {mention_html(r['user_id'], r['first_name'])} ↶ <code>{format_num(r['balance'])}</code> ريال" for i, r in enumerate(rows)]
        safe_reply(msg, fmt_card("قائمـة هواميـر البنـك 💎", bullets=bullets))
        return True

    if cmd_norm in ("توب المتبرعين", "الكرماء"):
        with db.conn() as c:
            rows = c.execute(
                "SELECT b.user_id, b.donated_total, u.first_name FROM bank_accounts b "
                "LEFT JOIN users u ON b.user_id = u.user_id WHERE b.donated_total > 0 ORDER BY b.donated_total DESC LIMIT 10"
            ).fetchall()
        if not rows:
            safe_reply(msg, "🤲 <b>ما فيه تبرعات مسجلة للحين!</b> اكتب <code>تبرع 100</code> وكن أول الكرماء.")
            return True
        bullets = [f"{i+1}. {mention_html(r['user_id'], r['first_name'])} ↶ <code>{format_num(r['donated_total'])}</code> ريال" for i, r in enumerate(rows)]
        safe_reply(msg, fmt_card("تـوب الكرمـاء والمتبرعيـن 🤲", bullets=bullets))
        return True

    if cmd_norm in ("توب السارقين", "الحراميه", "الحرامية"):
        with db.conn() as c:
            rows = c.execute(
                "SELECT b.user_id, b.rob_wins, u.first_name FROM bank_accounts b "
                "LEFT JOIN users u ON b.user_id = u.user_id WHERE b.rob_wins > 0 ORDER BY b.rob_wins DESC LIMIT 10"
            ).fetchall()
        if not rows:
            safe_reply(msg, "🥷 <b>ما فيه عمليات زرف ناجحة للحين!</b>")
            return True
        bullets = [f"{i+1}. {mention_html(r['user_id'], r['first_name'])} ↶ <code>{r['rob_wins']}</code> عملية" for i, r in enumerate(rows)]
        safe_reply(msg, fmt_card("تـوب الزرّافـة بالبنـك 🥷", bullets=bullets))
        return True

    if cmd_norm in ("توب التفاعل", "توب", "المتفاعلين", "توب اليوم"):
        if not is_group(msg):
            return False
        is_daily = cmd_norm == "توب اليوم"
        col = "daily_msgs" if is_daily else "msgs_count"
        with db.conn() as c:
            if is_daily:
                rows = c.execute(
                    "SELECT gu.user_id, gu.daily_msgs AS cnt, u.first_name FROM group_users gu "
                    "LEFT JOIN users u ON gu.user_id = u.user_id "
                    "WHERE gu.chat_id = ? AND gu.daily_date = ? ORDER BY gu.daily_msgs DESC LIMIT 10",
                    (chat_id, today_str()),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT gu.user_id, gu.msgs_count AS cnt, u.first_name FROM group_users gu "
                    "LEFT JOIN users u ON gu.user_id = u.user_id "
                    "WHERE gu.chat_id = ? ORDER BY gu.msgs_count DESC LIMIT 10",
                    (chat_id,),
                ).fetchall()
        if not rows:
            safe_reply(msg, "📊 <b>لسه ما فيه إحصائيات تفاعل هنا.</b>")
            return True
        medals = ["🥇", "🥈", "🥉"]
        bullets = [f"{medals[i] if i < 3 else f'{i+1}.'} {mention_html(r['user_id'], r['first_name'])} ↶ <code>{format_num(r['cnt'])}</code> رسالة" for i, r in enumerate(rows)]
        safe_reply(msg, fmt_card("تـوب التفاعـل اليومـي 🔥" if is_daily else "تـوب المتفاعليـن بالقـروب 🔥", bullets=bullets))
        return True

    return False


# ==============================================================================
# 11) نظام الزواج والأسرة الخليجي
# ==============================================================================

def handle_marriage_commands(msg: types.Message, cmd_norm: str) -> bool:
    if not is_group(msg) or not msg.from_user:
        return False
    chat_id = msg.chat.id
    if db.get_lock(chat_id, "marriage"):
        return False
    uid = msg.from_user.id

    if cmd_norm.startswith(("زواج", "خطبه", "خطبة", "تزوجني")):
        rest = cmd_norm.split(" ", 1)[1] if " " in cmd_norm else ""
        dowry = 500
        m_num = re.search(r"\b(\d+)\b", rest)
        if m_num:
            dowry = max(0, min(int(m_num.group(1)), 1_000_000))
        target_id, target_name, _ = resolve_target(msg, rest)
        if not target_id:
            safe_reply(msg, "💍 <b>رد على الشخص اللي تبي تتزوجه!</b>\n•-⛥⤻ مثـال بالـرد ↶ <code>زواج</code> أو <code>زواج 2000</code>")
            return True
        if target_id == uid:
            safe_reply(msg, "😂 <b>تبي تتزوج نفسك؟ عيّن خير يا الطيب!</b>")
            return True
        if target_id == BOT_ID:
            safe_reply(msg, "🙈 <b>معليش أنا بوت مشغول بحماية القروب!</b>")
            return True
        if get_user_marriage(chat_id, uid):
            safe_reply(msg, "⚠️ <b>أنت متزوج أصلاً! تبغى تعدد؟ طلق أول أو اكسب رضا الأول 😅</b>")
            return True
        if get_user_marriage(chat_id, target_id):
            safe_reply(msg, f"❌ <b>{mention_html(target_id, target_name)} متزوج/ة حالياً!</b>")
            return True
        if dowry > 0:
            acc = get_bank_account(uid)
            if not acc or int(acc["balance"]) < dowry:
                safe_reply(msg, f"💸 <b>المهر ({format_num(dowry)} ريال) أكبر من رصيدك!</b> افتح حساب بنكي أو قلّل المهر.")
                return True

        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("💍 أوافق وأنا كفو", callback_data=f"mar:acc:{uid}:{target_id}:{dowry}", style="success"),
            ikb("💔 ما فيه نصيب", callback_data=f"mar:rej:{uid}:{target_id}", style="danger"),
        )
        safe_reply(
            msg,
            fmt_card(
                "طلـب زواج رسمـي فـي القـروب 💐",
                [("العريـس", mention_html(uid, msg.from_user.first_name)), ("المطلـوب", mention_html(target_id, target_name))],
                f"يـا {mention_html(target_id, target_name)}، وش ردّك علـى طلـب الزواج؟",
                [f"المهـر المقـدّم ↶ <code>{format_num(dowry)}</code> ريال"],
            ),
            reply_markup=mk,
        )
        return True

    if cmd_norm in ("زوجتي", "زوجي", "شريكي", "حالتي"):
        mar = get_user_marriage(chat_id, uid)
        if not mar:
            safe_reply(msg, "🕊️ <b>أنت عزابي للحين!</b> الله يرزقك باللي يسعدك.")
            return True
        pid = mar["user2_id"] if mar["user1_id"] == uid else mar["user1_id"]
        pu = db.get_user(pid) or {}
        dt = datetime.fromtimestamp(mar["married_at"]).strftime("%Y-%m-%d")
        safe_reply(
            msg,
            fmt_card(
                "بطاقـة الـزواج المبـارك 💍",
                [("شريكـك", mention_html(pid, pu.get("first_name", str(pid))))],
                bullets=[
                    f"تاريـخ العقـد ↶ <code>{dt}</code>",
                    f"المهـر ↶ <code>{format_num(mar['dowry'])}</code> ريال",
                    f"نسبـة المـودة ↶ <code>{mar['love_score']}%</code>",
                ],
            ),
        )
        return True

    if cmd_norm in ("طلاق", "خلع", "طلقني"):
        mar = get_user_marriage(chat_id, uid)
        if not mar:
            safe_reply(msg, "😅 <b>أنت أصلاً مو متزوج عشان تطلق!</b>")
            return True
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("💔 تأكيد الطلاق", callback_data=f"mar:div:{mar['id']}:{uid}", style="danger"),
            ikb("❤️ تراجع", callback_data=f"mar:cancel:{uid}", style="success"),
        )
        safe_reply(msg, "⚠️ <b>متأكد تبي تنهي الزواج؟ الطلاق أبغض الحلال!</b>", reply_markup=mk)
        return True

    if cmd_norm in ("المتزوجين", "الانساب", "العرسان"):
        with db.conn() as c:
            rows = c.execute("SELECT * FROM marriages WHERE chat_id = ? ORDER BY married_at DESC LIMIT 15", (chat_id,)).fetchall()
        if not rows:
            safe_reply(msg, "💔 <b>ما فيه ولا زوجين في القروب للحين! شدّوا حيلكم يا عزابية 😅</b>")
            return True
        bullets = []
        for r in rows:
            u1 = db.get_user(r["user1_id"]) or {}
            u2 = db.get_user(r["user2_id"]) or {}
            bullets.append(
                f"{mention_html(r['user1_id'], u1.get('first_name', str(r['user1_id'])))} ❤️ "
                f"{mention_html(r['user2_id'], u2.get('first_name', str(r['user2_id'])))}"
            )
        safe_reply(msg, fmt_card("قائمـة المتزوجيـن بالقـروب 💍", [("العـدد", f"<code>{len(rows)}</code>")], bullets=bullets))
        return True

    if cmd_norm.startswith(("نسبه الحب", "نسبة الحب", "حبنا")):
        target_id, target_name, _ = resolve_target(msg, cmd_norm)
        if not target_id:
            safe_reply(msg, "❤️ <b>رد على الشخص اللي تبي تقيس نسبة الحب بينكم!</b>")
            return True
        seed = (min(uid, target_id) * 31 + max(uid, target_id) * 17 + int(time.strftime("%Y%m%d"))) % 101
        bar = "❤️" * max(1, seed // 20) + "🤍" * (5 - max(1, seed // 20))
        safe_reply(
            msg,
            fmt_card(
                "مقيـاس الحـب اليومـي 💘",
                [("الأول", mention_html(uid, msg.from_user.first_name)), ("الثانـي", mention_html(target_id, target_name))],
                bullets=[f"النسبـة ↶ <code>{seed}%</code> {bar}"],
                footer=False,
            ),
        )
        return True

    return False


# ==============================================================================
# 12) نظام الأيدي، البايو، الهمسة، الزخرفة، والردود المخصصة
# ==============================================================================

def decorate_text_styles(text: str) -> list[str]:
    """توليد 5 أنماط زخرفة عربية/إنجليزية جاهزة للنسخ."""
    clean = text.strip()[:45]
    kashida = "ـ".join(clean.split())
    spaced = " ".join(list(clean)) if len(clean) <= 18 else clean
    return [
        f"☆┊{clean}",
        f"꧁༒☬ {clean} ☬༒꧂",
        f"♛『 {clean} 』♛",
        f"✦•┈•• {kashida} ••┈•✦",
        f"⦅ {spaced} ⦆",
    ]


def build_id_text(chat_id: int, user: types.User, uid: int) -> str:
    gu = db.get_group_user(chat_id, uid) if chat_id < 0 else {"msgs_count": 0, "daily_msgs": 0, "warns": 0, "custom_title": ""}
    rank = get_user_rank(chat_id, uid)
    acc = get_bank_account(uid)
    mar = get_user_marriage(chat_id, uid) if chat_id < 0 else None
    partner_str = "عزابي 🕊️"
    if mar:
        pid = mar["user2_id"] if mar["user1_id"] == uid else mar["user1_id"]
        pu = db.get_user(pid) or {}
        partner_str = f"متزوج من {pu.get('first_name', pid)} 💍"
    uname = f"@{user.username}" if user.username else "ما عندك معرف"
    title_str = f" ({gu['custom_title']})" if gu.get("custom_title") else ""

    return fmt_card(
        "بطاقـة الهويـة الشخصيـة 🪪",
        [
            ("المستخـدم", f"{mention_html(uid, user.first_name)}{esc(title_str)}"),
            ("الرتبـة", rank_title(rank)),
        ],
        bullets=[
            f"الأيـدي ↶ <code>{uid}</code>",
            f"المعـرّف ↶ {esc(uname)}",
            f"الرسائـل ↶ <code>{format_num(gu['msgs_count'])}</code> (اليوم: {gu['daily_msgs']})",
            f"رصيـد البنـك ↶ <code>{format_num(acc['balance']) if acc else '0 (بدون حساب)'}</code> ريال",
            f"الارتبـاط ↶ {esc(partner_str)}",
            f"التحذيـرات ↶ <code>{gu['warns']}</code>",
        ],
    )


def handle_profile_whisper_replies(msg: types.Message, cmd_norm: str, raw_text: str) -> bool:
    if not msg.from_user:
        return False
    chat_id = msg.chat.id
    uid = msg.from_user.id

    # اختصارات سريعة للملف الشخصي
    if cmd_norm == "اسمي":
        safe_reply(msg, f"👤 <b>اسمك الحالي:</b> <code>{esc(msg.from_user.first_name)}</code>")
        return True
    if cmd_norm == "يوزري":
        u_txt = f"@{msg.from_user.username}" if msg.from_user.username else "ما عندك معرف حالياً!"
        safe_reply(msg, f"🏷️ <b>معرفك:</b> <code>{esc(u_txt)}</code>")
        return True
    if cmd_norm in ("ايدي القروب", "ايدي المجموعة", "ايدي المجموعه"):
        safe_reply(msg, f"🆔 <b>أيدي القروب:</b> <code>{chat_id}</code>")
        return True
    if cmd_norm in ("رسائلي", "تفاعلي"):
        if not is_group(msg):
            return False
        gu = db.get_group_user(chat_id, uid)
        safe_reply(msg, f"💬 <b>مجموع رسائلك هنا:</b> <code>{format_num(gu['msgs_count'])}</code> (اليوم: <code>{gu['daily_msgs']}</code>)")
        return True

    # زخرفة النصوص
    if cmd_norm.startswith(("زخرف ", "زخرفه ", "زخرفة ")):
        txt_z = re.split(r"\s+", raw_text.strip(), maxsplit=1)[1].strip()
        if not txt_z:
            return True
        styles = decorate_text_styles(txt_z)
        bullets = [f"<code>{esc(s)}</code>" for s in styles]
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("📋 نسخ أول زخرفة", copy_text=styles[0], style="primary"))
        safe_reply(msg, fmt_card("زخرفـة جاهـزة للنسـخ ✨", bullets=bullets, footer=False), reply_markup=mk)
        return True

    # حساب العمر من سنة الميلاد
    m_age = re.match(r"^(?:احسب عمري|عمري)\s+(\d{4})$", cmd_norm)
    if m_age:
        byear = int(m_age.group(1))
        cur_year = datetime.now().year
        if byear < 1920 or byear >= cur_year:
            safe_reply(msg, "❗ <b>اكتب سنة ميلاد معقولة مثل:</b> <code>احسب عمري 2002</code>")
            return True
        age = cur_year - byear
        gen = "جيل الألفية / زد ✨" if byear >= 1997 else "جيل الطيبين الذهبي 👑"
        safe_reply(
            msg,
            fmt_card(
                "حساب العمـر التقريبـي 🎂",
                bullets=[
                    f"عمـرك الحالـي ↶ <code>{age}</code> سنة",
                    f"جيـلك ↶ {gen}",
                    f"سنـة الميـلاد ↶ <code>{byear}</code>",
                ],
                footer=False,
            ),
        )
        return True

    # 1) الأيدي
    if cmd_norm in ("ايدي", "ايديي", "معلوماتي", "/id"):
        if is_group(msg):
            grp = db.ensure_group(chat_id)
            if not grp.get("id_enabled", 1):
                return True
        target_user = msg.reply_to_message.from_user if (msg.reply_to_message and msg.reply_to_message.from_user) else msg.from_user
        caption = build_id_text(chat_id, target_user, target_user.id)
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("📋 نسخ الأيدي", copy_text=str(target_user.id), style="primary"),
            ikb("✨ بايو عشوائي", callback_data=f"bio:rand:{uid}", style="success"),
        )
        sent_photo = False
        if not is_group(msg) or db.ensure_group(chat_id).get("id_photo_enabled", 1):
            assert bot is not None
            try:
                photos = bot.get_user_profile_photos(target_user.id, limit=1)
                if photos.total_count > 0:
                    fid = photos.photos[0][-1].file_id
                    bot.send_photo(
                        chat_id, fid, caption=caption, parse_mode="HTML",
                        reply_to_message_id=msg.message_id, reply_markup=mk,
                    )
                    sent_photo = True
            except Exception:
                pass
        if not sent_photo:
            safe_reply(msg, caption, reply_markup=mk)
        return True

    # 2) البايو العشوائي وحفظ بايو
    if cmd_norm in ("بايو", "بايو عشوائي", "بايوهات"):
        with db.conn() as c:
            row = c.execute("SELECT * FROM bios ORDER BY RANDOM() LIMIT 1").fetchone()
        if not row:
            return True
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("📋 نسخ البايو", copy_text=row["text"], style="primary"),
            ikb("🔄 بايو ثاني", callback_data=f"bio:rand:{uid}", style="success"),
        )
        safe_reply(msg, fmt_card("بايـو عشوائـي فخـم ✨", body=f"<blockquote>{esc(row['text'])}</blockquote>", footer=False), reply_markup=mk)
        return True

    if cmd_norm.startswith("حفظ بايو "):
        btxt = re.split(r"\s+", raw_text.strip(), maxsplit=2)[2].strip()
        if len(btxt) < 6 or len(btxt) > 180:
            safe_reply(msg, "❗ <b>البايو لازم يكون بين 6 و 180 حرف!</b>")
            return True
        with db.conn() as c:
            c.execute(
                "INSERT OR IGNORE INTO bios (user_id, text, likes, created_at) VALUES (?, ?, 1, ?)",
                (uid, btxt, now_ts()),
            )
        safe_reply(msg, "✅ <b>كفو! تم حفظ البايو بمكتبة البايهوات العشوائية ✨</b>")
        return True

    # 3) نظام الهمسة السرية
    if cmd_norm.startswith(("همسه ", "همسة ", "اهمس ")):
        if is_group(msg) and db.get_lock(chat_id, "whisper"):
            return False
        content = re.split(r"\s+", raw_text.strip(), maxsplit=1)[1].strip()
        target_id = 0
        target_name = ""
        target_uname = ""
        whisper_text = content

        if msg.reply_to_message and msg.reply_to_message.from_user:
            tu = msg.reply_to_message.from_user
            target_id = tu.id
            target_name = tu.first_name or str(tu.id)
            target_uname = (tu.username or "").lower()
        else:
            parts = content.split(" ", 1)
            if parts[0].startswith("@") and len(parts) == 2:
                target_uname = parts[0].lstrip("@").lower()
                u_row = db.find_user_by_username(target_uname)
                if u_row:
                    target_id = int(u_row["user_id"])
                    target_name = u_row["first_name"] or parts[0]
                else:
                    target_name = parts[0]
                whisper_text = parts[1].strip()
            else:
                safe_reply(msg, "🤫 <b>طريقة الهمسة:</b>\n•-⛥⤻ بالـرد ↶ <code>همسة كلامك السري</code>\n•-⛥⤻ بالمعـرّف ↶ <code>همسة @username كلامك</code>")
                return True

        if not whisper_text:
            return True
        if len(whisper_text) > 190:
            whisper_text = whisper_text[:187] + "..."

        safe_delete(chat_id, msg.message_id)
        token = uuid.uuid4().hex[:10]
        with db.conn() as c:
            c.execute(
                "INSERT INTO whispers (token, chat_id, sender_id, sender_name, target_id, target_username, text, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (token, chat_id, uid, msg.from_user.first_name, target_id, target_uname, whisper_text, now_ts()),
            )
        target_disp = mention_html(target_id, target_name) if target_id else esc(target_name)
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("👁️ افتح الهمسة السرية", callback_data=f"wsp:{token}", style="primary"))
        safe_send(
            chat_id,
            fmt_card(
                "همسـة سريـة 🤫",
                [("مـن", mention_html(uid, msg.from_user.first_name)), ("إلـى", target_disp)],
                "<i>لا تفتـح إلا لصاحبهـا والمُرسـل فقـط 🔒.</i>",
                footer=False,
            ),
            reply_markup=mk,
        )
        return True

    # 4) الردود المخصصة
    actor_rank = get_user_rank(chat_id, uid)
    if cmd_norm == "الردود":
        rows = db.list_replies(chat_id if is_group(msg) else 0)
        if not rows:
            safe_reply(msg, "💬 <b>ما فيه ردود مخصصة مضافة هنا للحين.</b>\n•-⛥⤻ للإضافـة اكتـب ↶ <code>اضف رد الكلمة | الرد</code>")
            return True
        bullets = [f"<code>{esc(r['trigger_raw'])}</code> ↶ ({r['reply_type']})" for r in rows[:40]]
        safe_reply(msg, fmt_card("قائمـة الـردود المخصصـة 💬", bullets=bullets))
        return True

    if cmd_norm in ("مسح الردود",):
        if actor_rank < RANK_MANAGER:
            safe_reply(msg, "❌ <b>مسح جميع الردود للمدراء وفوق!</b>")
            return True
        with db.conn() as c:
            c.execute("DELETE FROM custom_replies WHERE chat_id = ?", (chat_id,))
        safe_reply(msg, "🧹 <b>تم مسح جميع الردود المخصصة في القروب!</b>")
        return True

    if cmd_norm.startswith(("حذف رد عام ", "حذف رد ")):
        is_global = cmd_norm.startswith("حذف رد عام ")
        if is_global and actor_rank < RANK_DEV:
            safe_reply(msg, "❌ <b>حذف الردود العامة للمطورين فقط!</b>")
            return True
        if not is_global and actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>حذف الردود للمشرفين فقط!</b>")
            return True
        trig = re.split(r"\s+", raw_text.strip(), maxsplit=3 if is_global else 2)[-1].strip()
        ok = db.delete_reply(0 if is_global else chat_id, trig)
        safe_reply(msg, f"{'✅ تم حذف الرد:' if ok else '❌ ما لقيت رد بهذا الاسم:'} <code>{esc(trig)}</code>")
        return True

    if cmd_norm in ("اضف رد", "اضف رد عام") or cmd_norm.startswith(("اضف رد ", "اضف رد عام ")):
        is_global = cmd_norm == "اضف رد عام" or cmd_norm.startswith("اضف رد عام ")
        if is_global and actor_rank < RANK_DEV:
            safe_reply(msg, "❌ <b>الردود العامة للمطورين فقط!</b>")
            return True
        if not is_global and actor_rank < RANK_ADMIN:
            safe_reply(msg, "❌ <b>إضافة الردود للمشرفين فقط!</b>")
            return True
        scope = 0 if is_global else chat_id
        if "|" in raw_text:
            body = re.split(r"\s+", raw_text.strip(), maxsplit=3 if is_global else 2)[-1]
            trig, ans = [p.strip() for p in body.split("|", 1)]
            if trig and ans:
                db.save_reply(scope, trig, "text", ans, "", uid)
                safe_reply(msg, f"✅ <b>تم حفظ الرد على:</b> <code>{esc(trig)}</code>")
                return True
        db.set_state(chat_id, uid, "await_reply_trigger", {"scope": scope}, ttl=120)
        safe_reply(msg, "✍️ <b>أرسل الكلمة أو الجملة اللي تبي البوت يرد عليها الحين:</b>\n(أو اكتب <code>الغاء</code>)")
        return True

    return False


# ==============================================================================
# 13) الألعاب التفاعلية الخليجية (XO + روليت + حجر ورقة مقص + كت تويت + سرعة)
# ==============================================================================

KAT_TWEET_QUESTIONS = [
    "وش أكثر صفة تجذبك بالشخص من أول لقاء؟",
    "لو تقدر تمسح ذكرى وحدة من حياتك، بتمسحها ولا تتركها درس؟",
    "من هو الشخص اللي أول ما تتضايق يطري على بالك تكلمه؟",
    "وش أكثر شي ندمت إنك سويته بعفوية وطلعت نتيجته عكسية؟",
    "لو صرت ملياردير بكرة الصبح، وش أول شي بتشتريه؟",
    "تفضل الصراحة الجارحة ولا المجاملة اللطيفة؟",
    "وش الشي اللي ما تقدر تستغني عنه في يومك أبد؟",
    "آخر مرة ضحكت من قلبك متى وش كان السبب؟",
    "تسامح اللي خان ثقتك لو اعتذر لك بصدق؟",
    "وش حلمك اللي تحس إنك قريب تحققه هالسنة؟",
    "أغنية أو شيلة كل ما سمعتها تذكرت موقف ما ينسى؟",
    "لو عاد بك الزمن 5 سنوات ورا، وش النصيحة اللي تعطيها لنفسك؟",
    "وش الصفة اللي فيك وتتمنى تغيرها؟",
    "تحب طلعات البر والشتوية ولا سفرات الصيف والبحر؟",
    "أكثر أكلة خليجية ما تمل منها لو تاكلها كل يوم؟",
    "هل قد سويت نفسك نايم عشان تتهرب من سالفة أو عزيمة؟ 😂",
    "وش أغرب موقف محرج صار لك قدام الناس؟",
    "تثق بالناس بسرعة ولا تاخذ وقتك وتختبرهم؟",
    "أهم شي في الصديق: الفزعة، ولا الصدق، ولا خفة الدم؟",
    "لو عطوك تذكرة سفر مجانية لأي دولة الحين، وين تطير؟ ✈️",
]

TRUTH_QUESTIONS = [
    "صراحة: كم ساعة تقضيها على الجوال باليوم؟ 📱",
    "صراحة: مين آخر شخص زعلته ولسه ما اعتذرت له؟",
    "صراحة: قد كذبت كذبة بيضاء ومشت على الكل؟ وش كانت؟",
    "صراحة: وش أكثر شي يخوفك في المستقبل؟",
    "صراحة: كم مرة حذفت رسالة بعد ما أرسلتها وندمت؟",
    "صراحة: من أكثر عضو في القروب يعجبك أسلوبه؟ 👀",
]

DARE_CHALLENGES = [
    "جرأة: ارسل آخر صورة محفوظة بجوالك (محترمة طبعاً) أو صفها لنا! 📸",
    "جرأة: غيّر اسمك في تيليجرام لمدة ساعة إلى (مدلل القروب 👑)!",
    "جرأة: اكتب رسالة مدح فخمة لآخر شخص أرسل رسالة قبلك!",
    "جرأة: ارسل رسالة صوتية تقول فيها (أنا فخر القروب واللي مو عاجبه يشرب بحر) 🎙️",
    "جرأة: حوّل 300 ريال من بنكك لأول شخص يرد عليك بعد هالرسالة! 💸",
]

CAPITALS_QA = [
    ("السعودية", "الرياض"), ("الإمارات", "ابوظبي"), ("الكويت", "الكويت"),
    ("قطر", "الدوحة"), ("البحرين", "المنامة"), ("عمان", "مسقط"),
    ("الأردن", "عمان"), ("مصر", "القاهرة"), ("المغرب", "الرباط"),
    ("اليابان", "طوكيو"), ("فرنسا", "باريس"), ("إيطاليا", "روما"),
    ("إسبانيا", "مدريد"), ("تركيا", "انقرة"), ("ألمانيا", "برلين"),
    ("بريطانيا", "لندن"), ("روسيا", "موسكو"), ("البرازيل", "برازيليا"),
]

FAST_WORDS = [
    "المملكة العربية السعودية", "سبحان الله وبحمده", "يالله حيهم بالربع",
    "قهوة عربية مع هيل", "فنجال قهوة يعدل المزاج", "برمجة بوتات تيليجرام",
    "الذيب ما يهرول عبث", "على راسي والله يا كفو", "الحمد لله دائما وابدا",
]

RIDDLES_QA = [
    ("شي كل ما أخذت منه كبر، وكل ما أضفت له صغر؟", "الحفرة"),
    ("ما هو الشيء الذي يكتب ولا يقرأ؟", "القلم"),
    ("له أسنان ولا يعض، ما هو؟", "المشط"),
    ("يمشي بلا أرجل ويبكي بلا عيون؟", "السحاب"),
    ("ما هو الباب الذي لا يمكن فتحه؟", "الباب المفتوح"),
    ("كلما زاد نقص، ما هو؟", "العمر"),
]

EMOJI_QUIZ = [
    ("🦁👑", "الاسد الملك"), ("🕷️🧑", "سبايدر مان"), ("☕🌴🐪", "السعودية"),
    ("🗼🇫🇷🥐", "فرنسا"), ("🍕🇮🇹", "ايطاليا"), ("📱🍎", "ايفون"),
    ("⚽🏆", "كاس العالم"), ("🦇🧑", "باتمان"),
]

FLAGS_QUIZ = [
    ("🇸🇦", "السعودية"), ("🇦🇪", "الامارات"), ("🇰🇼", "الكويت"),
    ("🇶🇦", "قطر"), ("🇧🇭", "البحرين"), ("🇴🇲", "عمان"),
    ("🇯🇴", "الاردن"), ("🇪🇬", "مصر"), ("🇲🇦", "المغرب"),
    ("🇮🇶", "العراق"), ("🇹🇷", "تركيا"), ("🇯🇵", "اليابان"),
    ("🇫🇷", "فرنسا"), ("🇮🇹", "ايطاليا"), ("🇪🇸", "اسبانيا"),
    ("🇧🇷", "البرازيل"), ("🇩🇪", "المانيا"), ("🇬🇧", "بريطانيا"),
]

SCRAMBLE_WORDS = [
    "السعودية", "الكويت", "البحرين", "تيليجرام", "مبرمج", "مليونير",
    "شاورما", "كبسة", "الرياض", "جدة", "الدوحة", "ابوظبي", "مسقط", "القهوة",
]

WOULD_YOU_RATHER_QS = [
    ("تعيش بدون جوال سنة وتاخذ مليون ريال", "تاخذ جوال ذهب وتبقى مفلس"),
    ("تسافر كل دول العالم مجاناً لوحدك", "تعيش بقصر مع ربعك بنفس المدينة"),
    ("تعرف كل لغات العالم", "تقدر تقرأ أفكار اللي قدامك"),
    ("تاكل كبسة كل يوم لمدة شهر", "تعيش على ساندوتش جبن شهر"),
    ("تربح 500 ألف الحين كاش", "تاخذ راتب شهري 15 ألف مدى الحياة"),
    ("تنام 3 ساعات بس وتكون نشيط دايم", "تنام 12 ساعة وتحس بالراحة دايم"),
]

GULF_FACTS = [
    "العسل الطبيعي هو الطعام الوحيد اللي ما يفسد لو قعد آلاف السنين! 🍯",
    "أول من رسم خريطة دقيقة للعالم هو العالم المسلم الشريف الإدريسي 🗺️.",
    "طائر الفلامنغو يطلع لونه وردي بسبب نوع الأكل والطحالب اللي ياكلها! 🦩",
    "النخلة تعيش أكثر من 100 سنة وتستمر تعطي رطب وتمر كل موسم 🌴.",
    "أسرع عضلة بجسم الإنسان هي عضلة العين اللي ترمش فيه 👀.",
]


def render_xo_markup(game_id: str, g: dict[str, Any]) -> types.InlineKeyboardMarkup:
    mk = types.InlineKeyboardMarkup(row_width=3)
    board = g["board"]
    btns = []
    for idx, cell in enumerate(board):
        if cell == "X":
            btns.append(ikb("❌", callback_data=f"xo:m:{game_id}:{idx}", style="danger"))
        elif cell == "O":
            btns.append(ikb("⭕", callback_data=f"xo:m:{game_id}:{idx}", style="primary"))
        else:
            btns.append(ikb("▫️", callback_data=f"xo:m:{game_id}:{idx}"))
    mk.add(*btns[:3])
    mk.add(*btns[3:6])
    mk.add(*btns[6:9])
    if g["finished"]:
        mk.add(ikb("🔄 العبوا مرة ثانية", callback_data=f"xo:re:{game_id}", style="success"))
    return mk


def check_xo_winner(board: list[str]) -> Optional[str]:
    wins = [
        (0, 1, 2), (3, 4, 5), (6, 7, 8),
        (0, 3, 6), (1, 4, 7), (2, 5, 8),
        (0, 4, 8), (2, 4, 6),
    ]
    for a, b, c in wins:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    if all(cell != "" for cell in board):
        return "DRAW"
    return None


def bot_xo_best_move(board: list[str]) -> int:
    empties = [i for i, v in enumerate(board) if v == ""]
    if not empties:
        return -1
    for sym in ("O", "X"):
        for idx in empties:
            test = board[:]
            test[idx] = sym
            if check_xo_winner(test) == sym:
                return idx
    if 4 in empties:
        return 4
    corners = [i for i in (0, 2, 6, 8) if i in empties]
    if corners:
        return random.choice(corners)
    return random.choice(empties)


def handle_games_and_fun(msg: types.Message, cmd_norm: str) -> bool:
    if not msg.from_user:
        return False
    chat_id = msg.chat.id
    uid = msg.from_user.id
    if is_group(msg) and db.get_lock(chat_id, "games"):
        return False

    # 1) فحص الإجابة على لعبة السرعة أو تخمين الرقم الجارية في القروب
    with MEM_LOCK:
        active_q = ACTIVE_TRIVIA.get(chat_id)
        if active_q and cmd_norm == active_q["answer_norm"]:
            ACTIVE_TRIVIA.pop(chat_id, None)
            reward = int(active_q["reward"])
            if get_bank_account(uid):
                add_balance(uid, reward)
                b_txt = f"وأضفنـا لـك <code>+{reward}</code> ريـال فـي بنكـك 💰"
            else:
                b_txt = "افتـح حسـاب بنكـي عشـان تستلـم الجوائـز الماليـة 🏦"
            safe_react(chat_id, msg.message_id, "🎉")
            safe_reply(
                msg,
                fmt_card(
                    "كفـووو! إجابـة صحيحـة وأسـرع واحـد ⚡",
                    [("الفائـز", mention_html(uid, msg.from_user.first_name))],
                    bullets=[f"الإجابـة ↶ <code>{esc(active_q['display_answer'])}</code>", b_txt],
                    footer=False,
                ),
            )
            return True

        g_num = GUESS_GAMES.get(chat_id)
        if g_num and re.fullmatch(r"\d+", cmd_norm):
            val = int(cmd_norm)
            if 1 <= val <= 50:
                g_num["attempts"] += 1
                target = g_num["target"]
                if val == target:
                    GUESS_GAMES.pop(chat_id, None)
                    reward = int(g_num["reward"])
                    if get_bank_account(uid):
                        add_balance(uid, reward)
                    safe_react(chat_id, msg.message_id, "🎯")
                    safe_reply(
                        msg,
                        f"🎯 <b>برافو يا {mention_html(uid, msg.from_user.first_name)}!</b> خمنت الرقم الصح (<code>{target}</code>) بعد <code>{g_num['attempts']}</code> محاولة وربحت <code>+{reward}</code> ريال! 💰",
                    )
                elif val < target:
                    safe_reply(msg, f"⬆️ <b>أعلى من {val}!</b> حاول برقم أكبر.")
                else:
                    safe_reply(msg, f"⬇️ <b>أقل من {val}!</b> حاول برقم أصغر.")
                return True

    # 2) لعبة XO
    if cmd_norm in ("xo", "اكس او", "اكس"):
        opp_id, opp_name, _ = resolve_target(msg, "")
        if not opp_id or opp_id == uid or opp_id == BOT_ID:
            opp_id = BOT_ID
            opp_name = DEFAULT_BOT_NAME
        gid = uuid.uuid4().hex[:8]
        g = {
            "chat_id": chat_id,
            "x_id": uid,
            "x_name": msg.from_user.first_name,
            "o_id": opp_id,
            "o_name": opp_name,
            "turn": "X",
            "board": [""] * 9,
            "finished": False,
        }
        with MEM_LOCK:
            XO_GAMES[gid] = g
        mk = render_xo_markup(gid, g)
        safe_reply(
            msg,
            fmt_card(
                "تحـدي XO الخليجـي 🎮",
                [
                    ("اللاعـب ❌", mention_html(uid, g["x_name"])),
                    ("اللاعـب ⭕", mention_html(opp_id, opp_name) if opp_id != BOT_ID else esc(opp_name)),
                ],
                f"الـدور الحـين لـ ↶ <b>❌ {esc(g['x_name'])}</b>",
                footer=False,
            ),
            reply_markup=mk,
        )
        return True

    # 3) حجر ورقة مقص
    if cmd_norm in ("حجر", "حجر ورقه مقص", "حجر ورقة مقص", "rps"):
        opp_id, opp_name, _ = resolve_target(msg, "")
        if not opp_id or opp_id == uid or opp_id == BOT_ID:
            opp_id = BOT_ID
            opp_name = DEFAULT_BOT_NAME
        gid = uuid.uuid4().hex[:8]
        with MEM_LOCK:
            RPS_GAMES[gid] = {
                "p1": uid, "p1_name": msg.from_user.first_name,
                "p2": opp_id, "p2_name": opp_name,
                "choices": {},
            }
        mk = types.InlineKeyboardMarkup(row_width=3)
        mk.add(
            ikb("🪨 حجر", callback_data=f"rps:{gid}:rock", style="primary"),
            ikb("📄 ورقة", callback_data=f"rps:{gid}:paper", style="success"),
            ikb("✂️ مقص", callback_data=f"rps:{gid}:scissors", style="danger"),
        )
        safe_reply(
            msg,
            fmt_card(
                "حجـر ورقـة مقـص ✊✋✌️",
                [("المتنافسـان", f"{mention_html(uid, msg.from_user.first_name)} 🆚 {mention_html(opp_id, opp_name) if opp_id != BOT_ID else esc(opp_name)}")],
                "اختـاروا حركتكـم مـن الأزرار بالأسـفل 👇",
                footer=False,
            ),
            reply_markup=mk,
        )
        return True

    # 4) روليت
    if cmd_norm in ("روليت", "روليت الروسيه", "روليت الروسية"):
        gid = uuid.uuid4().hex[:8]
        with MEM_LOCK:
            ROULETTE_GAMES[gid] = {"host": uid, "players": {uid: msg.from_user.first_name}, "started": False}
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("🎯 انضم للروليت", callback_data=f"rl:join:{gid}", style="primary"),
            ikb("🔥 لف الروليت (ابدأ)", callback_data=f"rl:spin:{gid}", style="danger"),
        )
        safe_reply(
            msg,
            fmt_card(
                "لعبـة الروليـت الملكيـة 🔫",
                [("المضيـف", mention_html(uid, msg.from_user.first_name)), ("المشاركـون (1)", esc(msg.from_user.first_name))],
                "اضغـط <b>انضـم</b> للدخـول، والصامـد الأخيـر يربـح <code>1,000</code> ريـال 💰.",
                footer=False,
            ),
            reply_markup=mk,
        )
        return True

    # 4.5) لو خيروك (تصويت تفاعلي)
    if cmd_norm in ("لو خيروك", "خيروك"):
        opt1, opt2 = random.choice(WOULD_YOU_RATHER_QS)
        wid = uuid.uuid4().hex[:8]
        with MEM_LOCK:
            WOULD_YOU_RATHER[wid] = {"opt1": opt1, "opt2": opt2, "v1": set(), "v2": set()}
        mk = types.InlineKeyboardMarkup(row_width=1)
        mk.add(
            ikb(f"1️⃣ {opt1} (0)", callback_data=f"wyr:{wid}:1", style="primary"),
            ikb(f"2️⃣ {opt2} (0)", callback_data=f"wyr:{wid}:2", style="success"),
        )
        safe_reply(msg, fmt_card("لـو خيـروك 🤔", body="اختـر الخيـار اللـي تفضلـه بالأزرار 👇", footer=False), reply_markup=mk)
        return True

    # 4.6) عجلة الحظ + تخمين الرقم
    if cmd_norm in ("عجله الحظ", "عجلة الحظ", "سبين", "spin"):
        outcomes = [
            ("💰 جائزة كاش +600 ريال", 600),
            ("💎 جائزة كبرى +1,500 ريال", 1500),
            ("☕ فنجال قهوة وبس اليوم!", 0),
            ("🎁 هدية +300 ريال", 300),
            ("🔥 تحدي: اكتب بيت شعر بالقروب الحين!", 0),
        ]
        txt_o, prize = random.choice(outcomes)
        if prize > 0 and get_bank_account(uid):
            add_balance(uid, prize)
        safe_reply(msg, fmt_card("عجلـة الحـظ 🎡", [("اللاعـب", mention_html(uid, msg.from_user.first_name))], bullets=[f"النتيجـة ↶ <b>{txt_o}</b>"], footer=False))
        return True

    if cmd_norm in ("تخمين", "خمن الرقم", "خمن"):
        target = random.randint(1, 50)
        with MEM_LOCK:
            GUESS_GAMES[chat_id] = {"target": target, "attempts": 0, "reward": 500}
        safe_reply(msg, fmt_card("لعبـة تخميـن الرقـم 🔢", bullets=["خـمّن رقـم بيـن <code>1</code> و <code>50</code>", "الجائـزة ↶ <code>500</code> ريال 💰"], footer=False))
        return True

    # 5) كت تويت / صراحة / جرأة / تحدي
    if cmd_norm in ("كت", "كت تويت", "سؤال"):
        q = random.choice(KAT_TWEET_QUESTIONS)
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("🔄 سؤال كت تويت ثاني", callback_data="fun:kat", style="primary"))
        safe_reply(msg, fmt_card("سـؤال كـت تويـت 🐦", body=f"<blockquote>{esc(q)}</blockquote>", footer=False), reply_markup=mk)
        return True

    if cmd_norm in ("صراحه", "صراحة", "جراه", "جرأة", "تحدي"):
        is_dare = cmd_norm.startswith(("جر", "تح"))
        q = random.choice(DARE_CHALLENGES if is_dare else TRUTH_QUESTIONS)
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb("💬 صراحة", callback_data="fun:truth", style="primary"),
            ikb("🔥 جرأة", callback_data="fun:dare", style="danger"),
        )
        safe_reply(msg, fmt_card("صراحـة أو جـرأة 🎭", body=f"<b>{esc(q)}</b>", footer=False), reply_markup=mk)
        return True

    # 6) ألعاب السرعة والثقافة (اسرع / فكك / عواصم / اعلام / كلمات / رياضيات / الغاز / ايموجي)
    if cmd_norm in ("اسرع", "كتابة", "سرعه", "سرعة"):
        phrase = random.choice(FAST_WORDS)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(phrase), "display_answer": phrase, "reward": 350}
        safe_reply(msg, fmt_card("تحـدي أسـرع كتابـة ⚡", bullets=[f"الجملـة ↶ <code>{esc(phrase)}</code>", "الجائـزة ↶ <code>350</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("فكك", "تفكيك"):
        word = random.choice(["السعودية", "الكويت", "الامارات", "تليجرام", "المبرمج", "القهوة", "الخليج", "النجاح"])
        spaced = " ".join(list(word))
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(spaced), "display_answer": spaced, "reward": 300}
        safe_reply(msg, fmt_card("تحـدي تفكيـك الكلمـات 🧩", bullets=[f"الكلمـة ↶ <b>{esc(word)}</b>", "الجائـزة ↶ <code>300</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("كلمات", "رتب", "لخبطه", "لخبطة"):
        word = random.choice(SCRAMBLE_WORDS)
        letters = list(word)
        random.shuffle(letters)
        scrambled = " ".join(letters)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(word), "display_answer": word, "reward": 350}
        safe_reply(msg, fmt_card("رتّـب الحـروف 🔤", bullets=[f"الحـروف ↶ <code>{esc(scrambled)}</code>", "الجائـزة ↶ <code>350</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("اعلام", "أعلام", "علم"):
        flag, country = random.choice(FLAGS_QUIZ)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(country), "display_answer": country, "reward": 350}
        safe_reply(msg, fmt_card("لعبـة أعـلام الـدول 🏳️", bullets=[f"وش هالدولـة؟ ↶ {flag}", "الجائـزة ↶ <code>350</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("عواصم", "عاصمه", "عاصمة"):
        country, cap = random.choice(CAPITALS_QA)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(cap), "display_answer": cap, "reward": 350}
        safe_reply(msg, fmt_card("تحـدي العواصـم 🌍", bullets=[f"وش عاصمـة <b>{esc(country)}</b>؟", "الجائـزة ↶ <code>350</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("رياضيات", "احسب", "حساب"):
        a, b, c_num = random.randint(8, 35), random.randint(4, 25), random.randint(2, 9)
        ans = str(a + b * c_num)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": ans, "display_answer": ans, "reward": 400}
        safe_reply(msg, fmt_card("تحـدي الرياضيـات 🧮", bullets=[f"المسألـة ↶ <code>{a} + {b} × {c_num} = ؟</code>", "الجائـزة ↶ <code>400</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("الغاز", "لغز"):
        riddle, ans = random.choice(RIDDLES_QA)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(ans), "display_answer": ans, "reward": 450}
        safe_reply(msg, fmt_card("لغـز القـروب 🧠", body=esc(riddle), bullets=["الجائـزة ↶ <code>450</code> ريال 💰"], footer=False))
        return True

    if cmd_norm in ("ايموجي", "احزر"):
        emj, ans = random.choice(EMOJI_QUIZ)
        with MEM_LOCK:
            ACTIVE_TRIVIA[chat_id] = {"answer_norm": norm_ar(ans), "display_answer": ans, "reward": 400}
        safe_reply(msg, fmt_card("احـزر مـن الإيموجـي 🎬", bullets=[f"اللغـز ↶ {emj}", "الجائـزة ↶ <code>400</code> ريال 💰"], footer=False))
        return True

    # 7) ألعاب نرد تيليجرام المتحركة + رهان بنك
    dice_map = {
        "نرد": "🎲", "سهم": "🎯", "كره": "⚽", "كرة": "⚽",
        "سله": "🏀", "سلة": "🏀", "بولينج": "🎳", "سلوت": "🎰",
    }
    first_word = cmd_norm.split()[0]
    if first_word in dice_map:
        assert bot is not None
        emoji = dice_map[first_word]
        bet = 0
        parts = cmd_norm.split()
        if len(parts) > 1 and parts[1].isdigit():
            bet = int(parts[1])
            acc = get_bank_account(uid)
            if not acc or int(acc["balance"]) < bet or bet < 50:
                safe_reply(msg, "❗ <b>الرهان يتطلب حساب بنكي وأقل رهان 50 ريال!</b>")
                return True
        sent = bot.send_dice(chat_id, emoji=emoji, reply_to_message_id=msg.message_id)
        if bet > 0 and sent and sent.dice:
            val = sent.dice.value
            win = (emoji == "🎰" and val in (1, 22, 43, 64)) or (emoji != "🎰" and val >= 4)
            if win:
                prize = bet * (3 if emoji == "🎰" else 1)
                new_bal = add_balance(uid, prize)
                safe_reply(msg, f"🎉 <b>فزت بالرهان يا وحش!</b>\n•-⛥⤻ الربـح ↶ <code>+{format_num(prize)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
            else:
                new_bal = add_balance(uid, -bet)
                safe_reply(msg, f"😅 <b>راحت عليك هالمرة!</b>\n•-⛥⤻ الخسـارة ↶ <code>-{format_num(bet)}</code> ريال | رصيـدك ↶ <code>{format_num(new_bal)}</code>")
        return True

    # 8) تسبيح، ميمز، شخصيات، معلومات، اقتباسات، شعر، نكتة، حكمة، دعاء
    if cmd_norm in ("تسبيح", "مسبحه", "مسبحة", "اذكار"):
        tid = uuid.uuid4().hex[:8]
        with MEM_LOCK:
            TASBIH_COUNTS[tid] = 0
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("📿 سبحان الله وبحمده (0)", callback_data=f"tsb:{tid}", style="success"))
        safe_reply(msg, fmt_card("مسبحـة القـروب الإلكترونيـة 🕌", body="اضغـط بالأسـفل للتسبيـح ولك الأجـر إن شـاء الله:", footer=False), reply_markup=mk)
        return True

    if cmd_norm in ("غزل", "شعر", "ابيات"):
        poems = [
            "يا من سكنت القلب من غير استئذان، حبك بقلبي ثابتٍ ما يتغيّر ❤️",
            "على طاري الزين والذوق الرفيع، وجودك لحاله يرد الروح يا بعدهم ✨",
            "ما كل من يضحك بوجهك يحبك، لكن ضحكتك تسوى الدنيا وما فيها 🌹",
            "سألت القمر عن أجمل ما في الوجود، قال: نور وجهٍ لا غاب ضاع الكلام 🌙",
        ]
        safe_reply(msg, fmt_card("أبيـات شعريـة علـى ذوقـك 📜", body=f"<blockquote>{esc(random.choice(poems))}</blockquote>", footer=False))
        return True

    if cmd_norm in ("نكته", "نكتة"):
        jokes = [
            "محشش سألوه: وش أصعب شي بالحياة؟ قال: إنك تحك ظهرك بملعقة ساخنة 😂",
            "واحد بخيل اشترى لولده آلة حاسبة، قاله: لا تضغط على (=) عشان ما تخلص البطارية! 🤣",
            "قروي راح يشتري ساعة، قاله البائع: هذي ضد الماء، قال: واللي عندي ضد الشمس؟ ☀️😅",
            "واحد دخل مطعم فخم وسأل الجرسون: عندكم أكل سريع؟ قال: فيه فهد مشوي! 🐆😂",
        ]
        safe_reply(msg, fmt_card("نكتـة عالطايـر 😂", body=esc(random.choice(jokes)), footer=False))
        return True

    if cmd_norm in ("حكمه", "حكمة", "اقتباس"):
        wisdoms = [
            "من راقب الناس مات هماً، عِش حياتك بما يرضي الله ودع الخلق للخالق 🌿",
            "اللسان الحلو يفتح لك كل الأبواب المغلقة، والكلمة الطيبة صدقة ✨",
            "لا تقارن بدايتك بموسم حصاد غيرك، لكل مجتهد وقته ونصيبه ⏳",
            "القمة ما فيها زحمة، خلك صامل على حلمك وبتوصل بإذن الله 🏔️",
        ]
        safe_reply(msg, fmt_card("حكمـة اليـوم 💡", body=f"<blockquote>{esc(random.choice(wisdoms))}</blockquote>", footer=False))
        return True

    if cmd_norm in ("هل تعلم", "معلومه", "معلومة"):
        safe_reply(msg, fmt_card("هل تعـلم؟ 🧠", body=esc(random.choice(GULF_FACTS)), footer=False))
        return True

    if cmd_norm in ("دعاء",):
        duas = [
            "🤲 اللهم ارزقنا راحة البال، وسعة الرزق، وصلاح الحال، وحسن الخاتمة يا رب العالمين.",
            "🤲 اللهم اغفر لنا ولوالدينا، وبارك لنا في أوقاتنا وأهلنا وأحبابنا.",
            "🤲 يا حي يا قيوم برحمتك أستغيث، أصلح لنا شأننا كله ولا تكلنا إلى أنفسنا طرفة عين.",
        ]
        safe_reply(msg, random.choice(duas))
        return True

    if cmd_norm in ("شخصيتي", "وش شخصيتي"):
        traits = [
            ("الذيب الصامت 🐺", "هادئ برا، لكن بعقلك ألف خطة وذكي بتصرفاتك!"),
            ("راعي الفزعة 🔥", "ربعك ما يشيلون هم دامك موجود، كفو وتنشد فيك الظهر!"),
            ("رايق المزاج ☕", "ما تشيل هم الدنيا، دايم تبحث عن الروقان والضحكة الحلوة."),
            ("التاجر الطموح 💼", "تفكيرك دايم بالنجاح والفلوس وتحب تكون رقم 1 في كل مجال."),
        ]
        t_name, t_desc = random.choice(traits)
        safe_reply(msg, fmt_card("تحليـل شخصيتـك ✨", [("العضـو", mention_html(uid, msg.from_user.first_name))], bullets=[f"اللقـب ↶ <b>{t_name}</b>", t_desc], footer=False))
        return True

    if cmd_norm in ("فالي", "توقع", "حظي اليوم"):
        fortunes = [
            "اليوم فالك زين! فيه خبر حلو أو ضحكة بتسرّ خاطرك ☀️✨",
            "خلك رايق اليوم ولا تعصب على أمور بسيطة، بكرة أحلى بإذن الله ☕",
            "رزقك قريب! جرب حظك بالاستثمار أو الراتب في بنك ماتركس 💰🔥",
            "اليوم يوم الصداقة، اسأل عن خويك الغايب وبيفرح بسؤالك 🤍",
        ]
        safe_reply(msg, fmt_card("توقـع وحـظ اليـوم 🔮", [("المستخـدم", mention_html(uid, msg.from_user.first_name))], body=random.choice(fortunes), footer=False))
        return True

    # اختيار عضو عشوائي من المتفاعلين
    if is_group(msg) and cmd_norm in ("منشن عشوائي", "مين الذكي", "مين الفخم", "مين الطيب", "من يحبك"):
        with db.conn() as c:
            rows = c.execute(
                "SELECT gu.user_id, u.first_name FROM group_users gu JOIN users u ON gu.user_id = u.user_id "
                "WHERE gu.chat_id = ? ORDER BY gu.msgs_count DESC LIMIT 30",
                (chat_id,),
            ).fetchall()
        if not rows:
            safe_reply(msg, "😶 <b>لسه ما سجلت متفاعلين هنا!</b>")
            return True
        picked = random.choice(rows)
        pm = mention_html(picked["user_id"], picked["first_name"])
        labels = {
            "منشن عشوائي": f"🎲 طاح الاختيار العشوائي على ↶ {pm}!",
            "مين الذكي": f"🧠 أذكى واحد بالقروب بلا منازع هو ↶ {pm} 🔥",
            "مين الفخم": f"👑 قمة الفخامة والهيبة في القروب ↶ {pm} ✨",
            "مين الطيب": f"🤍 أطيب قلب معنا في القروب ↶ {pm} 🌹",
            "من يحبك": f"💘 اللي يعزك ويغليك بالخفاء هو ↶ {pm} 👀",
        }
        safe_reply(msg, labels[cmd_norm])
        return True

    # 9) نسب التفاعل المرحة + ميمز الردود (كف / بوسة / حضن / فنجال / طبطبة / دف / رشاش)
    pct_cmds = {
        "نسبه الذكاء": ("نسبـة الذكـاء 🧠", 45, 100), "نسبة الذكاء": ("نسبـة الذكـاء 🧠", 45, 100), "ذكائي": ("نسبـة الذكـاء 🧠", 45, 100),
        "نسبه الجمال": ("نسبـة الجمـال ✨", 65, 100), "نسبة الجمال": ("نسبـة الجمـال ✨", 65, 100), "جمالي": ("نسبـة الجمـال ✨", 65, 100),
        "نسبه الفخامه": ("نسبـة الفخامـة 👑", 60, 100), "نسبة الفخامة": ("نسبـة الفخامـة 👑", 60, 100),
        "نسبه الكرم": ("نسبـة الكـرم 🤲", 50, 100), "نسبة الكرم": ("نسبـة الكـرم 🤲", 50, 100),
        "نسبه الهياط": ("نسبـة الهيـاط 😎", 10, 100), "نسبة الهياط": ("نسبـة الهيـاط 😎", 10, 100),
        "نسبه الحظ": ("نسبـة الحـظ 🍀", 20, 100), "نسبة الحظ": ("نسبـة الحـظ 🍀", 20, 100),
        "نسبه الدلع": ("نسبـة الدلـع 🎀", 15, 100), "نسبة الدلع": ("نسبـة الدلـع 🎀", 15, 100),
        "نسبه الصدق": ("نسبـة الصـدق ⚖️", 55, 100), "نسبة الصدق": ("نسبـة الصـدق ⚖️", 55, 100),
        "نسبه الرجوله": ("نسبـة المرجـلة 🦅", 75, 100), "نسبة الرجولة": ("نسبـة المرجـلة 🦅", 75, 100),
    }
    if cmd_norm in pct_cmds:
        lbl, lo, hi = pct_cmds[cmd_norm]
        safe_reply(msg, f"📊 <b>{lbl} لـ {mention_html(uid, msg.from_user.first_name)}:</b> <code>{random.randint(lo, hi)}%</code> 🔥")
        return True

    if cmd_norm in ("كف", "بوسه", "بوسة", "حضن", "فنجال", "قهوه", "قهوة", "طبطبه", "طبطبة", "دف", "رشاش", "جحفله", "جحفلة"):
        target_id, target_name, _ = resolve_target(msg, "")
        if not target_id:
            return False
        t_m = mention_html(target_id, target_name)
        s_m = mention_html(uid, msg.from_user.first_name)
        if cmd_norm == "كف":
            safe_reply(msg, f"👋💥 <b>طرررراخ!</b> {s_m} عطى {t_m} كف يطير الجبهة للمريخ! 😂")
        elif cmd_norm.startswith("بوس"):
            safe_reply(msg, f"😘 <b>أمواااح!</b> أحلى بوسة من {s_m} إلى {t_m} ❤️")
        elif cmd_norm == "حضن":
            safe_reply(msg, f"🫂 <b>أحلى حضن أخوي من {s_m} إلى {t_m} 🤍</b>")
        elif cmd_norm in ("فنجال", "قهوه", "قهوة"):
            safe_reply(msg, f"☕ <b>تفضّل يا {t_m}، صبّ لك {s_m} فنجال قهوة مهيلة تعدل الرأس! 🇸🇦</b>")
        elif cmd_norm.startswith("طبطب"):
            safe_reply(msg, f"🤍 <b>{s_m} يطبطب على كتف {t_m}:</b> هونها وتهون يا الذيب!")
        elif cmd_norm == "دف":
            safe_reply(msg, f"💨 <b>دفّـة خفيفة!</b> {s_m} دفّ {t_m} برا الممر 😅")
        elif cmd_norm == "رشاش":
            safe_reply(msg, f"🔫💥 <b>طاخ طاخ طاخ!</b> {s_m} فتح النار على {t_m} بالتعليقات! 🤣")
        else:
            safe_reply(msg, f"🎭 <b>يا ساتر!</b> {s_m} جحفل {t_m} جحفلة ما ينساها 😂")
        return True

    return False


# ==============================================================================
# 14) لوحة الإعدادات التفاعلية + قوائم الأوامر + لوحة المطور
# ==============================================================================

GULF_AUTO_REPLIES = {
    "السلام عليكم": ["وعليكم السلام ورحمة الله وبركاته، يا هلا والله ومسهلا! 🌹", "وعليكم السلام ورحمة الله، حياك الله منور القروب ✨"],
    "هلا": ["هلا بك زود يا بعدي! 🤍", "يا هلا وغلا، شرفتنا بوجودك ✨"],
    "مرحبا": ["مراحب مليون، أرحب تراحيب المطر! 🌧️", "يا مرحبا بك، تو ما نور المكان 🌟"],
    "صباح الخير": ["صباح النور والسرور والقهوة المضبوطة ☕✨", "يا صباح الورد والعافية، فالك التوفيق اليوم 🌤️"],
    "مساء الخير": ["مساء النور والرضا، حياك الله يا الغالي 🌙", "مساء الفل والياسمين، شلونك عساك طيب؟ ✨"],
    "شلونكم": ["بخير ونعمة دامك بخير يا وجه الخير! 🤍", "الحمد لله بأفضل حال، علومك أنت؟ ☕"],
    "كيفكم": ["طيبين وبأحسن حال، تسلم على السؤال 🌹"],
    "تصبحون على خير": ["وأنت من أهل الخير وأحلام سعيدة يا رب 🌙💤"],
    "باي": ["في حفظ الله ورعايته، لا تبطي علينا! 👋"],
    "احبك": ["وأنا أعزك وأغليك يا بطل القروب 🤍✨", "حبّك الله الذي أحببتني فيه، عسى ربي يسعدك 🌹"],
    "طفش": ["افا! طفش وعندك بوت ماتركس؟ جرب اكتب (كت) أو (xo) أو (روليت) وغيّر جوك! 🎮🔥"],
    "بوت": ["لبيك وتحت أمرك! نادني باسمي (ماتركس) وابشر بسعدك 🧚‍♀️", "سمّ يا الطيب، شغال 24 ساعة لخدمتكم 🛡️"],
    "ماتركس": ["عووونك! آمر تدلل وش بخاطرك اليوم؟ 🧚‍♀️✨", "يا هلا باللي ناداني، تحت أمرك يا غالي 👑"],
}


def build_settings_panel(chat_id: int, page: str = "main", lock_page: int = 0) -> tuple[str, types.InlineKeyboardMarkup]:
    grp = db.ensure_group(chat_id)
    locks = grp["locks"]
    mk = types.InlineKeyboardMarkup(row_width=2)

    if page == "locks":
        items = list(LOCK_KEYS.items())
        per_page = 10
        total_pages = (len(items) + per_page - 1) // per_page
        lock_page = max(0, min(lock_page, total_pages - 1))
        slice_items = items[lock_page * per_page:(lock_page + 1) * per_page]

        row_btns = []
        for k, ar_name in slice_items:
            is_locked = bool(locks.get(k, False))
            label = f"{'🔒' if is_locked else '🔓'} {ar_name}"
            st = "danger" if is_locked else "success"
            row_btns.append(ikb(label, callback_data=f"panel:tgl:{k}:{lock_page}", style=st))
        for i in range(0, len(row_btns), 2):
            mk.add(*row_btns[i:i + 2])

        nav = []
        if lock_page > 0:
            nav.append(ikb("⬅️ السابق", callback_data=f"panel:locks:{lock_page - 1}", style="primary"))
        if lock_page < total_pages - 1:
            nav.append(ikb("التالي ➡️", callback_data=f"panel:locks:{lock_page + 1}", style="primary"))
        if nav:
            mk.add(*nav)
        mk.add(
            ikb("🔒 قفل الكل", callback_data=f"panel:lockall:{lock_page}", style="danger"),
            ikb("🔓 فتح الكل", callback_data=f"panel:unlockall:{lock_page}", style="success"),
        )
        mk.add(ikb("🔙 رجوع للإعدادات", callback_data="panel:main"))
        text = fmt_card(
            "لوحـة الأقفـال والحمايـة 🔐",
            [("الصفحـة", f"<code>{lock_page + 1}/{total_pages}</code>"), ("القـروب", f"<code>{esc(grp['title'])}</code>")],
            bullets=[
                "الأحمـر (🔒) ↶ مقفـل حاليـاً",
                "الأخضـر (🔓) ↶ مفتـوح ومسـموح",
                "اضغـط علـى أي زر للتبديـل الفـوري",
            ],
        )
        return text, mk

    if page == "actions":
        cur_act = grp.get("lock_action", "delete")
        for mode_k, mode_label in ACTION_MODES.items():
            mark = "✅ " if cur_act == mode_k else ""
            mk.add(ikb(f"{mark}{mode_label}", callback_data=f"panel:act:{mode_k}", style="success" if cur_act == mode_k else "primary"))
        mk.add(
            ikb(f"{'✅' if grp.get('welcome_enabled', 1) else '❌'} الترحيب", callback_data="panel:opt:welcome", style="success" if grp.get("welcome_enabled", 1) else "danger"),
            ikb(f"{'✅' if grp.get('captcha_enabled', 0) else '❌'} التحقق (كابتشا)", callback_data="panel:opt:captcha", style="success" if grp.get("captcha_enabled", 0) else "danger"),
            ikb(f"{'✅' if grp.get('antinuke_enabled', 1) else '❌'} حماية التصفية", callback_data="panel:opt:antinuke", style="success" if grp.get("antinuke_enabled", 1) else "danger"),
            ikb(f"{'✅' if grp.get('id_photo_enabled', 1) else '❌'} صورة الأيدي", callback_data="panel:opt:idphoto", style="success" if grp.get("id_photo_enabled", 1) else "danger"),
        )
        mk.add(ikb("🔙 رجوع للإعدادات", callback_data="panel:main"))
        text = fmt_card(
            "إعـدادات العقوبـة والحمايـة المتقدمـة ⚙️",
            [("القـروب", f"<code>{esc(grp['title'])}</code>")],
            bullets=[
                f"عقوبـة المخالفـة ↶ {ACTION_MODES.get(cur_act, cur_act)}",
                f"الحـد الأقصـى للتحذيـرات ↶ <code>{grp.get('max_warns', 3)}</code>",
                f"حـد التكـرار ↶ <code>{grp.get('flood_limit', 5)}</code> رسائل / <code>{grp.get('flood_window', 5)}</code> ثواني",
            ],
        )
        return text, mk

    locked_cnt = sum(1 for v in locks.values() if v)
    mk.add(
        ikb(f"🔐 الأقفال ({locked_cnt}/{len(LOCK_KEYS)})", callback_data="panel:locks:0", style="primary"),
        ikb("⚙️ العقوبة والمميزات", callback_data="panel:actions", style="primary"),
    )
    mk.add(
        ikb("📚 قائمة الأوامر", callback_data="help:main", style="success"),
        ikb("❌ إغلاق اللوحة", callback_data="panel:close", style="danger"),
    )
    text = fmt_card(
        f"لوحـة تحكـم {esc(grp['bot_name'])} الإداريـة 🛡️",
        [("القـروب", f"<code>{esc(grp['title'])}</code>"), ("الحالـة", "مفعّـل ✅" if grp.get("activated") else "معطّـل ❌")],
        bullets=[
            f"الأقفـال المفعّلـة ↶ <code>{locked_cnt}/{len(LOCK_KEYS)}</code>",
            f"عقوبـة المخالـف ↶ {ACTION_MODES.get(grp.get('lock_action', 'delete'))}",
            f"التحقـق (كابتشـا) ↶ {'مفعّـل ✅' if grp.get('captcha_enabled') else 'معطّـل ❌'}",
            f"حمايـة التصفيـة ↶ {'مفعّلـة ✅' if grp.get('antinuke_enabled', 1) else 'معطّلـة ❌'}",
        ],
    )
    return text, mk


HELP_SECTIONS = {
    "main": fmt_card(
        f"دليـل أوامـر بـوت {DEFAULT_BOT_NAME} الشامـل 📚",
        [("التصنيـف", "<code>7 أقسـام متكاملـة</code>")],
        "اختـر القسـم اللـي تبيـه مـن الأزرار بالأسـفل،\nأو اكتـب مباشـرة بالشـات مـن <code>م1</code> إلـى <code>م7</code>.",
        [
            "<code>م1</code> ↶ الحمايـة والأقفـال (32 قفل)",
            "<code>م2</code> ↶ الإشـراف، الرتـب، والملاحظـات",
            "<code>م3</code> ↶ بنـك ماتركـس والقـروض والمتجـر",
            "<code>م4</code> ↶ الـزواج، الأيـدي، والهمسـة",
            "<code>م5</code> ↶ الألعـاب التفاعليـة والتحديـات",
            "<code>م6</code> ↶ الميمـز، الزخرفـة، والخدمـات",
            "<code>م7</code> ↶ لوحـة وإدارة المطـوّر",
        ],
    ),
    "prot": (
        "☆┊<b>م1 — أوامـر الحمايـة والأقفـال 🛡️</b>\n"
        "☆┊<b>النظـام</b> ↶ حمايـة فوريـة ضد السبـام والتفليـش\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>تفعيل</code> / <code>تعطيل</code> ↶ تشغيل وإيقاف البوت بالقروب\n"
        "•-⛥⤻ <code>الاعدادات</code> ↶ لوحة الأقفال الملونة والمميزات\n"
        "•-⛥⤻ <code>قفل &lt;النوع&gt;</code> / <code>فتح &lt;النوع&gt;</code> ↶ قفل وفتح كل نوع لحاله أو <code>الكل</code>\n"
        "  <i>الروابط، المعرفات، التوجيه، توجيه القنوات، الوسائط، الصور، الفيديو، الصوت، الملصقات، المتحركات، الملفات، الجهات، المواقع، الاستفتاءات، البوتات، الدخول، الكلايش، التكرار، الإيموجي، السب، الانلاين، التعديل، اشعارات الدخول، القنوات، العربية فقط، الأوامر، الألعاب، البنك، الزواج، الردود، الهمسة، الدردشة</i>\n"
        "•-⛥⤻ <code>قفل التحقق</code> / <code>فتح التحقق</code> ↶ كابتشا دخول الأعضاء الجدد\n"
        "•-⛥⤻ <code>حماية التصفية</code> ↶ كشف وتنزيل المشرف المخرب تلقائياً\n"
        "•-⛥⤻ <code>عقوبة القفل &lt;مسح|كتم|طرد|تقييد&gt;</code> ↶ تحديد إجراء المخالفة\n"
        "•-⛥⤻ <code>حد التكرار &lt;رقم&gt;</code> / <code>حد الكلايش &lt;رقم&gt;</code> / <code>عدد التحذيرات &lt;رقم&gt;</code>\n"
        "•-⛥⤻ <code>تعيين الترحيب &lt;نص&gt;</code> / <code>تجربة الترحيب</code> / <code>قفل الترحيب</code>\n"
        "•-⛥⤻ <code>تعيين القوانين &lt;نص&gt;</code> / <code>القوانين</code>\n"
        "•-⛥⤻ <code>منع &lt;كلمة&gt;</code> / <code>سماح &lt;كلمة&gt;</code> / <code>الكلمات الممنوعة</code>"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ),
    "mod": (
        "☆┊<b>م2 — أوامـر الإشـراف والرتـب والملاحظـات 👮</b>\n"
        "☆┊<b>الاستخـدام</b> ↶ بالـرد أو المعـرّف <code>@</code> أو الأيـدي\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>حظر</code> / <code>الغاء حظر</code> / <code>طرد</code> (أو ban / unban / kick)\n"
        "•-⛥⤻ <code>كتم</code> / <code>كتم 10د</code> / <code>كتم 2س</code> / <code>الغاء كتم</code>\n"
        "•-⛥⤻ <code>تقييد</code> / <code>الغاء تقييد</code> / <code>المقيدين</code> / <code>مسح المقيدين</code>\n"
        "•-⛥⤻ <code>تحذير</code> / <code>حذف تحذير</code> / <code>التحذيرات</code> / <code>مسح التحذيرات</code>\n"
        "•-⛥⤻ <code>المحظورين</code> / <code>مسح المحظورين</code> / <code>المكتومين</code> / <code>مسح المكتومين</code>\n"
        "•-⛥⤻ <code>مسح &lt;عدد&gt;</code> / <code>تنظيف</code> / <code>احذف</code> (حذف الرسالة المردود عليها)\n"
        "•-⛥⤻ <code>تثبيت</code> / <code>الغاء تثبيت</code> / <code>الرابط</code> / <code>تغيير الرابط</code>\n"
        "•-⛥⤻ <code>كشف</code> / <code>معلومات القروب</code> / <code>المشرفين</code> / <code>سجل الادارة</code>\n"
        "•-⛥⤻ <code>تغيير اسم القروب</code> / <code>تغيير وصف القروب</code> / <code>تعيين اسم البوت</code>\n"
        "•-⛥⤻ <code>تاق</code> / <code>نداء</code> / <code>اضف ملاحظة الاسم | النص</code> / <code>#الاسم</code> / <code>الملاحظات</code>\n"
        "•-⛥⤻ <code>رفع / تنزيل</code> (مشرف، مالك، مدير، ادمن، مميز) و<code>رتبتي</code>"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ),
    "bank": (
        "☆┊<b>م3 — أوامـر بنـك ماتركـس والاقتصـاد 🏦</b>\n"
        "☆┊<b>العملـة</b> ↶ الريـال الخليجـي الافتراضـي\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>انشاء حساب بنكي</code> / <code>تغيير البنك</code> ↶ فتح حساب مع هدية 1,500\n"
        "•-⛥⤻ <code>رصيدي</code> / <code>بنكي</code> / <code>فلوسي</code> ↶ عرض البطاقة ورقم الحساب\n"
        "•-⛥⤻ <code>راتب</code> / <code>بخشيش</code> / <code>هدية يومية</code> ↶ رواتب ومكافآت يومية\n"
        "•-⛥⤻ <code>عمل</code> / <code>تعدين</code> ↶ وظائف سريعة واستخراج ذهب وكريبتو\n"
        "•-⛥⤻ <code>استثمار &lt;مبلغ|نص|الكل&gt;</code> / <code>مضاربة &lt;مبلغ&gt;</code> / <code>رهان &lt;مبلغ&gt;</code>\n"
        "•-⛥⤻ <code>قرض &lt;مبلغ&gt;</code> / <code>سداد القرض</code> / <code>قرضي</code>\n"
        "•-⛥⤻ <code>تحويل &lt;مبلغ&gt;</code> (بالرد أو @) / <code>تبرع &lt;مبلغ&gt;</code>\n"
        "•-⛥⤻ <code>زرف</code> (بالرد) / <code>حماية</code> (درع 24 ساعة ضد السرقة)\n"
        "•-⛥⤻ <code>المتجر</code> / <code>ممتلكاتي</code> / <code>بيع &lt;غرض&gt;</code>\n"
        "•-⛥⤻ <code>توب الفلوس</code> / <code>توب التفاعل</code> / <code>توب اليوم</code> / <code>توب المتبرعين</code> / <code>توب السارقين</code>"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ),
    "social": (
        "☆┊<b>م4 — الـزواج، الأيـدي، البايـو، والهمسـة 💍</b>\n"
        "☆┊<b>التفاعـل</b> ↶ بطاقـات أنيقـة ونسـخ فـوري\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>ايدي</code> / <code>ايديي</code> ↶ بطاقتك مع الصورة وزر نسخ الأيدي\n"
        "•-⛥⤻ <code>اسمي</code> / <code>يوزري</code> / <code>رسائلي</code> / <code>ايدي القروب</code>\n"
        "•-⛥⤻ <code>لقبي &lt;اللقب&gt;</code> ↶ تعيين لقب وتاگ بتيليجرام\n"
        "•-⛥⤻ <code>بايو</code> / <code>بايو عشوائي</code> / <code>حفظ بايو &lt;نص&gt;</code>\n"
        "•-⛥⤻ <code>همسة &lt;كلامك&gt;</code> ↶ بالرد أو <code>@username</code> أو بالإنلاين\n"
        "•-⛥⤻ <code>زواج &lt;المهر&gt;</code> / <code>زوجتي</code> / <code>طلاق</code> / <code>المتزوجين</code>\n"
        "•-⛥⤻ <code>نسبة الحب</code> (بالرد على شريكك)\n"
        "•-⛥⤻ <code>اضف رد</code> / <code>اضف رد الكلمة | الرد</code> / <code>حذف رد</code> / <code>الردود</code>"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ),
    "games": (
        "☆┊<b>م5 — الألعـاب التفاعليـة والتحديـات 🎮</b>\n"
        "☆┊<b>الجوائـز</b> ↶ تضاف أرباحـك تلقائيـاً لبنـك ماتركـس\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>xo</code> / <code>اكس او</code> ↶ تحدي 3×3 ضد صديق أو ضد ذكاء البوت\n"
        "•-⛥⤻ <code>حجر</code> / <code>rps</code> ↶ حجر ورقة مقص بالأزرار\n"
        "•-⛥⤻ <code>روليت</code> ↶ تحدي روليت جماعي بجائزة 1,000 ريال\n"
        "•-⛥⤻ <code>لو خيروك</code> / <code>عجلة الحظ</code> / <code>تخمين</code> (1–50)\n"
        "•-⛥⤻ <code>كت</code> / <code>كت تويت</code> / <code>صراحة</code> / <code>جرأة</code> / <code>تحدي</code>\n"
        "•-⛥⤻ <code>اسرع</code> / <code>فكك</code> / <code>كلمات</code> / <code>اعلام</code> / <code>عواصم</code> / <code>رياضيات</code> / <code>الغاز</code> / <code>ايموجي</code>\n"
        "•-⛥⤻ <code>نرد</code> / <code>سهم</code> / <code>كرة</code> / <code>سلة</code> / <code>بولينج</code> / <code>سلوت</code> (مع رهان مثل: <code>نرد 200</code>)"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ),
    "memes": (
        "☆┊<b>م6 — الميمـز، الزخرفـة، والخدمـات 🎭</b>\n"
        "☆┊<b>التسليـة</b> ↶ أوامـر تفاعليـة سريعـة وخليجيـة\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>زخرف &lt;نص&gt;</code> ↶ 5 أنماط زخرفة جاهزة للنسخ الفوري\n"
        "•-⛥⤻ <code>احسب عمري &lt;السنة&gt;</code> ↶ حساب العمر والجيل\n"
        "•-⛥⤻ <code>شخصيتي</code> / <code>فالي</code> / <code>هل تعلم</code> / <code>حكمة</code> / <code>اقتباس</code>\n"
        "•-⛥⤻ <code>غزل</code> / <code>شعر</code> / <code>نكتة</code> / <code>دعاء</code> / <code>تسبيح</code>\n"
        "•-⛥⤻ <code>منشن عشوائي</code> / <code>مين الذكي</code> / <code>مين الفخم</code> / <code>مين الطيب</code> / <code>من يحبك</code>\n"
        "•-⛥⤻ <code>نسبة الذكاء</code> / <code>الجمال</code> / <code>الفخامة</code> / <code>الكرم</code> / <code>الحظ</code> / <code>الهياط</code> / <code>الرجولة</code>\n"
        "•-⛥⤻ بالـرد ↶ <code>فنجال</code> / <code>كف</code> / <code>بوسه</code> / <code>حضن</code> / <code>طبطبة</code> / <code>دف</code> / <code>رشاش</code> / <code>جحفلة</code>"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ),
    "dev": (
        "☆┊<b>م7 — أوامـر المطـوّر الأساسـي والثانـوي ⚙️</b>\n"
        "☆┊<b>الصلاحيـة</b> ↶ خاصـة بـ @{0} والإدارة العليـا\n\n"
        "<blockquote expandable>"
        "•-⛥⤻ <code>لوحة المطور</code> / <code>الاحصائيات</code> / <code>البنج</code> / <code>القروبات</code>\n"
        "•-⛥⤻ <code>اذاعة</code> ↶ نشر رسالة لكل القروبات والمستخدمين\n"
        "•-⛥⤻ <code>تفعيل الاشتراك</code> / <code>تعطيل الاشتراك</code> / <code>تعيين قناة الاشتراك @ch</code>\n"
        "•-⛥⤻ <code>اضافة رصيد &lt;ID&gt; &lt;مبلغ&gt;</code> / <code>سحب رصيد &lt;ID&gt; &lt;مبلغ&gt;</code>\n"
        "•-⛥⤻ <code>نسخة احتياطية</code> / <code>تصفير الفلوس</code> / <code>تصفير التفاعل</code>\n"
        "•-⛥⤻ <code>رفع مطور</code> / <code>تنزيل مطور</code> / <code>المطورين</code> / <code>غادر &lt;ID&gt;</code>\n"
        "•-⛥⤻ <code>حظر عام</code> / <code>كتم عام</code> / <code>المحظورين عام</code> / <code>المكتومين عام</code>\n"
        "•-⛥⤻ <code>اضف رد عام</code> / <code>حذف رد عام</code> / <code>قفل البوت</code> / <code>فتح البوت</code>"
        "</blockquote>\n"
        f"{FOOTER_SIGN}"
    ).format(DEV_USERNAME),
}


def build_help_markup(owner_uid: int, active_tab: str = "main") -> types.InlineKeyboardMarkup:
    mk = types.InlineKeyboardMarkup(row_width=2)
    tabs = [
        ("🛡️ الحماية (م1)", "prot"),
        ("👮 الإشراف (م2)", "mod"),
        ("🏦 البنك (م3)", "bank"),
        ("💍 الزواج والأيدي (م4)", "social"),
        ("🎮 الألعاب (م5)", "games"),
        ("🎭 الميمز والخدمات (م6)", "memes"),
        ("⚙️ المطور (م7)", "dev"),
    ]
    btns = [
        ikb(
            f"{'🔹 ' if active_tab == k else ''}{lbl}",
            callback_data=f"help:{k}:{owner_uid}",
            style="success" if active_tab == k else "primary",
        )
        for lbl, k in tabs
    ]
    mk.add(*btns)
    mk.add(
        ikb(f"👨‍💻 المطور @{DEV_USERNAME}", url=DEV_ACCOUNT_URL),
        ikb(f"📢 القناة @{DEV_CHANNEL}", url=DEV_CHANNEL_URL),
    )
    mk.add(ikb("❌ إغلاق", callback_data=f"help:close:{owner_uid}", style="danger"))
    return mk


def build_dev_panel_text_and_markup() -> tuple[str, types.InlineKeyboardMarkup]:
    with db.conn() as c:
        total_groups = c.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
        active_groups = c.execute("SELECT COUNT(*) FROM groups WHERE activated = 1").fetchone()[0]
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        bank_cnt = c.execute("SELECT COUNT(*) FROM bank_accounts").fetchone()[0]
        bank_sum = c.execute("SELECT COALESCE(SUM(balance), 0) FROM bank_accounts").fetchone()[0]
    fsub = db.get_setting("forced_sub", "0") == "1"
    fch = db.get_setting("forced_channel", DEV_CHANNEL)
    locked = db.get_setting("bot_locked", "0") == "1"
    uptime = format_duration_ar(now_ts() - START_TIME)

    text = fmt_card(
        "لوحـة تحكـم المطـوّر الشاملـة ⚙️",
        [("المطـوّر", f"@{DEV_USERNAME} (<code>{DEV_ID}</code>)"), ("مـدة التشغيـل", uptime)],
        bullets=[
            f"القروبـات ↶ <code>{total_groups}</code> (مفعّلة: <code>{active_groups}</code>)",
            f"المستخدمـون ↶ <code>{total_users}</code>",
            f"حسابـات البنـك ↶ <code>{bank_cnt}</code> (السيولة: <code>{format_num(bank_sum)}</code> ريال)",
            f"الاشتـراك الإجبـاري (@{esc(fch)}) ↶ {'مفعّـل ✅' if fsub else 'معطّـل ❌'}",
            f"وضـع الصيانـة ↶ {'مقفـل 🔴' if locked else 'مفتـوح 🟢'}",
        ],
    )
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        ikb(f"{'✅ إيقاف' if fsub else '📢 تفعيل'} الاشتراك الإجباري", callback_data="dev:fsub", style="success" if not fsub else "danger"),
        ikb(f"{'🟢 فتح' if locked else '🔴 قفل'} البوت", callback_data="dev:lockbot", style="danger" if not locked else "success"),
    )
    mk.add(
        ikb("📣 إذاعة شاملة", callback_data="dev:broadcast", style="primary"),
        ikb("💾 نسخة احتياطية DB", callback_data="dev:backup", style="primary"),
    )
    mk.add(ikb("🔄 تحديث الإحصائيات", callback_data="dev:refresh"))
    return text, mk


def send_start_card(chat_id: int, user: types.User, reply_to: Optional[int] = None) -> None:
    bot_un = BOT_USERNAME or "bot"
    add_group_url = f"https://t.me/{bot_un}?startgroup=true"
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(ikb(f"➕ ضيفني لقروبك 🧚‍♀️", url=add_group_url, style="success"))
    mk.add(
        ikb("📚 قائمة الأوامر", callback_data=f"help:main:{user.id}", style="primary"),
        ikb("📢 قناة السورس", url=DEV_CHANNEL_URL, style="primary"),
    )
    mk.add(ikb(f"👨‍💻 مطور البوت @{DEV_USERNAME}", url=DEV_ACCOUNT_URL))
    text = fmt_card(
        f"أهـلاً بـك فـي بـوت {esc(DEFAULT_BOT_NAME)} الخليجـي",
        [("المستخـِدم", mention_html(user.id, user.first_name))],
        f"حيّـاك الله يـا بعـدي فـي {esc(DEFAULT_BOT_NAME)}،\n"
        f"منظومـة متكاملـة لحمايـة وإدارة القروبـات باللهجـة الخليجيـة،\n"
        f"مع بنـك {esc(DEFAULT_BOT_NAME)}، الزواج، الهمسـة، والألعـاب والميمـز بأسـرع استجابـة.",
        [
            "اضغـط علـى الأزرار بالأسـفل للانطـلاق أو تصفّـح الأوامـر",
            "للتفعيـل بالقـروب ↶ ارفعنـي مشـرف ثـم اكتـب <code>تفعيل</code>",
        ],
    )
    safe_send(chat_id, text, reply_markup=mk, reply_to_message_id=reply_to, allow_sending_without_reply=True)


def handle_dev_commands(msg: types.Message, cmd_norm: str, raw_text: str) -> bool:
    if not msg.from_user:
        return False
    uid = msg.from_user.id
    if get_user_rank(msg.chat.id, uid) < RANK_DEV:
        return False

    if cmd_norm in ("لوحه المطور", "لوحة المطور", "الاحصائيات", "احصائيات"):
        text, mk = build_dev_panel_text_and_markup()
        safe_reply(msg, text, reply_markup=mk)
        return True

    if cmd_norm in ("البنج", "فحص", "ping"):
        t0 = time.perf_counter()
        with db.conn() as c:
            c.execute("SELECT 1").fetchone()
        ms = (time.perf_counter() - t0) * 1000
        safe_reply(
            msg,
            fmt_card(
                "فحـص حالـة البـوت ⚡",
                [("استجابـة القاعـدة", f"<code>{ms:.2f} ms</code>"), ("مـدة التشغيـل", format_duration_ar(now_ts() - START_TIME))],
                footer=False,
            ),
        )
        return True

    if cmd_norm == "القروبات":
        with db.conn() as c:
            rows = c.execute("SELECT chat_id, title, activated FROM groups ORDER BY activated DESC, created_at DESC LIMIT 25").fetchall()
        if not rows:
            safe_reply(msg, "📭 <b>ما فيه قروبات مسجلة للحين.</b>")
            return True
        bullets = [
            f"{'🟢' if r['activated'] else '🔴'} <code>{r['chat_id']}</code> ↶ {esc(r['title'] or 'بدون اسم')}"
            for r in rows
        ]
        safe_reply(msg, fmt_card("قائمـة القروبـات المسجلـة 👥", [("العـدد", f"<code>{len(rows)}</code>")], bullets=bullets))
        return True

    m_leave = re.match(r"^غادر\s+(-?\d+)$", cmd_norm)
    if m_leave:
        target_cid = int(m_leave.group(1))
        assert bot is not None
        try:
            bot.leave_chat(target_cid)
            db.update_group(target_cid, activated=0)
            safe_reply(msg, f"🚪 <b>تمت مغادرة القروب</b> <code>{target_cid}</code>.")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذرت المغادرة:</b> <code>{esc(exc)}</code>")
        return True

    m_bal = re.match(r"^(اضافه رصيد|اضافة رصيد|سحب رصيد)\s+(\d+)\s+(\d+)$", cmd_norm)
    if m_bal:
        if uid != DEV_ID:
            safe_reply(msg, "❌ <b>هالأمر للمطور الأساسي فقط!</b>")
            return True
        act_w, tid, amt = m_bal.group(1), int(m_bal.group(2)), int(m_bal.group(3))
        if not get_bank_account(tid):
            create_bank_account(tid, "بنك الراجحي 🏦")
        delta = amt if "اضاف" in act_w else -amt
        new_bal = add_balance(tid, delta)
        safe_reply(msg, f"💰 <b>تم تحديث رصيد</b> <code>{tid}</code> <b>إلى</b> <code>{format_num(new_bal)}</code> <b>ريال!</b>")
        return True

    if cmd_norm in ("تصفير التفاعل",):
        if uid != DEV_ID:
            return True
        with db.conn() as c:
            c.execute("UPDATE group_users SET msgs_count = 0, daily_msgs = 0")
        safe_reply(msg, "🧹 <b>تم تصفير عدادات التفاعل في جميع القروبات!</b>")
        return True

    if cmd_norm in ("تفعيل الاشتراك", "تشغيل الاشتراك"):
        db.set_setting("forced_sub", "1")
        safe_reply(msg, f"📢 <b>تم تفعيل الاشتراك الإجباري على قناة @{esc(db.get_setting('forced_channel', DEV_CHANNEL))}!</b>")
        return True
    if cmd_norm in ("تعطيل الاشتراك", "ايقاف الاشتراك"):
        db.set_setting("forced_sub", "0")
        safe_reply(msg, "🔓 <b>تم تعطيل الاشتراك الإجباري.</b>")
        return True
    if cmd_norm.startswith(("تعيين قناه الاشتراك ", "تعيين قناة الاشتراك ")):
        ch = raw_text.split()[-1].lstrip("@").strip()
        db.set_setting("forced_channel", ch)
        safe_reply(msg, f"✅ <b>تم تعيين قناة الاشتراك الإجباري:</b> @{esc(ch)}")
        return True

    if cmd_norm in ("قفل البوت", "صيانه", "صيانة"):
        db.set_setting("bot_locked", "1")
        safe_reply(msg, "🔴 <b>تم تفعيل وضع الصيانة! البوت يستجيب للمطورين فقط الحين.</b>")
        return True
    if cmd_norm == "فتح البوت":
        db.set_setting("bot_locked", "0")
        safe_reply(msg, "🟢 <b>تم فتح البوت للجميع!</b>")
        return True

    if cmd_norm in ("نسخه احتياطيه", "نسخة احتياطية"):
        assert bot is not None
        try:
            with open(DB_PATH, "rb") as f:
                bot.send_document(uid, f, caption=f"💾 نسخة احتياطية بتاريخ {today_str()}")
            if msg.chat.id != uid:
                safe_reply(msg, "💾 <b>أرسلت لك النسخة الاحتياطية على الخاص!</b>")
        except Exception as exc:
            safe_reply(msg, f"❌ <b>تعذر إرسال النسخة:</b> <code>{esc(exc)}</code>")
        return True

    if cmd_norm == "تصفير الفلوس":
        if uid != DEV_ID:
            return True
        with db.conn() as c:
            c.execute("UPDATE bank_accounts SET balance = 1000, loan_amount = 0")
        safe_reply(msg, "💸 <b>تم تصفير أرصدة جميع الحسابات البنكية إلى 1,000 ريال!</b>")
        return True

    if cmd_norm in ("اذاعه", "إذاعة"):
        db.set_state(msg.chat.id, uid, "await_broadcast", {}, ttl=180)
        safe_reply(msg, "📣 <b>أرسل الرسالة (نص أو صورة أو فيديو) اللي تبي تذيعها لكل القروبات والمستخدمين:</b>\n(أو اكتب <code>الغاء</code>)")
        return True

    return False


# ==============================================================================
# 15) معالجة الحالات متعددة الخطوات + الرسائل الواردة + الردود التلقائية
# ==============================================================================

def handle_user_state(msg: types.Message) -> bool:
    if not msg.from_user:
        return False
    chat_id = msg.chat.id
    uid = msg.from_user.id
    st = db.get_state(chat_id, uid)
    if not st:
        return False

    txt = (msg.text or "").strip()
    if norm_ar(txt) in ("الغاء", "إلغاء", "كنسل"):
        db.clear_state(chat_id, uid)
        safe_reply(msg, "✅ <b>تم الإلغاء.</b>")
        return True

    state_name = st["state"]
    data = st["data"]

    if state_name == "await_reply_trigger":
        if not txt:
            safe_reply(msg, "❗ <b>أرسل نص الكلمة اللي تبي البوت يرد عليها!</b>")
            return True
        db.set_state(chat_id, uid, "await_reply_content", {"scope": data["scope"], "trigger": txt}, ttl=120)
        safe_reply(msg, f"🎯 <b>حلو! الحين أرسل الرد (نص، صورة، ملصق، بصمة، متحركة، ملف) لكلمة</b> <code>{esc(txt)}</code>:")
        return True

    if state_name == "await_reply_content":
        scope = int(data["scope"])
        trig = data["trigger"]
        rtype = msg.content_type
        fid = ""
        rtxt = msg.text or msg.caption or ""
        if rtype == "photo" and msg.photo:
            fid = msg.photo[-1].file_id
        elif rtype == "sticker" and msg.sticker:
            fid = msg.sticker.file_id
        elif rtype == "voice" and msg.voice:
            fid = msg.voice.file_id
        elif rtype == "audio" and msg.audio:
            fid = msg.audio.file_id
        elif rtype == "animation" and msg.animation:
            fid = msg.animation.file_id
        elif rtype == "video" and msg.video:
            fid = msg.video.file_id
        elif rtype == "document" and msg.document:
            fid = msg.document.file_id
        else:
            rtype = "text"
        db.save_reply(scope, trig, rtype, rtxt, fid, uid)
        db.clear_state(chat_id, uid)
        safe_reply(msg, f"✅ <b>تم حفظ الرد على</b> <code>{esc(trig)}</code> <b>بنجاح!</b>")
        return True

    if state_name == "await_broadcast":
        db.clear_state(chat_id, uid)
        assert bot is not None
        with db.conn() as c:
            g_ids = [r[0] for r in c.execute("SELECT chat_id FROM groups WHERE activated = 1").fetchall()]
            u_ids = [r[0] for r in c.execute("SELECT user_id FROM users").fetchall()]
        targets = list(dict.fromkeys(g_ids + u_ids))
        ok_cnt = 0
        fail_cnt = 0
        for tid in targets:
            try:
                bot.copy_message(tid, chat_id, msg.message_id)
                ok_cnt += 1
            except Exception:
                fail_cnt += 1
            time.sleep(0.04)
        safe_reply(
            msg,
            f"📣 <b>تمت الإذاعة بنجاح!</b>\n"
            f"✅ وصلت لـ: <code>{ok_cnt}</code>\n"
            f"❌ تعذر الإرسال لـ: <code>{fail_cnt}</code>",
        )
        return True

    return False


def send_custom_reply(msg: types.Message, rep: dict[str, Any]) -> None:
    assert bot is not None
    rtype = rep.get("reply_type", "text")
    rtxt = rep.get("reply_text", "")
    fid = rep.get("file_id", "")
    cid = msg.chat.id
    rid = msg.message_id
    try:
        if rtype == "photo" and fid:
            bot.send_photo(cid, fid, caption=rtxt or None, reply_to_message_id=rid)
        elif rtype == "sticker" and fid:
            bot.send_sticker(cid, fid, reply_to_message_id=rid)
        elif rtype == "voice" and fid:
            bot.send_voice(cid, fid, caption=rtxt or None, reply_to_message_id=rid)
        elif rtype == "audio" and fid:
            bot.send_audio(cid, fid, caption=rtxt or None, reply_to_message_id=rid)
        elif rtype == "animation" and fid:
            bot.send_animation(cid, fid, caption=rtxt or None, reply_to_message_id=rid)
        elif rtype == "video" and fid:
            bot.send_video(cid, fid, caption=rtxt or None, reply_to_message_id=rid)
        elif rtype == "document" and fid:
            bot.send_document(cid, fid, caption=rtxt or None, reply_to_message_id=rid)
        else:
            safe_reply(msg, esc(rtxt), parse_mode="HTML")
    except Exception as exc:
        logger.debug("send_custom_reply error: %s", exc)


def process_text_commands(msg: types.Message) -> None:
    if not msg.from_user or msg.from_user.is_bot:
        return
    uid = msg.from_user.id
    chat_id = msg.chat.id
    db.upsert_user(msg.from_user)

    # وضع الصيانة
    if db.get_setting("bot_locked", "0") == "1" and get_user_rank(chat_id, uid) < RANK_DEV:
        return

    # خطوات إدخال تفاعلية
    if handle_user_state(msg):
        return

    raw_text = (msg.text or "").strip()
    if not raw_text:
        return
    clean_text = raw_text.lstrip("/!.").strip()
    if clean_text and "@" in clean_text.split()[0] and BOT_USERNAME:
        clean_text = re.sub(rf"@{re.escape(BOT_USERNAME)}\b", "", clean_text, flags=re.IGNORECASE).strip()
    cmd_norm = norm_ar(clean_text)

    # أوامر عامة تعمل حتى قبل التفعيل
    if cmd_norm == "start" or cmd_norm.startswith("start "):
        ok_sub, ch = check_forced_sub(uid)
        if not ok_sub:
            safe_reply(msg, f"📢 <b>يا هلا! اشترك بقناة السورس أولاً عشان تستخدم البوت:</b>", reply_markup=forced_sub_markup(ch))
            return
        send_start_card(chat_id, msg.from_user, msg.message_id)
        return

    if cmd_norm in ("السورس", "المطور", "سورس", "مطور"):
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(
            ikb(f"👨‍💻 حساب المطور @{DEV_USERNAME}", url=DEV_ACCOUNT_URL, style="primary"),
            ikb(f"📢 قناة السورس @{DEV_CHANNEL}", url=DEV_CHANNEL_URL, style="success"),
        )
        safe_reply(
            msg,
            fmt_card(
                f"سـورس {esc(DEFAULT_BOT_NAME)} الخليجـي المطـوّر",
                [("المطـوّر", f"@{DEV_USERNAME} (<code>{DEV_ID}</code>)"), ("القنـاة", f"@{DEV_CHANNEL}")],
                bullets=[
                    "النـواة ↶ Bot API 9.4 / 9.5 + SQLite",
                    "النظـام ↶ حمايـة شاملة + بنـك + زواج + ألعـاب وميمـز",
                ],
            ),
            reply_markup=mk,
        )
        return

    if cmd_norm == "تفعيل":
        cmd_activate_group(msg)
        return
    if cmd_norm == "تعطيل":
        cmd_deactivate_group(msg)
        return

    # في القروبات: لازم يكون البوت مفعّل لبقية الأوامر
    if is_group(msg):
        grp = db.ensure_group(chat_id, msg.chat.title or "")
        if not grp.get("activated"):
            return
        if grp["locks"].get("commands") and get_user_rank(chat_id, uid) < RANK_VIP:
            return

    # لوحة المطور
    if handle_dev_commands(msg, cmd_norm, raw_text):
        return

    # لوحة الإعدادات التفاعلية
    if is_group(msg) and cmd_norm in ("الاعدادات", "اعدادات", "القفل", "الاقفال", "لوحه الحمايه", "لوحة الحماية"):
        if get_user_rank(chat_id, uid) < RANK_ADMIN:
            safe_reply(msg, "❌ <b>لوحة الإعدادات للمشرفين والمدراء فقط!</b>")
            return
        text, mk = build_settings_panel(chat_id, "main")
        safe_reply(msg, text, reply_markup=mk)
        return

    # قائمة الأوامر التفاعلية + م1..م7
    tab_shortcuts = {
        "الاوامر": "main", "اوامر": "main", "help": "main", "المساعده": "main", "المساعدة": "main",
        "م1": "prot", "م2": "mod", "م3": "bank", "م4": "social",
        "م5": "games", "م6": "memes", "م7": "dev",
    }
    if cmd_norm in tab_shortcuts:
        ok_sub, ch = check_forced_sub(uid)
        if not ok_sub:
            safe_reply(msg, "📢 <b>اشترك بقناة السورس أولاً:</b>", reply_markup=forced_sub_markup(ch))
            return
        tab = tab_shortcuts[cmd_norm]
        safe_reply(msg, HELP_SECTIONS[tab], reply_markup=build_help_markup(uid, tab))
        return

    # توجيه الأوامر إلى الأنظمة المتخصصة
    if handle_lock_unlock(msg, cmd_norm):
        return
    if handle_rank_commands(msg, cmd_norm):
        return
    if handle_moderation_commands(msg, cmd_norm, raw_text):
        return
    if handle_bank_commands(msg, cmd_norm):
        return
    if handle_marriage_commands(msg, cmd_norm):
        return
    if handle_profile_whisper_replies(msg, cmd_norm, raw_text):
        return
    if handle_games_and_fun(msg, cmd_norm):
        return

    # الردود المخصصة والردود الخليجية التلقائية
    if is_group(msg) and db.get_lock(chat_id, "replies"):
        return
    rep = db.get_reply(chat_id if is_group(msg) else 0, raw_text)
    if rep:
        send_custom_reply(msg, rep)
        return
    auto_list = GULF_AUTO_REPLIES.get(cmd_norm)
    if auto_list:
        safe_reply(msg, random.choice(auto_list))


# ==============================================================================
# 16) معالجة الأزرار التفاعلية (Callback Queries) والإنلاين والأعضاء الجدد
# ==============================================================================

def handle_callback(cb: types.CallbackQuery) -> None:
    assert bot is not None
    data = cb.data or ""
    uid = cb.from_user.id
    msg = cb.message
    chat_id = msg.chat.id if msg else 0
    db.upsert_user(cb.from_user)

    if data == "check_fsub":
        ok, _ = check_forced_sub(uid)
        if ok:
            safe_answer(cb.id, "✅ كفو! تم التحقق من اشتراكك، استخدم البوت الحين.", show_alert=True)
            if msg:
                safe_delete(chat_id, msg.message_id)
        else:
            safe_answer(cb.id, "❌ لسه ما اشتركت في القناة! اشترك واضغط تحقق.", show_alert=True)
        return

    if data.startswith("copyfb:"):
        safe_answer(cb.id, f"📋 انسخ النص: {data.split(':', 1)[1]}", show_alert=True)
        return

    # التحقق (Captcha)
    if data.startswith("cap:"):
        target_uid = int(data.split(":")[1])
        if uid != target_uid:
            safe_answer(cb.id, "😒 هذا الزر مو لك، خل العضو الجديد يضغطه بنفسه!", show_alert=True)
            return
        with db.conn() as c:
            c.execute("DELETE FROM pending_captchas WHERE chat_id = ? AND user_id = ?", (chat_id, uid))
        lift_chat_mute(chat_id, uid)
        safe_answer(cb.id, "✅ حياك الله! تم التحقق بنجاح وتقدر تشارك الحين.")
        if msg:
            safe_edit(chat_id, msg.message_id, f"✅ <b>تم التحقق من {mention_html(uid, cb.from_user.first_name)} بنجاح! منور القروب 🌹</b>")
        return

    # لوحة الإعدادات
    if data.startswith("panel:"):
        if get_user_rank(chat_id, uid) < RANK_ADMIN:
            safe_answer(cb.id, "❌ المعذرة! التحكم باللوحة للمشرفين والمدراء فقط.", show_alert=True)
            return
        parts = data.split(":")
        action = parts[1]
        if action == "close":
            safe_delete(chat_id, msg.message_id)
            safe_answer(cb.id, "تم إغلاق اللوحة.")
            return
        if action == "main":
            txt, mk = build_settings_panel(chat_id, "main")
            safe_edit(chat_id, msg.message_id, txt, mk)
        elif action == "locks":
            lp = int(parts[2])
            txt, mk = build_settings_panel(chat_id, "locks", lp)
            safe_edit(chat_id, msg.message_id, txt, mk)
        elif action == "tgl":
            lkey, lp = parts[2], int(parts[3])
            cur = db.get_lock(chat_id, lkey)
            db.set_lock(chat_id, lkey, not cur)
            txt, mk = build_settings_panel(chat_id, "locks", lp)
            safe_edit(chat_id, msg.message_id, txt, mk)
            safe_answer(cb.id, f"{'🔒 تم قفل' if not cur else '🔓 تم فتح'} {LOCK_KEYS.get(lkey, lkey)}")
            return
        elif action in ("lockall", "unlockall"):
            lp = int(parts[2])
            st = action == "lockall"
            grp = db.ensure_group(chat_id)
            locks = {k: st for k in grp["locks"].keys()}
            if not st:
                locks["chat"] = False
            db.update_group(chat_id, locks=locks)
            txt, mk = build_settings_panel(chat_id, "locks", lp)
            safe_edit(chat_id, msg.message_id, txt, mk)
        elif action == "actions":
            txt, mk = build_settings_panel(chat_id, "actions")
            safe_edit(chat_id, msg.message_id, txt, mk)
        elif action == "act":
            mode_k = parts[2]
            db.update_group(chat_id, lock_action=mode_k)
            txt, mk = build_settings_panel(chat_id, "actions")
            safe_edit(chat_id, msg.message_id, txt, mk)
        elif action == "opt":
            opt = parts[2]
            grp = db.ensure_group(chat_id)
            col_map = {
                "welcome": "welcome_enabled",
                "captcha": "captcha_enabled",
                "antinuke": "antinuke_enabled",
                "idphoto": "id_photo_enabled",
            }
            col = col_map.get(opt)
            if col:
                db.update_group(chat_id, **{col: 0 if grp.get(col) else 1})
            txt, mk = build_settings_panel(chat_id, "actions")
            safe_edit(chat_id, msg.message_id, txt, mk)
        safe_answer(cb.id)
        return

    # قائمة الأوامر
    if data.startswith("help:"):
        parts = data.split(":")
        tab = parts[1]
        owner_uid = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        if owner_uid and uid != owner_uid and get_user_rank(chat_id, uid) < RANK_ADMIN:
            safe_answer(cb.id, "😜 يا ملقوف افتح قائمة الأوامر حقتك واكتب (الاوامر)!", show_alert=True)
            return
        if tab == "close":
            safe_delete(chat_id, msg.message_id)
            safe_answer(cb.id)
            return
        txt = HELP_SECTIONS.get(tab, HELP_SECTIONS["main"])
        safe_edit(chat_id, msg.message_id, txt, build_help_markup(owner_uid or uid, tab))
        safe_answer(cb.id)
        return

    # أزرار الإشراف السريعة في بطاقة الكشف والكتم
    if data.startswith("mod:"):
        if get_user_rank(chat_id, uid) < RANK_ADMIN:
            safe_answer(cb.id, "❌ هالأزرار للمشرفين بس!", show_alert=True)
            return
        _, act, tid_s = data.split(":")
        tid = int(tid_s)
        ok, err = can_act_on(uid, tid, chat_id)
        if act in ("mute", "warn") and not ok:
            safe_answer(cb.id, err, show_alert=True)
            return
        if act == "mute":
            apply_chat_mute(chat_id, tid, now_ts() + 600)
            safe_answer(cb.id, "🔇 تم كتمه 10 دقائق!", show_alert=True)
        elif act == "unmute":
            lift_chat_mute(chat_id, tid)
            safe_answer(cb.id, "🔊 تم فك الكتم!", show_alert=True)
        elif act == "warn":
            w = db.add_warn(chat_id, tid)
            safe_answer(cb.id, f"⚠️ تم توجيه تحذير (التحذيرات: {w})", show_alert=True)
        elif act == "unwarn":
            gu = db.get_group_user(chat_id, tid)
            db.set_warns(chat_id, tid, max(0, int(gu["warns"]) - 1))
            safe_answer(cb.id, "✅ تم إنقاص تحذير!", show_alert=True)
        elif act == "vip":
            db.set_rank(chat_id, tid, RANK_VIP, uid)
            safe_answer(cb.id, "⭐ تم رفعه مميز في القروب!", show_alert=True)
        return

    # أزرار البنك والمتجر
    if data.startswith("bank:create:"):
        _, _, owner_s, bkey = data.split(":")
        if uid != int(owner_s):
            safe_answer(cb.id, "😅 اضغط الأمر لنفسك عشان تفتح حساب!", show_alert=True)
            return
        bname = BANK_CHOICES.get(bkey, "بنك الراجحي 🏦")
        existing = get_bank_account(uid)
        if existing:
            with db.conn() as c:
                c.execute("UPDATE bank_accounts SET bank_name = ? WHERE user_id = ?", (bname, uid))
            acc = get_bank_account(uid)  # type: ignore[assignment]
            title_b = "تـم تغييـر مصرفـك بنجـاح ✅"
        else:
            acc = create_bank_account(uid, bname)
            title_b = "مبـروك! تـم فتـح حسابـك البنكـي ✅"
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("📋 نسخ رقم الحساب", copy_text=acc["account_no"], style="primary"))
        safe_edit(
            chat_id,
            msg.message_id,
            fmt_card(
                title_b,
                [("العميـل", mention_html(uid, cb.from_user.first_name))],
                bullets=[
                    f"المصـرف ↶ {esc(acc['bank_name'])}",
                    f"رقـم الحسـاب ↶ <code>{esc(acc['account_no'])}</code>",
                    f"الرصيـد ↶ <code>{format_num(acc['balance'])}</code> ريال",
                    "جـرّب الحـين ↶ <code>راتب</code>، <code>عمل</code>، <code>تعدين</code>",
                ],
                footer=False,
            ),
            mk,
        )
        safe_answer(cb.id, "✅ تم تجهيز حسابك البنكي!")
        return

    if data.startswith("shop:"):
        parts = data.split(":")
        act = parts[1]
        owner_uid = int(parts[2])
        if uid != owner_uid:
            safe_answer(cb.id, "🛒 افتح المتجر لنفسك بأمر (المتجر)!", show_alert=True)
            return
        if act == "open":
            lines = [f"🛒 <b>متجر {esc(DEFAULT_BOT_NAME)} الفاخر:</b>\n"]
            mk = types.InlineKeyboardMarkup(row_width=1)
            for key, item in SHOP_ITEMS.items():
                lines.append(f"• <b>{item['name']}</b> — <code>{format_num(item['price'])}</code> ريال")
                mk.add(ikb(f"🛍️ شراء {item['name']} ({format_num(item['price'])})", callback_data=f"shop:buy:{uid}:{key}", style="primary"))
            safe_edit(chat_id, msg.message_id, "\n".join(lines), mk)
            safe_answer(cb.id)
            return
        if act == "buy":
            ikey = parts[3]
            item = SHOP_ITEMS.get(ikey)
            acc = get_bank_account(uid)
            if not item or not acc:
                safe_answer(cb.id, "❌ تأكد من حسابك البنكي!", show_alert=True)
                return
            if int(acc["balance"]) < item["price"]:
                safe_answer(cb.id, f"😅 رصيدك ({format_num(acc['balance'])}) ما يكفي!", show_alert=True)
                return
            add_balance(uid, -item["price"])
            with db.conn() as c:
                if ikey == "shield":
                    c.execute("UPDATE bank_accounts SET shield_until = ? WHERE user_id = ?", (now_ts() + 86400, uid))
                c.execute(
                    "INSERT INTO user_items (user_id, item_key, qty) VALUES (?, ?, 1) "
                    "ON CONFLICT(user_id, item_key) DO UPDATE SET qty = qty + 1",
                    (uid, ikey),
                )
            safe_answer(cb.id, f"🎉 مبروك! اشتريت {item['name']}!", show_alert=True)
            return

    # أزرار الزواج
    if data.startswith("mar:"):
        parts = data.split(":")
        act = parts[1]
        if act == "acc":
            u1, u2, dowry = int(parts[2]), int(parts[3]), int(parts[4])
            if uid != u2:
                safe_answer(cb.id, "😒 الزر هذا للعريس/العروس المطلوبة مو لك!", show_alert=True)
                return
            if get_user_marriage(chat_id, u1) or get_user_marriage(chat_id, u2):
                safe_edit(chat_id, msg.message_id, "⚠️ <b>أحد الطرفين تزوج بالفعل!</b>")
                safe_answer(cb.id)
                return
            if dowry > 0:
                acc1 = get_bank_account(u1)
                if not acc1 or int(acc1["balance"]) < dowry:
                    safe_edit(chat_id, msg.message_id, "💸 <b>رصيد العريس ما عاد يكفي للمهر!</b>")
                    safe_answer(cb.id)
                    return
                add_balance(u1, -dowry)
                if get_bank_account(u2):
                    add_balance(u2, dowry)
            with db.conn() as c:
                c.execute(
                    "INSERT INTO marriages (chat_id, user1_id, user2_id, dowry, love_score, married_at) VALUES (?, ?, ?, ?, 100, ?)",
                    (chat_id, u1, u2, dowry, now_ts()),
                )
            u1_d = db.get_user(u1) or {}
            safe_react(chat_id, msg.message_id, "🎉")
            safe_edit(
                chat_id,
                msg.message_id,
                f"🥳💐 <b>ألف ألف مبروك الزواج يا عرسان!</b>\n"
                f"💍 {mention_html(u1, u1_d.get('first_name', str(u1)))} ❤️ {mention_html(u2, cb.from_user.first_name)}\n"
                f"💰 المهر: <code>{format_num(dowry)}</code> ريال — بارك الله لكما وجمع بينكما في خير!",
            )
            safe_answer(cb.id, "💍 ألف مبروك!")
            return
        if act == "rej":
            u1, u2 = int(parts[2]), int(parts[3])
            if uid != u2:
                safe_answer(cb.id, "😒 خلك بعيد عن أمور الخطوبة!", show_alert=True)
                return
            safe_edit(chat_id, msg.message_id, f"💔 <b>الخير بالجايات! اعتذر {mention_html(u2, cb.from_user.first_name)} عن الزواج.</b>")
            safe_answer(cb.id)
            return
        if act == "div":
            mid, owner_u = int(parts[2]), int(parts[3])
            if uid != owner_u:
                safe_answer(cb.id, "❌ مو لك!", show_alert=True)
                return
            with db.conn() as c:
                c.execute("DELETE FROM marriages WHERE id = ?", (mid,))
            safe_edit(chat_id, msg.message_id, f"💔 <b>تم الطلاق بناءً على طلب {mention_html(uid, cb.from_user.first_name)}.</b> الله يعوض كل واحد بالخير.")
            safe_answer(cb.id)
            return
        if act == "cancel":
            if uid != int(parts[2]):
                safe_answer(cb.id, "❌ مو لك!", show_alert=True)
                return
            safe_edit(chat_id, msg.message_id, "❤️ <b>الحمد لله تعوذت من الشيطان وتراجعت عن الطلاق!</b>")
            safe_answer(cb.id)
            return

    # الهمسة السرية (سواء في القروب أو الإنلاين)
    if data.startswith("wsp:"):
        token = data.split(":", 1)[1]
        with db.conn() as c:
            w = c.execute("SELECT * FROM whispers WHERE token = ?", (token,)).fetchone()
        if not w:
            safe_answer(cb.id, "⌛ انتهت صلاحية الهمسة أو انمسحت!", show_alert=True)
            return
        uname = (cb.from_user.username or "").lower()
        allowed = (
            uid == int(w["sender_id"])
            or (w["target_id"] and uid == int(w["target_id"]))
            or (w["target_username"] and uname == w["target_username"])
        )
        if not allowed:
            safe_answer(cb.id, "😒 عيب عليك يا ملقوف! الهمسة السرية مو لك!", show_alert=True)
            return
        with db.conn() as c:
            c.execute("UPDATE whispers SET opened_count = opened_count + 1 WHERE token = ?", (token,))
        safe_answer(cb.id, f"🤫 همسة من {w['sender_name']}:\n\n{w['text']}", show_alert=True)
        return

    # البايو العشوائي
    if data.startswith("bio:rand:"):
        with db.conn() as c:
            row = c.execute("SELECT * FROM bios ORDER BY RANDOM() LIMIT 1").fetchone()
        if row:
            mk = types.InlineKeyboardMarkup(row_width=2)
            mk.add(
                ikb("📋 نسخ البايو", copy_text=row["text"], style="primary"),
                ikb("🔄 بايو ثاني", callback_data=f"bio:rand:{uid}", style="success"),
            )
            if msg and msg.photo:
                safe_send(chat_id, f"✨ <b>بايو جاهز يناسبك:</b>\n<blockquote>{esc(row['text'])}</blockquote>", reply_markup=mk)
            elif msg:
                safe_edit(chat_id, msg.message_id, f"✨ <b>بايو جاهز يناسبك:</b>\n<blockquote>{esc(row['text'])}</blockquote>", mk)
        safe_answer(cb.id)
        return

    # ألعاب XO
    if data.startswith("xo:"):
        parts = data.split(":")
        act, gid = parts[1], parts[2]
        with MEM_LOCK:
            g = XO_GAMES.get(gid)
            if not g:
                safe_answer(cb.id, "⌛ انتهت صلاحية اللعبة!", show_alert=True)
                return
            if act == "re":
                if uid not in (g["x_id"], g["o_id"]):
                    safe_answer(cb.id, "❌ خاص باللاعبين!", show_alert=True)
                    return
                g["board"] = [""] * 9
                g["turn"] = "X"
                g["finished"] = False
                mk = render_xo_markup(gid, g)
                safe_edit(
                    chat_id, msg.message_id,
                    f"🎮 <b>جولة XO جديدة!</b>\n❌ {esc(g['x_name'])} 🆚 ⭕ {esc(g['o_name'])}\n👈 الدور لـ <b>❌ {esc(g['x_name'])}</b>",
                    mk,
                )
                safe_answer(cb.id)
                return

            idx = int(parts[3])
            if g["finished"]:
                safe_answer(cb.id, "انتهت اللعبة! اضغط إعادة اللعب.", show_alert=False)
                return
            expected_uid = g["x_id"] if g["turn"] == "X" else g["o_id"]
            if uid != expected_uid:
                safe_answer(cb.id, "⏳ مو دورك الحين يا بطل!", show_alert=True)
                return
            if g["board"][idx] != "":
                safe_answer(cb.id, "❌ الخانة محجوزة!", show_alert=False)
                return
            g["board"][idx] = g["turn"]
            win = check_xo_winner(g["board"])
            if not win and g["o_id"] == BOT_ID:
                b_idx = bot_xo_best_move(g["board"])
                if b_idx >= 0:
                    g["board"][b_idx] = "O"
                    win = check_xo_winner(g["board"])
                g["turn"] = "X"
            elif not win:
                g["turn"] = "O" if g["turn"] == "X" else "X"

            if win:
                g["finished"] = True
                if win == "DRAW":
                    header = "🤝 <b>تعادل عادل بينكم!</b>"
                else:
                    w_uid = g["x_id"] if win == "X" else g["o_id"]
                    w_name = g["x_name"] if win == "X" else g["o_name"]
                    if w_uid != BOT_ID and get_bank_account(w_uid):
                        add_balance(w_uid, 250)
                        bonus = " (+250 ريال 🏦)"
                    else:
                        bonus = ""
                    header = f"🏆 <b>مبروك الفوز لـ {esc(w_name)} ({'❌' if win == 'X' else '⭕'})!{bonus}</b>"
            else:
                turn_name = g["x_name"] if g["turn"] == "X" else g["o_name"]
                header = f"👈 الدور الحين لـ <b>{'❌' if g['turn'] == 'X' else '⭕'} {esc(turn_name)}</b>"

            mk = render_xo_markup(gid, g)
            safe_edit(chat_id, msg.message_id, f"🎮 <b>لعبة XO:</b>\n❌ {esc(g['x_name'])} 🆚 ⭕ {esc(g['o_name'])}\n{header}", mk)
            safe_answer(cb.id)
        return

    # حجر ورقة مقص
    if data.startswith("rps:"):
        _, gid, move = data.split(":")
        with MEM_LOCK:
            g = RPS_GAMES.get(gid)
            if not g:
                safe_answer(cb.id, "⌛ انتهت اللعبة!", show_alert=True)
                return
            if uid not in (g["p1"], g["p2"]):
                safe_answer(cb.id, "❌ هالتحدي بين شخصين غيرك!", show_alert=True)
                return
            g["choices"][uid] = move
            if g["p2"] == BOT_ID:
                g["choices"][BOT_ID] = random.choice(["rock", "paper", "scissors"])
            if len(g["choices"]) < 2:
                safe_answer(cb.id, "✅ تم تسجيل اختيارك! بانتظار خصمك.", show_alert=False)
                return
            m1 = g["choices"][g["p1"]]
            m2 = g["choices"][g["p2"]]
            RPS_GAMES.pop(gid, None)
        names = {"rock": "🪨 حجر", "paper": "📄 ورقة", "scissors": "✂️ مقص"}
        beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
        if m1 == m2:
            res = "🤝 <b>تعادل!</b>"
        elif beats[m1] == m2:
            res = f"🏆 <b>الفائز: {esc(g['p1_name'])}!</b>"
            if get_bank_account(g["p1"]):
                add_balance(g["p1"], 200)
                res += " (+200 ريال 💰)"
        else:
            res = f"🏆 <b>الفائز: {esc(g['p2_name'])}!</b>"
            if g["p2"] != BOT_ID and get_bank_account(g["p2"]):
                add_balance(g["p2"], 200)
                res += " (+200 ريال 💰)"
        safe_edit(
            chat_id, msg.message_id,
            f"✊✋✌️ <b>نتيجة حجر ورقة مقص:</b>\n"
            f"• {esc(g['p1_name'])}: {names[m1]}\n"
            f"• {esc(g['p2_name'])}: {names[m2]}\n\n{res}",
        )
        safe_answer(cb.id)
        return

    # لعبة الروليت
    if data.startswith("rl:"):
        _, act, gid = data.split(":")
        with MEM_LOCK:
            g = ROULETTE_GAMES.get(gid)
            if not g:
                safe_answer(cb.id, "⌛ انتهت لعبة الروليت!", show_alert=True)
                return
            if act == "join":
                if g["started"]:
                    safe_answer(cb.id, "🚫 اللعبة بدأت بالفعل!", show_alert=True)
                    return
                g["players"][uid] = cb.from_user.first_name
                plist = "، ".join(esc(n) for n in g["players"].values())
                mk = types.InlineKeyboardMarkup(row_width=2)
                mk.add(
                    ikb("🎯 انضم للروليت", callback_data=f"rl:join:{gid}", style="primary"),
                    ikb("🔥 لف الروليت (ابدأ)", callback_data=f"rl:spin:{gid}", style="danger"),
                )
                safe_edit(
                    chat_id, msg.message_id,
                    f"🔫 <b>لعبة الروليت الملكية مفتوحة!</b>\n"
                    f"👥 المشاركون ({len(g['players'])}): {plist}\n\n"
                    f"اضغط <b>انضم</b> واللي يصمد للآخر يربح <code>1,000</code> ريال! 💰",
                    mk,
                )
                safe_answer(cb.id, "✅ سجّلناك بالروليت!")
                return
            if act == "spin":
                if uid != g["host"] and get_user_rank(chat_id, uid) < RANK_ADMIN:
                    safe_answer(cb.id, "❌ المضيف بس يقدر يلف الروليت!", show_alert=True)
                    return
                if len(g["players"]) < 2:
                    safe_answer(cb.id, "👥 لازم ينضم لاعبين على الأقل!", show_alert=True)
                    return
                g["started"] = True
                ROULETTE_GAMES.pop(gid, None)
                items = list(g["players"].items())
                random.shuffle(items)
                rounds = ["🔫 <b>تدوير أسطوانة الروليت...</b>\n"]
                while len(items) > 1:
                    victim_id, victim_name = items.pop()
                    rounds.append(f"💥 طلع من اللعبة: {mention_html(victim_id, victim_name)}")
                win_id, win_name = items[0]
                if get_bank_account(win_id):
                    add_balance(win_id, 1000)
                    prize_txt = " وربح <code>+1,000</code> ريال 💰"
                else:
                    prize_txt = ""
                rounds.append(f"\n👑 <b>الناجي الوحيد والبطل: {mention_html(win_id, win_name)}{prize_txt}!</b>")
                safe_edit(chat_id, msg.message_id, "\n".join(rounds))
                safe_answer(cb.id, "🎉 انتهت الروليت!")
        return

    # أزرار لو خيروك (تصويت حي)
    if data.startswith("wyr:"):
        _, wid, choice = data.split(":")
        with MEM_LOCK:
            g = WOULD_YOU_RATHER.get(wid)
            if not g:
                safe_answer(cb.id, "⌛ انتهت صلاحية التصويت!", show_alert=True)
                return
            g["v1"].discard(uid)
            g["v2"].discard(uid)
            if choice == "1":
                g["v1"].add(uid)
            else:
                g["v2"].add(uid)
            c1, c2 = len(g["v1"]), len(g["v2"])
            mk = types.InlineKeyboardMarkup(row_width=1)
            mk.add(
                ikb(f"1️⃣ {g['opt1']} ({c1})", callback_data=f"wyr:{wid}:1", style="primary"),
                ikb(f"2️⃣ {g['opt2']} ({c2})", callback_data=f"wyr:{wid}:2", style="success"),
            )
        safe_edit(chat_id, msg.message_id, fmt_card("لـو خيـروك 🤔", [("إجمالـي الأصـوات", f"<code>{c1 + c2}</code>")], "اختـر الخيـار اللـي تفضلـه بالأزرار 👇", footer=False), mk)
        safe_answer(cb.id, "✅ تم تسجيل تصويتك!")
        return

    # أزرار كت تويت / صراحة / جرأة / تسبيح
    if data == "fun:kat":
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb("🔄 سؤال كت تويت ثاني", callback_data="fun:kat", style="primary"))
        safe_edit(chat_id, msg.message_id, fmt_card("سـؤال كـت تويـت 🐦", body=f"<blockquote>{esc(random.choice(KAT_TWEET_QUESTIONS))}</blockquote>", footer=False), mk)
        safe_answer(cb.id)
        return
    if data in ("fun:truth", "fun:dare"):
        q = random.choice(TRUTH_QUESTIONS if data == "fun:truth" else DARE_CHALLENGES)
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.add(ikb("💬 صراحة", callback_data="fun:truth", style="primary"), ikb("🔥 جرأة", callback_data="fun:dare", style="danger"))
        safe_edit(chat_id, msg.message_id, fmt_card("صراحـة أو جـرأة 🎭", body=f"<b>{esc(q)}</b>", footer=False), mk)
        safe_answer(cb.id)
        return
    if data.startswith("tsb:"):
        tid = data.split(":", 1)[1]
        with MEM_LOCK:
            TASBIH_COUNTS[tid] = TASBIH_COUNTS.get(tid, 0) + 1
            cnt = TASBIH_COUNTS[tid]
        mk = types.InlineKeyboardMarkup()
        mk.add(ikb(f"📿 سبحان الله وبحمده ({cnt})", callback_data=f"tsb:{tid}", style="success"))
        safe_edit(chat_id, msg.message_id, fmt_card("مسبحـة القـروب الإلكترونيـة 🕌", body="تقبّـل الله منكـم صالـح الأعمـال:", footer=False), mk)
        safe_answer(cb.id, f"سبحان الله وبحمده ({cnt})")
        return

    # أزرار لوحة المطور
    if data.startswith("dev:"):
        if get_user_rank(chat_id, uid) < RANK_DEV:
            safe_answer(cb.id, "❌ خاص بالمطورين فقط!", show_alert=True)
            return
        act = data.split(":", 1)[1]
        if act == "fsub":
            cur = db.get_setting("forced_sub", "0") == "1"
            db.set_setting("forced_sub", "0" if cur else "1")
        elif act == "lockbot":
            cur = db.get_setting("bot_locked", "0") == "1"
            db.set_setting("bot_locked", "0" if cur else "1")
        elif act == "broadcast":
            db.set_state(chat_id, uid, "await_broadcast", {}, ttl=180)
            safe_send(chat_id, "📣 <b>أرسل رسالة الإذاعة الحين (أو اكتب <code>الغاء</code>):</b>")
            safe_answer(cb.id)
            return
        elif act == "backup":
            try:
                with open(DB_PATH, "rb") as f:
                    bot.send_document(uid, f, caption=f"💾 نسخة احتياطية {today_str()}")
                safe_answer(cb.id, "✅ تم إرسال النسخة للخاص!", show_alert=True)
            except Exception as exc:
                safe_answer(cb.id, f"❌ خطأ: {exc}", show_alert=True)
            return
        txt, mk = build_dev_panel_text_and_markup()
        safe_edit(chat_id, msg.message_id, txt, mk)
        safe_answer(cb.id)


def handle_inline_whisper(query: types.InlineQuery) -> None:
    """همسة إنلاين: @BotUsername @target كلام الهمسة."""
    assert bot is not None
    q = (query.query or "").strip()
    parts = q.split(" ", 1)
    if len(parts) < 2 or not parts[0].startswith("@"):
        r = types.InlineQueryResultArticle(
            id="wsp_help",
            title="🤫 أرسل همسة سرية لأي شخص",
            description="اكتب: @اسم_المستقبل كلامك السري",
            input_message_content=types.InputTextMessageContent(
                f"🤫 لإرسال همسة سرية اكتب:\n<code>@{BOT_USERNAME} @username كلامك</code>",
                parse_mode="HTML",
            ),
        )
        bot.answer_inline_query(query.id, [r], cache_time=5)
        return

    target_uname = parts[0].lstrip("@").lower()
    wtext = parts[1].strip()[:190]
    token = uuid.uuid4().hex[:10]
    u_row = db.find_user_by_username(target_uname)
    target_id = int(u_row["user_id"]) if u_row else 0
    with db.conn() as c:
        c.execute(
            "INSERT INTO whispers (token, chat_id, sender_id, sender_name, target_id, target_username, text, created_at) "
            "VALUES (?, 0, ?, ?, ?, ?, ?, ?)",
            (token, query.from_user.id, query.from_user.first_name, target_id, target_uname, wtext, now_ts()),
        )
    mk = types.InlineKeyboardMarkup()
    mk.add(ikb("👁️ افتح الهمسة السرية", callback_data=f"wsp:{token}", style="primary"))
    r = types.InlineQueryResultArticle(
        id=token,
        title=f"🤫 إرسال همسة سرية إلى @{target_uname}",
        description="اضغط هنا لإرسال الهمسة في المحادثة",
        input_message_content=types.InputTextMessageContent(
            f"🤫 <b>همسة سرية!</b>\n"
            f"📩 <b>من:</b> {mention_html(query.from_user.id, query.from_user.first_name)}\n"
            f"🎯 <b>إلى:</b> @{esc(target_uname)}\n"
            f"🔒 <i>ما تنفتح إلا لصاحبها!</i>",
            parse_mode="HTML",
        ),
        reply_markup=mk,
    )
    bot.answer_inline_query(query.id, [r], cache_time=0)


def handle_new_members(msg: types.Message) -> None:
    if not is_group(msg) or not msg.new_chat_members:
        return
    assert bot is not None
    chat_id = msg.chat.id
    grp = db.ensure_group(chat_id, msg.chat.title or "")
    if grp["locks"].get("service"):
        safe_delete(chat_id, msg.message_id)
    if not grp.get("activated"):
        return

    adder_id = msg.from_user.id if msg.from_user else 0
    adder_rank = get_user_rank(chat_id, adder_id) if adder_id else 0

    for member in msg.new_chat_members:
        if member.id == BOT_ID:
            continue
        db.upsert_user(member)

        # حماية من البوتات المضافة
        if member.is_bot and grp["locks"].get("bots") and adder_rank < RANK_GROUP_OWNER:
            try:
                bot.ban_chat_member(chat_id, member.id)
                bot.unban_chat_member(chat_id, member.id)
                safe_send(chat_id, f"🤖 <b>تم طرد البوت</b> {esc(member.first_name)} <b>لأن إضافة البوتات مقفلة!</b>")
            except Exception:
                pass
            continue

        # الحظر العام أو قفل الدخول (مكافحة التفليش)
        if db.is_globally_punished(member.id, "gban") or (grp["locks"].get("joins") and adder_rank < RANK_ADMIN):
            try:
                bot.ban_chat_member(chat_id, member.id)
                if not db.is_globally_punished(member.id, "gban"):
                    bot.unban_chat_member(chat_id, member.id)
            except Exception:
                pass
            continue

        # التحقق (الكابتشا)
        if grp.get("captcha_enabled"):
            try:
                bot.restrict_chat_member(chat_id, member.id, permissions=types.ChatPermissions(can_send_messages=False))
                mk = types.InlineKeyboardMarkup()
                mk.add(ikb("✅ أنا إنسان مو روبوت", callback_data=f"cap:{member.id}", style="success"))
                sent = safe_send(
                    chat_id,
                    f"🤖 <b>يا هلا {mention_html(member.id, member.first_name)}!</b>\n"
                    f"اضغط الزر تحت عشان تقدر تسولف وتثبت إنك مو روبوت:",
                    reply_markup=mk,
                )
                with db.conn() as c:
                    c.execute(
                        "INSERT OR REPLACE INTO pending_captchas (chat_id, user_id, msg_id, expires_at) VALUES (?, ?, ?, ?)",
                        (chat_id, member.id, sent.message_id if sent else 0, now_ts() + 300),
                    )
            except Exception:
                pass
            continue

        # رسالة الترحيب الخليجية
        if grp.get("welcome_enabled", 1):
            custom_w = grp.get("welcome_text")
            if custom_w:
                uname = f"@{member.username}" if member.username else "بدون معرف"
                w_txt = (
                    custom_w
                    .replace("{الاسم}", esc(member.first_name))
                    .replace("{اليوزر}", esc(uname))
                    .replace("{الايدي}", str(member.id))
                    .replace("{القروب}", esc(msg.chat.title or ""))
                )
            else:
                w_txt = (
                    f"🌹 <b>يا هلا ومرحبا ومسهلا بـ {mention_html(member.id, member.first_name)}!</b>\n"
                    f"نورت قروب <b>{esc(msg.chat.title or '')}</b>، قهوتك جاهزة وخذ راحتك بين ربعك ☕✨"
                )
            safe_send(chat_id, w_txt)


def handle_chat_member_update(upd: types.ChatMemberUpdated) -> None:
    """حماية التصفية (Anti-Nuke): كشف المشرف المخرب الذي يحظر/يطرد أعضاء بشكل متكرر سريع."""
    assert bot is not None
    chat_id = upd.chat.id
    if chat_id > 0:
        return
    ADMIN_CACHE.pop(chat_id, None)
    grp = db.ensure_group(chat_id, upd.chat.title or "")
    if not grp.get("activated") or not grp.get("antinuke_enabled", 1):
        return

    actor = upd.from_user
    if not actor or actor.id in (BOT_ID, DEV_ID):
        return
    old_st = upd.old_chat_member.status
    new_st = upd.new_chat_member.status
    if old_st not in ("kicked", "left") and new_st == "kicked":
        if get_user_rank(chat_id, actor.id) >= RANK_GROUP_OWNER:
            return
        now = time.time()
        with MEM_LOCK:
            dq = ANTI_NUKE_TRACKER[(chat_id, actor.id)]
            dq.append(now)
            while dq and now - dq[0] > 30.0:
                dq.popleft()
            if len(dq) >= 4:
                dq.clear()
                try:
                    bot.promote_chat_member(
                        chat_id, actor.id,
                        can_change_info=False, can_delete_messages=False,
                        can_invite_users=False, can_restrict_members=False,
                        can_pin_messages=False, can_promote_members=False,
                    )
                    db.set_rank(chat_id, actor.id, RANK_MEMBER, BOT_ID)
                    safe_send(
                        chat_id,
                        f"🚨 <b>إنذار حماية التصفية (Anti-Nuke)!</b>\n"
                        f"⛔ تم تنزيل {mention_html(actor.id, actor.first_name)} من الإشراف فوراً لمحاولته طرد/حظر الأعضاء بشكل متكرر!",
                    )
                except Exception:
                    pass


# ==============================================================================
# 17) تسجيل الهاندلرز وتشغيل البوت
# ==============================================================================

def register_bot_handlers(tb: telebot.TeleBot) -> None:
    @tb.message_handler(content_types=[
        "new_chat_members", "left_chat_member", "new_chat_title",
        "new_chat_photo", "delete_chat_photo", "pinned_message",
    ])
    def _on_service(m: types.Message) -> None:
        if m.new_chat_members:
            handle_new_members(m)
        else:
            enforce_protection(m)

    @tb.message_handler(func=lambda m: True, content_types=[
        "text", "photo", "video", "video_note", "audio", "voice",
        "sticker", "animation", "document", "contact", "location", "venue", "dice", "game",
    ])
    def _on_message(m: types.Message) -> None:
        try:
            if enforce_protection(m):
                return
            if m.content_type == "text":
                process_text_commands(m)
            elif m.from_user and not m.from_user.is_bot:
                handle_user_state(m)
        except Exception as exc:
            logger.exception("خطأ أثناء معالجة رسالة: %s", exc)

    @tb.edited_message_handler(func=lambda m: True, content_types=["text", "photo", "video", "document", "audio", "animation"])
    def _on_edited(m: types.Message) -> None:
        try:
            if not is_group(m) or not m.from_user:
                return
            grp = db.ensure_group(m.chat.id)
            if not grp.get("activated"):
                return
            if get_user_rank(m.chat.id, m.from_user.id) >= RANK_VIP:
                return
            if grp["locks"].get("edits"):
                apply_violation_penalty(m, grp, "تعديل الرسائل مقفل ✏️")
                return
            enforce_protection(m)
        except Exception as exc:
            logger.debug("edited handler error: %s", exc)

    @tb.callback_query_handler(func=lambda c: True)
    def _on_callback(c: types.CallbackQuery) -> None:
        try:
            handle_callback(c)
        except Exception as exc:
            logger.exception("خطأ أثناء معالجة زر: %s", exc)
            safe_answer(c.id, "⚠️ صار خطأ بسيط، جرب مرة ثانية!")

    @tb.inline_handler(func=lambda q: True)
    def _on_inline(q: types.InlineQuery) -> None:
        try:
            handle_inline_whisper(q)
        except Exception as exc:
            logger.debug("inline handler error: %s", exc)

    @tb.chat_member_handler()
    def _on_chat_member(upd: types.ChatMemberUpdated) -> None:
        try:
            handle_chat_member_update(upd)
        except Exception as exc:
            logger.debug("chat_member handler error: %s", exc)


def create_bot(token: str) -> telebot.TeleBot:
    global bot
    tb = telebot.TeleBot(token, parse_mode="HTML", threaded=True, num_threads=8)
    bot = tb
    register_bot_handlers(tb)
    return tb


def setup_bot_commands(tb: telebot.TeleBot) -> None:
    try:
        cmds = [
            types.BotCommand("start", "تشغيل البوت والقائمة الرئيسية"),
            types.BotCommand("help", "قائمة أوامر بوت ماتركس الكاملة"),
            types.BotCommand("id", "عرض بطاقة الأيدي والمعلومات"),
        ]
        tb.set_my_commands(cmds)
    except Exception as exc:
        logger.debug("set_my_commands error: %s", exc)


def resolve_token(cli_token: Optional[str] = None) -> str:
    load_dotenv_file()
    tok = (
        cli_token
        or os.getenv("BOT_TOKEN")
        or os.getenv("TOKEN")
        or (DEFAULT_BOT_TOKEN if DEFAULT_BOT_TOKEN != "PUT_YOUR_BOT_TOKEN_HERE" else "")
    ).strip()
    if not tok and sys.stdin.isatty():
        tok = input("🤖 أدخل توكن البوت من @BotFather: ").strip()
    return tok


def main() -> int:
    global BOT_USERNAME, BOT_ID
    parser = argparse.ArgumentParser(description="بوت ماتركس الخليجي المطور للحماية وإدارة القروبات")
    parser.add_argument("--token", help="توكن البوت من BotFather")
    parser.add_argument("--check", action="store_true", help="فحص التهيئة وقاعدة البيانات بدون تشغيل البولنج")
    args = parser.parse_args()

    if args.check:
        tb = create_bot("123456:TEST_TOKEN_CHECK")
        assert tb is not None
        print(f"OK: DB={DB_PATH}, DEV={DEV_ID} (@{DEV_USERNAME}), CHANNEL=@{DEV_CHANNEL}, STYLE={SUPPORTS_BTN_STYLE}, COPY={SUPPORTS_COPY_TEXT}")
        return 0

    token = resolve_token(args.token)
    if not token:
        print(
            "❌ لم يتم العثور على توكن البوت!\n"
            "ضع التوكن في متغير البيئة BOT_TOKEN أو عدّل DEFAULT_BOT_TOKEN في أعلى الملف،\n"
            "أو شغّل البوت عبر: python3 bot.py --token YOUR_TOKEN"
        )
        return 1

    tb = create_bot(token)
    me = tb.get_me()
    BOT_USERNAME = me.username or ""
    BOT_ID = me.id
    setup_bot_commands(tb)

    logger.info("==================================================")
    logger.info("🛡️  تم تشغيل بوت %s الخليجي بنجاح!", DEFAULT_BOT_NAME)
    logger.info("🤖 البوت   : @%s (ID: %s)", BOT_USERNAME, BOT_ID)
    logger.info("👨‍💻 المطور  : @%s (ID: %s)", DEV_USERNAME, DEV_ID)
    logger.info("📢 القناة  : @%s (%s)", DEV_CHANNEL, DEV_CHANNEL_URL)
    logger.info("🎨 الأزرار : style=%s | copy_text=%s | member_tag=%s", SUPPORTS_BTN_STYLE, SUPPORTS_COPY_TEXT, SUPPORTS_MEMBER_TAG)
    logger.info("==================================================")

    allowed = [
        "message", "edited_message", "callback_query",
        "inline_query", "chat_member", "my_chat_member",
    ]
    tb.infinity_polling(timeout=30, long_polling_timeout=25, allowed_updates=allowed, skip_pending=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
