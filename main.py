import os
import re
import sys
import json
import time
import html
import logging
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from flask import Flask
import telebot
from telebot import types
from telebot.apihelper import ApiTelegramException

# ==========================================
# BASIC LOGGING & TIMEZONE SETUP
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

DHAKA_TZ = ZoneInfo("Asia/Dhaka")

# ==========================================
# CONFIGURATION & ENVIRONMENT VARIABLES
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "8224570221:AAHr2W64pB7L68u09T5d4f1Q-114xT4_r70").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "5052988061"))
ADMIN_IDS = {int(ADMIN_ID)}
for _extra_aid in os.getenv("EXTRA_ADMIN_IDS", "").split(","):
    if _extra_aid.strip().isdigit():
        ADMIN_IDS.add(int(_extra_aid.strip()))

API_URL = os.getenv(
    "API_URL",
    "https://api.bdg88zf.com/api/webapi/GetNoaverageEmerdList",
).strip()

CHECK_INTERVAL = max(3, int(os.getenv("CHECK_INTERVAL", "5")))
PORT = int(os.getenv("PORT", "10000"))
KEEPALIVE_URL = os.getenv("KEEPALIVE_URL", "").strip()
STATE_FILE = os.getenv("STATE_FILE", "nx_drk_bot_state.json").strip()

SECRET_ADMIN_COMMAND = "/admnmahadi22110"
UPDATE_NOTIFY_TAG = "2026-11-19-v1"

ENABLE_PRIVATE_CHANNEL_LOCK = True
FORCE_CHANNEL_ID = os.getenv("FORCE_CHANNEL_ID", "").strip() or None
FORCE_CHANNEL_URL = os.getenv("FORCE_CHANNEL_URL", "https://t.me/+KiTyaxnZGzs5NTNl").strip()

BKASH_NUMBER = os.getenv("BKASH_NUMBER", "017XXXXXXXX").strip()
NAGAD_NUMBER = os.getenv("NAGAD_NUMBER", "018XXXXXXXX").strip()
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@ONR_DARK_AI").strip()
SUPPORT_PHONE = os.getenv("SUPPORT_PHONE", "017XXXXXXXX").strip()

COINS_PER_UNIT = max(1, int(os.getenv("COINS_PER_UNIT", "100")))
BDT_PER_UNIT = max(0.01, float(os.getenv("BDT_PER_UNIT", "10")))
FREE_CHANNEL_LIMIT = max(1, int(os.getenv("FREE_CHANNEL_LIMIT", "1")))
DAILY_BONUS_COINS = max(0, int(os.getenv("DAILY_BONUS_COINS", "10")))
REFERRAL_REWARD_COINS = max(0, int(os.getenv("REFERRAL_REWARD_COINS", "25")))

SUBSCRIPTION_PLANS = {
    "pro": {
        "name": "Pro Plan",
        "price_coins": 100,
        "max_channels": 3,
        "badge": "💎",
        "enabled": True,
        "desc": "সর্বোচ্চ ৩টি চ্যানেল কানেক্ট ও লাইভ সিগন্যাল সাপোর্ট",
    },
    "pro_plan_two": {
        "name": "Pro Plus Plan",
        "price_coins": 180,
        "max_channels": 6,
        "badge": "⚡",
        "enabled": True,
        "desc": "সর্বোচ্চ ৬টি চ্যানেল কানেক্ট ও দ্রুত সিগন্যাল ডেলিভারি",
    },
    "pro_plan_three": {
        "name": "VIP Studio Plan",
        "price_coins": 300,
        "max_channels": 12,
        "badge": "👑",
        "enabled": True,
        "desc": "সর্বোচ্চ ১২টি চ্যানেল কানেক্ট ও অগ্রাধিকার সাপোর্ট",
    },
    "pro_plan_unlimited": {
        "name": "Unlimited Plan",
        "price_coins": 500,
        "max_channels": 999999,
        "badge": "🚀",
        "enabled": True,
        "desc": "আনলিমিটেড চ্যানেল কানেক্ট ও 24/7 ফুল অ্যাক্সেস",
    },
}

# ==========================================
# BOT, HTTP SESSION & FLASK SERVER
# ==========================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML", threaded=True)
HTTP_SESSION = requests.Session()
app = Flask(__name__)


@app.route("/")
def health_check():
    return "200 OK - Mahadi NX DRK Predictor Bot is running 24/7!", 200


@app.route("/health")
def health_endpoint():
    return {"status": "ok", "time": datetime.now(DHAKA_TZ).isoformat()}, 200


def start_web_server():
    try:
        app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)
    except Exception as e:
        logging.error(f"Flask server error: {e}")


def start_self_keepalive():
    if not KEEPALIVE_URL:
        return
    while True:
        time.sleep(240)
        try:
            HTTP_SESSION.get(KEEPALIVE_URL, timeout=10)
        except Exception as e:
            logging.debug(f"Keepalive ping failed: {e}")


# ==========================================
# SHARED STATE & PERSISTENCE
# ==========================================

state_lock = threading.RLock()

last_processed_issue = None
target_issue = None
pending_prediction = None
pending_confidence = 75
last_history_count = 0
last_history_cache = []

total_signals = 0
total_wins = 0
total_losses = 0
current_win_streak = 0
current_loss_streak = 0
highest_win_streak = 0
highest_loss_streak = 0
recent_outcome_logs = []

active_market_mode = "FLOW"
forced_market_mode = "AUTO"
last_market_tag = "Classic Flow"

admin_signal_broadcast_enabled = True
free_signal_mode_enabled = False
free_signal_target_wins = None
free_signal_wins_today = 0
free_signal_losses_today = 0
free_signal_active_counted = False
free_signal_target_achieved_notified = False
owner_free_signals_today = 0
free_signal_counter_date = None

admin_signal_chats = set()
managed_group_ids = []
group_target_sessions = {}

detected_channel_id = None
verified_private_users = set()
join_requested_users = set()
all_known_users = set()
user_usernames = {}
user_display_names = {}
banned_users = {}

bot_added_channels = set()
channel_titles = {}
channel_owner_map = {}
user_owned_channels = {}
user_channel_running = {}

user_coins = {}
user_sub_active = {}
user_sub_key = {}
user_sub_max_channels = {}
user_refer_count = {}
pending_referrer_of = {}
rewarded_referrals = set()
last_daily_bonus_date = {}
gift_codes = {}

coin_buy_sessions = {}
pending_coin_requests = {}
coin_req_counter = 1000

waiting_gift_code_users = set()
waiting_calc_users = set()
transfer_coin_sessions = {}
admin_input_sessions = {}
notified_update_tags = set()
bot_username_cache = None


def esc(val):
    return html.escape(str(val or ""))


def get_dhaka_now_str():
    return datetime.now(DHAKA_TZ).strftime("%Y-%m-%d %I:%M:%S %p")


def get_dhaka_date_str():
    return datetime.now(DHAKA_TZ).strftime("%Y-%m-%d")


def is_admin_id(uid):
    try:
        return int(uid) in ADMIN_IDS
    except Exception:
        return False


def is_admin_user(user_obj):
    if not user_obj:
        return False
    return is_admin_id(getattr(user_obj, "id", None))


def format_user_display_name(user_obj):
    if not user_obj:
        return "বন্ধু"
    first = (getattr(user_obj, "first_name", "") or "").strip()
    last = (getattr(user_obj, "last_name", "") or "").strip()
    full = f"{first} {last}".strip()
    if full:
        return full
    uname = (getattr(user_obj, "username", "") or "").strip()
    if uname:
        return f"@{uname}"
    return f"User {getattr(user_obj, 'id', '')}"


def get_bot_username():
    global bot_username_cache
    if bot_username_cache:
        return bot_username_cache
    try:
        me = bot.get_me()
        if me and getattr(me, "username", None):
            bot_username_cache = str(me.username).strip()
            return bot_username_cache
    except Exception:
        pass
    return "nx_drk_predictor_bot"


def _ensure_group_session_locked(gid):
    g = str(gid).strip()
    if g not in group_target_sessions:
        group_target_sessions[g] = {
            "target_wins": None,
            "wins": 0,
            "losses": 0,
            "signals_sent": 0,
            "active_signal_counted": False,
            "current_loss_step": 0,
            "max_loss_step": 0,
            "status": "RUNNING",
        }
    return group_target_sessions[g]


def _sync_daily_free_counter_locked():
    global free_signal_counter_date, owner_free_signals_today
    global free_signal_wins_today, free_signal_losses_today
    global free_signal_target_achieved_notified, free_signal_active_counted
    today = get_dhaka_date_str()
    if free_signal_counter_date != today:
        free_signal_counter_date = today
        owner_free_signals_today = 0
        free_signal_wins_today = 0
        free_signal_losses_today = 0
        free_signal_active_counted = False
        free_signal_target_achieved_notified = False


def save_persistent_data_locked():
    try:
        payload = {
            "total_signals": total_signals,
            "total_wins": total_wins,
            "total_losses": total_losses,
            "current_win_streak": current_win_streak,
            "current_loss_streak": current_loss_streak,
            "highest_win_streak": highest_win_streak,
            "highest_loss_streak": highest_loss_streak,
            "recent_outcome_logs": recent_outcome_logs[-20:],
            "forced_market_mode": forced_market_mode,
            "admin_signal_broadcast_enabled": admin_signal_broadcast_enabled,
            "free_signal_mode_enabled": free_signal_mode_enabled,
            "free_signal_target_wins": free_signal_target_wins,
            "free_signal_wins_today": free_signal_wins_today,
            "free_signal_losses_today": free_signal_losses_today,
            "owner_free_signals_today": owner_free_signals_today,
            "free_signal_counter_date": free_signal_counter_date,
            "bkash_number": BKASH_NUMBER,
            "nagad_number": NAGAD_NUMBER,
            "support_username": SUPPORT_USERNAME,
            "support_phone": SUPPORT_PHONE,
            "coins_per_unit": COINS_PER_UNIT,
            "bdt_per_unit": BDT_PER_UNIT,
            "free_channel_limit": FREE_CHANNEL_LIMIT,
            "daily_bonus_coins": DAILY_BONUS_COINS,
            "referral_reward_coins": REFERRAL_REWARD_COINS,
            "subscription_plans": SUBSCRIPTION_PLANS,
            "admin_signal_chats": list(admin_signal_chats),
            "managed_group_ids": list(managed_group_ids),
            "group_target_sessions": group_target_sessions,
            "detected_channel_id": detected_channel_id,
            "verified_private_users": list(verified_private_users),
            "join_requested_users": list(join_requested_users),
            "all_known_users": list(all_known_users),
            "user_usernames": {str(k): v for k, v in user_usernames.items()},
            "user_display_names": {str(k): v for k, v in user_display_names.items()},
            "banned_users": {str(k): v for k, v in banned_users.items()},
            "bot_added_channels": list(bot_added_channels),
            "channel_titles": channel_titles,
            "channel_owner_map": channel_owner_map,
            "user_owned_channels": {str(k): list(v) for k, v in user_owned_channels.items()},
            "user_channel_running": user_channel_running,
            "user_coins": {str(k): int(v) for k, v in user_coins.items()},
            "user_sub_active": {str(k): bool(v) for k, v in user_sub_active.items()},
            "user_sub_key": {str(k): v for k, v in user_sub_key.items() if v},
            "user_sub_max_channels": {str(k): int(v) for k, v in user_sub_max_channels.items()},
            "user_refer_count": {str(k): int(v) for k, v in user_refer_count.items()},
            "pending_referrer_of": {str(k): int(v) for k, v in pending_referrer_of.items()},
            "rewarded_referrals": list(rewarded_referrals),
            "last_daily_bonus_date": {str(k): v for k, v in last_daily_bonus_date.items()},
            "gift_codes": {
                code: {
                    "bonus_coins": int(info.get("bonus_coins", 0)),
                    "max_claims": int(info.get("max_claims", 1)),
                    "claimed_by": list(info.get("claimed_by", set())),
                }
                for code, info in gift_codes.items()
            },
            "pending_coin_requests": pending_coin_requests,
            "coin_req_counter": coin_req_counter,
            "notified_update_tags": list(notified_update_tags),
        }
        tmp_path = f"{STATE_FILE}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, STATE_FILE)
    except Exception as e:
        logging.warning(f"Failed saving persistent state: {e}")


def load_persistent_data():
    global total_signals, total_wins, total_losses, current_win_streak, current_loss_streak
    global highest_win_streak, highest_loss_streak, recent_outcome_logs
    global forced_market_mode, admin_signal_broadcast_enabled, free_signal_mode_enabled
    global free_signal_target_wins, free_signal_wins_today, free_signal_losses_today
    global owner_free_signals_today, free_signal_counter_date
    global BKASH_NUMBER, NAGAD_NUMBER, SUPPORT_USERNAME, SUPPORT_PHONE
    global COINS_PER_UNIT, BDT_PER_UNIT, FREE_CHANNEL_LIMIT, DAILY_BONUS_COINS, REFERRAL_REWARD_COINS
    global detected_channel_id, coin_req_counter

    if not os.path.exists(STATE_FILE):
        with state_lock:
            _sync_daily_free_counter_locked()
            for aid in ADMIN_IDS:
                all_known_users.add(int(aid))
                user_display_names.setdefault(int(aid), f"Admin {aid}")
                user_coins.setdefault(int(aid), 999999)
                user_sub_active.setdefault(int(aid), True)
                user_sub_key.setdefault(int(aid), "pro_plan_unlimited")
                user_sub_max_channels.setdefault(int(aid), 999999)
                user_owned_channels.setdefault(int(aid), [])
                user_refer_count.setdefault(int(aid), 0)
        return

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as e:
        logging.warning(f"Could not load {STATE_FILE}: {e}")
        return

    with state_lock:
        total_signals = int(data.get("total_signals", 0))
        total_wins = int(data.get("total_wins", 0))
        total_losses = int(data.get("total_losses", 0))
        current_win_streak = int(data.get("current_win_streak", 0))
        current_loss_streak = int(data.get("current_loss_streak", 0))
        highest_win_streak = int(data.get("highest_win_streak", 0))
        highest_loss_streak = int(data.get("highest_loss_streak", 0))
        recent_outcome_logs = list(data.get("recent_outcome_logs", []))[-20:]

        f_mode = str(data.get("forced_market_mode", "AUTO")).upper()
        if f_mode in ("AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"):
            forced_market_mode = f_mode

        admin_signal_broadcast_enabled = bool(data.get("admin_signal_broadcast_enabled", True))
        free_signal_mode_enabled = bool(data.get("free_signal_mode_enabled", False))
        free_signal_target_wins = data.get("free_signal_target_wins")
        free_signal_wins_today = int(data.get("free_signal_wins_today", 0))
        free_signal_losses_today = int(data.get("free_signal_losses_today", 0))
        owner_free_signals_today = int(data.get("owner_free_signals_today", 0))
        free_signal_counter_date = data.get("free_signal_counter_date")

        if data.get("bkash_number"):
            BKASH_NUMBER = str(data["bkash_number"]).strip()
        if data.get("nagad_number"):
            NAGAD_NUMBER = str(data["nagad_number"]).strip()
        if data.get("support_username"):
            SUPPORT_USERNAME = str(data["support_username"]).strip()
        if data.get("support_phone"):
            SUPPORT_PHONE = str(data["support_phone"]).strip()
        if data.get("coins_per_unit"):
            COINS_PER_UNIT = max(1, int(data["coins_per_unit"]))
        if data.get("bdt_per_unit"):
            BDT_PER_UNIT = max(0.01, float(data["bdt_per_unit"]))
        if data.get("free_channel_limit"):
            FREE_CHANNEL_LIMIT = max(1, int(data["free_channel_limit"]))
        if data.get("daily_bonus_coins") is not None:
            DAILY_BONUS_COINS = max(0, int(data["daily_bonus_coins"]))
        if data.get("referral_reward_coins") is not None:
            REFERRAL_REWARD_COINS = max(0, int(data["referral_reward_coins"]))

        saved_plans = data.get("subscription_plans")
        if isinstance(saved_plans, dict):
            for p_key, p_val in saved_plans.items():
                if p_key in SUBSCRIPTION_PLANS and isinstance(p_val, dict):
                    if "price_coins" in p_val:
                        SUBSCRIPTION_PLANS[p_key]["price_coins"] = max(1, int(p_val["price_coins"]))
                    if "max_channels" in p_val:
                        SUBSCRIPTION_PLANS[p_key]["max_channels"] = max(1, int(p_val["max_channels"]))
                    if "enabled" in p_val:
                        SUBSCRIPTION_PLANS[p_key]["enabled"] = bool(p_val["enabled"])

        admin_signal_chats.update(str(x) for x in data.get("admin_signal_chats", []))
        for g in data.get("managed_group_ids", []):
            gs = str(g).strip()
            if gs.startswith("-100") and gs not in managed_group_ids:
                managed_group_ids.append(gs)

        saved_gs = data.get("group_target_sessions", {})
        if isinstance(saved_gs, dict):
            for gk, gv in saved_gs.items():
                if isinstance(gv, dict):
                    s = _ensure_group_session_locked(gk)
                    s.update(gv)

        detected_channel_id = data.get("detected_channel_id")
        verified_private_users.update(int(x) for x in data.get("verified_private_users", []) if str(x).isdigit())
        join_requested_users.update(int(x) for x in data.get("join_requested_users", []) if str(x).isdigit())
        all_known_users.update(int(x) for x in data.get("all_known_users", []) if str(x).isdigit())

        for k, v in (data.get("user_usernames") or {}).items():
            if str(k).isdigit() and v:
                user_usernames[int(k)] = str(v).lstrip("@")

        for k, v in (data.get("user_display_names") or {}).items():
            if str(k).isdigit() and v:
                user_display_names[int(k)] = str(v)

        for k, v in (data.get("banned_users") or {}).items():
            if str(k).isdigit() and isinstance(v, dict):
                banned_users[int(k)] = dict(v)

        bot_added_channels.update(str(x) for x in data.get("bot_added_channels", []))
        channel_titles.update(data.get("channel_titles") or {})

        for k, v in (data.get("channel_owner_map") or {}).items():
            if str(v).isdigit():
                channel_owner_map[str(k)] = int(v)

        for k, v in (data.get("user_owned_channels") or {}).items():
            if str(k).isdigit() and isinstance(v, list):
                user_owned_channels[int(k)] = [str(c) for c in v]

        for k, v in (data.get("user_channel_running") or {}).items():
            user_channel_running[str(k)] = bool(v)

        for k, v in (data.get("user_coins") or {}).items():
            if str(k).isdigit():
                user_coins[int(k)] = int(v)

        for k, v in (data.get("user_sub_active") or {}).items():
            if str(k).isdigit():
                user_sub_active[int(k)] = bool(v)

        for k, v in (data.get("user_sub_key") or {}).items():
            if str(k).isdigit() and v in SUBSCRIPTION_PLANS:
                user_sub_key[int(k)] = str(v)

        for k, v in (data.get("user_sub_max_channels") or {}).items():
            if str(k).isdigit():
                user_sub_max_channels[int(k)] = int(v)

        for k, v in (data.get("user_refer_count") or {}).items():
            if str(k).isdigit():
                user_refer_count[int(k)] = int(v)

        for k, v in (data.get("pending_referrer_of") or {}).items():
            if str(k).isdigit() and str(v).isdigit():
                pending_referrer_of[int(k)] = int(v)

        rewarded_referrals.update(int(x) for x in data.get("rewarded_referrals", []) if str(x).isdigit())

        for k, v in (data.get("last_daily_bonus_date") or {}).items():
            if str(k).isdigit() and v:
                last_daily_bonus_date[int(k)] = str(v)

        for code, info in (data.get("gift_codes") or {}).items():
            if isinstance(info, dict):
                gift_codes[str(code).upper()] = {
                    "bonus_coins": int(info.get("bonus_coins", 0)),
                    "max_claims": int(info.get("max_claims", 1)),
                    "claimed_by": {int(x) for x in info.get("claimed_by", []) if str(x).isdigit()},
                }

        pending_coin_requests.update(data.get("pending_coin_requests") or {})
        coin_req_counter = max(1000, int(data.get("coin_req_counter", 1000)))
        notified_update_tags.update(str(x) for x in data.get("notified_update_tags", []))

        _sync_daily_free_counter_locked()

        for aid in ADMIN_IDS:
            all_known_users.add(int(aid))
            user_display_names.setdefault(int(aid), f"Admin {aid}")
            user_coins.setdefault(int(aid), 999999)
            user_sub_active.setdefault(int(aid), True)
            user_sub_key.setdefault(int(aid), "pro_plan_unlimited")
            user_sub_max_channels.setdefault(int(aid), 999999)
            user_owned_channels.setdefault(int(aid), [])
            user_refer_count.setdefault(int(aid), 0)


