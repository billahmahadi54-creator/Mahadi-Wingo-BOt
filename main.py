import os
import json
import html
import time
import logging
import threading
from datetime import datetime, timezone, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
import telebot
from telebot import types
from telebot.apihelper import ApiTelegramException

# ==========================================
# CONFIGURATION
# ==========================================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9070783363:AAFeb0--wqjNuknmZyZ1L-7Q6mybpsG-JkQ").strip()
ADMIN_ID = 5451749892
ADMIN_IDS = {5451749892}
ADMIN_USERNAMES = {"nx_drk_onr"}

SECRET_ADMIN_COMMAND = "/admnmahadi22110"
STATE_FILE = os.environ.get("STATE_FILE", "bot_state.json")

PAYMENT_SUPPORT_CONFIG = {
    "support_username": "@ONR_DARK_AI",
    "support_number": "01750910080",
    "bkash_number": "01750910080",
    "nagad_number": "01750910080",
    "coins_per_unit": 100,
    "bdt_per_unit": 10.0,
}

GROUP_ID = "-1005451749892"

SUBSCRIPTION_PLANS = {
    "pro": {
        "key": "pro",
        "name": "Pro",
        "badge": "⚡",
        "price_coins": 100,
        "max_channels": 1,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + All Pro Features + 1 Auto-Connected Channel",
    },
    "pro_plan_two": {
        "key": "pro_plan_two",
        "name": "Pro Plan Two",
        "badge": "🔥",
        "price_coins": 180,
        "max_channels": 3,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + Up to 3 Auto-Connected Channels + Fast Recovery",
    },
    "pro_plan_three": {
        "key": "pro_plan_three",
        "name": "Pro Plan Three",
        "badge": "👑",
        "price_coins": 260,
        "max_channels": 6,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + Up to 6 Auto-Connected Channels + Priority Engine",
    },
    "pro_plan_unlimited": {
        "key": "pro_plan_unlimited",
        "name": "Pro Plan Unlimited",
        "badge": "♾️",
        "price_coins": 400,
        "max_channels": 999999,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + Unlimited Channels + Full VIP Control",
    },
}

FORCE_CHANNEL_URL = "https://t.me/+KiTyaxnZGzs5NTNl"
FORCE_CHANNEL_ID = ""
ENABLE_PRIVATE_CHANNEL_LOCK = True

REFERRAL_REWARD_COINS = 50
DHAKA_TZ = timezone(timedelta(hours=6))

API_URL = "https://sky-predictor-1012593186417.asia-southeast1.run.app/api/wingo-history-30s-100"
CHECK_INTERVAL = 3

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=8)
BOT_USERNAME_CACHE = None


def esc(val):
    return html.escape(str(val if val is not None else ""))


def get_dhaka_date_str():
    return datetime.now(DHAKA_TZ).strftime("%Y-%m-%d")


def is_admin_user(user):
    if user is None:
        return False
    uid = getattr(user, "id", None)
    uname = (getattr(user, "username", None) or "").strip().lstrip("@").lower()
    if uname and uname in ADMIN_USERNAMES:
        return True
    try:
        if uid is not None and (int(uid) in ADMIN_IDS or int(uid) == int(ADMIN_ID)):
            return True
    except (ValueError, TypeError):
        pass
    return False


def format_user_display_name(user):
    if not user:
        return "বন্ধু"
    first = (getattr(user, "first_name", None) or "").strip()
    last = (getattr(user, "last_name", None) or "").strip()
    username = (getattr(user, "username", None) or "").strip().lstrip("@")
    full_name = f"{first} {last}".strip()
    if username and full_name:
        return f"@{username} ({full_name})"
    if username:
        return f"@{username}"
    if full_name:
        return full_name
    return f"User {getattr(user, 'id', '')}".strip()


def react_to_message(chat_id, message_id, emoji="🔥"):
    if not BOT_TOKEN or not chat_id or not message_id:
        return
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/setMessageReaction"
        payload = {
            "chat_id": chat_id,
            "message_id": int(message_id),
            "reaction": [{"type": "emoji", "emoji": emoji}],
            "is_big": True,
        }
        requests.post(url, json=payload, timeout=4)
    except Exception:
        pass


def get_bot_username():
    global BOT_USERNAME_CACHE
    if BOT_USERNAME_CACHE:
        return BOT_USERNAME_CACHE
    try:
        me = bot.get_me()
        if me and getattr(me, "username", None):
            BOT_USERNAME_CACHE = str(me.username).strip()
            return BOT_USERNAME_CACHE
    except Exception:
        pass
    return "YourBotUsername"


def reset_webhook_cleanly():
    try:
        bot.delete_webhook(drop_pending_updates=False)
    except Exception:
        try:
            bot.remove_webhook()
        except Exception:
            pass


reset_webhook_cleanly()

try:
    bot.set_my_commands([
        types.BotCommand("start", "Start & quick dashboard"),
        types.BotCommand("gift", "Redeem a gift code for bonus coins"),
        types.BotCommand("refer", "Get referral link & earn 50 coins"),
        types.BotCommand("coins", "Check coin balance & plan"),
        types.BotCommand("buycoins", "Buy coins via Bkash / Nagad"),
        types.BotCommand("support", "Contact admin support"),
        types.BotCommand("stats", "Show session report & accuracy"),
    ])
except Exception as cmd_err:
    logging.warning(f"Could not register slash commands: {cmd_err}")


def get_styled_reply_keyboard_dict():
    return {
        "keyboard": [
            [
                {"text": "🚀 START PREDICTION", "style": "success"},
                {"text": "🔴 STOP PREDICTION", "style": "danger"},
            ],
            [
                {"text": "📺 MY CHANNELS", "style": "primary"},
                {"text": "📊 SESSION REPORT", "style": "primary"},
            ],
            [
                {"text": "👑 MY PLAN", "style": "primary"},
                {"text": "💎 PREMIUM PLANS", "style": "success"},
            ],
            [
                {"text": "💳 BUY COINS", "style": "danger"},
                {"text": "🎁 GIFT CODE", "style": "primary"},
            ],
            [
                {"text": "📞 CONTACT SUPPORT", "style": "primary"},
            ],
        ],
        "resize_keyboard": True,
    }


def send_styled_message(chat_id, text, reply_markup=None, parse_mode="HTML", reply_to_message_id=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_to_message_id:
        payload["reply_to_message_id"] = int(reply_to_message_id)
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup.to_dict() if hasattr(reply_markup, "to_dict") else reply_markup

    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json() if resp.content else {}
        if data.get("ok"):
            return True
        if isinstance(payload.get("reply_markup"), dict):
            cleaned_rm = dict(payload["reply_markup"])
            for row_key in ("keyboard", "inline_keyboard"):
                if row_key in cleaned_rm:
                    cleaned_rm[row_key] = [
                        [{k: v for k, v in btn.items() if k != "style"} for btn in row]
                        for row in cleaned_rm[row_key]
                    ]
            payload["reply_markup"] = cleaned_rm
            resp2 = requests.post(url, json=payload, timeout=10)
            return bool(resp2.json().get("ok"))
    except Exception as e:
        logging.warning(f"send_styled_message error for {chat_id}: {e}")
    return False


class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Mahadi NX DRK Predictor Bot is running 24/7!")

    def log_message(self, format, *args):
        pass


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    logging.info(f"Health-check web server running on port {port}")
    server.serve_forever()


def start_self_keepalive():
    port = int(os.environ.get("PORT", 10000))
    external_url = (os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    target_url = f"{external_url}/" if external_url else f"http://127.0.0.1:{port}/"
    time.sleep(25)
    while True:
        try:
            requests.get(target_url, timeout=10)
        except Exception:
            try:
                requests.get(f"http://127.0.0.1:{port}/", timeout=5)
            except Exception:
                pass
        time.sleep(240)