load_persistent_data()

# ==========================================
# SAFE TELEGRAM HELPERS & MAIN REPLY KEYBOARD
# ==========================================

def get_main_reply_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.row(
        types.KeyboardButton("🚀 START PREDICTION"),
        types.KeyboardButton("🔴 STOP PREDICTION"),
    )
    kb.row(
        types.KeyboardButton("📺 MY CHANNELS"),
        types.KeyboardButton("📊 SESSION REPORT"),
    )
    kb.row(
        types.KeyboardButton("👑 MY PLAN"),
        types.KeyboardButton("💎 PREMIUM PLANS"),
    )
    kb.row(
        types.KeyboardButton("💳 BUY COINS"),
        types.KeyboardButton("💸 SEND COINS"),
    )
    kb.row(
        types.KeyboardButton("🧮 COIN CALCULATOR"),
        types.KeyboardButton("🎛️ PATTERN MODE"),
    )
    kb.row(
        types.KeyboardButton("🎁 DAILY BONUS"),
        types.KeyboardButton("🎁 GIFT CODE"),
    )
    kb.row(
        types.KeyboardButton("👥 REFER & EARN"),
        types.KeyboardButton("👤 MY PROFILE"),
    )
    kb.row(
        types.KeyboardButton("⚡ LIVE PREVIEW"),
        types.KeyboardButton("📜 RECENT LOGS"),
    )
    kb.row(
        types.KeyboardButton("🩺 BOT STATUS"),
        types.KeyboardButton("💡 QUICK GUIDE"),
    )
    kb.row(
        types.KeyboardButton("📞 CONTACT SUPPORT"),
    )
    return kb


def send_msg(chat_id, text, reply_markup=None, reply_to_message_id=None):
    try:
        bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            reply_to_message_id=reply_to_message_id,
            disable_web_page_preview=True,
        )
        return True
    except ApiTelegramException as e:
        err_msg = str(e).lower()
        if "blocked" in err_msg or "deactivated" in err_msg or "chat not found" in err_msg:
            logging.warning(f"Cannot message chat {chat_id}: {e}")
        else:
            logging.error(f"Telegram send_message failed for {chat_id}: {e}")
        return False
    except Exception as e:
        logging.error(f"Unexpected send_message error for {chat_id}: {e}")
        return False


def react_to_message(chat_id, message_id, emoji="🔥"):
    if not message_id:
        return
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/setMessageReaction"
        payload = {
            "chat_id": chat_id,
            "message_id": int(message_id),
            "reaction": [{"type": "emoji", "emoji": emoji}],
            "is_big": False,
        }
        HTTP_SESSION.post(url, json=payload, timeout=5)
    except Exception:
        pass


def reset_webhook_cleanly():
    try:
        bot.remove_webhook()
        time.sleep(0.5)
        logging.info("Webhook removed cleanly; polling mode active.")
    except Exception as e:
        logging.warning(f"remove_webhook warning: {e}")


def setup_bot_commands():
    try:
        bot.set_my_commands([
            types.BotCommand("start", "বট ড্যাশবোর্ড খুলুন"),
            types.BotCommand("gift", "গিফট কোড রিডিম করুন"),
            types.BotCommand("coins", "কয়েন ও প্ল্যান দেখুন"),
            types.BotCommand("buycoins", "কয়েন কিনুন"),
            types.BotCommand("refer", "রেফার লিংক ও বোনাস"),
            types.BotCommand("stats", "সেশন রিপোর্ট দেখুন"),
            types.BotCommand("support", "সাপোর্ট ও ওয়ালেট তথ্য"),
        ])
    except Exception as e:
        logging.debug(f"set_my_commands note: {e}")


def send_restart_update_notification():
    with state_lock:
        if UPDATE_NOTIFY_TAG in notified_update_tags:
            return
        recipients = {int(ADMIN_ID)} | set(int(x) for x in ADMIN_IDS)
        for uid in all_known_users:
            if uid not in banned_users:
                recipients.add(int(uid))
        notified_update_tags.add(UPDATE_NOTIFY_TAG)
        save_persistent_data_locked()

    msg_text = (
        "<b>বট আপডেট ও রিস্টার্ট সম্পন্ন</b>\n\n"
        "বন্ধু, আমাদের বটটি নতুন আপডেটসহ পুনরায় চালু হয়েছে।\n"
        "আপনার চ্যানেল, কয়েন ও প্ল্যানের তথ্য নিরাপদ আছে। নিচের মেনু বাটন থেকে সহজেই সব ফিচার ব্যবহার করতে পারবেন।"
    )
    for uid in recipients:
        send_msg(uid, msg_text, reply_markup=get_main_reply_keyboard())


# ==========================================
# USER REGISTRY, WALLET, BAN & SUBSCRIPTION
# ==========================================

def register_user_identity(user_obj):
    if not user_obj or getattr(user_obj, "is_bot", False):
        return
    uid = int(user_obj.id)
    uname = (getattr(user_obj, "username", None) or "").strip().lstrip("@")
    disp = format_user_display_name(user_obj)

    changed = False
    with state_lock:
        if uid not in all_known_users:
            all_known_users.add(uid)
            changed = True
        if uname:
            if user_usernames.get(uid) != uname:
                user_usernames[uid] = uname
                changed = True
        if disp and user_display_names.get(uid) != disp:
            user_display_names[uid] = disp
            changed = True
        if is_admin_id(uid):
            if not user_sub_active.get(uid):
                user_sub_active[uid] = True
                changed = True
            if user_sub_key.get(uid) != "pro_plan_unlimited":
                user_sub_key[uid] = "pro_plan_unlimited"
                changed = True
            user_sub_max_channels[uid] = 999999
        if uid not in user_coins:
            user_coins[uid] = 0
            changed = True
        if uid not in user_sub_active:
            user_sub_active[uid] = False
            changed = True
        if uid not in user_refer_count:
            user_refer_count[uid] = 0
            changed = True
        if uid not in user_owned_channels:
            user_owned_channels[uid] = []
            changed = True
        if changed:
            save_persistent_data_locked()


def ensure_user_wallet(user_id):
    uid = int(user_id)
    changed = False
    with state_lock:
        if uid not in all_known_users:
            all_known_users.add(uid)
            changed = True
        if uid not in user_display_names:
            user_display_names[uid] = f"User {uid}"
            changed = True
        if uid not in user_coins:
            user_coins[uid] = 0
            changed = True
        if uid not in user_sub_active:
            user_sub_active[uid] = False
            changed = True
        if uid not in user_refer_count:
            user_refer_count[uid] = 0
            changed = True
        if uid not in user_owned_channels:
            user_owned_channels[uid] = []
            changed = True
        if changed:
            save_persistent_data_locked()


def get_user_name(user_id):
    uid = int(user_id)
    with state_lock:
        return user_display_names.get(uid, f"User {uid}")


def get_channel_display(cid_str):
    with state_lock:
        t = channel_titles.get(str(cid_str))
    return f"{t} ({cid_str})" if t else str(cid_str)


def get_ban_info(user):
    if not user or not getattr(user, "id", None):
        return None
    if is_admin_user(user):
        return None
    uid = int(user.id)
    with state_lock:
        info = banned_users.get(uid)
        return dict(info) if info else None


def guard_not_banned(message_or_call, is_callback=False):
    user_obj = message_or_call.from_user if message_or_call else None
    ban_info = get_ban_info(user_obj)
    if not ban_info:
        return True

    reason = ban_info.get("reason") or "নিয়ম ভঙ্গ"
    with state_lock:
        sup_u = SUPPORT_USERNAME
    ban_text = (
        "<b>অ্যাকাউন্ট ব্যান করা হয়েছে</b>\n\n"
        f"ইউজার: <b>{esc(format_user_display_name(user_obj))}</b>\n"
        f"কারণ: <b>{esc(reason)}</b>\n"
        f"সাপোর্ট: {esc(sup_u)}"
    )
    try:
        if is_callback:
            bot.answer_callback_query(message_or_call.id, f"অ্যাকাউন্ট ব্যান! কারণ: {reason}", show_alert=True)
            if message_or_call.message:
                send_msg(message_or_call.message.chat.id, ban_text)
        else:
            send_msg(message_or_call.chat.id, ban_text, reply_to_message_id=message_or_call.message_id)
    except Exception:
        pass
    return False


def get_user_subscription_info(user_id):
    ensure_user_wallet(user_id)
    uid = int(user_id)
    with state_lock:
        coins = user_coins.get(uid, 0)
        active = bool(user_sub_active.get(uid, False))
        s_key = user_sub_key.get(uid)
        plan_obj = SUBSCRIPTION_PLANS.get(s_key) if s_key else None
        plan_title = plan_obj["name"] if (active and plan_obj) else "Free (Normal)"
        if is_admin_id(uid):
            max_ch = 999999
        elif active and plan_obj:
            max_ch = int(plan_obj.get("max_channels", user_sub_max_channels.get(uid, 3)))
        else:
            max_ch = int(FREE_CHANNEL_LIMIT)
        owned = list(user_owned_channels.get(uid, []))
        refs = user_refer_count.get(uid, 0)
    return coins, active, s_key, plan_title, max_ch, owned, refs


def calculate_bdt_for_coins(coins_amount):
    with state_lock:
        c_unit = max(1, int(COINS_PER_UNIT))
        b_unit = float(BDT_PER_UNIT)
    return (float(coins_amount) / float(c_unit)) * b_unit


def calculate_coins_for_bdt(bdt_amount):
    with state_lock:
        c_unit = max(1, int(COINS_PER_UNIT))
        b_unit = max(0.01, float(BDT_PER_UNIT))
    return (float(bdt_amount) / b_unit) * float(c_unit)


def build_refer_link(user_id):
    uname = get_bot_username()
    return f"https://t.me/{uname}?start=ref_{int(user_id)}"


def claim_daily_bonus(user_id):
    uid = int(user_id)
    ensure_user_wallet(uid)
    today_str = get_dhaka_date_str()
    with state_lock:
        if last_daily_bonus_date.get(uid) == today_str:
            return False, "আজকের ডেইলি বোনাস আপনি ইতিমধ্যে নিয়েছেন বন্ধু।\n\nআগামীকাল আবার চেষ্টা করুন।"
        last_daily_bonus_date[uid] = today_str
        user_coins[uid] = user_coins.get(uid, 0) + int(DAILY_BONUS_COINS)
        new_bal = user_coins[uid]
        bonus_amt = int(DAILY_BONUS_COINS)
        save_persistent_data_locked()
    return True, f"ডেইলি বোনাস যুক্ত হয়েছে!\n\nবোনাস: <b>+{bonus_amt} Coins</b>\nবর্তমান ব্যালেন্স: <b>{new_bal} Coins</b>"


def credit_referral_if_eligible(referred_user_id):
    ref_uid = int(referred_user_id)
    referrer_id = None
    awarded = False

    with state_lock:
        if ref_uid in rewarded_referrals:
            return False
        referrer_id = pending_referrer_of.get(ref_uid)
        ref_bonus = int(REFERRAL_REWARD_COINS)
        if referrer_id and int(referrer_id) != ref_uid and int(referrer_id) not in banned_users:
            rid = int(referrer_id)
            rewarded_referrals.add(ref_uid)
            user_coins[rid] = user_coins.get(rid, 0) + ref_bonus
            user_refer_count[rid] = user_refer_count.get(rid, 0) + 1
            new_bal = user_coins[rid]
            save_persistent_data_locked()
            awarded = True

    if awarded and referrer_id:
        ref_name = get_user_name(ref_uid)
        send_msg(
            int(referrer_id),
            f"রেফার বোনাস যুক্ত হয়েছে!\n\nনতুন ইউজার: <b>{esc(ref_name)}</b>\nবোনাস: <b>+{ref_bonus} Coins</b>\nবর্তমান ব্যালেন্স: <b>{new_bal} Coins</b>",
            reply_markup=get_main_reply_keyboard(),
        )
    return awarded


def redeem_gift_code_for_user(user_id, raw_code):
    uid = int(user_id)
    ensure_user_wallet(uid)
    cleaned = (raw_code or "").strip().upper()
    if not cleaned or len(cleaned) > 30 or " " in cleaned:
        return (
            False,
            "সঠিক গিফট কোড লিখুন বন্ধু।\n\nস্পেস ছাড়া কোড পাঠান (যেমন: <b>NXDRK100</b>)।"
        )

    with state_lock:
        g_item = gift_codes.get(cleaned)
        if not g_item:
            return False, f"<b>{esc(cleaned)}</b> নামে কোনো সক্রিয় গিফট কোড পাওয়া যায়নি।"
        claimed_set = g_item.get("claimed_by")
        if uid in claimed_set:
            return False, f"আপনি ইতিমধ্যে <b>{esc(cleaned)}</b> গিফট কোডটি ব্যবহার করেছেন।"
        max_c = int(g_item.get("max_claims", 1))
        if len(claimed_set) >= max_c:
            return False, f"<b>{esc(cleaned)}</b> গিফট কোডটির ক্লেইম সীমা শেষ হয়ে গেছে।"

        bonus = int(g_item.get("bonus_coins", 0))
        claimed_set.add(uid)
        user_coins[uid] = user_coins.get(uid, 0) + bonus
        new_bal = user_coins[uid]
        save_persistent_data_locked()

    return (
        True,
        f"গিফট কোড রিডিম হয়েছে!\n\nকোড: <b>{esc(cleaned)}</b>\nবোনাস: <b>+{bonus} Coins</b>\nবর্তমান ব্যালেন্স: <b>{new_bal} Coins</b>"
    )


def _resolve_channel_owner_from_chat(cid_str, fallback_user=None):
    try:
        admins = bot.get_chat_administrators(cid_str)
        me_id = bot.get_me().id
        for adm in admins:
            u = getattr(adm, "user", None)
            if not u or getattr(u, "is_bot", False) or int(u.id) == int(me_id):
                continue
            uid_cand = int(u.id)
            if not is_admin_user(u):
                register_user_identity(u)
                return uid_cand
    except Exception as e:
        logging.debug(f"get_chat_administrators check for {cid_str}: {e}")

    if fallback_user and not getattr(fallback_user, "is_bot", False) and not is_admin_user(fallback_user):
        return int(fallback_user.id)
    return None


def attach_channel_to_owner(cid_str, ch_title, owner_uid):
    owner_uid = int(owner_uid)
    ensure_user_wallet(owner_uid)
    notify = False
    limit_reached = False
    ch_cap = int(FREE_CHANNEL_LIMIT)

    with state_lock:
        bot_added_channels.add(cid_str)
        if ch_title:
            channel_titles[cid_str] = ch_title
        active = bool(user_sub_active.get(owner_uid, False))
        s_key = user_sub_key.get(owner_uid)
        plan_obj = SUBSCRIPTION_PLANS.get(s_key) if s_key else None
        if is_admin_id(owner_uid):
            ch_cap = 999999
        elif active and plan_obj:
            ch_cap = int(plan_obj.get("max_channels", 3))
        else:
            ch_cap = int(FREE_CHANNEL_LIMIT)

        owned = user_owned_channels.setdefault(owner_uid, [])
        if cid_str in owned:
            channel_owner_map[cid_str] = owner_uid
            save_persistent_data_locked()
            return False, False, ch_cap

        if len(owned) < ch_cap or ch_cap >= 999999:
            owned.append(cid_str)
            channel_owner_map[cid_str] = owner_uid
            notify = True
        else:
            limit_reached = True
        save_persistent_data_locked()

    return notify, limit_reached, ch_cap


# ==========================================
# INLINE MARKUPS (CLEAN)
# ==========================================

def get_subscription_plans_markup():
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            if not p.get("enabled", True):
                continue
            price = int(p.get("price_coins", 0))
            ch_cnt = int(p.get("max_channels", 3))
            ch_lbl = "Unlimited Channels" if ch_cnt >= 999999 else f"{ch_cnt} Channels"
            kb.add(
                types.InlineKeyboardButton(
                    f"{p['badge']} {p['name']} ({price} Coins • {ch_lbl})",
                    callback_data=f"sub_buy_{p_key}",
                )
            )
    kb.add(types.InlineKeyboardButton("💳 Buy Coins", callback_data="inline_buy_coins"))
    return kb


def get_pattern_mode_markup():
    with state_lock:
        cur = forced_market_mode
    kb = types.InlineKeyboardMarkup(row_width=2)
    for mode_opt in ("AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"):
        mark = " ✅" if cur == mode_opt else ""
        kb.add(types.InlineKeyboardButton(f"{mode_opt}{mark}", callback_data=f"set_pat_{mode_opt}"))
    return kb


def get_active_subscriber_channel_markup(user_id):
    _, active, _, _, max_ch, owned, _ = get_user_subscription_info(user_id)
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for cid in owned:
            is_run = bool(user_channel_running.get(cid, False))
            c_disp = get_channel_display(cid)
            if is_run:
                kb.add(types.InlineKeyboardButton(f"🔴 Stop ({c_disp})", callback_data=f"user_stop_ch_{cid}"))
            else:
                kb.add(types.InlineKeyboardButton(f"🚀 Start ({c_disp})", callback_data=f"user_start_ch_{cid}"))
    ch_cap_txt = "Unlimited" if max_ch >= 999999 else f"{len(owned)}/{max_ch}"
    kb.add(types.InlineKeyboardButton(f"📺 My Channels ({ch_cap_txt})", callback_data="user_auto_channel_guide"))
    if not active:
        kb.add(types.InlineKeyboardButton("💎 Upgrade to Pro (3 Channels)", callback_data="inline_sub_menu"))
    return kb


def get_welcome_inline_markup(user_id=None):
    _, _, _, _, _, owned, _ = get_user_subscription_info(user_id) if user_id else (0, False, None, "Free", 1, [], 0)
    kb = types.InlineKeyboardMarkup(row_width=2)
    if owned:
        kb.row(
            types.InlineKeyboardButton("🚀 Start Prediction", callback_data="user_start_pred_menu"),
            types.InlineKeyboardButton("📺 My Channels", callback_data="user_auto_channel_guide"),
        )
    else:
        kb.row(
            types.InlineKeyboardButton("💎 Subscription Plans", callback_data="inline_sub_menu"),
            types.InlineKeyboardButton("💳 Buy Coins", callback_data="inline_buy_coins"),
        )
    kb.row(
        types.InlineKeyboardButton("🎁 Daily Bonus", callback_data="inline_daily_bonus"),
        types.InlineKeyboardButton("🎁 Gift Code", callback_data="inline_gift"),
    )
    kb.row(
        types.InlineKeyboardButton("⚡ Live Preview", callback_data="inline_live_preview"),
        types.InlineKeyboardButton("📞 Contact Support", callback_data="inline_support"),
    )
    return kb


def get_support_markup():
    with state_lock:
        clean_user = (SUPPORT_USERNAME or "@ONR_DARK_AI").strip().lstrip("@")
        lbl = SUPPORT_USERNAME or "@ONR_DARK_AI"
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(f"📞 Message {lbl}", url=f"https://t.me/{clean_user}"))
    return kb


def get_admin_request_markup(req_id):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Approve (+Coins)", callback_data=f"adm_app_{req_id}"),
        types.InlineKeyboardButton("❌ Reject (Reason)", callback_data=f"adm_rej_{req_id}"),
    )
    return kb


def get_secret_admin_markup():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.row(
        types.InlineKeyboardButton("🟢 Engine ON", callback_data="sec_sig_on"),
        types.InlineKeyboardButton("🔴 Engine OFF", callback_data="sec_sig_off"),
    )
    kb.row(
        types.InlineKeyboardButton("📱 Wallet Numbers", callback_data="sec_wallet_settings"),
        types.InlineKeyboardButton("📞 Support & Rates", callback_data="sec_support_rate_settings"),
    )
    kb.row(
        types.InlineKeyboardButton("💰 Edit Plan Prices", callback_data="sec_sub_prices_menu"),
        types.InlineKeyboardButton("📺 Edit Plan Limits", callback_data="sec_sub_limits_menu"),
    )
    kb.row(
        types.InlineKeyboardButton("🔒 Toggle Sub Plans", callback_data="sec_sub_toggle_menu"),
        types.InlineKeyboardButton("🆓 Toggle Free Signal", callback_data="sec_toggle_free"),
    )
    kb.row(
        types.InlineKeyboardButton("🎯 Set Free Target WIN", callback_data="sec_set_free_target"),
        types.InlineKeyboardButton("🎯 Set Group Target WIN", callback_data="sec_set_target"),
    )
    kb.row(
        types.InlineKeyboardButton("📊 Group Targets", callback_data="sec_grp_targets"),
        types.InlineKeyboardButton("➕ Add Group (-100)", callback_data="sec_add_group"),
    )
    kb.row(
        types.InlineKeyboardButton("➖ Remove Group (-100)", callback_data="sec_rem_group"),
        types.InlineKeyboardButton("👥 Total Users", callback_data="sec_users_list"),
    )
    kb.row(
        types.InlineKeyboardButton("🔍 User Lookup", callback_data="sec_user_lookup"),
        types.InlineKeyboardButton("🪙 Adjust User Coins", callback_data="sec_adj_coins"),
    )
    kb.row(
        types.InlineKeyboardButton("🚫 Ban User (Reason)", callback_data="sec_ban_user"),
        types.InlineKeyboardButton("✅ Unban User", callback_data="sec_unban_user"),
    )
    kb.row(
        types.InlineKeyboardButton("🎁 Create Gift Code", callback_data="sec_gift_create"),
        types.InlineKeyboardButton("📋 Gift Codes", callback_data="sec_gift_list"),
    )
    kb.row(
        types.InlineKeyboardButton("🗑️ Delete Gift Code", callback_data="sec_gift_del"),
        types.InlineKeyboardButton("📥 Pending Requests", callback_data="sec_pending_reqs"),
    )
    kb.row(
        types.InlineKeyboardButton("📢 Broadcast Notice", callback_data="sec_broadcast"),
        types.InlineKeyboardButton("♻️ Reset Stats", callback_data="sec_reset_stats"),
    )
    return kb


def get_wallet_settings_markup():
    with state_lock:
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(f"✏️ Edit Bkash ({bk})", callback_data="sec_edit_bkash"))
    kb.add(types.InlineKeyboardButton(f"✏️ Edit Nagad ({ng})", callback_data="sec_edit_nagad"))
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def get_support_rate_settings_markup():
    with state_lock:
        su = SUPPORT_USERNAME
        sp = SUPPORT_PHONE
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT
        fl = FREE_CHANNEL_LIMIT
        db = DAILY_BONUS_COINS
        rr = REFERRAL_REWARD_COINS
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(f"✏️ Support Username ({su})", callback_data="sec_edit_sup_user"))
    kb.add(types.InlineKeyboardButton(f"✏️ Support Phone ({sp})", callback_data="sec_edit_sup_phone"))
    kb.add(types.InlineKeyboardButton(f"✏️ Coin Rate ({cu}c = {bu:g} Tk)", callback_data="sec_edit_coin_rate"))
    kb.add(types.InlineKeyboardButton(f"✏️ Free Ch Limit ({fl}) & Daily Bonus ({db}c)", callback_data="sec_edit_free_limit"))
    kb.add(types.InlineKeyboardButton(f"✏️ Refer Bonus ({rr}c)", callback_data="sec_edit_refer_bonus"))
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def get_sub_price_edit_markup():
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            kb.add(
                types.InlineKeyboardButton(
                    f"✏️ {p['name']} ({p['price_coins']} Coins)",
                    callback_data=f"sec_edit_price_{p_key}",
                )
            )
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def get_sub_limit_edit_markup():
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            c_cnt = int(p.get("max_channels", 3))
            c_lbl = "Unlimited" if c_cnt >= 999999 else str(c_cnt)
            kb.add(
                types.InlineKeyboardButton(
                    f"✏️ {p['name']} (Limit: {c_lbl})",
                    callback_data=f"sec_edit_limit_{p_key}",
                )
            )
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def get_sub_toggle_markup():
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            is_en = bool(p.get("enabled", True))
            st_icon = "🟢" if is_en else "🔴"
            kb.add(types.InlineKeyboardButton(f"{st_icon} {p['name']}", callback_data=f"sec_toggle_plan_{p_key}"))
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def build_admin_support_message(user_id=None):
    with state_lock:
        su = SUPPORT_USERNAME
        sp = SUPPORT_PHONE
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT
    greeting = f"হ্যালো {esc(get_user_name(user_id))},\n\n" if user_id else "হ্যালো বন্ধু,\n\n"
    return (
        "<b>কন্টাক্ট সাপোর্ট ও ওয়ালেট তথ্য</b>\n\n"
        f"{greeting}"
        f"অ্যাডমিন সাপোর্ট ইউজারনেম: {esc(su)}\n"
        f"সাপোর্ট / হেল্পলাইন নাম্বার: <b>{esc(sp)}</b>\n\n"
        f"বিকাশ নাম্বার: <b>{esc(bk)}</b>\n"
        f"নগদ নাম্বার: <b>{esc(ng)}</b>\n"
        f"কয়েন রেট: <b>{cu} Coins = {bu:g} Taka</b>"
    )


def prompt_user_gift_code(chat_id, user_id):
    uid = int(user_id)
    with state_lock:
        waiting_gift_code_users.add(uid)
        waiting_calc_users.discard(uid)
        transfer_coin_sessions.pop(uid, None)
    send_msg(
        chat_id,
        f"<b>গিফট কোড রিডিম</b>\n\nহ্যালো {esc(get_user_name(uid))},\nআপনার গিফট কোডটি লিখে পাঠান (যেমন: <b>NXDRK100</b>)।",
        reply_markup=get_main_reply_keyboard(),
    )


def prompt_user_calculator(chat_id, user_id):
    uid = int(user_id)
    with state_lock:
        waiting_calc_users.add(uid)
        waiting_gift_code_users.discard(uid)
        transfer_coin_sessions.pop(uid, None)
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT
    send_msg(
        chat_id,
        "<b>কয়েন ও টাকা ক্যালকুলেটর</b>\n\n"
        f"বর্তমান রেট: <b>{cu} Coins = {bu:g} Taka</b>\n\n"
        "• টাকার হিসাব জানতে শুধু সংখ্যা লিখুন (যেমন: <b>250</b> → কয়েনে রূপান্তর)\n"
        "• কয়েনের সাথে c বা coin লিখুন (যেমন: <b>150c</b> → টাকায় রূপান্তর)",
        reply_markup=get_main_reply_keyboard(),
    )


def prompt_user_coin_transfer(chat_id, user_id):
    uid = int(user_id)
    coins, _, _, _, _, _, _ = get_user_subscription_info(uid)
    with state_lock:
        waiting_calc_users.discard(uid)
        waiting_gift_code_users.discard(uid)
        transfer_coin_sessions[uid] = {"step": "WAITING_UID"}
    send_msg(
        chat_id,
        "<b>কয়েন ট্রান্সফার</b>\n\n"
        f"আপনার বর্তমান ব্যালেন্স: <b>{coins} Coins</b>\n\n"
        "যাকে কয়েন পাঠাতে চান, তার <b>User ID</b> সংখ্যায় লিখুন।",
        reply_markup=get_main_reply_keyboard(),
    )


# ==========================================
# CHANNEL VERIFY (SAFE & NON-BLOCKING)
# ==========================================

def set_detected_channel(cid):
    global detected_channel_id
    if cid is None:
        return
    s = str(cid).strip()
    if s.startswith("-100") or s.startswith("@"):
        with state_lock:
            if not detected_channel_id:
                detected_channel_id = s
                logging.info(f"Auto-detected channel ID: {detected_channel_id}")


def get_effective_channel_id():
    with state_lock:
        if detected_channel_id:
            return detected_channel_id
    cfg = str(FORCE_CHANNEL_ID or "").strip()
    return cfg if cfg else None


def verify_and_mark_channel_member(user_obj_or_id, allow_existing_member_fallback=False):
    if hasattr(user_obj_or_id, "id") or hasattr(user_obj_or_id, "username"):
        if is_admin_user(user_obj_or_id):
            return True
        uid = int(user_obj_or_id.id)
    else:
        uid = int(user_obj_or_id)
        if is_admin_id(uid):
            return True

    if not ENABLE_PRIVATE_CHANNEL_LOCK:
        return True

    with state_lock:
        if uid in verified_private_users or uid in join_requested_users:
            verified_private_users.add(uid)
            return True

    ch_id = get_effective_channel_id()
    if ch_id:
        try:
            member = bot.get_chat_member(ch_id, uid)
            status = getattr(member, "status", "")
            if status in ("creator", "administrator", "member"):
                with state_lock:
                    verified_private_users.add(uid)
                    save_persistent_data_locked()
                return True
            if status == "restricted" and getattr(member, "is_member", False):
                with state_lock:
                    verified_private_users.add(uid)
                    save_persistent_data_locked()
                return True
        except Exception as e:
            logging.debug(f"Channel get_chat_member check for {uid} on {ch_id}: {e}")
            if allow_existing_member_fallback:
                with state_lock:
                    verified_private_users.add(uid)
                    save_persistent_data_locked()
                return True
            return False

    if allow_existing_member_fallback:
        with state_lock:
            verified_private_users.add(uid)
            save_persistent_data_locked()
        return True

    return False


def get_lock_markup():
    ch_url = FORCE_CHANNEL_URL if FORCE_CHANNEL_URL else "https://t.me/+KiTyaxnZGzs5NTNl"
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("📢 চ্যানেলে জয়েন করুন", url=ch_url))
    kb.add(types.InlineKeyboardButton("✅ ভেরিফাই করুন", callback_data="verify_channel"))
    return kb


def send_lock_prompt(chat_id, user_name="বন্ধু", reply_to_msg=None):
    text = (
        "<b>চ্যানেল ভেরিফিকেশন</b>\n\n"
        f"হ্যালো {esc(user_name)},\n"
        "বটটি ব্যবহার করতে চ্যানেলে জয়েন করে নিচের <b>ভেরিফাই করুন</b> বাটনে চাপ দিন।"
    )
    rep_id = reply_to_msg.message_id if reply_to_msg is not None else None
    send_msg(chat_id, text, reply_markup=get_lock_markup(), reply_to_message_id=rep_id)


def check_access_allowed(message_or_call, is_callback=False):
    if not guard_not_banned(message_or_call, is_callback=is_callback):
        return False

    if is_callback:
        chat = message_or_call.message.chat if message_or_call.message else None
        user_obj = message_or_call.from_user
        user_id = int(user_obj.id)
        register_user_identity(user_obj)
        chat_id = chat.id if chat else user_id
        if chat and chat.type in ("group", "supergroup", "channel"):
            return True
        if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=False):
            return True
        try:
            bot.answer_callback_query(
                message_or_call.id,
                "আগে চ্যানেলে জয়েন করে ভেরিফাই করুন!",
                show_alert=True,
            )
        except Exception:
            pass
        send_lock_prompt(chat_id, user_name=format_user_display_name(user_obj))
        return False
    else:
        msg = message_or_call
        if msg.chat and msg.chat.type in ("group", "supergroup", "channel"):
            return True
        user_obj = msg.from_user
        register_user_identity(user_obj)
        if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=False):
            return True
        send_lock_prompt(msg.chat.id, user_name=format_user_display_name(user_obj), reply_to_msg=msg)
        return False


# ==========================================
# WELCOME, PLANS, CHANNELS & FRIENDLY REPLIES
# ==========================================

def send_single_short_welcome(chat_id, user_id, bonus_note=""):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, refs = get_user_subscription_info(user_id)
    ch_txt = f"{len(owned)}/{'∞' if max_ch >= 999999 else max_ch}"
    sub_lbl = f"{plan_title} ({ch_txt})" if active else f"Free ({ch_txt})"
    ref_link = build_refer_link(user_id)

    with state_lock:
        bk = BKASH_NUMBER
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT
        su = SUPPORT_USERNAME
        f_lim = FREE_CHANNEL_LIMIT
        ref_b = REFERRAL_REWARD_COINS

    short_msg = (
        "<b>NX DARK PREDICTOR ড্যাশবোর্ড</b>\n\n"
        f"স্বাগতম, <b>{esc(name)}</b>!{bonus_note}\n"
        "আমি আপনার পাশে আছি বন্ধু—যেকোনো প্রয়োজনে নিচের বাটনগুলো চাপুন।\n\n"
        f"কয়েন ব্যালেন্স: <b>{coins}</b>\n"
        f"বর্তমান প্ল্যান: <b>{esc(sub_lbl)}</b>\n"
        f"মোট রেফার: <b>{refs}</b>\n\n"
        "চ্যানেল লিমিট:\n"
        f"• ফ্রি প্ল্যান: সর্বোচ্চ <b>{f_lim}</b> চ্যানেল\n"
        "• Pro প্ল্যান: সর্বোচ্চ <b>3</b> চ্যানেল\n"
        "• Unlimited প্ল্যান: আনলিমিটেড চ্যানেল\n"
        "আপনার চ্যানেলে বটকে Admin অ্যাড করলেই অটো-কানেক্ট হয়ে যাবে।\n\n"
        f"কয়েন রেট: <b>{cu} Coins = {bu:g} Taka</b> (Bkash: <b>{esc(bk)}</b>)\n"
        f"রেফার লিংক (<b>+{ref_b}</b>/ref): {esc(ref_link)}\n"
        f"সাপোর্ট: {esc(su)}"
    )
    send_msg(chat_id, short_msg, reply_markup=get_main_reply_keyboard())
    send_msg(chat_id, "<b>কুইক অ্যাকশন মেনু</b>", reply_markup=get_welcome_inline_markup(user_id))


def build_my_profile_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, refs = get_user_subscription_info(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)
    with state_lock:
        uname = user_usernames.get(int(user_id))
        handle_str = f"@{uname}" if uname else "Set নয়"
    return (
        "<b>আমার প্রোফাইল</b>\n\n"
        f"নাম: <b>{esc(name)}</b>\n"
        f"User ID: <b>{int(user_id)}</b>\n"
        f"Username: <b>{esc(handle_str)}</b>\n"
        f"কয়েন: <b>{coins} Coins</b>\n"
        f"প্ল্যান: <b>{esc(plan_title)}</b>\n"
        f"চ্যানেল: <b>{len(owned)}/{ch_cap}</b>\n"
        f"রেফার: <b>{refs}</b>"
    )


def build_bot_status_text(user_id):
    with state_lock:
        eng_on = admin_signal_broadcast_enabled
        free_on = free_signal_mode_enabled
        u_cnt = len(all_known_users)
        g_cnt = len(managed_group_ids)
        c_cnt = len(bot_added_channels)
        m_mode = active_market_mode
        f_mode = forced_market_mode
        m_tag = last_market_tag
    return (
        "<b>বট স্ট্যাটাস ও হেলথ রিপোর্ট</b>\n\n"
        f"ইউজার: <b>{esc(get_user_name(user_id))}</b>\n"
        f"সময় (Dhaka): <b>{esc(get_dhaka_now_str())}</b>\n"
        f"সিগন্যাল ইঞ্জিন: <b>{'ONLINE' if eng_on else 'STANDBY'}</b>\n"
        f"ফ্রি মোড: <b>{'ACTIVE' if free_on else 'OFF'}</b>\n"
        f"প্যাটার্ন মোড: <b>{esc(f_mode)}</b> (Active: <b>{esc(m_mode)}</b> • {esc(m_tag)})\n"
        f"মোট ইউজার: <b>{u_cnt}</b> | গ্রুপ: <b>{g_cnt}</b> | চ্যানেল: <b>{c_cnt}</b>"
    )


def build_live_preview_text():
    history = fetch_history()
    if not history:
        return (
            "<b>লাইভ সিগন্যাল প্রিভিউ</b>\n\n"
            "API থেকে এখন লাইভ হিস্ট্রি লোড হচ্ছে। কয়েক সেকেন্ড পর আবার চেষ্টা করুন।"
        )
    last_issue, last_num = history[-1]
    next_issue = get_next_issue_str(last_issue)
    pred, conf_pct, m_tag = analyze_patterns(history)
    last_side = determine_big_small(last_num)
    with state_lock:
        m_mode = active_market_mode
    return (
        "<b>লাইভ সিগন্যাল প্রিভিউ</b>\n\n"
        f"সর্বশেষ পিরিয়ড: <b>{esc(format_period_display(last_issue))}</b> (<b>{last_num} • {last_side}</b>)\n"
        f"পরবর্তী পিরিয়ড: <b>{esc(format_period_display(next_issue))}</b>\n"
        f"সম্ভাব্য প্রেডিকশন: <b>{esc(pred)}</b>\n"
        f"অ্যাকুরেসি: <b>{conf_pct}%</b>\n"
        f"মার্কেট মোড: <b>{esc(m_mode)}</b> ({esc(m_tag)})"
    )


def build_recent_logs_text():
    with state_lock:
        logs = list(recent_outcome_logs[-10:])
    if not logs:
        return (
            "<b>সাম্প্রতিক আউটকাম লগ</b>\n\n"
            "এখনো কোনো রাউন্ডের রেজাল্ট লগ যুক্ত হয়নি বন্ধু।"
        )
    lines = ["<b>সাম্প্রতিক আউটকাম লগ</b>\n"]
    for idx, item in enumerate(reversed(logs), start=1):
        lines.append(
            f"{idx}. Period <b>{esc(item.get('period'))}</b> • Pred: <b>{esc(item.get('pred'))}</b> → <b>{esc(item.get('outcome'))}</b> ({esc(item.get('time'))})"
        )
    return "\n".join(lines)


def build_quick_guide_text():
    return (
        "<b>বট ব্যবহারের সহজ গাইড</b>\n\n"
        "১. <b>চ্যানেল কানেক্ট:</b> আপনার চ্যানেলের Administrators সেকশনে গিয়ে এই বটকে Admin অ্যাড করুন, অটো-কানেক্ট হয়ে যাবে।\n"
        "২. <b>সিগন্যাল চালু/বন্ধ:</b> <b>🚀 START PREDICTION</b> বা <b>🔴 STOP PREDICTION</b> চাপুন।\n"
        "৩. <b>কয়েন ও প্ল্যান:</b> <b>🎁 DAILY BONUS</b>, <b>🎁 GIFT CODE</b> বা <b>💳 BUY COINS</b> দিয়ে কয়েন নিয়ে <b>💎 PREMIUM PLANS</b> আপগ্রেড করুন।\n"
        "৪. <b>কয়েন ট্রান্সফার:</b> <b>💸 SEND COINS</b> চেপে যেকোনো ইউজারের ID-তে কয়েন পাঠান।"
    )


def build_premium_plans_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
    cur_lbl = f"{plan_title} ({len(owned)}/{'∞' if max_ch >= 999999 else max_ch} চ্যানেল)"

    with state_lock:
        lines = [
            "<b>প্রিমিয়াম সাবস্ক্রিপশন প্ল্যানসমূহ</b>",
            "",
            f"ইউজার: <b>{esc(name)}</b>",
            f"কয়েন ব্যালেন্স: <b>{coins} Coins</b>",
            f"বর্তমান প্ল্যান: <b>{esc(cur_lbl)}</b>",
            f"বিনা প্ল্যানে চ্যানেল লিমিট: <b>{FREE_CHANNEL_LIMIT}</b> চ্যানেল",
            "",
        ]
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            st_lbl = "" if p.get("enabled", True) else " (বন্ধ)"
            c_cnt = int(p.get("max_channels", 3))
            c_lim = "আনলিমিটেড চ্যানেল" if c_cnt >= 999999 else f"{c_cnt} চ্যানেল"
            lines.append(
                f"{p['badge']} <b>{esc(p['name'])}</b> — <b>{p['price_coins']} Coins</b> ({esc(c_lim)}){st_lbl}\n"
                f"   {esc(p['desc'])}\n"
            )
    return "\n".join(lines).strip()


def build_my_plan_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, refs = get_user_subscription_info(user_id)
    link = build_refer_link(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)
    with state_lock:
        ref_b = int(REFERRAL_REWARD_COINS)
    sub_lbl = f"{esc(plan_title)} (চ্যানেল: <b>{len(owned)}/{ch_cap}</b>)" if active else f"Free Plan (চ্যানেল: <b>{len(owned)}/{ch_cap}</b>)"
    return (
        "<b>আমার প্ল্যান ও ওয়ালেট</b>\n\n"
        f"ইউজার: <b>{esc(name)}</b>\n"
        f"প্ল্যান: {sub_lbl}\n"
        f"কয়েন: <b>{coins} Coins</b>\n"
        f"রেফার সংখ্যা: <b>{refs}</b> (প্রতি রেফারে <b>+{ref_b} Coins</b>)\n\n"
        f"আপনার রেফার লিংক:\n{esc(link)}"
    )


def build_my_channels_text(user_id):
    _, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)

    with state_lock:
        grp_list = list(managed_group_ids)
        run_map = dict(user_channel_running)
        added_set = set(bot_added_channels)

    lines = [
        "<b>আমার কানেক্টেড চ্যানেলসমূহ</b>",
        "",
        f"প্ল্যান: <b>{esc(plan_title)}</b>",
        f"চ্যানেল লিমিট: <b>{len(owned)}/{ch_cap}</b>",
        "",
    ]
    if owned:
        for idx, cid in enumerate(owned, start=1):
            r_st = "RUNNING" if run_map.get(cid) else "STOPPED"
            a_st = "Admin Active" if cid in added_set else "Connected"
            c_disp = get_channel_display(cid)
            lines.append(f"{idx}. <b>{esc(c_disp)}</b> — <b>{r_st}</b> ({a_st})")
    else:
        lines.append(
            "এখনো কোনো চ্যানেল যুক্ত হয়নি বন্ধু।\n\n"
            "আপনার চ্যানেলের Administrators সেকশনে গিয়ে এই বটটিকে Admin অ্যাড করুন, অটো-কানেক্ট হয়ে যাবে।"
        )

    if is_admin_id(user_id) and grp_list:
        lines.append("\n<b>Admin Managed Groups:</b>\n" + "\n".join(f"• <b>{esc(g)}</b>" for g in grp_list))

    return "\n".join(lines)


def build_smart_friendly_reply(user_id, text):
    name = get_user_name(user_id)
    low = (text or "").strip().lower()

    with state_lock:
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT
        su = SUPPORT_USERNAME
        sp = SUPPORT_PHONE
        f_lim = FREE_CHANNEL_LIMIT

    if any(w in low for w in ("hi", "hello", "hey", "হাই", "হ্যালো", "সালাম", "assalamu", "আসসালামু", "কেমন")):
        return (
            f"ওয়ালাইকুম আসসালাম / হ্যালো <b>{esc(name)}</b>!\n\n"
            "আমি একদম ভালো আছি বন্ধু, আশা করি আপনিও ভালো আছেন। আপনার যেকোনো প্রশ্ন বা প্রয়োজনে আমি পাশে আছি।\n\n"
            "• প্রেডিকশন চালু করতে: <b>🚀 START PREDICTION</b> চাপুন\n"
            "• কয়েন/টাকার হিসাব করতে: <b>🧮 COIN CALCULATOR</b> চাপুন\n"
            f"• সরাসরি কথা বলতে: {esc(su)}"
        )
    if any(w in low for w in ("coin", "কয়েন", "টাকা", "bkash", "বিকাশ", "nagad", "নগদ", "price", "দাম", "wallet", "ওয়ালেট")):
        return (
            f"<b>{esc(name)}</b>, আমাদের বর্তমান কয়েন ও ওয়ালেট তথ্য নিচে দেওয়া হলো:\n\n"
            f"• রেট: <b>{cu} Coins = {bu:g} Taka</b>\n"
            f"• বিকাশ: <b>{esc(bk)}</b>\n"
            f"• নগদ: <b>{esc(ng)}</b>\n\n"
            "কয়েন নিতে নিচের <b>💳 BUY COINS</b> বাটনে চাপুন, অথবা <b>🎁 DAILY BONUS</b> ও <b>🎁 GIFT CODE</b> ব্যবহার করতে পারেন।"
        )
    if any(w in low for w in ("channel", "চ্যানেল", "admin", "অ্যাডমিন", "start", "প্রেডিকশন", "সিগন্যাল")):
        return (
            f"<b>{esc(name)}</b>, চ্যানেলে প্রেডিকশন চালু করার নিয়ম:\n\n"
            "১. আপনার চ্যানেলে বটকে <b>Admin</b> অ্যাড করুন।\n"
            "২. নিচে <b>🚀 START PREDICTION</b> বাটনে চাপুন।\n"
            f"৩. লিমিট: ফ্রি প্ল্যানে <b>{f_lim}</b> চ্যানেল, Pro প্ল্যানে <b>3</b> চ্যানেল এবং Unlimited প্ল্যানে আনলিমিটেড চ্যানেল।"
        )
    if any(w in low for w in ("thanks", "thank", "ধন্যবাদ", "সাবাস", "nice", "good", "ভালো", "অস্থির", "জোস")):
        return (
            f"অনেক ধন্যবাদ <b>{esc(name)}</b>!\n\n"
            "আপনার সুন্দর কথায় আমরা আরও ভালো কাজ করার অনুপ্রেরণা পাই। আর কোনো সাহায্য লাগলে নির্দ্বিধায় জানাবেন বন্ধু।"
        )
    return (
        f"সুন্দর কথা বলেছেন <b>{esc(name)}</b>!\n\n"
        f"আপনার মেসেজটি আমি পেয়েছি। প্রয়োজন অনুযায়ী নিচের মেনু বাটনগুলো ব্যবহার করতে পারেন অথবা {esc(su)} (<b>{esc(sp)}</b>) এ যোগাযোগ করতে পারেন।"
    )


def start_buy_coins_flow(chat_id, user_id):
    uid = int(user_id)
    name = get_user_name(uid)
    with state_lock:
        waiting_calc_users.discard(uid)
        waiting_gift_code_users.discard(uid)
        transfer_coin_sessions.pop(uid, None)
        coin_buy_sessions[uid] = {
            "step": "WAITING_AMOUNT",
            "coins": None,
            "bdt": None,
            "photo_file_id": None,
            "sender_number": None,
        }
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT

    text = (
        "<b>কয়েন কেনার নির্দেশনা</b>\n\n"
        f"ইউজার: <b>{esc(name)}</b>\n"
        f"রেট: <b>{cu} Coins = {bu:g} Taka</b>\n"
        f"বিকাশ নাম্বার: <b>{esc(bk)}</b>\n"
        f"নগদ নাম্বার: <b>{esc(ng)}</b>\n\n"
        "কত <b>Coins</b> কিনতে চান তা সংখ্যায় লিখুন (যেমন: <b>100</b> বা <b>200</b>)।"
    )
    send_msg(chat_id, text, reply_markup=get_main_reply_keyboard())


def build_group_list_text():
    with state_lock:
        grp_list = list(managed_group_ids)
    if not grp_list:
        return "কোনো -100 গ্রুপ চ্যাট আইডি যুক্ত নেই।"
    lines = ["<b>Managed Group IDs:</b>\n"]
    for idx, gid in enumerate(grp_list, start=1):
        lines.append(f"{idx}. <b>{esc(gid)}</b>")
    return "\n".join(lines)


def build_group_targets_report_text():
    with state_lock:
        grp_list = list(managed_group_ids)
        sessions_copy = {k: dict(v) for k, v in group_target_sessions.items()}

    if not grp_list:
        return "কোনো গ্রুপ যুক্ত নেই।"

    lines = ["<b>Group Targets &amp; Stats</b>\n"]
    for idx, gid in enumerate(grp_list, start=1):
        s = sessions_copy.get(gid, {})
        t_win = s.get("target_wins")
        w_cnt = s.get("wins", 0)
        l_cnt = s.get("losses", 0)
        sig_cnt = s.get("signals_sent", 0)
        max_step = s.get("max_loss_step", 0)
        cur_step = s.get("current_loss_step", 0)
        st = s.get("status", "RUNNING")
        t_disp = f"{t_win} WIN" if t_win else "Not Set"
        lines.append(
            f"{idx}. Group: <b>{esc(gid)}</b> (<b>{esc(st)}</b>)\n"
            f"   Target: <b>{esc(t_disp)}</b> | Signals: <b>{sig_cnt}</b>\n"
            f"   WIN: <b>{w_cnt}</b> | LOSS: <b>{l_cnt}</b> | Step: <b>{max_step}</b> (Cur: {cur_step})\n"
        )
    return "\n".join(lines).strip()


def build_users_overview_text():
    with state_lock:
        uids = sorted(all_known_users)
        unames_copy = dict(user_usernames)
        names_copy = dict(user_display_names)
        coins_copy = dict(user_coins)
        sub_copy = dict(user_sub_key)
        sub_act_copy = dict(user_sub_active)
        bans_copy = {k: dict(v) for k, v in banned_users.items()}

    lines = [
        "<b>Total Users Directory</b>\n",
        f"মোট ইউজার: <b>{len(uids)}</b> | ব্যানড: <b>{len(bans_copy)}</b>\n",
    ]
    for idx, uid in enumerate(uids[:60], start=1):
        uname = unames_copy.get(uid)
        handle_str = f"@{uname}" if uname else "no_username"
        disp_str = names_copy.get(uid, f"User {uid}")
        c_bal = coins_copy.get(uid, 0)
        p_key = sub_copy.get(uid) if sub_act_copy.get(uid) else None
        p_lbl = SUBSCRIPTION_PLANS[p_key]["name"] if p_key in SUBSCRIPTION_PLANS else "Free"
        if uid in bans_copy:
            b_reason = bans_copy[uid].get("reason", "Banned")
            lines.append(
                f"{idx}. <b>{uid}</b> • <b>{esc(handle_str)}</b> ({esc(disp_str)}) • <b>{c_bal}c</b> • <b>{esc(p_lbl)}</b> • Banned: <b>{esc(b_reason)}</b>"
            )
        else:
            lines.append(
                f"{idx}. <b>{uid}</b> • <b>{esc(handle_str)}</b> ({esc(disp_str)}) • <b>{c_bal}c</b> • <b>{esc(p_lbl)}</b>"
            )

    if len(uids) > 60:
        lines.append(f"\n... এবং আরও <b>{len(uids) - 60}</b> জন (মোট <b>{len(uids)}</b>)।")
    return "\n".join(lines)


def build_user_lookup_report(query_text):
    q = (query_text or "").strip().lstrip("@").lower()
    with state_lock:
        matched_uid = None
        if q.isdigit() and int(q) in all_known_users:
            matched_uid = int(q)
        else:
            for uid, u_handle in user_usernames.items():
                if u_handle.lower() == q:
                    matched_uid = int(uid)
                    break
        if matched_uid is None:
            for uid, d_name in user_display_names.items():
                if q and q in d_name.lower():
                    matched_uid = int(uid)
                    break

        if matched_uid is None:
            return f"<b>{esc(query_text)}</b> দিয়ে কোনো ইউজার পাওয়া যায়নি।"

        uname = user_usernames.get(matched_uid)
        handle_str = f"@{uname}" if uname else "No username"
        disp_str = user_display_names.get(matched_uid, f"User {matched_uid}")
        coins_bal = user_coins.get(matched_uid, 0)
        s_key = user_sub_key.get(matched_uid) if user_sub_active.get(matched_uid) else None
        p_name = SUBSCRIPTION_PLANS[s_key]["name"] if s_key in SUBSCRIPTION_PLANS else "Free"
        owned_ch = list(user_owned_channels.get(matched_uid, []))
        ref_c = user_refer_count.get(matched_uid, 0)
        b_info = banned_users.get(matched_uid)

    ban_line = f"Banned: <b>YES</b> (<b>{esc(b_info.get('reason', 'N/A'))}</b>)" if b_info else "Banned: <b>NO</b>"
    ch_line = ", ".join(esc(get_channel_display(c)) for c in owned_ch) if owned_ch else "None"
    return (
        "<b>User Profile Details</b>\n\n"
        f"ID: <b>{matched_uid}</b>\n"
        f"Username: <b>{esc(handle_str)}</b>\n"
        f"Name: <b>{esc(disp_str)}</b>\n"
        f"Coins: <b>{coins_bal}</b> | Plan: <b>{esc(p_name)}</b> | Refers: <b>{ref_c}</b>\n"
        f"Channels: <b>{ch_line}</b>\n"
        f"{ban_line}"
    )


def build_gift_codes_list_text():
    with state_lock:
        items = [
            (k, v.get("bonus_coins", 0), v.get("max_claims", 1), len(v.get("claimed_by", set())))
            for k, v in gift_codes.items()
        ]
    if not items:
        return "কোনো গিফট কোড নেই।"
    lines = ["<b>Active Gift Codes</b>\n"]
    for code, bonus, max_c, used_c in items:
        lines.append(f"• <b>{esc(code)}</b> → <b>+{bonus} Coins</b> (<b>{used_c}/{max_c}</b>)")
    return "\n".join(lines)


def build_secret_admin_panel_text(admin_uid):
    admin_name = get_user_name(admin_uid)
    coins, _, _, _, _, _, refs = get_user_subscription_info(admin_uid)
    with state_lock:
        _sync_daily_free_counter_locked()
        sig_on = bool(admin_signal_broadcast_enabled)
        free_on = bool(free_signal_mode_enabled)
        free_cnt_today = owner_free_signals_today
        free_w_today = free_signal_wins_today
        f_target = free_signal_target_wins
        free_target_disp = f"{free_w_today}/{f_target} WIN" if f_target else "Unlimited"
        pending_cnt = len(pending_coin_requests)
        tot_u = len(all_known_users)
        ban_u = len(banned_users)
        grp_cnt = len(managed_group_ids)
        active_own_ch = sum(1 for v in user_channel_running.values() if v)
        gift_cnt = len(gift_codes)
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        su = SUPPORT_USERNAME
        sp = SUPPORT_PHONE
        cu = COINS_PER_UNIT
        bu = BDT_PER_UNIT
        fl = FREE_CHANNEL_LIMIT
        db = DAILY_BONUS_COINS
        rr = REFERRAL_REWARD_COINS
        sub_summary = " | ".join(
            f"{SUBSCRIPTION_PLANS[k]['name']}:{SUBSCRIPTION_PLANS[k]['price_coins']}c"
            for k in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited")
        )
    return (
        "<b>MASTER ADMIN CONTROL PANEL</b>\n\n"
        f"Admin: <b>{esc(admin_name)}</b> (<b>{admin_uid}</b>)\n"
        f"Engine: <b>{'ON' if sig_on else 'OFF'}</b> | Free Mode: <b>{'ON' if free_on else 'OFF'}</b> (Today: {free_cnt_today} | <b>{esc(free_target_disp)}</b>)\n\n"
        f"বিকাশ: <b>{esc(bk)}</b> | নগদ: <b>{esc(ng)}</b>\n"
        f"সাপোর্ট: {esc(su)} (<b>{esc(sp)}</b>)\n"
        f"রেট: <b>{cu}c = {bu:g} Tk</b> | ফ্রি চ্যানেল লিমিট: <b>{fl}</b>\n"
        f"ডেইলি বোনাস: <b>{db}c</b> | রেফার বোনাস: <b>{rr}c</b>\n"
        f"প্ল্যান প্রাইস: <b>{esc(sub_summary)}</b>\n\n"
        f"Users: <b>{tot_u}</b> | Banned: <b>{ban_u}</b> | Groups: <b>{grp_cnt}</b> | Live Ch: <b>{active_own_ch}</b>\n"
        f"Gifts: <b>{gift_cnt}</b> | Pending Req: <b>{pending_cnt}</b> | Coins: <b>{coins}</b> | Refers: <b>{refs}</b>\n\n"
        + format_stats_block()
    )


def send_pending_requests_to_admin(chat_id):
    with state_lock:
        reqs = list(pending_coin_requests.values())

    if not reqs:
        send_msg(chat_id, "বর্তমানে কোনো পেন্ডিং কয়েন রিকোয়েস্ট নেই।")
        return

    for r in reqs:
        caption = (
            "<b>PENDING COIN REQUEST</b>\n\n"
            f"Req ID: <b>{esc(r['req_id'])}</b>\n"
            f"User: <b>{esc(r['user_name'])}</b> (<b>{r['user_id']}</b>)\n"
            f"Coins: <b>{r['coins']}</b> | Price: <b>{r['bdt']:.2f} Taka</b>\n"
            f"Number: <b>{esc(r['sender_number'])}</b>"
        )
        try:
            if r.get("photo_file_id"):
                bot.send_photo(
                    chat_id,
                    r["photo_file_id"],
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=get_admin_request_markup(r["req_id"]),
                )
            else:
                send_msg(chat_id, caption, reply_markup=get_admin_request_markup(r["req_id"]))
        except Exception as e:
            logging.warning(f"Failed sending pending request {r['req_id']}: {e}")


def format_stats_block():
    with state_lock:
        t_sig = total_signals
        t_win = total_wins
        t_loss = total_losses
        h_win = highest_win_streak
        h_loss = highest_loss_streak
        c_win = current_win_streak
        c_loss = current_loss_streak
        m_mode = active_market_mode
        m_tag = last_market_tag

    decided = t_win + t_loss
    win_rate = (t_win / decided * 100.0) if decided > 0 else 0.0

    return (
        "<b>SESSION REPORT</b>\n\n"
        f"Pattern: <b>{esc(m_mode)}</b> ({esc(m_tag)})\n"
        f"Signals: <b>{t_sig}</b> | WIN: <b>{t_win}</b> | LOSS: <b>{t_loss}</b>\n"
        f"Accuracy: <b>{win_rate:.1f}%</b>\n"
        f"Max Streak: <b>W:{h_win} / L:{h_loss}</b> (Cur: W:{c_win} / L:{c_loss})"
    )


def record_outcome(is_win, issue_str=""):
    global total_wins, total_losses, current_win_streak, current_loss_streak
    global highest_win_streak, highest_loss_streak, recent_outcome_logs

    with state_lock:
        if is_win:
            total_wins += 1
            current_win_streak += 1
            current_loss_streak = 0
            if current_win_streak > highest_win_streak:
                highest_win_streak = current_win_streak
        else:
            total_losses += 1
            current_loss_streak += 1
            current_win_streak = 0
            if current_loss_streak > highest_loss_streak:
                highest_loss_streak = current_loss_streak

        recent_outcome_logs.append({
            "period": format_period_display(issue_str),
            "pred": pending_prediction or "-",
            "outcome": "WIN" if is_win else "LOSS",
            "time": datetime.now(DHAKA_TZ).strftime("%I:%M %p"),
        })
        recent_outcome_logs = recent_outcome_logs[-20:]
        save_persistent_data_locked()


def reset_all_stats():
    global total_signals, total_wins, total_losses, recent_outcome_logs
    global current_win_streak, current_loss_streak, highest_win_streak, highest_loss_streak
    with state_lock:
        total_signals = 0
        total_wins = 0
        total_losses = 0
        current_win_streak = 0
        current_loss_streak = 0
        highest_win_streak = 0
        highest_loss_streak = 0
        recent_outcome_logs = []
        save_persistent_data_locked()


# ==========================================
# API & CLASSIC 4-MARKET PATTERN ENGINE
# ==========================================

def fetch_history():
    global last_history_cache
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }

    try:
        response = HTTP_SESSION.get(API_URL, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()

            list_data = None
            if isinstance(data, dict):
                raw_data = data.get("data")
                if isinstance(raw_data, dict):
                    list_data = raw_data.get("list")
                elif isinstance(raw_data, list):
                    list_data = raw_data
                if not list_data:
                    list_data = data.get("list")
            elif isinstance(data, list):
                list_data = data

            if list_data:
                history = []
                for item in reversed(list_data):
                    if not isinstance(item, dict):
                        continue
                    issue_number = str(item.get("issueNumber") or item.get("issue") or "")
                    raw_num = item.get("number") if item.get("number") is not None else item.get("result", 0)
                    try:
                        number = int(raw_num)
                    except (ValueError, TypeError):
                        number = 0
                    if issue_number:
                        history.append((issue_number, number))
                if history:
                    with state_lock:
                        last_history_cache = list(history)
                return history
    except Exception as e:
        logging.error(f"API Fetch Error: {e}")

    with state_lock:
        return list(last_history_cache)


def determine_big_small(number):
    return "BIG" if number >= 5 else "SMALL"


def _opposite(side):
    return "SMALL" if side == "BIG" else "BIG"


def _pred_zigzag_market(outcomes, idx):
    if idx < 2:
        return None
    if outcomes[idx - 1] != outcomes[idx - 2]:
        return _opposite(outcomes[idx - 1])
    return None


def _pred_trend_market(outcomes, idx):
    if idx < 2:
        return None
    if outcomes[idx - 1] == outcomes[idx - 2]:
        return outcomes[idx - 1]
    return None


def _pred_flow_market(outcomes, idx):
    if idx < 3:
        return None
    if idx >= 4 and outcomes[idx - 1] == outcomes[idx - 2] and outcomes[idx - 3] == outcomes[idx - 4]:
        return _opposite(outcomes[idx - 1])
    if outcomes[idx - 2] == outcomes[idx - 3] and outcomes[idx - 1] != outcomes[idx - 2]:
        return outcomes[idx - 1]
    return None


def _pred_markov_market(outcomes, idx):
    if idx < 2:
        return None
    last_side = outcomes[idx - 1]
    big_to_big = big_to_small = small_to_big = small_to_small = 0
    for i in range(1, idx):
        prev, curr = outcomes[i - 1], outcomes[i]
        if prev == "BIG":
            if curr == "BIG":
                big_to_big += 1
            else:
                big_to_small += 1
        else:
            if curr == "BIG":
                small_to_big += 1
            else:
                small_to_small += 1

    if last_side == "BIG":
        tot = big_to_big + big_to_small
        if tot == 0:
            return None
        return "BIG" if big_to_big >= big_to_small else "SMALL"
    else:
        tot = small_to_big + small_to_small
        if tot == 0:
            return None
        return "BIG" if small_to_big >= small_to_small else "SMALL"


MARKET_DETECTORS = {
    "ZIGZAG": _pred_zigzag_market,
    "TREND": _pred_trend_market,
    "FLOW": _pred_flow_market,
    "MARKOV": _pred_markov_market,
}


def analyze_patterns(history):
    global active_market_mode, last_market_tag, pending_confidence

    if not history:
        with state_lock:
            active_market_mode = "FLOW"
            last_market_tag = "Classic Flow"
            pending_confidence = 74
        return "BIG", 74, "Classic Flow"

    outcomes = [determine_big_small(n) for _, n in history]
    n = len(outcomes)

    with state_lock:
        preferred = forced_market_mode

    if n < 3:
        pred = _opposite(outcomes[-1])
        with state_lock:
            active_market_mode = "ZIGZAG"
            last_market_tag = "Alternating Rhythm"
            pending_confidence = 75
        return pred, 75, "Alternating Rhythm"

    recent_slice = outcomes[-8:]
    alt_ratio = (
        sum(1 for a, b in zip(recent_slice, recent_slice[1:]) if a != b)
        / (len(recent_slice) - 1)
    )

    if alt_ratio >= 0.65:
        market_tag = "Choppy ZigZag"
    elif alt_ratio <= 0.35:
        market_tag = "Strong Trend"
    else:
        market_tag = "Smooth Flow"

    if preferred in MARKET_DETECTORS:
        det = MARKET_DETECTORS[preferred]
        p = det(outcomes, n)
        if p is None:
            p = _opposite(outcomes[-1]) if preferred == "ZIGZAG" else outcomes[-1]
        conf = min(92, max(68, int(65 + alt_ratio * 25)))
        with state_lock:
            active_market_mode = preferred
            last_market_tag = market_tag
            pending_confidence = conf
        return p, conf, market_tag

    lookback_start = max(3, n - 40)
    best_mode = "MARKOV"
    best_pred = None
    best_score = -1.0
    best_acc = 0.6

    for mode_name, detector_fn in MARKET_DETECTORS.items():
        hits = 0
        total = 0
        for j in range(lookback_start, n):
            p = detector_fn(outcomes, j)
            if p is not None:
                total += 1
                if p == outcomes[j]:
                    hits += 1

        accuracy = (hits / total) if total > 0 else 0.55
        weight = 0.0
        if mode_name == "ZIGZAG" and alt_ratio >= 0.65:
            weight += 0.14
        elif mode_name == "TREND" and alt_ratio <= 0.35:
            weight += 0.14
        elif mode_name == "FLOW" and 0.35 < alt_ratio < 0.65:
            weight += 0.10

        score = accuracy + weight
        candidate_pred = detector_fn(outcomes, n)
        if candidate_pred is not None and score > best_score:
            best_score = score
            best_acc = accuracy
            best_mode = mode_name
            best_pred = candidate_pred

    if best_pred is None:
        best_pred = _opposite(outcomes[-1]) if alt_ratio >= 0.5 else outcomes[-1]
        best_mode = "ZIGZAG" if alt_ratio >= 0.5 else "TREND"
        best_acc = 0.60

    conf = min(95, max(70, int(best_acc * 100)))
    with state_lock:
        active_market_mode = best_mode
        last_market_tag = market_tag
        pending_confidence = conf

    return best_pred, conf, market_tag


def get_next_issue_str(current_issue_str):
    try:
        return str(int(current_issue_str) + 1)
    except ValueError:
        return current_issue_str


def issue_to_int(issue):
    try:
        return int(issue)
    except (ValueError, TypeError):
        return None


def format_period_display(issue_str):
    if not issue_str:
        return "N/A"
    return issue_str[-5:] if len(issue_str) >= 5 else issue_str


def build_signal_text(
    target_issue_str, prediction, sig_num, conf_pct, m_tag,
    grp_progress=None, free_today_num=None, free_target_str=None, plan_label=None
):
    period_display = format_period_display(target_issue_str)
    with state_lock:
        mode_lbl = active_market_mode
    side_badge = "<b>BIG</b>" if prediction == "BIG" else "<b>SMALL</b>"

    if free_today_num is not None:
        tgt_part = f" (<b>{esc(free_target_str)}</b>)" if free_target_str else ""
        tier_line = f"Free Signal Today: <b>#{free_today_num}</b>{tgt_part}\n"
    elif plan_label:
        tier_line = f"Plan: <b>{esc(plan_label)}</b> (Live)\n"
    elif grp_progress:
        tier_line = f"Group Target: <b>{esc(grp_progress)}</b>\n"
    else:
        tier_line = "Classic Signal\n"

    return (
        "<b>WINGO 30S SIGNAL</b>\n\n"
        f"{tier_line}"
        f"Period: <b>{esc(period_display)}</b>  |  Signal: <b>#{sig_num}</b>\n"
        f"Prediction: {side_badge}  |  Accuracy: <b>{conf_pct}%</b>\n"
        f"Mode: <b>{esc(mode_lbl)}</b> ({esc(m_tag)})"
    )


def build_short_result_text(issue_str, is_win):
    period_display = format_period_display(issue_str)
    with state_lock:
        w_cnt = total_wins
        l_cnt = total_losses
        c_win = current_win_streak
        c_loss = current_loss_streak

    if is_win:
        return f"<b>WIN</b> | Period <b>{esc(period_display)}</b>\nWIN: <b>{w_cnt}</b> | Streak: <b>{c_win}</b>"
    else:
        return f"<b>LOSS</b> | Period <b>{esc(period_display)}</b>\nLOSS: <b>{l_cnt}</b> | Streak: <b>{c_loss}</b>"


def build_group_target_completed_report(gid, session_snap):
    t_win = session_snap.get("target_wins", 0)
    w_cnt = session_snap.get("wins", 0)
    l_cnt = session_snap.get("losses", 0)
    sig_cnt = session_snap.get("signals_sent", 0)
    max_step = session_snap.get("max_loss_step", 0)

    return (
        "<b>GROUP TARGET ACHIEVED</b>\n\n"
        f"Group: <b>{esc(gid)}</b>\n"
        f"Target: <b>{t_win} WIN</b>\n"
        f"Signals: <b>{sig_cnt}</b> | WIN: <b>{w_cnt}</b> | LOSS: <b>{l_cnt}</b>\n"
        f"Max Step: <b>{max_step}</b>"
    )


def build_free_target_completed_report(f_target, f_wins, f_losses, f_sigs_today):
    return (
        "<b>FREE SIGNAL TARGET ACHIEVED</b>\n\n"
        f"Target: <b>{f_target} WIN</b> | Free Today: <b>{f_sigs_today}</b>\n"
        f"WIN: <b>{f_wins}</b> | LOSS: <b>{f_losses}</b>"
    )


def _safe_send_message(cid, text, reply_markup=None):
    ok = send_msg(cid, text, reply_markup=reply_markup)
    if not ok:
        with state_lock:
            admin_signal_chats.discard(str(cid))
    return ok


def send_signal_to_chat(
    chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag,
    grp_progress=None, free_today_num=None, free_target_str=None, plan_label=None
):
    cid = str(chat_id).strip()
    message = build_signal_text(
        target_issue_str, prediction, sig_num, conf_pct, m_tag,
        grp_progress=grp_progress, free_today_num=free_today_num,
        free_target_str=free_target_str, plan_label=plan_label,
    )
    return _safe_send_message(cid, message)


def _get_active_groups_locked():
    active_grps = []
    for gid in managed_group_ids:
        s = _ensure_group_session_locked(gid)
        if s.get("status", "RUNNING") == "RUNNING":
            active_grps.append(gid)
    return active_grps


def _get_running_subscriber_channels_locked():
    result = []
    for cid, is_run in user_channel_running.items():
        if not is_run:
            continue
        owner_id = channel_owner_map.get(cid)
        if not owner_id:
            continue
        if owner_id in banned_users:
            continue
        if cid not in user_owned_channels.get(owner_id, []):
            continue
        active = bool(user_sub_active.get(owner_id, False))
        s_key = user_sub_key.get(owner_id)
        p_title = SUBSCRIPTION_PLANS[s_key]["name"] if (active and s_key in SUBSCRIPTION_PLANS) else "Free"
        result.append((cid, p_title))
    return result


def _is_free_target_reached_locked():
    if free_signal_target_wins is None:
        return False
    return int(free_signal_wins_today) >= int(free_signal_target_wins)


def send_instant_signal_to_group(gid, force_count=True):
    g = str(gid).strip()
    history = fetch_history()
    if not history:
        _safe_send_message(g, "API থেকে এখন ডেটা পাওয়া যাচ্ছে না।")
        return False

    issue_number, _ = history[-1]
    next_issue = get_next_issue_str(issue_number)
    pred, conf_pct, m_tag = analyze_patterns(history)

    with state_lock:
        s = _ensure_group_session_locked(g)
        if s.get("status") != "RUNNING":
            return False
        if force_count:
            s["signals_sent"] = s.get("signals_sent", 0) + 1
            s["active_signal_counted"] = True
        sig_num = max(1, s.get("signals_sent", 1))
        t_win = s.get("target_wins")
        w_cnt = s.get("wins", 0)
        prog = f"{w_cnt}/{t_win} WIN" if t_win else None

    return send_signal_to_chat(g, next_issue, pred, sig_num, conf_pct, m_tag, grp_progress=prog)


def send_instant_signal_to_subscriber_channel(cid, plan_title="Pro"):
    history = fetch_history()
    if not history:
        return False
    issue_number, _ = history[-1]
    next_issue = get_next_issue_str(issue_number)
    pred, conf_pct, m_tag = analyze_patterns(history)
    with state_lock:
        sig_num = max(1, total_signals + 1)
    return send_signal_to_chat(cid, next_issue, pred, sig_num, conf_pct, m_tag, plan_label=plan_title)


def broadcast_paid_and_admin_signals(target_issue_str, prediction, conf_pct, m_tag):
    global total_signals, owner_free_signals_today, free_signal_active_counted
    with state_lock:
        _sync_daily_free_counter_locked()
        engine_on = bool(admin_signal_broadcast_enabled)

        active_grps = _get_active_groups_locked() if engine_on else []
        sub_channels = _get_running_subscriber_channels_locked()
        free_on = engine_on and bool(free_signal_mode_enabled) and (not _is_free_target_reached_locked())

        free_users = []
        if free_on:
            free_users = [
                uid for uid in all_known_users
                if uid not in banned_users and not is_admin_id(uid)
            ]

        if not active_grps and not sub_channels and not free_users:
            return

        total_signals += 1
        sig_num = total_signals

        cur_free_today = None
        free_target_str = None
        if free_on and free_users:
            owner_free_signals_today += 1
            free_signal_active_counted = True
            cur_free_today = owner_free_signals_today
            if free_signal_target_wins:
                free_target_str = f"{free_signal_wins_today}/{free_signal_target_wins} WIN"

        grp_payload = []
        for gid in active_grps:
            s = _ensure_group_session_locked(gid)
            s["signals_sent"] = s.get("signals_sent", 0) + 1
            s["active_signal_counted"] = True
            t_win = s.get("target_wins")
            w_cnt = s.get("wins", 0)
            prog = f"{w_cnt}/{t_win} WIN" if t_win else None
            grp_payload.append((gid, s["signals_sent"], prog))

    for gid, g_sig_num, prog in grp_payload:
        send_signal_to_chat(gid, target_issue_str, prediction, g_sig_num, conf_pct, m_tag, grp_progress=prog)

    for ch_id, p_title in sub_channels:
        send_signal_to_chat(ch_id, target_issue_str, prediction, sig_num, conf_pct, m_tag, plan_label=p_title)

    if free_on and cur_free_today is not None:
        for uid in free_users:
            send_signal_to_chat(
                uid, target_issue_str, prediction, sig_num, conf_pct, m_tag,
                free_today_num=cur_free_today, free_target_str=free_target_str,
            )


def broadcast_results_for_active_recipients(issue_str, is_win):
    global free_signal_wins_today, free_signal_losses_today
    global free_signal_active_counted, free_signal_target_achieved_notified, free_signal_mode_enabled

    completed_reports = []
    free_done_report = None

    with state_lock:
        _sync_daily_free_counter_locked()
        engine_on = bool(admin_signal_broadcast_enabled)

        active_grps = _get_active_groups_locked() if engine_on else []
        sub_channels = _get_running_subscriber_channels_locked()
        free_on = engine_on and bool(free_signal_mode_enabled)

        free_users = []
        if free_on:
            free_users = [
                uid for uid in all_known_users
                if uid not in banned_users and not is_admin_id(uid)
            ]

        if free_signal_active_counted:
            free_signal_active_counted = False
            if is_win:
                free_signal_wins_today += 1
            else:
                free_signal_losses_today += 1

            if (
                free_signal_target_wins is not None
                and int(free_signal_wins_today) >= int(free_signal_target_wins)
                and not free_signal_target_achieved_notified
            ):
                free_signal_target_achieved_notified = True
                free_signal_mode_enabled = False
                free_done_report = build_free_target_completed_report(
                    free_signal_target_wins, free_signal_wins_today,
                    free_signal_losses_today, owner_free_signals_today,
                )

        grp_updates = []
        for gid in active_grps:
            s = _ensure_group_session_locked(gid)
            if not s.get("active_signal_counted", False):
                continue
            s["active_signal_counted"] = False
            if is_win:
                s["wins"] = s.get("wins", 0) + 1
                s["current_loss_step"] = 0
            else:
                s["losses"] = s.get("losses", 0) + 1
                next_step = s.get("current_loss_step", 0) + 1
                s["current_loss_step"] = next_step
                if next_step > s.get("max_loss_step", 0):
                    s["max_loss_step"] = next_step

            t_win = s.get("target_wins")
            reached = bool(t_win is not None and int(t_win) > 0 and s["wins"] >= int(t_win))
            if reached:
                s["status"] = "ACHIEVED"
                snap = dict(s)
                completed_reports.append((gid, snap))
            grp_updates.append((gid, reached))

    short_msg = build_short_result_text(issue_str, is_win)

    for gid, _ in grp_updates:
        _safe_send_message(gid, short_msg)

    for gid, snap in completed_reports:
        rep_text = build_group_target_completed_report(gid, snap)
        _safe_send_message(gid, rep_text)
        for aid in ADMIN_IDS:
            _safe_send_message(str(aid), rep_text)

    for ch_id, _ in sub_channels:
        _safe_send_message(ch_id, short_msg)

    if free_on:
        for uid in free_users:
            _safe_send_message(uid, short_msg)
            if free_done_report:
                _safe_send_message(uid, free_done_report)

    if free_done_report:
        for aid in ADMIN_IDS:
            _safe_send_message(str(aid), free_done_report)


# ==========================================
# HANDLERS
# ==========================================

def _parse_referrer_from_start_text(text):
    if not text:
        return None
    parts = text.strip().split(maxsplit=1)
    if len(parts) < 2:
        return None
    payload = parts[1].strip()
    if payload.startswith("ref_"):
        raw_id = payload[4:].strip()
        if raw_id.isdigit():
            return int(raw_id)
    return None


@bot.message_handler(commands=["start"])
def handle_start_command(message):
    try:
        user_obj = message.from_user
        if not guard_not_banned(message, is_callback=False):
            return

        uid = int(user_obj.id) if user_obj else int(message.chat.id)
        is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
        register_user_identity(user_obj)
        react_to_message(message.chat.id, message.message_id, "🎉")

        if is_group:
            cid_str = str(message.chat.id).strip()
            ch_title = getattr(message.chat, "title", None) or cid_str
            if cid_str.startswith("-100"):
                if is_admin_user(user_obj):
                    with state_lock:
                        bot_added_channels.add(cid_str)
                        channel_titles[cid_str] = ch_title
                        if cid_str not in managed_group_ids:
                            managed_group_ids.append(cid_str)
                        _ensure_group_session_locked(cid_str)
                        save_persistent_data_locked()
                else:
                    owner_uid = _resolve_channel_owner_from_chat(cid_str, user_obj)
                    if owner_uid:
                        attach_channel_to_owner(cid_str, ch_title, owner_uid)
            if is_admin_user(user_obj):
                send_msg(
                    message.chat.id,
                    f"স্বাগতম অ্যাডমিন <b>{esc(format_user_display_name(user_obj))}</b>!\n\nচ্যানেল/গ্রুপ <b>{esc(ch_title)}</b> যুক্ত হয়েছে।",
                    reply_to_message_id=message.message_id,
                )
            return

        if user_obj:
            ref_from = _parse_referrer_from_start_text(message.text or "")
            if ref_from and int(ref_from) != int(uid):
                ensure_user_wallet(ref_from)
                with state_lock:
                    if int(uid) not in rewarded_referrals and int(uid) not in pending_referrer_of:
                        pending_referrer_of[int(uid)] = int(ref_from)
                        save_persistent_data_locked()

        if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=False):
            got_bonus = credit_referral_if_eligible(uid) if user_obj else False
            with state_lock:
                ref_b = int(REFERRAL_REWARD_COINS)
            bonus_note = f" (<b>+{ref_b}</b> রেফার বোনাস যুক্ত হয়েছে)" if got_bonus else ""
            send_single_short_welcome(message.chat.id, uid, bonus_note=bonus_note)
            return

        send_lock_prompt(message.chat.id, user_name=format_user_display_name(user_obj), reply_to_msg=message)
    except Exception as e:
        logging.error(f"handle_start_command error: {e}")
        send_msg(message.chat.id, "স্বাগতম বন্ধু! আবার /start পাঠান।", reply_markup=get_main_reply_keyboard())


@bot.message_handler(commands=["gift"])
def handle_gift_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "🎁")
    if not check_access_allowed(message, is_callback=False):
        return
    prompt_user_gift_code(message.chat.id, uid)


@bot.message_handler(commands=["support"])
def handle_support_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "❤️")
    if not check_access_allowed(message, is_callback=False):
        return
    send_msg(
        message.chat.id,
        build_admin_support_message(uid),
        reply_markup=get_support_markup(),
        reply_to_message_id=message.message_id,
    )


@bot.message_handler(commands=["refer"])
def handle_refer_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "🚀")
    if not check_access_allowed(message, is_callback=False):
        return
    send_msg(
        message.chat.id,
        build_my_plan_text(uid),
        reply_markup=get_main_reply_keyboard(),
        reply_to_message_id=message.message_id,
    )


@bot.message_handler(commands=["coins"])
def handle_coins_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "🪙")
    if not check_access_allowed(message, is_callback=False):
        return
    send_msg(
        message.chat.id,
        build_my_plan_text(uid),
        reply_markup=get_main_reply_keyboard(),
        reply_to_message_id=message.message_id,
    )


@bot.message_handler(commands=["buycoins"])
def handle_buycoins_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "💳")
    if not check_access_allowed(message, is_callback=False):
        return
    start_buy_coins_flow(message.chat.id, uid)


@bot.message_handler(commands=["stats"])
def handle_stats_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "🔥")
    if not check_access_allowed(message, is_callback=False):
        return
    send_msg(
        message.chat.id,
        format_stats_block(),
        reply_markup=get_main_reply_keyboard(),
        reply_to_message_id=message.message_id,
    )


@bot.message_handler(content_types=["photo"])
def handle_photo_for_coin_buy(message):
    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    react_to_message(message.chat.id, message.message_id, "📸")
    if not check_access_allowed(message, is_callback=False):
        return

    with state_lock:
        sess = coin_buy_sessions.get(uid)
        if not sess or sess.get("step") != "WAITING_SCREENSHOT":
            return
        best_photo = message.photo[-1]
        sess["photo_file_id"] = best_photo.file_id
        sess["step"] = "WAITING_NUMBER"

    send_msg(
        message.chat.id,
        "স্ক্রিনশট গ্রহণ করা হয়েছে বন্ধু।\n\nএবার যে নাম্বার থেকে টাকা পাঠিয়েছেন, সেই নাম্বারটি লিখে পাঠান।",
        reply_markup=get_main_reply_keyboard(),
        reply_to_message_id=message.message_id,
    )


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_text_and_menu(message):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled
    global free_signal_target_wins, free_signal_wins_today, free_signal_losses_today, free_signal_target_achieved_notified
    global BKASH_NUMBER, NAGAD_NUMBER, SUPPORT_USERNAME, SUPPORT_PHONE
    global COINS_PER_UNIT, BDT_PER_UNIT, FREE_CHANNEL_LIMIT, DAILY_BONUS_COINS, REFERRAL_REWARD_COINS
    global coin_req_counter

    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return

    txt = (message.text or "").strip()
    user_obj = message.from_user
    uid = int(user_obj.id) if user_obj else int(message.chat.id)
    register_user_identity(user_obj)

    if is_admin_user(user_obj) and txt.lower().startswith("/admnmahadi"):
        react_to_message(message.chat.id, message.message_id, "⚡")
        if txt.split()[0].lower() == SECRET_ADMIN_COMMAND.lower():
            with state_lock:
                admin_input_sessions.pop(uid, None)
                admin_signal_chats.add(str(uid))
            send_msg(
                message.chat.id,
                build_secret_admin_panel_text(uid),
                reply_markup=get_secret_admin_markup(),
                reply_to_message_id=message.message_id,
            )
        return

    react_to_message(message.chat.id, message.message_id, "🔥")

    # Admin interactive settings flows
    if is_admin_user(user_obj):
        with state_lock:
            adm_sess = admin_input_sessions.get(uid)

        if adm_sess:
            act = adm_sess.get("action")

            if act == "EDIT_BKASH":
                val = txt.strip()
                if len(val) < 6:
                    send_msg(message.chat.id, "সঠিক বিকাশ নাম্বার লিখুন।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    BKASH_NUMBER = val
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"বিকাশ নাম্বার আপডেট হয়েছে: <b>{esc(val)}</b>",
                    reply_markup=get_wallet_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_NAGAD":
                val = txt.strip()
                if len(val) < 6:
                    send_msg(message.chat.id, "সঠিক নগদ নাম্বার লিখুন।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    NAGAD_NUMBER = val
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"নগদ নাম্বার আপডেট হয়েছে: <b>{esc(val)}</b>",
                    reply_markup=get_wallet_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_SUP_USER":
                val = txt.strip()
                if not val.startswith("@"):
                    val = "@" + val.lstrip("@")
                if len(val) < 3:
                    send_msg(message.chat.id, "সঠিক সাপোর্ট ইউজারনেম লিখুন (যেমন: @ONR_DARK_AI)।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    SUPPORT_USERNAME = val
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"সাপোর্ট ইউজারনেম আপডেট হয়েছে: {esc(val)}",
                    reply_markup=get_support_rate_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_SUP_PHONE":
                val = txt.strip()
                if len(val) < 5:
                    send_msg(message.chat.id, "সঠিক সাপোর্ট নাম্বার লিখুন।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    SUPPORT_PHONE = val
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"সাপোর্ট নাম্বার আপডেট হয়েছে: <b>{esc(val)}</b>",
                    reply_markup=get_support_rate_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_COIN_RATE":
                parts = txt.replace(",", " ").split()
                if len(parts) != 2:
                    send_msg(
                        message.chat.id,
                        "দুটি সংখ্যা স্পেস দিয়ে লিখুন: কয়েন টাকা\nযেমন: 100 10",
                        reply_to_message_id=message.message_id,
                    )
                    return
                try:
                    c_u = int(parts[0])
                    b_u = float(parts[1])
                    if c_u <= 0 or b_u <= 0:
                        raise ValueError()
                except ValueError:
                    send_msg(message.chat.id, "সঠিক সংখ্যা লিখুন (যেমন: 100 10)।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    COINS_PER_UNIT = c_u
                    BDT_PER_UNIT = b_u
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"কয়েন রেট আপডেট হয়েছে: <b>{c_u} Coins = {b_u:g} Taka</b>",
                    reply_markup=get_support_rate_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_FREE_LIMIT":
                parts = txt.replace(",", " ").split()
                if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                    send_msg(
                        message.chat.id,
                        "দুটি সংখ্যা স্পেস দিয়ে লিখুন: ফ্রি_চ্যানেল_লিমিট ডেইলি_বোনাস\nযেমন: 1 20",
                        reply_to_message_id=message.message_id,
                    )
                    return
                fl_val = max(1, int(parts[0]))
                db_val = max(0, int(parts[1]))
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    FREE_CHANNEL_LIMIT = fl_val
                    DAILY_BONUS_COINS = db_val
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"আপডেট হয়েছে!\nফ্রি চ্যানেল লিমিট: <b>{fl_val}</b> | ডেইলি বোনাস: <b>{db_val} Coins</b>",
                    reply_markup=get_support_rate_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_REFER_BONUS":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit():
                    send_msg(message.chat.id, "সঠিক কয়েন সংখ্যা লিখুন (যেমন: 50)।", reply_to_message_id=message.message_id)
                    return
                ref_val = max(0, int(cleaned))
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    REFERRAL_REWARD_COINS = ref_val
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"রেফার বোনাস আপডেট হয়েছে: <b>+{ref_val} Coins</b>",
                    reply_markup=get_support_rate_settings_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_SUB_PRICE":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    send_msg(message.chat.id, "সঠিক কয়েন প্রাইস সংখ্যায় লিখুন (যেমন: 100)।", reply_to_message_id=message.message_id)
                    return
                new_price = int(cleaned)
                p_key = adm_sess.get("plan_key")
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if p_key in SUBSCRIPTION_PLANS:
                        SUBSCRIPTION_PLANS[p_key]["price_coins"] = new_price
                        p_name = SUBSCRIPTION_PLANS[p_key]["name"]
                    else:
                        p_name = p_key
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"<b>{esc(p_name)}</b> প্রাইস আপডেট হয়েছে: <b>{new_price} Coins</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "EDIT_SUB_LIMIT":
                cleaned = txt.replace(",", "").strip().lower()
                if cleaned in ("inf", "unlimited", "আনলিমিটেড", "999999"):
                    new_lim = 999999
                elif cleaned.isdigit() and int(cleaned) > 0:
                    new_lim = int(cleaned)
                else:
                    send_msg(message.chat.id, "সঠিক চ্যানেল সংখ্যা লিখুন (যেমন: 3 বা unlimited)।", reply_to_message_id=message.message_id)
                    return
                p_key = adm_sess.get("plan_key")
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if p_key in SUBSCRIPTION_PLANS:
                        SUBSCRIPTION_PLANS[p_key]["max_channels"] = new_lim
                        for u_id, u_pk in user_sub_key.items():
                            if u_pk == p_key:
                                user_sub_max_channels[u_id] = new_lim
                        p_name = SUBSCRIPTION_PLANS[p_key]["name"]
                    else:
                        p_name = p_key
                    save_persistent_data_locked()
                lim_disp = "Unlimited" if new_lim >= 999999 else str(new_lim)
                send_msg(
                    message.chat.id,
                    f"<b>{esc(p_name)}</b> চ্যানেল লিমিট আপডেট হয়েছে: <b>{esc(lim_disp)}</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "ADD_GROUP":
                cand = txt.strip()
                if not cand.startswith("-100") or not cand[4:].isdigit():
                    send_msg(message.chat.id, "সঠিক -100 গ্রুপ চ্যাট আইডি দিন।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if cand not in managed_group_ids:
                        managed_group_ids.append(cand)
                    _ensure_group_session_locked(cand)
                    engine_is_on = bool(admin_signal_broadcast_enabled)
                    save_persistent_data_locked()

                send_msg(
                    message.chat.id,
                    f"গ্রুপ যুক্ত হয়েছে: <b>{esc(cand)}</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                if engine_is_on:
                    send_instant_signal_to_group(cand, force_count=True)
                return

            if act == "REMOVE_GROUP":
                cand = txt.strip()
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    existed = cand in managed_group_ids
                    if cand in managed_group_ids:
                        managed_group_ids.remove(cand)
                    group_target_sessions.pop(cand, None)
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"গ্রুপ রিমুভ হয়েছে: <b>{esc(cand)}</b>" if existed else f"<b>{esc(cand)}</b> পাওয়া যায়নি।",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "SET_TARGET_GROUP":
                cand = txt.strip()
                if not cand.startswith("-100") or not cand[4:].isdigit():
                    send_msg(message.chat.id, "সঠিক -100 গ্রুপ চ্যাট আইডি দিন।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    if cand not in managed_group_ids:
                        managed_group_ids.append(cand)
                    _ensure_group_session_locked(cand)
                    admin_input_sessions[uid] = {"action": "SET_TARGET_WINS", "gid": cand}
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"Group: <b>{esc(cand)}</b>\n\nকত <b>WIN</b> টার্গেট সেট করবেন সংখ্যায় লিখুন (যেমন: 5)।",
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "SET_TARGET_WINS":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    send_msg(message.chat.id, "সঠিক WIN টার্গেট সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                    return
                target_w = int(cleaned)
                gid = adm_sess.get("gid")
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if gid not in managed_group_ids:
                        managed_group_ids.append(gid)
                    group_target_sessions[gid] = {
                        "target_wins": target_w,
                        "wins": 0,
                        "losses": 0,
                        "signals_sent": 0,
                        "active_signal_counted": False,
                        "current_loss_step": 0,
                        "max_loss_step": 0,
                        "status": "RUNNING",
                    }
                    engine_is_on = bool(admin_signal_broadcast_enabled)
                    save_persistent_data_locked()

                send_msg(
                    message.chat.id,
                    f"টার্গেট সেট হয়েছে: Group <b>{esc(gid)}</b> → <b>{target_w} WIN</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                if engine_is_on:
                    send_instant_signal_to_group(gid, force_count=True)
                return

            if act == "SET_FREE_TARGET":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    send_msg(message.chat.id, "ফ্রি সিগন্যালের সঠিক WIN টার্গেট সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                    return
                f_win = int(cleaned)
                with state_lock:
                    _sync_daily_free_counter_locked()
                    admin_input_sessions.pop(uid, None)
                    free_signal_target_wins = f_win
                    free_signal_wins_today = 0
                    free_signal_losses_today = 0
                    free_signal_target_achieved_notified = False
                    free_signal_mode_enabled = True
                    save_persistent_data_locked()

                send_msg(
                    message.chat.id,
                    f"ফ্রি সিগন্যাল টার্গেট সেট হয়েছে: <b>{f_win} WIN</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "USER_LOOKUP":
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                send_msg(
                    message.chat.id,
                    build_user_lookup_report(txt),
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "BAN_USER_ID":
                if not txt.isdigit():
                    send_msg(message.chat.id, "সঠিক সংখ্যায় User ID লিখুন।", reply_to_message_id=message.message_id)
                    return
                target_uid = int(txt)
                if is_admin_id(target_uid):
                    send_msg(message.chat.id, "অ্যাডমিনকে ব্যান করা যাবে না।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions[uid] = {"action": "BAN_USER_REASON", "target_uid": target_uid}
                send_msg(message.chat.id, f"User <b>{target_uid}</b>\n\nব্যানের রিজন (Reason) লিখে পাঠান।", reply_to_message_id=message.message_id)
                return

            if act == "BAN_USER_REASON":
                target_uid = int(adm_sess.get("target_uid"))
                reason_txt = txt.strip() or "নিয়ম ভঙ্গ"
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    banned_users[target_uid] = {
                        "reason": reason_txt,
                        "banned_at": datetime.now(DHAKA_TZ).strftime("%Y-%m-%d %H:%M"),
                    }
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"ব্যান সম্পন্ন: User <b>{target_uid}</b>\nকারণ: <b>{esc(reason_txt)}</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                _safe_send_message(target_uid, f"আপনার অ্যাকাউন্ট ব্যান করা হয়েছে।\n\nকারণ: <b>{esc(reason_txt)}</b>")
                return

            if act == "UNBAN_USER_ID":
                if not txt.isdigit():
                    send_msg(message.chat.id, "সঠিক সংখ্যায় User ID লিখুন।", reply_to_message_id=message.message_id)
                    return
                target_uid = int(txt)
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    existed = banned_users.pop(target_uid, None) is not None
                    if existed:
                        save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"আনব্যান সম্পন্ন: <b>{target_uid}</b>" if existed else f"<b>{target_uid}</b> ব্যান লিস্টে নেই।",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                if existed:
                    _safe_send_message(
                        target_uid,
                        "অভিনন্দন বন্ধু! আপনার অ্যাকাউন্ট আনব্যান করা হয়েছে।\n\nআবার সব সেবা উপভোগ করতে /start লিখুন।",
                        reply_markup=get_main_reply_keyboard(),
                    )
                return

            if act == "REJECT_REASON":
                req_id = adm_sess.get("req_id")
                reason_txt = txt.strip() or "পেমেন্ট যাচাই করা যায়নি"
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    req_data = pending_coin_requests.pop(req_id, None)
                if not req_data:
                    send_msg(
                        message.chat.id,
                        "এই রিকোয়েস্টটি আগেই প্রসেস করা হয়েছে।",
                        reply_markup=get_secret_admin_markup(),
                        reply_to_message_id=message.message_id,
                    )
                    return
                target_uid = int(req_data["user_id"])
                send_msg(
                    message.chat.id,
                    f"Rejected <b>{esc(req_id)}</b> (<b>{target_uid}</b>)\nকারণ: <b>{esc(reason_txt)}</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                _safe_send_message(
                    target_uid,
                    f"ডিপোজিট রিকোয়েস্ট (<b>{esc(req_id)}</b>) রিজেক্ট করা হয়েছে।\n\nকারণ: <b>{esc(reason_txt)}</b>\nসাপোর্ট: {esc(SUPPORT_USERNAME)}",
                )
                return

            if act == "GIFT_CREATE_CODE":
                code_str = txt.strip().upper().replace(" ", "")
                if len(code_str) < 2:
                    send_msg(message.chat.id, "কমপক্ষে ২ অক্ষরের গিফট কোড লিখুন।", reply_to_message_id=message.message_id)
                    return
                with state_lock:
                    admin_input_sessions[uid] = {"action": "GIFT_CREATE_BONUS", "code": code_str}
                send_msg(message.chat.id, f"Code: <b>{esc(code_str)}</b>\n\nকত <b>Coins</b> বোনাস দেবেন সংখ্যায় লিখুন।", reply_to_message_id=message.message_id)
                return

            if act == "GIFT_CREATE_BONUS":
                if not txt.isdigit() or int(txt) <= 0:
                    send_msg(message.chat.id, "সঠিক কয়েন সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                    return
                bonus_val = int(txt)
                code_str = adm_sess.get("code")
                with state_lock:
                    admin_input_sessions[uid] = {"action": "GIFT_CREATE_MAX", "code": code_str, "bonus": bonus_val}
                send_msg(message.chat.id, f"Code: <b>{esc(code_str)}</b> (<b>+{bonus_val}c</b>)\n\nকতজন ব্যবহার করতে পারবে সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                return

            if act == "GIFT_CREATE_MAX":
                if not txt.isdigit() or int(txt) <= 0:
                    send_msg(message.chat.id, "সঠিক ম্যাক্স ক্লেইম সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                    return
                max_c = int(txt)
                code_str = adm_sess.get("code")
                bonus_val = int(adm_sess.get("bonus"))
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    gift_codes[code_str] = {"bonus_coins": bonus_val, "max_claims": max_c, "claimed_by": set()}
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"Gift Code তৈরি হয়েছে: <b>{esc(code_str)}</b> → <b>+{bonus_val} Coins</b> (<b>{max_c}</b> users)",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "GIFT_DELETE_CODE":
                code_str = txt.strip().upper()
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    existed = gift_codes.pop(code_str, None) is not None
                    if existed:
                        save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"Deleted: <b>{esc(code_str)}</b>" if existed else f"<b>{esc(code_str)}</b> পাওয়া যায়নি।",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

            if act == "ADJUST_COINS_UID":
                if not txt.isdigit():
                    send_msg(message.chat.id, "সঠিক সংখ্যায় User ID লিখুন।", reply_to_message_id=message.message_id)
                    return
                target_uid = int(txt)
                ensure_user_wallet(target_uid)
                with state_lock:
                    admin_input_sessions[uid] = {"action": "ADJUST_COINS_AMT", "target_uid": target_uid}
                send_msg(message.chat.id, f"User <b>{target_uid}</b>\n\nকত কয়েন যোগ বা বিয়োগ করবেন লিখুন (যেমন: 50 বা -20)।", reply_to_message_id=message.message_id)
                return

            if act == "ADJUST_COINS_AMT":
                try:
                    delta_c = int(txt.replace(",", "").strip())
                except ValueError:
                    send_msg(message.chat.id, "সঠিক পূর্ণসংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                    return
                target_uid = int(adm_sess.get("target_uid"))
                ensure_user_wallet(target_uid)
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    new_bal = max(0, user_coins.get(target_uid, 0) + delta_c)
                    user_coins[target_uid] = new_bal
                    save_persistent_data_locked()
                send_msg(
                    message.chat.id,
                    f"কয়েন আপডেট হয়েছে: <b>{target_uid}</b> → <b>{new_bal} Coins</b>",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                _safe_send_message(target_uid, f"আপনার কয়েন ব্যালেন্স আপডেট হয়েছে: <b>{new_bal} Coins</b>")
                return

            if act == "BROADCAST_MSG":
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    recipients = [u for u in all_known_users if u not in banned_users]
                sent_ok = 0
                for ru in recipients:
                    if _safe_send_message(ru, f"<b>নোটিস</b>\n\n{esc(txt)}"):
                        sent_ok += 1
                send_msg(
                    message.chat.id,
                    f"ব্রডকাস্ট সম্পন্ন হয়েছে (<b>{sent_ok}</b> জন ইউজার)।",
                    reply_markup=get_secret_admin_markup(),
                    reply_to_message_id=message.message_id,
                )
                return

    # Coin transfer flow
    with state_lock:
        tr_sess = transfer_coin_sessions.get(uid)

    if tr_sess:
        tr_step = tr_sess.get("step")
        if tr_step == "WAITING_UID":
            if not txt.isdigit():
                send_msg(message.chat.id, "সঠিক সংখ্যায় Receiver User ID লিখুন বন্ধু।", reply_to_message_id=message.message_id)
                return
            rec_uid = int(txt)
            if rec_uid == uid:
                send_msg(message.chat.id, "নিজের ID-তে কয়েন ট্রান্সফার করা যাবে না বন্ধু।", reply_to_message_id=message.message_id)
                return
            ensure_user_wallet(rec_uid)
            with state_lock:
                transfer_coin_sessions[uid] = {"step": "WAITING_AMT", "rec_uid": rec_uid}
            send_msg(
                message.chat.id,
                f"প্রাপক: <b>{esc(get_user_name(rec_uid))}</b> (<b>{rec_uid}</b>)\n\nকত <b>Coins</b> পাঠাতে চান সংখ্যায় লিখুন।",
                reply_to_message_id=message.message_id,
            )
            return

        if tr_step == "WAITING_AMT":
            cleaned = txt.replace(",", "").strip()
            if not cleaned.isdigit() or int(cleaned) <= 0:
                send_msg(message.chat.id, "সঠিক কয়েন সংখ্যা লিখুন (যেমন: 20)।", reply_to_message_id=message.message_id)
                return
            amt = int(cleaned)
            rec_uid = int(tr_sess.get("rec_uid"))
            with state_lock:
                transfer_coin_sessions.pop(uid, None)
                cur_bal = user_coins.get(uid, 0)
                if cur_bal < amt:
                    send_msg(
                        message.chat.id,
                        f"আপনার ব্যালেন্সে পর্যাপ্ত কয়েন নেই। আপনার আছে <b>{cur_bal} Coins</b>।",
                        reply_markup=get_main_reply_keyboard(),
                        reply_to_message_id=message.message_id,
                    )
                    return
                user_coins[uid] = cur_bal - amt
                user_coins[rec_uid] = user_coins.get(rec_uid, 0) + amt
                sender_new = user_coins[uid]
                rec_new = user_coins[rec_uid]
                save_persistent_data_locked()

            send_msg(
                message.chat.id,
                f"কয়েন পাঠানো সফল হয়েছে!\n\nপ্রাপক: <b>{esc(get_user_name(rec_uid))}</b> (<b>{rec_uid}</b>)\nপাঠানো কয়েন: <b>{amt} Coins</b>\nআপনার নতুন ব্যালেন্স: <b>{sender_new} Coins</b>",
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )
            _safe_send_message(
                rec_uid,
                f"আপনি কয়েন পেয়েছেন!\n\nপ্রেরক: <b>{esc(get_user_name(uid))}</b> (<b>{uid}</b>)\nপ্রাপ্ত কয়েন: <b>+{amt} Coins</b>\nআপনার নতুন ব্যালেন্স: <b>{rec_new} Coins</b>",
            )
            return

    with state_lock:
        awaiting_gift = uid in waiting_gift_code_users
        awaiting_calc = uid in waiting_calc_users

    if awaiting_gift:
        with state_lock:
            waiting_gift_code_users.discard(uid)
        ok, res_msg = redeem_gift_code_for_user(uid, txt)
        react_to_message(message.chat.id, message.message_id, "🎉" if ok else "😅")
        send_msg(message.chat.id, res_msg, reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        return

    if awaiting_calc:
        with state_lock:
            waiting_calc_users.discard(uid)
            cu = COINS_PER_UNIT
            bu = BDT_PER_UNIT
        low_t = txt.lower().replace(",", "").strip()
        is_coin_input = low_t.endswith("c") or low_t.endswith("coin") or low_t.endswith("coins")
        num_part = "".join(ch for ch in low_t if ch.isdigit() or ch == ".")
        try:
            val_num = float(num_part)
            if val_num <= 0:
                raise ValueError()
            if is_coin_input:
                bdt_val = calculate_bdt_for_coins(val_num)
                calc_msg = (
                    "<b>ক্যালকুলেটর ফলাফল</b>\n\n"
                    f"কয়েন: <b>{val_num:g} Coins</b>\n"
                    f"সমপরিমাণ টাকা: <b>{bdt_val:.2f} Taka</b>\n"
                    f"রেট: <b>{cu} Coins = {bu:g} Taka</b>"
                )
            else:
                coins_val = calculate_coins_for_bdt(val_num)
                calc_msg = (
                    "<b>ক্যালকুলেটর ফলাফল</b>\n\n"
                    f"টাকা: <b>{val_num:g} Taka</b>\n"
                    f"সমপরিমাণ কয়েন: <b>{coins_val:.0f} Coins</b>\n"
                    f"রেট: <b>{cu} Coins = {bu:g} Taka</b>"
                )
            send_msg(message.chat.id, calc_msg, reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        except Exception:
            send_msg(
                message.chat.id,
                "সঠিক সংখ্যা লিখুন বন্ধু (যেমন: 250 টাকার জন্য বা 150c কয়েনের জন্য)।",
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )
        return

    menu_buttons = {
        "🚀 START PREDICTION",
        "🔴 STOP PREDICTION",
        "📺 MY CHANNELS",
        "📊 SESSION REPORT",
        "👑 MY PLAN",
        "💎 PREMIUM PLANS",
        "💳 BUY COINS",
        "💸 SEND COINS",
        "🧮 COIN CALCULATOR",
        "🎛️ PATTERN MODE",
        "🎁 DAILY BONUS",
        "🎁 GIFT CODE",
        "👥 REFER & EARN",
        "👤 MY PROFILE",
        "⚡ LIVE PREVIEW",
        "📜 RECENT LOGS",
        "🩺 BOT STATUS",
        "💡 QUICK GUIDE",
        "📞 CONTACT SUPPORT",
    }

    if txt in menu_buttons:
        if not check_access_allowed(message, is_callback=False):
            return

        if txt == "🚀 START PREDICTION":
            _, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(uid)
            if not owned:
                send_msg(
                    message.chat.id,
                    f"প্ল্যান: <b>{esc(plan_title)}</b>\n\n"
                    "এখনো কোনো চ্যানেল যুক্ত হয়নি বন্ধু।\n"
                    "আপনার চ্যানেলের Administrators সেকশনে গিয়ে এই বটটিকে Admin অ্যাড করুন, তারপর আবার <b>🚀 START PREDICTION</b> চাপুন।",
                    reply_markup=get_active_subscriber_channel_markup(uid),
                    reply_to_message_id=message.message_id,
                )
                return

            allowed_owned = owned if max_ch >= 999999 else owned[:max_ch]
            with state_lock:
                for cid in allowed_owned:
                    user_channel_running[cid] = True
                save_persistent_data_locked()

            for cid in allowed_owned:
                send_instant_signal_to_subscriber_channel(cid, plan_title=plan_title)

            ch_names = ", ".join(esc(get_channel_display(c)) for c in allowed_owned)
            send_msg(
                message.chat.id,
                f"<b>Prediction Started!</b> ({esc(plan_title)})\n\n"
                f"Active Channels ({len(allowed_owned)}/{'∞' if max_ch >= 999999 else max_ch}):\n<b>{ch_names}</b>\n\n"
                "এখন থেকে প্রতি রাউন্ডে আপনার চ্যানেলে সিগন্যাল ও রেজাল্ট যাবে।",
                reply_markup=get_active_subscriber_channel_markup(uid),
                reply_to_message_id=message.message_id,
            )

        elif txt == "🔴 STOP PREDICTION":
            _, _, _, _, _, owned, _ = get_user_subscription_info(uid)
            with state_lock:
                for cid in owned:
                    user_channel_running[cid] = False
                save_persistent_data_locked()
            send_msg(
                message.chat.id,
                "<b>Prediction Stopped!</b>\n\nআপনার চ্যানেলে সিগন্যাল পাঠানো বন্ধ করা হয়েছে বন্ধু।",
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "📺 MY CHANNELS":
            send_msg(
                message.chat.id,
                build_my_channels_text(uid),
                reply_markup=get_active_subscriber_channel_markup(uid),
                reply_to_message_id=message.message_id,
            )

        elif txt == "📊 SESSION REPORT":
            send_msg(
                message.chat.id,
                format_stats_block(),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "👑 MY PLAN":
            send_msg(
                message.chat.id,
                build_my_plan_text(uid),
                reply_markup=get_active_subscriber_channel_markup(uid),
                reply_to_message_id=message.message_id,
            )

        elif txt == "💎 PREMIUM PLANS":
            send_msg(
                message.chat.id,
                build_premium_plans_text(uid),
                reply_markup=get_subscription_plans_markup(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "💳 BUY COINS":
            start_buy_coins_flow(message.chat.id, uid)

        elif txt == "💸 SEND COINS":
            prompt_user_coin_transfer(message.chat.id, uid)

        elif txt == "🧮 COIN CALCULATOR":
            prompt_user_calculator(message.chat.id, uid)

        elif txt == "🎛️ PATTERN MODE":
            with state_lock:
                cur_m = forced_market_mode
            send_msg(
                message.chat.id,
                f"<b>প্যাটার্ন মোড নির্বাচন করুন</b>\n\nবর্তমান মোড: <b>{esc(cur_m)}</b>",
                reply_markup=get_pattern_mode_markup(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "🎁 GIFT CODE":
            prompt_user_gift_code(message.chat.id, uid)

        elif txt == "🎁 DAILY BONUS":
            ok, bonus_msg = claim_daily_bonus(uid)
            react_to_message(message.chat.id, message.message_id, "🎉" if ok else "😊")
            send_msg(
                message.chat.id,
                bonus_msg,
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "👥 REFER & EARN":
            send_msg(
                message.chat.id,
                build_my_plan_text(uid),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "👤 MY PROFILE":
            send_msg(
                message.chat.id,
                build_my_profile_text(uid),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "⚡ LIVE PREVIEW":
            send_msg(
                message.chat.id,
                build_live_preview_text(),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "📜 RECENT LOGS":
            send_msg(
                message.chat.id,
                build_recent_logs_text(),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "🩺 BOT STATUS":
            send_msg(
                message.chat.id,
                build_bot_status_text(uid),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "💡 QUICK GUIDE":
            send_msg(
                message.chat.id,
                build_quick_guide_text(),
                reply_markup=get_main_reply_keyboard(),
                reply_to_message_id=message.message_id,
            )

        elif txt == "📞 CONTACT SUPPORT":
            send_msg(
                message.chat.id,
                build_admin_support_message(uid),
                reply_markup=get_support_markup(),
                reply_to_message_id=message.message_id,
            )
        return

    # Step-by-step coin purchase flow
    with state_lock:
        sess = coin_buy_sessions.get(uid)
        step = sess.get("step") if sess else None
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER

    if step == "WAITING_AMOUNT":
        cleaned = txt.replace(",", "").strip()
        if not cleaned.isdigit() or int(cleaned) <= 0:
            send_msg(message.chat.id, "কয়েনের পরিমাণ সংখ্যায় লিখুন বন্ধু (যেমন: 100 বা 200)।", reply_to_message_id=message.message_id)
            return

        coins_amt = int(cleaned)
        bdt_amt = calculate_bdt_for_coins(coins_amt)
        with state_lock:
            coin_buy_sessions[uid]["coins"] = coins_amt
            coin_buy_sessions[uid]["bdt"] = bdt_amt
            coin_buy_sessions[uid]["step"] = "WAITING_SCREENSHOT"

        send_msg(
            message.chat.id,
            f"<b>অর্ডার সামারি</b>\n\n"
            f"কয়েন: <b>{coins_amt} Coins</b>\n"
            f"মোট টাকা: <b>{bdt_amt:.2f} Taka</b>\n"
            f"বিকাশ: <b>{esc(bk)}</b> | নগদ: <b>{esc(ng)}</b>\n\n"
            "টাকা পাঠানোর পর স্ক্রিনশট ছবি পাঠান।",
            reply_markup=get_main_reply_keyboard(),
            reply_to_message_id=message.message_id,
        )
        return

    if step == "WAITING_SCREENSHOT":
        send_msg(
            message.chat.id,
            "আমরা আপনার পেমেন্ট স্ক্রিনশটটির অপেক্ষায় আছি বন্ধু। অনুগ্রহ করে ছবি আপলোড করুন।",
            reply_markup=get_main_reply_keyboard(),
            reply_to_message_id=message.message_id,
        )
        return

    if step == "WAITING_NUMBER":
        sender_num = txt.strip()
        digits_only = "".join(ch for ch in sender_num if ch.isdigit())
        if len(digits_only) < 6:
            send_msg(message.chat.id, "সঠিক ফোন নাম্বার লিখুন বন্ধু (যেমন: 017xxxxxxxx)।", reply_to_message_id=message.message_id)
            return

        u_disp = get_user_name(uid)
        with state_lock:
            sess = coin_buy_sessions.pop(uid, {})
            coin_req_counter += 1
            req_id = f"REQ{coin_req_counter}"
            req_data = {
                "req_id": req_id,
                "user_id": uid,
                "user_name": u_disp,
                "coins": int(sess.get("coins") or 0),
                "bdt": float(sess.get("bdt") or 0.0),
                "photo_file_id": sess.get("photo_file_id"),
                "sender_number": sender_num,
            }
            pending_coin_requests[req_id] = req_data
            save_persistent_data_locked()
            target_admins = set(ADMIN_IDS) | {int(ADMIN_ID)}

        react_to_message(message.chat.id, message.message_id, "🎉")
        send_msg(
            message.chat.id,
            f"রিকোয়েস্ট পাঠানো হয়েছে!\n\nRequest ID: <b>{esc(req_id)}</b>\nকয়েন: <b>{req_data['coins']} Coins</b> (<b>{req_data['bdt']:.2f} Taka</b>)",
            reply_markup=get_main_reply_keyboard(),
            reply_to_message_id=message.message_id,
        )

        caption = (
            "<b>NEW COIN BUY REQUEST</b>\n\n"
            f"Req ID: <b>{esc(req_id)}</b>\n"
            f"User: <b>{esc(u_disp)}</b> (<b>{uid}</b>)\n"
            f"Coins: <b>{req_data['coins']}</b> | Price: <b>{req_data['bdt']:.2f} Taka</b>\n"
            f"Number: <b>{esc(sender_num)}</b>"
        )
        for aid in target_admins:
            try:
                if req_data.get("photo_file_id"):
                    bot.send_photo(
                        int(aid),
                        req_data["photo_file_id"],
                        caption=caption,
                        parse_mode="HTML",
                        reply_markup=get_admin_request_markup(req_id),
                    )
                else:
                    send_msg(int(aid), caption, reply_markup=get_admin_request_markup(req_id))
            except Exception as adm_err:
                logging.warning(f"Could not forward coin request to admin {aid}: {adm_err}")
        return

    if check_access_allowed(message, is_callback=False):
        send_msg(
            message.chat.id,
            build_smart_friendly_reply(uid, txt),
            reply_markup=get_main_reply_keyboard(),
            reply_to_message_id=message.message_id,
        )


@bot.my_chat_member_handler()
def handle_my_chat_member_update(update):
    try:
        chat = getattr(update, "chat", None)
        new_st = getattr(update.new_chat_member, "status", "")
        actor = getattr(update, "from_user", None)
        if chat and chat.id:
            cid_str = str(chat.id).strip()
            ch_title = getattr(chat, "title", None) or cid_str
            if actor:
                register_user_identity(actor)

            with state_lock:
                if new_st in ("administrator", "member", "creator"):
                    bot_added_channels.add(cid_str)
                    channel_titles[cid_str] = ch_title
                    if actor and is_admin_user(actor) and cid_str.startswith("-100"):
                        if cid_str not in managed_group_ids:
                            managed_group_ids.append(cid_str)
                        _ensure_group_session_locked(cid_str)
                        save_persistent_data_locked()
                        return
                    save_persistent_data_locked()
                elif new_st in ("left", "kicked", "banned"):
                    bot_added_channels.discard(cid_str)
                    user_channel_running[cid_str] = False
                    save_persistent_data_locked()
                    return

            if new_st in ("administrator", "member", "creator") and cid_str.startswith("-100"):
                owner_uid = _resolve_channel_owner_from_chat(cid_str, actor)
                if owner_uid:
                    notify, limit_reached, ch_cap = attach_channel_to_owner(cid_str, ch_title, owner_uid)
                    if notify:
                        send_msg(
                            owner_uid,
                            f"চ্যানেল অটো-কানেক্ট হয়েছে!\n\n"
                            f"Channel: <b>{esc(ch_title)}</b>\n\n"
                            "এবার নিচের <b>🚀 Start</b> বাটনে চাপলেই সিগন্যাল শুরু হয়ে যাবে।",
                            reply_markup=get_active_subscriber_channel_markup(owner_uid),
                        )
                    elif limit_reached:
                        send_msg(
                            owner_uid,
                            f"চ্যানেল লিমিট পূর্ণ!\n\nআপনার বর্তমান লিমিট: <b>{ch_cap}</b> চ্যানেল।\n"
                            "Pro প্ল্যানে ৩টি চ্যানেল ও Unlimited প্ল্যানে আনলিমিটেড চ্যানেল যুক্ত করতে <b>💎 PREMIUM PLANS</b> দেখুন।",
                            reply_markup=get_subscription_plans_markup(),
                        )
    except Exception as e:
        logging.debug(f"my_chat_member_handler note: {e}")


@bot.chat_join_request_handler()
def handle_join_request(join_req):
    try:
        chat = getattr(join_req, "chat", None)
        user = getattr(join_req, "from_user", None)
        if chat and chat.id and getattr(chat, "type", "") == "channel":
            set_detected_channel(chat.id)
        if user and user.id:
            uid = int(user.id)
            register_user_identity(user)
            with state_lock:
                join_requested_users.add(uid)
                verified_private_users.add(uid)
                save_persistent_data_locked()
            credit_referral_if_eligible(uid)
    except Exception as e:
        logging.debug(f"chat_join_request_handler note: {e}")


@bot.chat_member_handler()
def handle_chat_member_update(update):
    try:
        new_status = getattr(update.new_chat_member, "status", "")
        user = getattr(update.new_chat_member, "user", None)
        chat = getattr(update, "chat", None)
        if chat and chat.id and chat.type == "channel":
            set_detected_channel(chat.id)
            if user and new_status in ("member", "administrator", "creator"):
                uid = int(user.id)
                register_user_identity(user)
                with state_lock:
                    verified_private_users.add(uid)
                    save_persistent_data_locked()
                credit_referral_if_eligible(uid)
    except Exception as e:
        logging.debug(f"chat_member_handler note: {e}")


@bot.channel_post_handler(func=lambda msg: True)
def handle_channel_post(message):
    if message.chat and message.chat.id:
        set_detected_channel(message.chat.id)


def _purchase_subscription_plan(call, plan_key):
    uid = int(call.from_user.id)
    chat_id = call.message.chat.id if call.message else uid
    ensure_user_wallet(uid)

    with state_lock:
        plan = SUBSCRIPTION_PLANS.get(plan_key)
        if not plan or not plan.get("enabled", True):
            bot.answer_callback_query(call.id, "এই প্ল্যানটি আপাতত বন্ধ আছে।", show_alert=True)
            return
        cost = int(plan.get("price_coins", 0))
        max_ch = int(plan.get("max_channels", 3))
        p_name = plan.get("name", plan_key)
        bal = user_coins.get(uid, 0)
        if bal < cost:
            bot.answer_callback_query(
                call.id,
                f"কয়েন কম আছে! {p_name} নিতে {cost} Coins দরকার, আপনার আছে {bal} Coins।",
                show_alert=True,
            )
            return
        user_coins[uid] = bal - cost
        user_sub_key[uid] = plan_key
        user_sub_active[uid] = True
        user_sub_max_channels[uid] = max_ch
        new_bal = user_coins[uid]
        owned_now = list(user_owned_channels.get(uid, []))
        save_persistent_data_locked()

    bot.answer_callback_query(call.id, f"{p_name} Activated!")
    ch_cap_txt = "Unlimited" if max_ch >= 999999 else str(max_ch)
    extra_hint = (
        "আপনার চ্যানেল কানেক্ট করা আছে। নিচের <b>🚀 Start</b> বাটনে চাপলেই সিগন্যাল শুরু হবে।"
        if owned_now else
        "এবার বটকে আপনার চ্যানেলে Admin হিসেবে অ্যাড করুন, তারপর <b>🚀 START PREDICTION</b> চাপুন।"
    )
    send_msg(
        chat_id,
        f"<b>{esc(p_name)} Activated!</b>\n\n"
        f"ইউজার: <b>{esc(get_user_name(uid))}</b>\n"
        f"খরচ: <b>{cost} Coins</b> | বাকি কয়েন: <b>{new_bal} Coins</b>\n"
        f"চ্যানেল লিমিট: <b>{ch_cap_txt}</b>\n\n"
        f"{extra_hint}",
        reply_markup=get_active_subscriber_channel_markup(uid),
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled, forced_market_mode
    global free_signal_target_achieved_notified

    user_obj = call.from_user
    if not guard_not_banned(call, is_callback=True):
        return

    user_id = int(user_obj.id)
    register_user_identity(user_obj)
    chat = call.message.chat if call.message else None
    chat_id = chat.id if chat else user_id

    try:
        if call.data and call.data.startswith("set_pat_"):
            if not check_access_allowed(call, is_callback=True):
                return
            m_choice = call.data.replace("set_pat_", "", 1).upper()
            if m_choice in ("AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"):
                with state_lock:
                    forced_market_mode = m_choice
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, f"Mode set to {m_choice}")
                send_msg(
                    chat_id,
                    f"প্যাটার্ন মোড পরিবর্তন করা হয়েছে: <b>{esc(m_choice)}</b>",
                    reply_markup=get_pattern_mode_markup(),
                )
            return

        if call.data and (call.data.startswith("adm_app_") or call.data.startswith("adm_rej_")):
            if not is_admin_user(user_obj):
                return
            is_approve = call.data.startswith("adm_app_")
            req_id = call.data.replace("adm_app_", "", 1) if is_approve else call.data.replace("adm_rej_", "", 1)

            if is_approve:
                with state_lock:
                    req_data = pending_coin_requests.pop(req_id, None)
                if not req_data:
                    bot.answer_callback_query(call.id, "আগেই প্রসেস করা হয়েছে।", show_alert=True)
                    return
                target_uid = int(req_data["user_id"])
                req_coins = int(req_data["coins"])
                ensure_user_wallet(target_uid)
                with state_lock:
                    user_coins[target_uid] = user_coins.get(target_uid, 0) + req_coins
                    new_bal = user_coins[target_uid]
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, f"+{req_coins} Coins added!")
                _safe_send_message(
                    target_uid,
                    f"কয়েন অ্যাপ্রুভ হয়েছে!\n\nRequest ID: <b>{esc(req_id)}</b>\nযুক্ত হয়েছে: <b>+{req_coins} Coins</b>\nবর্তমান ব্যালেন্স: <b>{new_bal} Coins</b>",
                    reply_markup=get_main_reply_keyboard(),
                )
                send_msg(chat_id, f"Approved <b>{esc(req_id)}</b> (<b>+{req_coins}</b> to <b>{target_uid}</b>).")
            else:
                with state_lock:
                    exists = req_id in pending_coin_requests
                    if exists:
                        admin_input_sessions[user_id] = {"action": "REJECT_REASON", "req_id": req_id}
                if not exists:
                    bot.answer_callback_query(call.id, "আগেই প্রসেস করা হয়েছে।", show_alert=True)
                    return
                bot.answer_callback_query(call.id, "Enter rejection reason...")
                send_msg(chat_id, f"Reject <b>{esc(req_id)}</b>\n\nরিজেক্টের কারণ (Reason) লিখে পাঠান।")
            return

        if call.data and call.data.startswith("sec_"):
            if not is_admin_user(user_obj):
                return
            if call.data == "sec_back_panel":
                with state_lock:
                    admin_input_sessions.pop(user_id, None)
                bot.answer_callback_query(call.id, "Admin Panel")
                send_msg(chat_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_wallet_settings":
                bot.answer_callback_query(call.id, "Wallet Settings")
                send_msg(chat_id, "<b>ওয়ালেট নাম্বার সেটিংস</b>\n\nবিকাশ বা নগদ নাম্বার পরিবর্তন করতে নিচের বাটনে চাপুন।", reply_markup=get_wallet_settings_markup())
            elif call.data == "sec_support_rate_settings":
                bot.answer_callback_query(call.id, "Support & Rate Settings")
                send_msg(chat_id, "<b>সাপোর্ট, রেট ও লিমিট সেটিংস</b>\n\nযে তথ্যটি বদলাতে চান সেটি বেছে নিন।", reply_markup=get_support_rate_settings_markup())
            elif call.data == "sec_edit_bkash":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_BKASH"}
                bot.answer_callback_query(call.id, "Edit Bkash")
                send_msg(chat_id, "নতুন <b>বিকাশ নাম্বার</b> লিখে পাঠান:")
            elif call.data == "sec_edit_nagad":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_NAGAD"}
                bot.answer_callback_query(call.id, "Edit Nagad")
                send_msg(chat_id, "নতুন <b>নগদ নাম্বার</b> লিখে পাঠান:")
            elif call.data == "sec_edit_sup_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_SUP_USER"}
                bot.answer_callback_query(call.id, "Edit Support Username")
                send_msg(chat_id, "নতুন <b>অ্যাডমিন সাপোর্ট ইউজারনেম</b> লিখুন (যেমন: @ONR_DARK_AI):")
            elif call.data == "sec_edit_sup_phone":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_SUP_PHONE"}
                bot.answer_callback_query(call.id, "Edit Support Phone")
                send_msg(chat_id, "নতুন <b>সাপোর্ট / হেল্পলাইন নাম্বার</b> লিখুন:")
            elif call.data == "sec_edit_coin_rate":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_COIN_RATE"}
                bot.answer_callback_query(call.id, "Edit Coin Rate")
                send_msg(chat_id, "নতুন রেট লিখুন: কয়েন টাকা\nযেমন: 100 10")
            elif call.data == "sec_edit_free_limit":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_FREE_LIMIT"}
                bot.answer_callback_query(call.id, "Edit Free Limit & Daily Bonus")
                send_msg(chat_id, "লিখুন: ফ্রি_চ্যানেল_লিমিট ডেইলি_বোনাস\nযেমন: 1 20")
            elif call.data == "sec_edit_refer_bonus":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "EDIT_REFER_BONUS"}
                bot.answer_callback_query(call.id, "Edit Refer Bonus")
                send_msg(chat_id, "নতুন <b>রেফার বোনাস কয়েন</b> সংখ্যায় লিখুন (যেমন: 50):")
            elif call.data == "sec_sub_prices_menu":
                bot.answer_callback_query(call.id, "Select plan to edit price")
                send_msg(chat_id, "<b>যে প্ল্যানের প্রাইস বদলাতে চান সেটি বেছে নিন:</b>", reply_markup=get_sub_price_edit_markup())
            elif call.data == "sec_sub_limits_menu":
                bot.answer_callback_query(call.id, "Select plan to edit channel limit")
                send_msg(chat_id, "<b>যে প্ল্যানের চ্যানেল লিমিট বদলাতে চান সেটি বেছে নিন:</b>", reply_markup=get_sub_limit_edit_markup())
            elif call.data == "sec_sub_toggle_menu":
                bot.answer_callback_query(call.id, "Toggle plan ON/OFF")
                send_msg(chat_id, "<b>কোন প্ল্যান চালু বা বন্ধ করতে চান চাপুন:</b>", reply_markup=get_sub_toggle_markup())
            elif call.data.startswith("sec_edit_price_"):
                p_key = call.data.replace("sec_edit_price_", "", 1)
                with state_lock:
                    p_info = SUBSCRIPTION_PLANS.get(p_key)
                    if not p_info:
                        return
                    admin_input_sessions[user_id] = {"action": "EDIT_SUB_PRICE", "plan_key": p_key}
                bot.answer_callback_query(call.id, f"Edit {p_info['name']} price")
                send_msg(
                    chat_id,
                    f"<b>{esc(p_info['name'])}</b> (বর্তমান: <b>{p_info['price_coins']} Coins</b>)\n\nনতুন Coins Price সংখ্যায় লিখুন:",
                )
            elif call.data.startswith("sec_edit_limit_"):
                p_key = call.data.replace("sec_edit_limit_", "", 1)
                with state_lock:
                    p_info = SUBSCRIPTION_PLANS.get(p_key)
                    if not p_info:
                        return
                    admin_input_sessions[user_id] = {"action": "EDIT_SUB_LIMIT", "plan_key": p_key}
                bot.answer_callback_query(call.id, f"Edit {p_info['name']} channel limit")
                send_msg(
                    chat_id,
                    f"<b>{esc(p_info['name'])}</b> (বর্তমান লিমিট: <b>{p_info['max_channels']}</b>)\n\nনতুন চ্যানেল সংখ্যা লিখুন (বা unlimited):",
                )
            elif call.data.startswith("sec_toggle_plan_"):
                p_key = call.data.replace("sec_toggle_plan_", "", 1)
                with state_lock:
                    if p_key in SUBSCRIPTION_PLANS:
                        SUBSCRIPTION_PLANS[p_key]["enabled"] = not SUBSCRIPTION_PLANS[p_key].get("enabled", True)
                        save_persistent_data_locked()
                bot.answer_callback_query(call.id, "Plan status updated!")
                send_msg(chat_id, "<b>Updated Plan Status:</b>", reply_markup=get_sub_toggle_markup())
            elif call.data == "sec_sig_on":
                with state_lock:
                    admin_signal_broadcast_enabled = True
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, "Signal Engine ON!")
                send_msg(chat_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_sig_off":
                with state_lock:
                    admin_signal_broadcast_enabled = False
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, "Signal Engine OFF!")
                send_msg(chat_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_toggle_free":
                with state_lock:
                    free_signal_mode_enabled = not free_signal_mode_enabled
                    if free_signal_mode_enabled:
                        free_signal_target_achieved_notified = False
                    now_free = free_signal_mode_enabled
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, f"Free Mode {'ON' if now_free else 'OFF'}!")
                send_msg(chat_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_set_free_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_FREE_TARGET"}
                bot.answer_callback_query(call.id, "Set Free Target WIN...")
                send_msg(chat_id, "ফ্রি সিগন্যালের Target WIN সংখ্যা লিখুন (যেমন: 5)।")
            elif call.data == "sec_add_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADD_GROUP"}
                bot.answer_callback_query(call.id, "Send -100 Group ID...")
                send_msg(chat_id, "-100 দিয়ে শুরু হওয়া গ্রুপ চ্যাট আইডি লিখুন।")
            elif call.data == "sec_rem_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "REMOVE_GROUP"}
                bot.answer_callback_query(call.id, "Send -100 Group ID to remove...")
                send_msg(chat_id, "রিমুভ করার গ্রুপ আইডি লিখুন:\n\n" + build_group_list_text())
            elif call.data == "sec_set_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_TARGET_GROUP"}
                bot.answer_callback_query(call.id, "Select Group for Target...")
                send_msg(chat_id, "টার্গেট সেট করার গ্রুপ আইডি লিখুন:\n\n" + build_group_list_text())
            elif call.data == "sec_grp_targets":
                bot.answer_callback_query(call.id, "Loading Group Targets...")
                send_msg(chat_id, build_group_targets_report_text(), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_users_list":
                bot.answer_callback_query(call.id, "Total Users Loaded!")
                send_msg(chat_id, build_users_overview_text(), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_user_lookup":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "USER_LOOKUP"}
                bot.answer_callback_query(call.id, "Enter ID or @username...")
                send_msg(chat_id, "ইউজারের User ID বা @username লিখুন।")
            elif call.data == "sec_ban_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "BAN_USER_ID"}
                bot.answer_callback_query(call.id, "Enter User ID to ban...")
                send_msg(chat_id, "যে ইউজারকে ব্যান করবেন তার User ID লিখুন।")
            elif call.data == "sec_unban_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "UNBAN_USER_ID"}
                bot.answer_callback_query(call.id, "Enter User ID to unban...")
                send_msg(chat_id, "যে ইউজারকে আনব্যান করবেন তার User ID লিখুন।")
            elif call.data == "sec_gift_create":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "GIFT_CREATE_CODE"}
                bot.answer_callback_query(call.id, "Create Gift Code...")
                send_msg(chat_id, "নতুন গিফট কোড নাম লিখুন (যেমন: WIN50)।")
            elif call.data == "sec_gift_list":
                bot.answer_callback_query(call.id, "Gift Codes Loaded!")
                send_msg(chat_id, build_gift_codes_list_text(), reply_markup=get_secret_admin_markup())
            elif call.data == "sec_gift_del":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "GIFT_DELETE_CODE"}
                bot.answer_callback_query(call.id, "Delete Gift Code...")
                send_msg(chat_id, "যে গিফট কোড ডিলিট করবেন সেটি লিখুন:\n\n" + build_gift_codes_list_text())
            elif call.data == "sec_adj_coins":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADJUST_COINS_UID"}
                bot.answer_callback_query(call.id, "Adjust Coins...")
                send_msg(chat_id, "যার কয়েন বদলাবেন তার User ID লিখুন।")
            elif call.data == "sec_pending_reqs":
                bot.answer_callback_query(call.id, "Loading requests...")
                send_pending_requests_to_admin(chat_id)
            elif call.data == "sec_broadcast":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "BROADCAST_MSG"}
                bot.answer_callback_query(call.id, "Type broadcast...")
                send_msg(chat_id, "সকল ইউজারকে পাঠানোর নোটিস লিখুন।")
            elif call.data == "sec_reset_stats":
                reset_all_stats()
                bot.answer_callback_query(call.id, "Stats reset!")
                send_msg(chat_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())
            return

        if call.data == "verify_channel":
            if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=True):
                got_bonus = credit_referral_if_eligible(user_id)
                bot.answer_callback_query(call.id, f"ভেরিফাই সফল! স্বাগতম {get_user_name(user_id)}")
                try:
                    if call.message:
                        bot.delete_message(chat_id, call.message.message_id)
                except Exception:
                    pass
                with state_lock:
                    ref_b = int(REFERRAL_REWARD_COINS)
                bonus_note = f" (<b>+{ref_b}</b> রেফার বোনাস যুক্ত হয়েছে)" if got_bonus else ""
                send_single_short_welcome(chat_id, user_id, bonus_note=bonus_note)
            else:
                bot.answer_callback_query(
                    call.id,
                    "আগে চ্যানেলে জয়েন করে ভেরিফাই করুন!",
                    show_alert=True,
                )
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data == "inline_sub_menu":
            bot.answer_callback_query(call.id, "Subscription Plans...")
            send_msg(chat_id, build_premium_plans_text(user_id), reply_markup=get_subscription_plans_markup())

        elif call.data == "inline_buy_coins":
            bot.answer_callback_query(call.id, "Buy Coins...")
            start_buy_coins_flow(chat_id, user_id)

        elif call.data == "inline_daily_bonus":
            ok, bonus_msg = claim_daily_bonus(user_id)
            bot.answer_callback_query(call.id, "Daily Bonus!" if ok else "Already Claimed!", show_alert=not ok)
            send_msg(chat_id, bonus_msg, reply_markup=get_main_reply_keyboard())

        elif call.data == "inline_gift":
            bot.answer_callback_query(call.id, "Gift Code...")
            prompt_user_gift_code(chat_id, user_id)

        elif call.data == "inline_live_preview":
            bot.answer_callback_query(call.id, "Live Preview...")
            send_msg(chat_id, build_live_preview_text(), reply_markup=get_main_reply_keyboard())

        elif call.data == "inline_support":
            bot.answer_callback_query(call.id, "Support...")
            send_msg(chat_id, build_admin_support_message(user_id), reply_markup=get_support_markup())

        elif call.data == "user_auto_channel_guide":
            bot.answer_callback_query(call.id, "My Channels")
            send_msg(chat_id, build_my_channels_text(user_id), reply_markup=get_active_subscriber_channel_markup(user_id))

        elif call.data == "user_start_pred_menu":
            _, _, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
            if not owned:
                bot.answer_callback_query(call.id, "আগে বটকে চ্যানেলে Admin অ্যাড করুন!", show_alert=True)
                return
            allowed_owned = owned if max_ch >= 999999 else owned[:max_ch]
            with state_lock:
                for cid in allowed_owned:
                    user_channel_running[cid] = True
                save_persistent_data_locked()
            for cid in allowed_owned:
                send_instant_signal_to_subscriber_channel(cid, plan_title=plan_title)
            bot.answer_callback_query(call.id, "Prediction Started!")
            send_msg(
                chat_id,
                f"<b>Prediction Started!</b> ({esc(plan_title)})\n\nআপনার চ্যানেলে সিগন্যাল চালু হয়েছে।",
                reply_markup=get_active_subscriber_channel_markup(user_id),
            )

        elif call.data and call.data.startswith("user_start_ch_"):
            target_cid = call.data.replace("user_start_ch_", "", 1)
            _, _, _, plan_title, _, owned, _ = get_user_subscription_info(user_id)
            if target_cid in owned:
                with state_lock:
                    user_channel_running[target_cid] = True
                    save_persistent_data_locked()
                send_instant_signal_to_subscriber_channel(target_cid, plan_title=plan_title)
                bot.answer_callback_query(call.id, "Started!")
                send_msg(
                    chat_id,
                    f"Prediction Started for <b>{esc(get_channel_display(target_cid))}</b>",
                    reply_markup=get_active_subscriber_channel_markup(user_id),
                )

        elif call.data and call.data.startswith("user_stop_ch_"):
            target_cid = call.data.replace("user_stop_ch_", "", 1)
            _, _, _, _, _, owned, _ = get_user_subscription_info(user_id)
            if target_cid in owned:
                with state_lock:
                    user_channel_running[target_cid] = False
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, "Stopped!")
                send_msg(
                    chat_id,
                    f"Prediction Stopped for <b>{esc(get_channel_display(target_cid))}</b>",
                    reply_markup=get_active_subscriber_channel_markup(user_id),
                )

        elif call.data and call.data.startswith("sub_buy_"):
            p_key = call.data.replace("sub_buy_", "", 1)
            _purchase_subscription_plan(call, p_key)

    except Exception as cb_err:
        logging.error(f"Callback error: {cb_err}")


# ==========================================
# TELEGRAM POLLING & UPDATE NOTIFIER
# ==========================================

def start_telegram_polling():
    logging.info("Telegram polling thread started.")
    time.sleep(2)
    reset_webhook_cleanly()
    setup_bot_commands()
    send_restart_update_notification()

    conflict_wait = 5
    while True:
        try:
            bot.infinity_polling(
                interval=1,
                timeout=20,
                long_polling_timeout=20,
                skip_pending=False,
                allowed_updates=[
                    "message",
                    "callback_query",
                    "my_chat_member",
                    "chat_member",
                    "chat_join_request",
                    "channel_post",
                ],
            )
            conflict_wait = 5
        except ApiTelegramException as e:
            err_str = str(e)
            if "409" in err_str or "conflict" in err_str.lower():
                logging.warning(f"Polling conflict detected; retrying in {conflict_wait}s...")
                time.sleep(conflict_wait)
                reset_webhook_cleanly()
                conflict_wait = min(20, conflict_wait + 4)
            else:
                logging.error(f"Telegram polling error: {e}. Retrying in 2s...")
                time.sleep(2)
        except Exception as e:
            logging.error(f"Polling unexpected error: {e}. Retrying in 2s...")
            time.sleep(2)


# ==========================================
# MAIN 24/7 SUBSCRIBER, FREE & GROUP LOOP
# ==========================================

def run_auto_system():
    global last_processed_issue, pending_prediction, target_issue, last_history_count

    logging.info("24/7 Subscriber Channel, Free & Group Signal Engine started.")

    while True:
        try:
            with state_lock:
                _sync_daily_free_counter_locked()
                engine_on = bool(admin_signal_broadcast_enabled)
                free_on = engine_on and bool(free_signal_mode_enabled) and (not _is_free_target_reached_locked())
                has_sub_channels = len(_get_running_subscriber_channels_locked()) > 0
                has_free_users = free_on and any(
                    uid not in banned_users and not is_admin_id(uid)
                    for uid in all_known_users
                )
                has_active_groups = engine_on and (len(_get_active_groups_locked()) > 0)

            if not has_sub_channels and not has_free_users and not has_active_groups:
                time.sleep(CHECK_INTERVAL)
                continue

            history = fetch_history()

            if history:
                issue_number, number = history[-1]
                next_issue = get_next_issue_str(issue_number)

                with state_lock:
                    last_history_count = len(history)
                    is_first = (target_issue is None)
                    is_new_issue = (issue_number != last_processed_issue)
                    cur_target = target_issue
                    cur_pred = pending_prediction

                if is_first:
                    pred, conf_pct, m_tag = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred

                    logging.info(f"Initial signal -> Last: {issue_number} | Target: {next_issue} | Pred: {pred}")
                    broadcast_paid_and_admin_signals(next_issue, pred, conf_pct, m_tag)

                elif is_new_issue:
                    current_issue_num = issue_to_int(issue_number)
                    target_issue_num = issue_to_int(cur_target)

                    if cur_pred is not None and (
                        target_issue_num is None
                        or current_issue_num is None
                        or current_issue_num >= target_issue_num
                    ):
                        actual_result = determine_big_small(number)
                        is_win = (cur_pred == actual_result)
                        record_outcome(is_win, issue_str=issue_number)
                        broadcast_results_for_active_recipients(issue_number, is_win)

                    pred, conf_pct, m_tag = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred

                    logging.info(f"Next signal -> Completed: {issue_number} | Target: {next_issue} | Pred: {pred}")
                    broadcast_paid_and_admin_signals(next_issue, pred, conf_pct, m_tag)

        except ApiTelegramException as tele_err:
            logging.error(f"Telegram API Exception: {tele_err}")
        except Exception as err:
            logging.error(f"Unexpected Loop Error: {err}")

        time.sleep(CHECK_INTERVAL)


# ==========================================
# ENTRY POINT & RESTART HANDLER
# ==========================================

if __name__ == "__main__":
    web_thread = threading.Thread(target=start_web_server, daemon=True)
    web_thread.start()

    keepalive_thread = threading.Thread(target=start_self_keepalive, daemon=True)
    keepalive_thread.start()

    polling_thread = threading.Thread(target=start_telegram_polling, daemon=True)
    polling_thread.start()

    while True:
        try:
            run_auto_system()
        except KeyboardInterrupt:
            logging.info("Bot manually stopped.")
            break
        except Exception as fatal_err:
            logging.critical(
                "Fatal connection error: %s. Restarting in 3 seconds...",
                fatal_err,
            )
            time.sleep(3)
