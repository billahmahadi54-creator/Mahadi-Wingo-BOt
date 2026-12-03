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
SUPPORT_USERNAME = "@ONR_DARK_AI"
GROUP_ID = "-1005451749892"

SECRET_ADMIN_COMMAND = "/admnmahadi22110"
CODE_VERSION = os.environ.get("BOT_CODE_VERSION", "v2026.12.05-stable").strip()

BKASH_NUMBER = "01750910080"
NAGAD_NUMBER = "01750910080"
COINS_PER_UNIT = 100
BDT_PER_UNIT = 10.0

BRAND_BUTTON_TEXT = "NX DARK™ Wallet & Signal Hub"
SIGNAL_REACTIONS_ENABLED = True
SIGNAL_REACTION_EMOJI = "🔥"
SHOW_RESULT_MESSAGES = True

DEFAULT_STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_state.json")
STATE_FILE = os.environ.get("STATE_FILE", DEFAULT_STATE_PATH)

SUBSCRIPTION_PLANS = {
    "pro": {
        "key": "pro",
        "name": "Pro Wallet Pass",
        "badge": "⚡",
        "price_coins": 100,
        "max_channels": 1,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals • Wallet VIP Access • 1 Channel/Group Slot",
    },
    "pro_plan_two": {
        "key": "pro_plan_two",
        "name": "Pro Plan Two",
        "badge": "🔥",
        "price_coins": 180,
        "max_channels": 3,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals • Up to 3 Channels/Groups • Fast Recovery",
    },
    "pro_plan_three": {
        "key": "pro_plan_three",
        "name": "Pro Plan Three",
        "badge": "👑",
        "price_coins": 260,
        "max_channels": 6,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals • Up to 6 Channels/Groups • Priority Engine",
    },
    "pro_plan_unlimited": {
        "key": "pro_plan_unlimited",
        "name": "Pro Plan Unlimited",
        "badge": "♾️",
        "price_coins": 400,
        "max_channels": 999999,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals • Unlimited Channels/Groups • Full VIP Control",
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

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=12)
BOT_USERNAME_CACHE = None


def esc(val):
    return html.escape(str(val if val is not None else ""))


def get_dhaka_date_str():
    return datetime.now(DHAKA_TZ).strftime("%Y-%m-%d")


def is_admin_user(user, username_override=None):
    if user is None:
        return False
    uid = getattr(user, "id", None)
    uname = (
        username_override
        if username_override is not None
        else (getattr(user, "username", None) or "")
    ).strip().lstrip("@").lower()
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
        return "বন্ধু ✨"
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


def get_bot_username():
    global BOT_USERNAME_CACHE
    if BOT_USERNAME_CACHE:
        return BOT_USERNAME_CACHE
    try:
        me = bot.get_me()
        if me and getattr(me, "username", None):
            BOT_USERNAME_CACHE = str(me.username).strip().lstrip("@")
            return BOT_USERNAME_CACHE
    except Exception:
        pass
    return "YourBotUsername"


def get_bot_redirect_url():
    return f"https://t.me/{get_bot_username()}"


def get_add_to_channel_url():
    uname = get_bot_username()
    return f"https://t.me/{uname}?startchannel=true&admin=post_messages+edit_messages+delete_messages+invite_users"


def get_add_to_group_url():
    uname = get_bot_username()
    return f"https://t.me/{uname}?startgroup=true&admin=post_messages+edit_messages+delete_messages+invite_users"


def react_to_message(chat_id, message_id, emoji=None):
    if not chat_id or not message_id:
        return
    try:
        with state_lock:
            if not SIGNAL_REACTIONS_ENABLED:
                return
            emo = emoji or SIGNAL_REACTION_EMOJI or "🔥"
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/setMessageReaction"
        payload = {
            "chat_id": chat_id,
            "message_id": int(message_id),
            "reaction": [{"type": "emoji", "emoji": emo}],
            "is_big": True,
        }
        requests.post(url, json=payload, timeout=3)
    except Exception:
        pass


def reset_webhook_cleanly():
    try:
        bot.delete_webhook(drop_pending_updates=False)
    except Exception:
        try:
            bot.remove_webhook()
        except Exception:
            pass


# ==========================================
# STYLED BUTTONS & IN-PLACE EDIT HELPERS
# ==========================================
def get_styled_reply_keyboard_dict():
    return {
        "keyboard": [
            [
                {"text": "🚀 START PREDICTION", "style": "success"},
                {"text": "🛑 STOP PREDICTION", "style": "danger"},
            ],
            [
                {"text": "💼 MY WALLET", "style": "success"},
                {"text": "💰 ADD MONEY", "style": "danger"},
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
                {"text": "🎁 GIFT WALLET", "style": "primary"},
                {"text": "🤝 REFER & EARN", "style": "success"},
            ],
            [
                {"text": "🎲 LIVE PATTERN", "style": "primary"},
                {"text": "📖 BOT GUIDE", "style": "primary"},
            ],
            [
                {"text": "🎧 CONTACT SUPPORT", "style": "primary"},
            ],
        ],
        "resize_keyboard": True,
    }


def _strip_button_styles(markup_dict):
    if not isinstance(markup_dict, dict):
        return markup_dict
    cleaned = dict(markup_dict)
    for row_key in ("keyboard", "inline_keyboard"):
        if row_key in cleaned and isinstance(cleaned[row_key], list):
            cleaned[row_key] = [
                [{k: v for k, v in btn.items() if k != "style"} for btn in row]
                for row in cleaned[row_key]
            ]
    return cleaned


def send_styled_message(
    chat_id,
    text,
    reply_markup=None,
    parse_mode="HTML",
    reply_to_message_id=None,
    reaction_emoji=None,
    return_message_id=False,
):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    rm = reply_markup.to_dict() if hasattr(reply_markup, "to_dict") else reply_markup

    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_to_message_id:
        payload["reply_to_message_id"] = int(reply_to_message_id)
    if rm is not None:
        payload["reply_markup"] = rm

    def _on_ok(resp_json):
        mid = (resp_json.get("result") or {}).get("message_id")
        if mid and reaction_emoji is not None:
            react_to_message(chat_id, mid, emoji=reaction_emoji)
        return mid if return_message_id else True

    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json() if resp.content else {}
        if data.get("ok"):
            return _on_ok(data)

        if isinstance(payload.get("reply_markup"), dict):
            payload["reply_markup"] = _strip_button_styles(payload["reply_markup"])
            resp2 = requests.post(url, json=payload, timeout=10)
            data2 = resp2.json() if resp2.content else {}
            if data2.get("ok"):
                return _on_ok(data2)

        if parse_mode:
            fallback_payload = {
                "chat_id": chat_id,
                "text": text.replace("<b>", "").replace("</b>", "")
                .replace("<i>", "").replace("</i>", "")
                .replace("<code>", "").replace("</code>", ""),
            }
            if isinstance(payload.get("reply_markup"), dict):
                fallback_payload["reply_markup"] = _strip_button_styles(payload["reply_markup"])
            resp3 = requests.post(url, json=fallback_payload, timeout=10)
            data3 = resp3.json() if resp3.content else {}
            if data3.get("ok"):
                return _on_ok(data3)
    except Exception as e:
        logging.warning(f"send_styled_message error for {chat_id}: {e}")
    return None if return_message_id else False


def edit_styled_message(chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
    if not chat_id or not message_id:
        return send_styled_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/editMessageText"
    rm = reply_markup.to_dict() if hasattr(reply_markup, "to_dict") else reply_markup
    payload = {
        "chat_id": chat_id,
        "message_id": int(message_id),
        "text": text,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if rm is not None:
        payload["reply_markup"] = rm

    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json() if resp.content else {}
        if data.get("ok"):
            return True

        desc = str(data.get("description") or "").lower()
        if "message is not modified" in desc:
            return True

        if isinstance(payload.get("reply_markup"), dict):
            payload["reply_markup"] = _strip_button_styles(payload["reply_markup"])
            resp2 = requests.post(url, json=payload, timeout=10)
            data2 = resp2.json() if resp2.content else {}
            if data2.get("ok") or "message is not modified" in str(data2.get("description") or "").lower():
                return True
    except Exception:
        pass

    return send_styled_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)


def with_back_button(markup_dict, back_callback="sec_back_panel", back_text="⬅️ Back"):
    base = dict(markup_dict) if isinstance(markup_dict, dict) else {}
    rows = [list(r) for r in base.get("inline_keyboard", [])]
    rows.append([{"text": back_text, "callback_data": back_callback, "style": "danger"}])
    base["inline_keyboard"] = rows
    return base


def get_signal_branding_markup():
    with state_lock:
        b_text = BRAND_BUTTON_TEXT or "NX DARK™ Wallet & Signal Hub"
    return {
        "inline_keyboard": [
            [{"text": f"💼 {b_text} ✨", "url": get_bot_redirect_url(), "style": "success"}]
        ]
    }


# ==========================================
# WEB SERVER & 24/7 SELF-KEEPALIVE
# ==========================================
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Mahadi NX DRK Wallet Predictor Bot is running 24/7!")

    def log_message(self, format, *args):
        pass


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    try:
        server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
        logging.info(f"Health-check web server running on port {port}")
        server.serve_forever()
    except Exception as e:
        logging.error(f"Web server error on port {port}: {e}")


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


# ==========================================
# GLOBAL STATE & PERSISTENCE
# ==========================================
state_lock = threading.Lock()
last_processed_issue = None
last_history_count = 0
last_history_cache = []
pending_prediction = None
pending_confidence = 78
target_issue = None

detected_channel_id = str(FORCE_CHANNEL_ID).strip() if FORCE_CHANNEL_ID else ""

forced_market_mode = "AUTO"
active_market_mode = "AUTO"
last_market_tag = "Smart Hybrid"

total_signals = 0
total_wins = 0
total_losses = 0
current_win_streak = 0
current_loss_streak = 0
highest_win_streak = 0
highest_loss_streak = 0

owner_free_signal_date = get_dhaka_date_str()
owner_free_signals_today = 0
free_signal_target_wins = None
free_signal_wins_today = 0
free_signal_losses_today = 0
free_signal_active_counted = False
free_signal_target_achieved_notified = False

all_known_users = set()
verified_private_users = set()
join_requested_users = set()
banned_users = {}

for aid in ADMIN_IDS:
    all_known_users.add(int(aid))
    verified_private_users.add(int(aid))

user_display_names = {}
user_usernames = {}

user_coins = {}
user_sub_key = {}
user_sub_active = {}
user_sub_max_channels = {}
user_owned_channels = {}
user_selected_channels = {}
channel_titles = {}
channel_types_map = {}
user_channel_running = {}
channel_owner_map = {}
bot_added_channels = set()
unclaimed_detected_channels = []

pending_referrer_of = {}
rewarded_referrals = set()
user_refer_count = {}

gift_codes = {
    "NXDRK100": {"bonus_coins": 100, "max_claims": 50, "claimed_by": set()},
}
waiting_gift_code_users = set()
waiting_manual_link_users = set()

coin_buy_sessions = {}
pending_coin_requests = {}
coin_req_counter = 0

admin_input_sessions = {}

admin_signal_broadcast_enabled = False
free_signal_mode_enabled = False

managed_group_ids = []
admin_signal_chats = set()
group_target_sessions = {}

last_saved_code_version = ""
update_notice_sent_for_version = ""


def _sync_daily_free_counter_locked():
    global owner_free_signal_date, owner_free_signals_today
    global free_signal_wins_today, free_signal_losses_today, free_signal_target_achieved_notified
    today_str = get_dhaka_date_str()
    if owner_free_signal_date != today_str:
        owner_free_signal_date = today_str
        owner_free_signals_today = 0
        free_signal_wins_today = 0
        free_signal_losses_today = 0
        free_signal_target_achieved_notified = False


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


def save_persistent_state(make_backup=False):
    try:
        with state_lock:
            payload = {
                "code_version": CODE_VERSION,
                "update_notice_sent_for_version": update_notice_sent_for_version,
                "settings": {
                    "bkash_number": BKASH_NUMBER,
                    "nagad_number": NAGAD_NUMBER,
                    "coins_per_unit": COINS_PER_UNIT,
                    "bdt_per_unit": BDT_PER_UNIT,
                    "support_username": SUPPORT_USERNAME,
                    "brand_button_text": BRAND_BUTTON_TEXT,
                    "signal_reactions_enabled": SIGNAL_REACTIONS_ENABLED,
                    "signal_reaction_emoji": SIGNAL_REACTION_EMOJI,
                    "show_result_messages": SHOW_RESULT_MESSAGES,
                    "forced_market_mode": forced_market_mode,
                    "referral_reward_coins": REFERRAL_REWARD_COINS,
                    "force_channel_url": FORCE_CHANNEL_URL,
                    "force_channel_id": FORCE_CHANNEL_ID,
                    "enable_private_channel_lock": ENABLE_PRIVATE_CHANNEL_LOCK,
                    "detected_channel_id": detected_channel_id,
                },
                "all_known_users": list(all_known_users),
                "verified_private_users": list(verified_private_users),
                "banned_users": {str(k): v for k, v in banned_users.items()},
                "user_display_names": {str(k): v for k, v in user_display_names.items()},
                "user_usernames": {str(k): v for k, v in user_usernames.items()},
                "user_coins": {str(k): v for k, v in user_coins.items()},
                "user_sub_key": {str(k): v for k, v in user_sub_key.items()},
                "user_sub_active": {str(k): v for k, v in user_sub_active.items()},
                "user_sub_max_channels": {str(k): v for k, v in user_sub_max_channels.items()},
                "user_owned_channels": {str(k): v for k, v in user_owned_channels.items()},
                "user_selected_channels": {str(k): v for k, v in user_selected_channels.items()},
                "channel_titles": dict(channel_titles),
                "channel_types_map": dict(channel_types_map),
                "user_channel_running": dict(user_channel_running),
                "channel_owner_map": dict(channel_owner_map),
                "bot_added_channels": list(bot_added_channels),
                "unclaimed_detected_channels": list(unclaimed_detected_channels),
                "rewarded_referrals": list(rewarded_referrals),
                "user_refer_count": {str(k): v for k, v in user_refer_count.items()},
                "managed_group_ids": list(managed_group_ids),
                "gift_codes": {
                    code: {
                        "bonus_coins": info.get("bonus_coins", 0),
                        "max_claims": info.get("max_claims", 1),
                        "claimed_by": list(info.get("claimed_by", set())),
                    }
                    for code, info in gift_codes.items()
                },
                "plan_prices": {k: v.get("price_coins") for k, v in SUBSCRIPTION_PLANS.items()},
                "plan_max_channels": {k: v.get("max_channels") for k, v in SUBSCRIPTION_PLANS.items()},
                "plan_enabled": {k: v.get("enabled", True) for k, v in SUBSCRIPTION_PLANS.items()},
            }

        parent_dir = os.path.dirname(STATE_FILE)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        tmp_path = f"{STATE_FILE}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, STATE_FILE)

        if make_backup:
            bak_path = f"{STATE_FILE}.bak"
            with open(bak_path, "w", encoding="utf-8") as bf:
                json.dump(payload, bf, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.warning(f"Failed saving state: {e}")


def load_persistent_state():
    global BKASH_NUMBER, NAGAD_NUMBER, COINS_PER_UNIT, BDT_PER_UNIT, SUPPORT_USERNAME
    global BRAND_BUTTON_TEXT, SIGNAL_REACTIONS_ENABLED, SIGNAL_REACTION_EMOJI, SHOW_RESULT_MESSAGES
    global forced_market_mode, REFERRAL_REWARD_COINS, FORCE_CHANNEL_URL, FORCE_CHANNEL_ID
    global ENABLE_PRIVATE_CHANNEL_LOCK, detected_channel_id
    global last_saved_code_version, update_notice_sent_for_version

    candidate_paths = [STATE_FILE, f"{STATE_FILE}.bak", "/tmp/bot_state.json", "bot_state.json"]
    data = None
    for p in candidate_paths:
        if not p or not os.path.exists(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and ("user_coins" in loaded or "all_known_users" in loaded):
                data = loaded
                break
        except Exception as e:
            logging.warning(f"Failed loading state from {p}: {e}")

    if not data:
        return

    try:
        with state_lock:
            last_saved_code_version = str(data.get("code_version") or "").strip()
            update_notice_sent_for_version = str(data.get("update_notice_sent_for_version") or "").strip()

            sett = data.get("settings", {})
            if sett.get("bkash_number"):
                BKASH_NUMBER = str(sett["bkash_number"]).strip()
            if sett.get("nagad_number"):
                NAGAD_NUMBER = str(sett["nagad_number"]).strip()
            if sett.get("coins_per_unit"):
                COINS_PER_UNIT = int(sett["coins_per_unit"])
            if sett.get("bdt_per_unit") is not None:
                BDT_PER_UNIT = float(sett["bdt_per_unit"])
            if sett.get("support_username"):
                su = str(sett["support_username"]).strip()
                SUPPORT_USERNAME = su if su.startswith("@") else f"@{su}"
            if sett.get("brand_button_text"):
                BRAND_BUTTON_TEXT = str(sett["brand_button_text"]).strip()
            if "signal_reactions_enabled" in sett:
                SIGNAL_REACTIONS_ENABLED = bool(sett["signal_reactions_enabled"])
            if sett.get("signal_reaction_emoji"):
                SIGNAL_REACTION_EMOJI = str(sett["signal_reaction_emoji"]).strip()
            if "show_result_messages" in sett:
                SHOW_RESULT_MESSAGES = bool(sett["show_result_messages"])
            if sett.get("forced_market_mode") in ("AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"):
                forced_market_mode = sett["forced_market_mode"]
            if sett.get("referral_reward_coins") is not None:
                REFERRAL_REWARD_COINS = int(sett["referral_reward_coins"])
            if "force_channel_url" in sett and sett["force_channel_url"]:
                FORCE_CHANNEL_URL = str(sett["force_channel_url"]).strip()
            if "force_channel_id" in sett:
                FORCE_CHANNEL_ID = str(sett["force_channel_id"] or "").strip()
            if "enable_private_channel_lock" in sett:
                ENABLE_PRIVATE_CHANNEL_LOCK = bool(sett["enable_private_channel_lock"])
            if sett.get("detected_channel_id"):
                detected_channel_id = str(sett["detected_channel_id"]).strip()

            for uid in data.get("all_known_users", []):
                all_known_users.add(int(uid))
            for uid in data.get("verified_private_users", []):
                verified_private_users.add(int(uid))
            for k, v in data.get("banned_users", {}).items():
                banned_users[int(k)] = v
            for k, v in data.get("user_display_names", {}).items():
                user_display_names[int(k)] = v
            for k, v in data.get("user_usernames", {}).items():
                user_usernames[int(k)] = v
            for k, v in data.get("user_coins", {}).items():
                uid_int = int(k)
                val_int = int(v)
                user_coins[uid_int] = max(user_coins.get(uid_int, 0), val_int)
            for k, v in data.get("user_sub_key", {}).items():
                user_sub_key[int(k)] = v
            for k, v in data.get("user_sub_active", {}).items():
                user_sub_active[int(k)] = bool(v)
            for k, v in data.get("user_sub_max_channels", {}).items():
                user_sub_max_channels[int(k)] = int(v)
            for k, v in data.get("user_owned_channels", {}).items():
                user_owned_channels[int(k)] = list(v)
            for k, v in data.get("user_selected_channels", {}).items():
                user_selected_channels[int(k)] = list(v)
            channel_titles.update(data.get("channel_titles", {}))
            channel_types_map.update(data.get("channel_types_map", {}))
            for k, v in data.get("user_channel_running", {}).items():
                user_channel_running[k] = bool(v)
            channel_owner_map.update({k: int(v) for k, v in data.get("channel_owner_map", {}).items()})
            for cid in data.get("bot_added_channels", []):
                bot_added_channels.add(str(cid))
            for cid in data.get("unclaimed_detected_channels", []):
                if str(cid) not in unclaimed_detected_channels:
                    unclaimed_detected_channels.append(str(cid))
            for uid in data.get("rewarded_referrals", []):
                rewarded_referrals.add(int(uid))
            for k, v in data.get("user_refer_count", {}).items():
                user_refer_count[int(k)] = int(v)
            for gid in data.get("managed_group_ids", []):
                if gid not in managed_group_ids:
                    managed_group_ids.append(gid)
                _ensure_group_session_locked(gid)
            for code, info in data.get("gift_codes", {}).items():
                gift_codes[code] = {
                    "bonus_coins": int(info.get("bonus_coins", 0)),
                    "max_claims": int(info.get("max_claims", 1)),
                    "claimed_by": set(int(x) for x in info.get("claimed_by", [])),
                }
            for k, price in data.get("plan_prices", {}).items():
                if k in SUBSCRIPTION_PLANS and price is not None:
                    SUBSCRIPTION_PLANS[k]["price_coins"] = int(price)
            for k, mch in data.get("plan_max_channels", {}).items():
                if k in SUBSCRIPTION_PLANS and mch is not None:
                    SUBSCRIPTION_PLANS[k]["max_channels"] = int(mch)
            for k, en in data.get("plan_enabled", {}).items():
                if k in SUBSCRIPTION_PLANS:
                    SUBSCRIPTION_PLANS[k]["enabled"] = bool(en)
    except Exception as e:
        logging.warning(f"Failed loading state: {e}")


if GROUP_ID and str(GROUP_ID).strip().startswith("-100"):
    _gid0 = str(GROUP_ID).strip()
    if _gid0 not in managed_group_ids:
        managed_group_ids.append(_gid0)
    _ensure_group_session_locked(_gid0)

for aid in ADMIN_IDS:
    admin_signal_chats.add(str(aid).strip())

load_persistent_state()
save_persistent_state(make_backup=True)


def broadcast_bot_updated_start_notice(force=False):
    global update_notice_sent_for_version
    try:
        with state_lock:
            if not force and update_notice_sent_for_version == CODE_VERSION:
                return 0
            recipients = [u for u in all_known_users if u not in banned_users]
            update_notice_sent_for_version = CODE_VERSION

        save_persistent_state(make_backup=True)
        sent_count = 0
        notice_text = (
            "<b>🔄✨ বট আপডেট করা হয়েছে! 🚀</b>\n\n"
            f"• <b>Version:</b> <code>{esc(CODE_VERSION)}</code>\n\n"
            "• 💼 আপনার ওয়ালেট ব্যালেন্স, কয়েন, সাবস্ক্রিপশন ও সব ডেটা সুরক্ষিত রাখা হয়েছে এবং নতুন ফিচার ও বাটন যুক্ত করা হয়েছে।\n\n"
            "👉 দয়া করে <b>/start</b> লিখুন।"
        )
        for ru in recipients:
            try:
                if send_styled_message(int(ru), notice_text, reply_markup=get_styled_reply_keyboard_dict(), reaction_emoji="🔄"):
                    sent_count += 1
            except Exception:
                pass
        return sent_count
    except Exception as e:
        logging.warning(f"broadcast_bot_updated_start_notice safe guard: {e}")
        return 0


# ==========================================
# CHANNEL & GROUP AUTO-DETECT HELPER
# ==========================================
def _claim_unclaimed_for_user_locked(uid):
    claimed_now = []
    if not unclaimed_detected_channels:
        return claimed_now
    owned = user_owned_channels.setdefault(int(uid), [])
    sel = user_selected_channels.setdefault(int(uid), [])
    max_ch = int(user_sub_max_channels.get(int(uid), 1))
    is_adm = is_admin_user(
        type("U", (), {"id": int(uid), "username": user_usernames.get(int(uid), "")})(),
        username_override=user_usernames.get(int(uid), ""),
    )
    for cid in list(unclaimed_detected_channels):
        if cid in channel_owner_map:
            unclaimed_detected_channels.remove(cid)
            continue
        if not is_adm and max_ch < 999999 and len(owned) >= max_ch:
            continue
        if cid not in owned:
            owned.append(cid)
        if cid not in sel:
            sel.append(cid)
        channel_owner_map[cid] = int(uid)
        unclaimed_detected_channels.remove(cid)
        claimed_now.append(cid)
    return claimed_now


def attach_channel_to_context(chat, actor=None, is_admin_status=True):
    try:
        if not chat or getattr(chat, "id", None) is None:
            return None
        cid_str = str(chat.id).strip()
        ch_title = getattr(chat, "title", None) or getattr(chat, "username", None) or cid_str
        chat_type = getattr(chat, "type", "") or ("channel" if cid_str.startswith("-100") else "group")

        if chat_type not in ("channel", "supergroup", "group") and not cid_str.startswith("-100"):
            return None

        actor_id = int(actor.id) if (actor and getattr(actor, "id", None)) else None
        actor_is_admin = bool(actor and is_admin_user(actor))
        notify_actor_id = None
        changed = False
        kind_label = "Group 👥" if chat_type in ("group", "supergroup") else "Channel 📢"

        with state_lock:
            if is_admin_status:
                if cid_str not in bot_added_channels:
                    bot_added_channels.add(cid_str)
                    changed = True
                if channel_titles.get(cid_str) != ch_title:
                    channel_titles[cid_str] = ch_title
                    changed = True
                if channel_types_map.get(cid_str) != chat_type:
                    channel_types_map[cid_str] = chat_type
                    changed = True

                if actor_id:
                    if actor_is_admin:
                        if cid_str not in managed_group_ids:
                            managed_group_ids.append(cid_str)
                            changed = True
                        _ensure_group_session_locked(cid_str)
                    owned = user_owned_channels.setdefault(actor_id, [])
                    if cid_str not in owned:
                        owned.append(cid_str)
                        changed = True
                    sel = user_selected_channels.setdefault(actor_id, [])
                    if cid_str not in sel:
                        sel.append(cid_str)
                        changed = True
                    if channel_owner_map.get(cid_str) != actor_id:
                        channel_owner_map[cid_str] = actor_id
                        changed = True
                    if cid_str in unclaimed_detected_channels:
                        unclaimed_detected_channels.remove(cid_str)
                        changed = True
                    notify_actor_id = actor_id
                elif cid_str in channel_owner_map:
                    notify_actor_id = channel_owner_map[cid_str]
                else:
                    if cid_str not in unclaimed_detected_channels:
                        unclaimed_detected_channels.append(cid_str)
                        changed = True
                    active_subs = [
                        u for u, act in user_sub_active.items()
                        if act and not is_admin_user(
                            type("U", (), {"id": u, "username": user_usernames.get(u, "")})(),
                            username_override=user_usernames.get(u, ""),
                        )
                    ]
                    if len(active_subs) == 1:
                        only_u = active_subs[0]
                        c_owned = user_owned_channels.setdefault(only_u, [])
                        c_max = int(user_sub_max_channels.get(only_u, 1))
                        if c_max >= 999999 or len(c_owned) < c_max:
                            if cid_str not in c_owned:
                                c_owned.append(cid_str)
                            if cid_str not in user_selected_channels.setdefault(only_u, []):
                                user_selected_channels[only_u].append(cid_str)
                            channel_owner_map[cid_str] = only_u
                            if cid_str in unclaimed_detected_channels:
                                unclaimed_detected_channels.remove(cid_str)
                            notify_actor_id = only_u
                            changed = True
            else:
                if cid_str in bot_added_channels:
                    bot_added_channels.discard(cid_str)
                    changed = True
                if user_channel_running.get(cid_str):
                    user_channel_running[cid_str] = False
                    changed = True

        if changed:
            save_persistent_state()

        if notify_actor_id and is_admin_status:
            send_styled_message(
                notify_actor_id,
                f"🎉✅ <b>{kind_label} Added &amp; Detected!</b>\n\n"
                f"• <b>নাম:</b> <code>{esc(ch_title)}</code>\n\n"
                f"• <b>Chat ID:</b> <code>{esc(cid_str)}</code>\n\n"
                f"👉 এখন <b>📺 MY CHANNELS</b> বা নিচের বাটন থেকে সিলেক্ট করে <b>🚀 START PREDICTION</b> চাপুন!",
                reply_markup=get_active_subscriber_channel_markup(notify_actor_id),
                reaction_emoji="🎉",
            )
        elif is_admin_status:
            for aid in ADMIN_IDS:
                send_styled_message(
                    int(aid),
                    f"🎉✅ <b>{kind_label} Auto-Detected!</b>\n\n"
                    f"• <b>নাম:</b> <code>{esc(ch_title)}</code>\n\n"
                    f"• <b>Chat ID:</b> <code>{esc(cid_str)}</code>\n\n"
                    f"👉 চ্যানেল/গ্রুপে বটের অ্যাড ডিটেক্ট হয়েছে! <b>📺 MY CHANNELS</b> বা অ্যাডমিন প্যানেল থেকে ম্যানেজ করতে পারবেন।",
                    reaction_emoji="🎉",
                )
        return cid_str
    except Exception as e:
        logging.warning(f"attach_channel_to_context safe guard caught error: {e}")
        return None


def refresh_bot_channels_safe():
    checked = 0
    try:
        with state_lock:
            candidate_ids = list(dict.fromkeys(
                list(bot_added_channels)
                + list(managed_group_ids)
                + [c for lst in user_owned_channels.values() for c in lst]
            ))

        for cid in candidate_ids:
            try:
                chat_obj = bot.get_chat(cid)
                if chat_obj:
                    attach_channel_to_context(chat_obj, actor=None, is_admin_status=True)
                    checked += 1
            except Exception as e:
                logging.debug(f"refresh_bot_channels_safe skip {cid}: {e}")
    except Exception as e:
        logging.warning(f"refresh_bot_channels_safe outer guard: {e}")
    return checked


# ==========================================
# USER WALLET, SUBSCRIPTION & REFERRAL
# ==========================================
def register_user_identity(user):
    try:
        if not user or not getattr(user, "id", None):
            return
        uid = int(user.id)
        disp = format_user_display_name(user)
        uname = (getattr(user, "username", None) or "").strip().lstrip("@")
        changed = False
        with state_lock:
            if uid not in all_known_users:
                all_known_users.add(uid)
                changed = True
            if user_display_names.get(uid) != disp:
                user_display_names[uid] = disp
                changed = True
            if uname and user_usernames.get(uid) != uname:
                user_usernames[uid] = uname
                changed = True
            if is_admin_user(user):
                verified_private_users.add(uid)
                admin_signal_chats.add(str(uid))
                user_sub_active[uid] = True
                user_sub_key[uid] = "pro_plan_unlimited"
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
            if uid not in user_selected_channels:
                user_selected_channels[uid] = []
                changed = True
            if _claim_unclaimed_for_user_locked(uid):
                changed = True
        if changed:
            save_persistent_state()
    except Exception as e:
        logging.warning(f"register_user_identity safe guard: {e}")


def ensure_user_wallet(user_id):
    uid = int(user_id)
    with state_lock:
        all_known_users.add(uid)
        if uid not in user_display_names:
            user_display_names[uid] = f"User {uid}"
        if uid not in user_coins:
            user_coins[uid] = 0
        if uid not in user_sub_active:
            user_sub_active[uid] = False
        if uid not in user_refer_count:
            user_refer_count[uid] = 0
        if uid not in user_owned_channels:
            user_owned_channels[uid] = []
        if uid not in user_selected_channels:
            user_selected_channels[uid] = []
        _claim_unclaimed_for_user_locked(uid)


def get_user_name(user_id):
    uid = int(user_id)
    with state_lock:
        return user_display_names.get(uid, f"User {uid}")


def get_channel_display(cid_str):
    with state_lock:
        t = channel_titles.get(str(cid_str))
        ctype = channel_types_map.get(str(cid_str), "")
    prefix = "👥 " if ctype in ("group", "supergroup") else "📢 "
    base = f"{t} ({cid_str})" if t else str(cid_str)
    return f"{prefix}{base}"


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
    try:
        user_obj = message_or_call.from_user if message_or_call else None
        ban_info = get_ban_info(user_obj)
        if not ban_info:
            return True

        reason = ban_info.get("reason") or "Rule violation"
        with state_lock:
            sup_u = SUPPORT_USERNAME
        ban_text = (
            "<b>🚫 ACCOUNT SUSPENDED</b>\n\n"
            f"• <b>User:</b> <code>{esc(format_user_display_name(user_obj))}</code>\n\n"
            f"• <b>কারণ (Reason):</b> <code>{esc(reason)}</code>\n\n"
            f"• <b>Support:</b> {esc(sup_u)} 💬"
        )
        if is_callback:
            try:
                bot.answer_callback_query(message_or_call.id, f"🚫 Banned! Reason: {reason}", show_alert=True)
            except Exception:
                pass
            if message_or_call.message:
                edit_styled_message(message_or_call.message.chat.id, message_or_call.message.message_id, ban_text)
        else:
            send_styled_message(message_or_call.chat.id, ban_text, reply_to_message_id=message_or_call.message_id)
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
        plan_title = plan_obj["name"] if plan_obj else "None"
        max_ch = int(user_sub_max_channels.get(uid, plan_obj.get("max_channels", 0) if plan_obj else 0))
        owned = list(user_owned_channels.get(uid, []))
        selected = [c for c in user_selected_channels.get(uid, []) if c in owned]
        refs = user_refer_count.get(uid, 0)
    return coins, active, s_key, plan_title, max_ch, owned, selected, refs


def calculate_bdt_for_coins(coins_amount):
    with state_lock:
        c_unit = max(1, int(COINS_PER_UNIT))
        b_unit = float(BDT_PER_UNIT)
    return (float(coins_amount) / float(c_unit)) * b_unit


def format_wallet_balance_text(coins_amount):
    bdt_val = calculate_bdt_for_coins(coins_amount)
    return f"{int(coins_amount)} Coins (~৳{bdt_val:.2f})"


def build_refer_link(user_id):
    uname = get_bot_username()
    return f"https://t.me/{uname}?start=ref_{int(user_id)}"


def credit_referral_if_eligible(referred_user_id):
    ref_uid = int(referred_user_id)
    referrer_id = None
    awarded = False
    reward_amt = REFERRAL_REWARD_COINS

    with state_lock:
        reward_amt = int(REFERRAL_REWARD_COINS)
        if ref_uid in rewarded_referrals:
            return False
        referrer_id = pending_referrer_of.get(ref_uid)
        if referrer_id and int(referrer_id) != ref_uid and int(referrer_id) not in banned_users:
            rid = int(referrer_id)
            rewarded_referrals.add(ref_uid)
            user_coins[rid] = user_coins.get(rid, 0) + reward_amt
            user_refer_count[rid] = user_refer_count.get(rid, 0) + 1
            new_bal = user_coins[rid]
            awarded = True

    if awarded and referrer_id:
        save_persistent_state()
        ref_name = get_user_name(ref_uid)
        send_styled_message(
            int(referrer_id),
            f"🎊💼 <b>ওয়ালেটে রেফার বোনাস যুক্ত হয়েছে!</b>\n\n"
            f"• <b>নতুন বন্ধু:</b> <code>{esc(ref_name)}</code> ✨\n\n"
            f"• <b>বোনাস:</b> <code>+{reward_amt} Coins</code> 💰\n\n"
            f"• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(new_bal))}</code>",
            reply_markup=get_styled_reply_keyboard_dict(),
            reaction_emoji="🎁",
        )
    return awarded


def redeem_gift_code_for_user(user_id, raw_code):
    uid = int(user_id)
    ensure_user_wallet(uid)
    cleaned = (raw_code or "").strip().upper()
    if not cleaned or len(cleaned) > 30 or " " in cleaned:
        return (
            False,
            "😅🎁 <b>এটা ঠিক গিফট কোড নয় বন্ধু!</b>\n\nস্পেস ছাড়া সঠিক <b>Gift Code</b> লিখে পাঠান (যেমন: <code>NXDRK100</code>) ✨"
        )

    with state_lock:
        g_item = gift_codes.get(cleaned)
        if not g_item:
            return False, f"🙈🎟️ <b><code>{esc(cleaned)}</code> নামে কোনো সক্রিয় গিফট কোড পাওয়া যায়নি।</b>"
        claimed_set = g_item.get("claimed_by")
        if uid in claimed_set:
            return False, f"😄🎉 <b>আপনি ইতিমধ্যে <code>{esc(cleaned)}</code> গিফট কোডটি ব্যবহার করেছেন!</b>"
        max_c = int(g_item.get("max_claims", 1))
        if len(claimed_set) >= max_c:
            return False, f"⏳🎟️ <b><code>{esc(cleaned)}</code> গিফট কোডটির সীমা শেষ হয়ে গেছে।</b>"

        bonus = int(g_item.get("bonus_coins", 0))
        claimed_set.add(uid)
        user_coins[uid] = user_coins.get(uid, 0) + bonus
        new_bal = user_coins[uid]

    save_persistent_state()
    return (
        True,
        f"🎉💼 <b>গিফট ওয়ালেট বোনাস যুক্ত হয়েছে!</b>\n\n"
        f"• <b>Gift Code:</b> <code>{esc(cleaned)}</code> 🎟️\n\n"
        f"• <b>Bonus:</b> <code>+{bonus} Coins</code> 💰\n\n"
        f"• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(new_bal))}</code> ✨"
    )


def _normalize_target_identifier(raw_target):
    cleaned = (raw_target or "").strip()
    if not cleaned:
        return None, "😅📡 চ্যানেল বা গ্রুপের <code>-100...</code> ID, <code>@username</code> অথবা পাবলিক লিংক লিখে পাঠান।"

    if cleaned.startswith("https://t.me/") or cleaned.startswith("http://t.me/"):
        slug = cleaned.split("t.me/", 1)[1].strip("/").split("?")[0]
        if slug.startswith("c/"):
            parts = slug.split("/")
            if len(parts) >= 2 and parts[1].isdigit():
                return f"-100{parts[1]}", None
        if slug.startswith("joinchat/") or slug.startswith("+"):
            return None, "⚠️🔒 প্রাইভেট ইনভাইট লিংক সরাসরি রিড করা যায় না। দয়া করে চ্যানেল/গ্রুপের <code>-100...</code> Chat ID অথবা <code>@username</code> দিন।"
        if not slug:
            return None, "😅🔗 সঠিক পাবলিক লিংক বা <code>@username</code> দিন।"
        return f"@{slug.lstrip('@')}", None

    if cleaned.startswith("t.me/"):
        slug = cleaned.split("t.me/", 1)[1].strip("/").split("?")[0]
        if slug.startswith("c/"):
            parts = slug.split("/")
            if len(parts) >= 2 and parts[1].isdigit():
                return f"-100{parts[1]}", None
        if slug and not slug.startswith("+") and not slug.startswith("joinchat/"):
            return f"@{slug.lstrip('@')}", None
        return None, "⚠️🔒 প্রাইভেট ইনভাইট লিংক সরাসরি রিড করা যায় না। দয়া করে <code>-100...</code> Chat ID অথবা <code>@username</code> দিন।"

    if cleaned.lstrip("-").isdigit():
        raw_num = cleaned.lstrip("-")
        if cleaned.startswith("-100"):
            return cleaned, None
        if len(raw_num) >= 10:
            return f"-100{raw_num}", None
        return cleaned, None

    if cleaned.startswith("@"):
        return cleaned, None

    valid_uname = all(ch.isalnum() or ch == "_" for ch in cleaned) and len(cleaned) >= 4
    if valid_uname:
        return f"@{cleaned}", None

    return None, "😅📡 সঠিক <code>-100...</code> চ্যাট আইডি, <code>@username</code> অথবা পাবলিক লিংক দিন।"


def link_channel_or_group_manually(user_id, raw_target):
    """Safely resolves channel/group ID, @username, or public t.me link; returns clear error without crashing."""
    try:
        uid = int(user_id)
        ensure_user_wallet(uid)
        target_chat, err_hint = _normalize_target_identifier(raw_target)
        if not target_chat:
            return False, err_hint or "😅📡 সঠিক চ্যাট আইডি বা লিংক দিন।"

        cid_str = str(target_chat).strip()
        title_str = cid_str
        ctype_str = "group" if cid_str.startswith("-100") else "channel"

        try:
            chat_info = bot.get_chat(target_chat)
            if chat_info and getattr(chat_info, "id", None) is not None:
                cid_str = str(chat_info.id).strip()
                title_str = getattr(chat_info, "title", None) or getattr(chat_info, "username", None) or cid_str
                ctype_str = getattr(chat_info, "type", "") or ("group" if cid_str.startswith("-100") else "channel")
        except Exception as e:
            err_msg = str(e)
            if cid_str.startswith("-100") and cid_str[4:].isdigit():
                title_str = cid_str
                ctype_str = "channel"
            elif cid_str.startswith("@"):
                return (
                    False,
                    f"⚠️🚫 <b><code>{esc(cid_str)}</code> ডিটেক্ট করা যায়নি (Error)!</b>\n\n"
                    f"• চ্যানেল/গ্রুপের ইউজারনেম/লিংক সঠিক কি না দেখুন, অথবা সেখানে বটকে <b>Admin</b> বানিয়ে <code>-100...</code> ID পাঠান।\n\n"
                    f"• <b>Error Detail:</b> <code>{esc(err_msg[:110])}</code>"
                )
            else:
                return (
                    False,
                    f"⚠️🚫 <b><code>{esc(cid_str)}</code> যুক্ত করা যায়নি (Error)!</b>\n\n"
                    f"• <b>Error Detail:</b> <code>{esc(err_msg[:110])}</code>"
                )

        with state_lock:
            max_ch = int(user_sub_max_channels.get(uid, 1))
            owned = user_owned_channels.setdefault(uid, [])
            is_adm = is_admin_user(
                type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})(),
                username_override=user_usernames.get(uid, ""),
            )
            if cid_str not in owned and not is_adm:
                if max_ch < 999999 and len(owned) >= max_ch:
                    return False, f"⚠️💎 আপনার বর্তমান প্ল্যানে সর্বোচ্চ <code>{max_ch}</code>টি চ্যানেল/গ্রুপ যুক্ত করা যাবে।"
            if cid_str not in owned:
                owned.append(cid_str)
            sel = user_selected_channels.setdefault(uid, [])
            if cid_str not in sel:
                sel.append(cid_str)
            bot_added_channels.add(cid_str)
            channel_titles[cid_str] = title_str
            channel_types_map[cid_str] = ctype_str
            if cid_str not in channel_owner_map:
                channel_owner_map[cid_str] = uid
            if cid_str in unclaimed_detected_channels:
                unclaimed_detected_channels.remove(cid_str)
            if is_adm and cid_str.startswith("-100") and cid_str not in managed_group_ids:
                managed_group_ids.append(cid_str)
                _ensure_group_session_locked(cid_str)

        save_persistent_state()
        kind_lbl = "Group 👥" if ctype_str in ("group", "supergroup") else "Channel 📢"
        return (
            True,
            f"🎉✅ <b>{kind_lbl} Linked Successfully!</b>\n\n"
            f"• <b>নাম:</b> <code>{esc(title_str)}</code> ✨\n\n"
            f"• <b>ID / Handle:</b> <code>{esc(cid_str)}</code> 📡\n\n"
            f"👉 এখন <b>🚀 START PREDICTION</b> বা <b>📺 MY CHANNELS</b> থেকে সিলেক্ট করে চালু করুন!"
        )
    except Exception as e:
        logging.error(f"link_channel_or_group_manually error: {e}")
        return False, f"⚠️🚫 <b>চ্যানেল লিংক এরর:</b> <code>{esc(str(e)[:110])}</code>"


# ==========================================
# INLINE MARKUPS
# ==========================================
def get_subscription_plans_markup():
    with state_lock:
        c_unit = COINS_PER_UNIT
        b_unit = BDT_PER_UNIT
        rows = []
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            if not p.get("enabled", True):
                continue
            price = int(p.get("price_coins", 0))
            ch_lbl = "Unlimited" if int(p.get("max_channels", 1)) >= 999999 else f"{p.get('max_channels', 1)} Slot(s)"
            st_style = "success" if p_key in ("pro", "pro_plan_unlimited") else "primary"
            rows.append([
                {
                    "text": f"{p['badge']} Unlock {p['name']} • {price} Coins ({ch_lbl})",
                    "callback_data": f"sub_buy_{p_key}",
                    "style": st_style,
                }
            ])
        rows.append([
            {"text": f"💰 Add Money ({c_unit} Coins = {b_unit:g} ৳)", "callback_data": "inline_buy_coins", "style": "danger"}
        ])
    return {"inline_keyboard": rows}


def get_quick_coin_packages_markup():
    with state_lock:
        c_unit = max(1, int(COINS_PER_UNIT))
        b_unit = float(BDT_PER_UNIT)
    pkgs = [100, 200, 500, 1000]
    rows = []
    for amt in pkgs:
        tk = (float(amt) / float(c_unit)) * b_unit
        rows.append([
            {"text": f"💼 {amt} Coins — ৳{tk:g} 💸", "callback_data": f"quick_coins_{amt}", "style": "success"}
        ])
    rows.append([
        {"text": "✏️ Custom Wallet Amount", "callback_data": "inline_buy_coins_custom", "style": "primary"}
    ])
    return {"inline_keyboard": rows}


def get_add_channel_or_group_markup():
    return {
        "inline_keyboard": [
            [{"text": "📢 Add to Channel", "url": get_add_to_channel_url(), "style": "success"}],
            [{"text": "👥 Add to Group", "url": get_add_to_group_url(), "style": "primary"}],
            [{"text": "🔗 Link by ID / @Username / Link", "callback_data": "user_manual_link_prompt", "style": "primary"}],
            [{"text": "🔄 Refresh Channels", "callback_data": "user_refresh_channels", "style": "success"}],
            [{"text": "⬅️ Back", "callback_data": "user_my_channels_view", "style": "danger"}],
        ]
    }


def get_active_subscriber_channel_markup(user_id):
    _, active, _, _, max_ch, owned, selected, _ = get_user_subscription_info(user_id)
    rows = []
    if active:
        with state_lock:
            for cid in owned:
                is_sel = cid in selected
                is_run = bool(user_channel_running.get(cid, False))
                c_disp = get_channel_display(cid)
                mark = "✅" if is_sel else "☑️"
                live_tag = " [🟢 LIVE]" if is_run else ""
                rows.append([
                    {
                        "text": f"{mark} {c_disp}{live_tag}",
                        "callback_data": f"user_toggle_ch_{cid}",
                        "style": "success" if is_sel else "primary",
                    }
                ])
        if owned:
            rows.append([
                {"text": "🚀 Start Selected", "callback_data": "user_start_selected_now", "style": "success"},
                {"text": "🛑 Stop All", "callback_data": "user_stop_all_now", "style": "danger"},
            ])
        ch_cap_txt = "Unlimited" if max_ch >= 999999 else f"{len(owned)}/{max_ch}"
        if max_ch >= 999999 or len(owned) < max_ch:
            rows.append([
                {"text": f"➕ Add Channel / Group ({ch_cap_txt})", "callback_data": "user_add_ch_or_grp_menu", "style": "success"}
            ])
        rows.append([
            {"text": "🔗 Link ID / @User", "callback_data": "user_manual_link_prompt", "style": "primary"},
            {"text": "🔄 Refresh", "callback_data": "user_refresh_channels", "style": "primary"},
        ])
    else:
        rows.append([
            {"text": "💎 Unlock Subscription via Wallet", "callback_data": "inline_sub_menu", "style": "success"}
        ])
    return {"inline_keyboard": rows}


def get_welcome_inline_markup(user_id=None):
    _, active, _, _, _, owned, _, _ = get_user_subscription_info(user_id) if user_id else (0, False, None, "None", 0, [], [], 0)
    rows = []
    if active:
        if owned:
            rows.append([
                {"text": "🚀 Start Prediction", "callback_data": "user_start_pred_menu", "style": "success"},
                {"text": "📺 My Channels", "callback_data": "user_my_channels_view", "style": "primary"},
            ])
        else:
            rows.append([
                {"text": "➕ Add Channel / Group", "callback_data": "user_add_ch_or_grp_menu", "style": "success"},
                {"text": "📺 My Channels", "callback_data": "user_my_channels_view", "style": "primary"},
            ])
    else:
        rows.append([
            {"text": "💎 Premium Plans", "callback_data": "inline_sub_menu", "style": "success"},
            {"text": "💰 Add Money", "callback_data": "inline_buy_coins", "style": "danger"},
        ])
    rows.append([
        {"text": "🎁 Gift Wallet", "callback_data": "inline_gift", "style": "primary"},
        {"text": "🤝 Refer & Earn", "callback_data": "inline_refer_info", "style": "success"},
    ])
    rows.append([
        {"text": "🎲 Live Pattern", "callback_data": "inline_live_pattern", "style": "primary"},
        {"text": "📖 Bot Guide", "callback_data": "inline_bot_guide", "style": "primary"},
    ])
    rows.append([
        {"text": "🎧 Support Center", "callback_data": "inline_support", "style": "primary"},
    ])
    return {"inline_keyboard": rows}


def get_support_markup():
    with state_lock:
        sup = SUPPORT_USERNAME
    clean_user = sup.lstrip("@")
    return {
        "inline_keyboard": [
            [{"text": f"🎧 Chat with {sup} 💬", "url": f"https://t.me/{clean_user}", "style": "primary"}]
        ]
    }


def get_admin_request_markup(req_id):
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Approve (+Wallet)", "callback_data": f"adm_app_{req_id}", "style": "success"},
                {"text": "❌ Reject (Reason)", "callback_data": f"adm_rej_{req_id}", "style": "danger"},
            ]
        ]
    }


def get_secret_admin_markup():
    return {
        "inline_keyboard": [
            [
                {"text": "🟢 Engine ON", "callback_data": "sec_sig_on", "style": "success"},
                {"text": "🔴 Engine OFF", "callback_data": "sec_sig_off", "style": "danger"},
            ],
            [
                {"text": "🚀 Start All User Ch", "callback_data": "sec_start_all_user_ch", "style": "success"},
                {"text": "🛑 Stop All User Ch", "callback_data": "sec_stop_all_user_ch", "style": "danger"},
            ],
            [
                {"text": "🆓 Toggle Free Signal", "callback_data": "sec_toggle_free", "style": "primary"},
                {"text": "🎯 Set Free Target WIN", "callback_data": "sec_set_free_target", "style": "primary"},
            ],
            [
                {"text": "⚙️ Editable Settings", "callback_data": "sec_bot_settings", "style": "success"},
                {"text": "🧠 Strategy Mode", "callback_data": "sec_market_mode_menu", "style": "primary"},
            ],
            [
                {"text": "🧪 Test Signal", "callback_data": "sec_test_signal", "style": "primary"},
                {"text": "⚡ Force Signal All", "callback_data": "sec_force_signal_all", "style": "success"},
            ],
            [
                {"text": "🎯 Set Group Target WIN", "callback_data": "sec_set_target", "style": "primary"},
                {"text": "📊 Group Targets", "callback_data": "sec_grp_targets", "style": "primary"},
            ],
            [
                {"text": "📺 Detected Channels", "callback_data": "sec_all_channels", "style": "primary"},
                {"text": "🔄 Refresh Channels", "callback_data": "sec_refresh_channels", "style": "success"},
            ],
            [
                {"text": "➕ Add Group (-100)", "callback_data": "sec_add_group", "style": "success"},
                {"text": "➖ Remove Group (-100)", "callback_data": "sec_rem_group", "style": "danger"},
            ],
            [
                {"text": "💰 Edit Sub Prices", "callback_data": "sec_sub_prices_menu", "style": "success"},
                {"text": "📐 Edit Plan Slots", "callback_data": "sec_sub_slots_menu", "style": "primary"},
            ],
            [
                {"text": "🔒 Toggle Sub Plans", "callback_data": "sec_sub_toggle_menu", "style": "primary"},
                {"text": "👥 Total Users", "callback_data": "sec_users_list", "style": "primary"},
            ],
            [
                {"text": "🔍 User Lookup", "callback_data": "sec_user_lookup", "style": "primary"},
                {"text": "💼 Adjust Wallet Coins", "callback_data": "sec_adj_coins", "style": "success"},
            ],
            [
                {"text": "🚫 Ban User (Reason)", "callback_data": "sec_ban_user", "style": "danger"},
                {"text": "✅ Unban User", "callback_data": "sec_unban_user", "style": "success"},
            ],
            [
                {"text": "🎁 Create Gift Code", "callback_data": "sec_gift_create", "style": "success"},
                {"text": "📋 Gift Codes", "callback_data": "sec_gift_list", "style": "primary"},
            ],
            [
                {"text": "🗑️ Delete Gift Code", "callback_data": "sec_gift_del", "style": "danger"},
                {"text": "📥 Pending Deposits", "callback_data": "sec_pending_reqs", "style": "primary"},
            ],
            [
                {"text": "📢 Broadcast Notice", "callback_data": "sec_broadcast", "style": "primary"},
                {"text": "🔄 Send Update (/start)", "callback_data": "sec_send_update_notice", "style": "success"},
            ],
            [
                {"text": "💾 Backup Wallet DB", "callback_data": "sec_backup_now", "style": "primary"},
                {"text": "♻️ Reset Stats", "callback_data": "sec_reset_stats", "style": "danger"},
            ],
        ]
    }


def get_bot_settings_markup():
    with state_lock:
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        sup = SUPPORT_USERNAME
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT
        ref_b = REFERRAL_REWARD_COINS
        brand_t = BRAND_BUTTON_TEXT
        react_on = SIGNAL_REACTIONS_ENABLED
        react_e = SIGNAL_REACTION_EMOJI
        res_on = SHOW_RESULT_MESSAGES
        lock_en = ENABLE_PRIVATE_CHANNEL_LOCK
    return with_back_button({
        "inline_keyboard": [
            [
                {"text": f"📲 Edit bKash: {bk}", "callback_data": "sec_set_bkash", "style": "primary"},
                {"text": f"📲 Edit Nagad: {ng}", "callback_data": "sec_set_nagad", "style": "primary"},
            ],
            [
                {"text": f"🎧 Support: {sup}", "callback_data": "sec_set_support", "style": "primary"},
                {"text": f"💱 Rate: {c_u}={b_u:g}৳", "callback_data": "sec_set_coin_rate", "style": "primary"},
            ],
            [
                {"text": f"🏷️ Brand: {brand_t[:26]}", "callback_data": "sec_set_brand", "style": "success"},
            ],
            [
                {"text": f"{'🟢' if react_on else '🔴'} React: {react_e}", "callback_data": "sec_toggle_reaction", "style": "success" if react_on else "danger"},
                {"text": "😀 Set Emoji", "callback_data": "sec_set_reaction_emoji", "style": "primary"},
            ],
            [
                {"text": f"{'🟢' if res_on else '🔴'} WIN/LOSS: {'ON' if res_on else 'OFF'}", "callback_data": "sec_toggle_result_msg", "style": "success" if res_on else "danger"},
                {"text": f"🤝 Refer: +{ref_b}c", "callback_data": "sec_set_ref_bonus", "style": "primary"},
            ],
            [
                {"text": f"{'🟢' if lock_en else '🔴'} Lock: {'ON' if lock_en else 'OFF'}", "callback_data": "sec_toggle_ch_lock", "style": "success" if lock_en else "danger"},
                {"text": "📢 Force URL/ID", "callback_data": "sec_set_force_ch", "style": "primary"},
            ],
        ]
    })


def get_market_mode_markup():
    with state_lock:
        cur = forced_market_mode
    modes = ["AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"]
    rows = []
    for m in modes:
        mark = "✅ " if cur == m else ""
        rows.append([
            {"text": f"{mark}{m}", "callback_data": f"sec_set_mmode_{m}", "style": "success" if cur == m else "primary"}
        ])
    return with_back_button({"inline_keyboard": rows})


def get_sub_price_edit_markup():
    rows = []
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            rows.append([
                {"text": f"✏️ {p['name']} ({p['price_coins']} Coins)", "callback_data": f"sec_edit_price_{p_key}", "style": "primary"}
            ])
    return with_back_button({"inline_keyboard": rows})


def get_sub_slots_edit_markup():
    rows = []
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            slot_lbl = "Unlimited" if int(p.get("max_channels", 1)) >= 999999 else str(p.get("max_channels", 1))
            rows.append([
                {"text": f"📐 {p['name']} (Slots: {slot_lbl})", "callback_data": f"sec_edit_slots_{p_key}", "style": "primary"}
            ])
    return with_back_button({"inline_keyboard": rows})


def get_sub_toggle_markup():
    rows = []
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            is_en = bool(p.get("enabled", True))
            st_icon = "🟢" if is_en else "🔴"
            rows.append([
                {"text": f"{st_icon} {p['name']}", "callback_data": f"sec_toggle_plan_{p_key}", "style": "success" if is_en else "danger"}
            ])
    return with_back_button({"inline_keyboard": rows})


def build_admin_support_message(user_id=None):
    with state_lock:
        sup = SUPPORT_USERNAME
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT
    name_line = f"👋✨ হ্যালো <b>{esc(get_user_name(user_id))}</b>,\n\n" if user_id else "👋✨ হ্যালো বন্ধু,\n\n"
    return (
        "<b>🎧 WALLET &amp; SUPPORT CENTER 💬</b>\n\n"
        f"{name_line}"
        f"• <b>Support Desk:</b> {esc(sup)}\n\n"
        f"• <b>bKash Money:</b> <code>{esc(bk)}</code> 📲\n\n"
        f"• <b>Nagad Money:</b> <code>{esc(ng)}</code> 📲\n\n"
        f"• <b>Wallet Rate:</b> <code>{c_u} Coins = {b_u:g} ৳</code> 💰"
    )


def build_bot_guide_text(user_id=None):
    with state_lock:
        ref_b = REFERRAL_REWARD_COINS
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT
    return (
        "<b>📖 SMART WALLET &amp; BOT GUIDE ✨</b>\n\n"
        "• <b>ধাপ ১:</b> <b>💰 ADD MONEY</b> বা <b>🎁 GIFT WALLET</b> দিয়ে ওয়ালেট ব্যালেন্স বাড়ান অথবা রেফার করে বোনাস নিন 💼।\n\n"
        "• <b>ধাপ ২:</b> <b>💎 PREMIUM PLANS</b> থেকে আপনার পছন্দমতো প্ল্যান আনলক করুন 👑।\n\n"
        "• <b>ধাপ ৩:</b> <b>📺 MY CHANNELS</b> চেপে চ্যানেল/গ্রুপ যুক্ত করুন (অথবা <code>-100...</code> ID / <code>@username</code> / পাবলিক লিংক পাঠান) ও সিলেক্ট করুন 📡।\n\n"
        "• <b>ধাপ ৪:</b> <b>🚀 START PREDICTION</b> চাপলে লাইভ সিগন্যাল শুরু হয়ে যাবে 🚀।\n\n"
        f"• <b>Refer Reward:</b> <code>+{ref_b} Coins</code>/ref  |  <b>Rate:</b> <code>{c_u} Coins = {b_u:g} ৳</code>"
    )


def build_live_pattern_text():
    with state_lock:
        m_mode = active_market_mode
        f_mode = forced_market_mode
        m_tag = last_market_tag
        conf = pending_confidence
        hist_len = len(last_history_cache)
        recent_outcomes = [determine_big_small(n) for _, n in last_history_cache[-8:]] if last_history_cache else []
    seq_str = " → ".join(recent_outcomes) if recent_outcomes else "No recent data"
    return (
        "<b>🎲⚡ LIVE MARKET &amp; PATTERN ENGINE</b>\n\n"
        f"• <b>Active Engine:</b> <code>{esc(m_mode)}</code>  |  <b>Mode:</b> <code>{esc(f_mode)}</code>\n\n"
        f"• <b>Market Rhythm:</b> <code>{esc(m_tag)}</code>  |  <b>Accuracy:</b> <code>{conf}%</code> 🎯\n\n"
        f"• <b>Samples:</b> <code>{hist_len}</code>\n\n"
        f"• <b>Recent Flow:</b> <code>{esc(seq_str)}</code>"
    )


def prompt_user_gift_code(chat_id, user_id, edit_msg_id=None):
    uid = int(user_id)
    with state_lock:
        waiting_gift_code_users.add(uid)
    txt = (
        "<b>🎁💰 GIFT WALLET REWARD</b>\n\n"
        f"👋✨ <b>{esc(get_user_name(uid))}</b>, আপনার গিফট কোডটি লিখে পাঠান।\n\n"
        "উদাহরণ: <code>NXDRK100</code> 🎟️"
    )
    if edit_msg_id:
        edit_styled_message(chat_id, edit_msg_id, txt)
    else:
        send_styled_message(chat_id, txt, reply_markup=get_styled_reply_keyboard_dict(), reaction_emoji="🎁")


# ==========================================
# CHANNEL VERIFY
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
        try:
            if int(uid) in ADMIN_IDS or int(uid) == int(ADMIN_ID):
                return True
        except (ValueError, TypeError):
            pass

    with state_lock:
        lock_enabled = bool(ENABLE_PRIVATE_CHANNEL_LOCK)
        already_verified = (uid in join_requested_users) or (uid in verified_private_users)
        if already_verified:
            verified_private_users.add(uid)

    if not lock_enabled:
        return True
    if already_verified:
        return True

    ch_id = get_effective_channel_id()
    if ch_id:
        try:
            member = bot.get_chat_member(ch_id, uid)
            status = getattr(member, "status", "")
            if status in ("creator", "administrator", "member") or (
                status == "restricted" and getattr(member, "is_member", False)
            ):
                with state_lock:
                    verified_private_users.add(uid)
                save_persistent_state()
                return True
        except Exception:
            if allow_existing_member_fallback:
                with state_lock:
                    verified_private_users.add(uid)
                save_persistent_state()
                return True
            return False

    if allow_existing_member_fallback:
        with state_lock:
            verified_private_users.add(uid)
        save_persistent_state()
        return True

    return False


def get_lock_markup():
    with state_lock:
        ch_url = FORCE_CHANNEL_URL if FORCE_CHANNEL_URL else "https://t.me/+KiTyaxnZGzs5NTNl"
    return {
        "inline_keyboard": [
            [{"text": "📢 চ্যানেল জয়েন / রিকোয়েস্ট করুন", "url": ch_url, "style": "primary"}],
            [{"text": "✅ ভেরিফাই করুন", "callback_data": "verify_channel", "style": "success"}],
        ]
    }


def send_lock_prompt(chat_id, user_name="বন্ধু", reply_to_msg=None, edit_msg_id=None):
    text = (
        "<b>🔒✨ CHANNEL VERIFICATION</b>\n\n"
        f"👋 হ্যালো <b>{esc(user_name)}</b>!\n\n"
        "আগে আমাদের চ্যানেলে জয়েন করুন, তারপর নিচের <b>✅ ভেরিফাই করুন</b> বাটনে চাপ দিন।"
    )
    if edit_msg_id:
        edit_styled_message(chat_id, edit_msg_id, text, reply_markup=get_lock_markup())
    else:
        rep_id = reply_to_msg.message_id if reply_to_msg is not None else None
        send_styled_message(chat_id, text, reply_markup=get_lock_markup(), reply_to_message_id=rep_id)


def check_access_allowed(message_or_call, is_callback=False):
    if not guard_not_banned(message_or_call, is_callback=is_callback):
        return False

    if is_callback:
        chat = message_or_call.message.chat if message_or_call.message else None
        msg_id = message_or_call.message.message_id if message_or_call.message else None
        user_obj = message_or_call.from_user
        user_id = int(user_obj.id)
        register_user_identity(user_obj)
        chat_id = chat.id if chat else user_id
        if chat and chat.type in ("group", "supergroup", "channel"):
            return True
        if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=False):
            return True
        try:
            bot.answer_callback_query(message_or_call.id, "🔒 চ্যানেল জয়েন করে ভেরিফাই করুন!", show_alert=True)
        except Exception:
            pass
        send_lock_prompt(chat_id, user_name=format_user_display_name(user_obj), edit_msg_id=msg_id)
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
# WELCOME, WALLET, PLANS, CHANNELS & ADMIN
# ==========================================
def send_single_short_welcome(chat_id, user_id, bonus_note=""):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, _, refs = get_user_subscription_info(user_id)
    ch_txt = f"{len(owned)}/{'∞' if max_ch >= 999999 else max_ch}"
    sub_lbl = f"{plan_title} ({ch_txt})" if active else "None"
    ref_link = build_refer_link(user_id)

    with state_lock:
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT
        ref_b = REFERRAL_REWARD_COINS
        sup = SUPPORT_USERNAME

    short_msg = (
        "<b>💼⚡ NX DARK™ WALLET &amp; SIGNAL BOT</b>\n\n"
        f"👋✨ স্বাগতম, <b>{esc(name)}</b>!{bonus_note}\n\n"
        f"• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(coins))}</code> 💰\n\n"
        f"• <b>Active Plan:</b> <code>{esc(sub_lbl)}</code> 👑\n\n"
        f"• <b>Total Refers:</b> <code>{refs}</code> 🤝\n\n"
        "• <b>সহজ নিয়ম:</b> <b>📺 MY CHANNELS</b> চেপে চ্যানেল বা গ্রুপ যুক্ত করুন (অথবা <code>-100...</code> ID / <code>@username</code> / লিংক দিন), সিলেক্ট করুন, তারপর <b>🚀 START PREDICTION</b> চাপুন।\n\n"
        f"• <b>Coin Rate:</b> <code>{c_u} Coins = {b_u:g} ৳</code> 💱\n\n"
        f"• <b>bKash:</b> <code>{esc(bk)}</code>  |  <b>Nagad:</b> <code>{esc(ng)}</code> 📲\n\n"
        f"• <b>Gift Wallet:</b> /gift 🎁  |  <b>Refer:</b> <code>+{ref_b}</code>/ref\n\n"
        f"• <b>Refer Link:</b> <code>{esc(ref_link)}</code> 🔗\n\n"
        f"• <b>Support:</b> {esc(sup)} 🎧"
    )
    send_styled_message(chat_id, short_msg, reply_markup=get_styled_reply_keyboard_dict(), reaction_emoji="🔥")
    send_styled_message(chat_id, "<b>🎛️✨ QUICK WALLET &amp; SIGNAL BAR</b>", reply_markup=get_welcome_inline_markup(user_id))


def build_my_wallet_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, selected, refs = get_user_subscription_info(user_id)
    link = build_refer_link(user_id)
    with state_lock:
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        ref_b = REFERRAL_REWARD_COINS
    sub_lbl = f"🟢 {esc(plan_title)}" if active else "⚪ Free Wallet"
    return (
        "<b>💼💰 MY DIGITAL WALLET</b>\n\n"
        f"👤 <b>Account:</b> <code>{esc(name)}</code> (<code>{int(user_id)}</code>)\n\n"
        f"• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(coins))}</code> 💵\n\n"
        f"• <b>Exchange Rate:</b> <code>{c_u} Coins = {b_u:g} ৳</code> 💱\n\n"
        f"• <b>Plan Status:</b> {sub_lbl}  |  <b>Channels:</b> <code>{len(selected)}/{len(owned)}</code>\n\n"
        f"• <b>Referrals:</b> <code>{refs}</code> (<code>+{ref_b}</code>/ref) 🤝\n\n"
        f"• <b>bKash:</b> <code>{esc(bk)}</code>  |  <b>Nagad:</b> <code>{esc(ng)}</code> 📲\n\n"
        f"• <b>Invite Link:</b> <code>{esc(link)}</code> 🔗"
    )


def build_premium_plans_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, _, _ = get_user_subscription_info(user_id)
    cur_lbl = f"{plan_title} ({len(owned)}/{'∞' if max_ch >= 999999 else max_ch})" if active else "Free Wallet"

    with state_lock:
        lines = [
            "<b>💎👑 PREMIUM WALLET PLANS</b>\n",
            f"👤 <b>{esc(name)}</b>\n",
            f"• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(coins))}</code> 💰\n",
            f"• <b>Active Plan:</b> <code>{esc(cur_lbl)}</code>\n",
        ]
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            st_lbl = "" if p.get("enabled", True) else " <i>(Off)</i>"
            c_lim = "Unlimited" if int(p.get("max_channels", 1)) >= 999999 else f"{p.get('max_channels', 1)} Slot(s)"
            lines.append(
                f"{p['badge']} <b>{esc(p['name'])}</b> — <code>{p['price_coins']} Coins</code> (<code>{esc(c_lim)}</code>){st_lbl}\n"
                f"   <i>{esc(p['desc'])}</i>\n"
            )
    return "\n".join(lines).strip()


def build_my_plan_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, selected, refs = get_user_subscription_info(user_id)
    link = build_refer_link(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)
    with state_lock:
        ref_b = REFERRAL_REWARD_COINS
    sub_lbl = f"🟢 {esc(plan_title)} (Slots: <code>{len(owned)}/{ch_cap}</code> | Selected: <code>{len(selected)}</code>)" if active else "⚪ Free Wallet (No Active Plan)"
    return (
        "<b>👑💼 MY PLAN &amp; WALLET</b>\n\n"
        f"👤 <b>{esc(name)}</b>\n\n"
        f"• <b>Plan:</b> {sub_lbl}\n\n"
        f"• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(coins))}</code> 💰\n\n"
        f"• <b>Refers:</b> <code>{refs}</code> (<code>+{ref_b}</code>/ref) 🤝\n\n"
        f"• <b>Refer Link:</b> <code>{esc(link)}</code> 🔗"
    )


def build_my_channels_text(user_id):
    _, active, _, plan_title, max_ch, owned, selected, _ = get_user_subscription_info(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)

    with state_lock:
        run_map = dict(user_channel_running)
        added_set = set(bot_added_channels)

    lines = [
        "<b>📺📡 MY CHANNELS &amp; GROUPS</b>\n",
        f"• <b>Plan:</b> <code>{esc(plan_title if active else 'Free Wallet')}</code>\n",
        f"• <b>Slots:</b> <code>{len(owned)}/{ch_cap}</code>  |  <b>Selected:</b> <code>{len(selected)}</code>\n",
    ]
    if owned:
        lines.append("<b>আপনার যুক্ত চ্যানেল / গ্রুপসমূহ (ক্লিক করে সিলেক্ট করুন):</b>\n")
        for idx, cid in enumerate(owned, start=1):
            sel_st = "✅ Selected" if cid in selected else "⬜ Unselected"
            r_st = "🟢 LIVE" if run_map.get(cid) else "⏸️ STOPPED"
            a_st = "Admin Active" if cid in added_set else "Connected"
            c_disp = get_channel_display(cid)
            lines.append(f"{idx}. <code>{esc(c_disp)}</code>\n   <code>{sel_st}</code>  |  <code>{r_st}</code>  ({a_st})\n")
    else:
        lines.append(
            "📭 এখনো কোনো চ্যানেল বা গ্রুপ যুক্ত হয়নি।\n\n"
            "👉 নিচের <b>Add Channel / Group</b> বাটনে চেপে <b>Channel</b> বা <b>Group</b> অ্যাড করুন অথবা <b>Link by ID / @Username / Link</b> চাপুন।"
        )
    return "\n".join(lines).strip()


def build_all_detected_channels_text():
    with state_lock:
        added = list(bot_added_channels)
        titles = dict(channel_titles)
        owners = dict(channel_owner_map)
        run_map = dict(user_channel_running)
        grps = list(managed_group_ids)
        unclaimed = list(unclaimed_detected_channels)
    lines = [
        "<b>📺📡 ALL DETECTED CHANNELS &amp; GROUPS</b>\n",
        f"• <b>Bot Active Channels/Groups:</b> <code>{len(added)}</code>\n",
        f"• <b>Managed Groups:</b> <code>{len(grps)}</code>\n",
        f"• <b>Unclaimed Detected:</b> <code>{len(unclaimed)}</code>\n",
    ]
    if not added:
        lines.append("📭 কোনো চ্যানেল বা গ্রুপে বটকে এখনো ডিটেক্ট করা যায়নি।")
    else:
        for i, cid in enumerate(added, start=1):
            ct = titles.get(cid, cid)
            own = owners.get(cid, "Unclaimed")
            st = "🟢 LIVE" if run_map.get(cid) else "⏸️ IDLE"
            lines.append(f"{i}. <b>{esc(ct)}</b>\n   ID: <code>{esc(cid)}</code>  •  Owner: <code>{esc(str(own))}</code>  •  <code>{st}</code>\n")
    if grps:
        lines.append("<b>Managed Groups:</b> " + ", ".join(f"<code>{esc(g)}</code>" for g in grps))
    return "\n".join(lines).strip()


def start_buy_coins_flow(chat_id, user_id, edit_msg_id=None, preset_coins=None):
    uid = int(user_id)
    name = get_user_name(uid)
    with state_lock:
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT

    if preset_coins is not None and int(preset_coins) > 0:
        coins_amt = int(preset_coins)
        bdt_amt = calculate_bdt_for_coins(coins_amt)
        with state_lock:
            coin_buy_sessions[uid] = {
                "step": "WAITING_SCREENSHOT",
                "coins": coins_amt,
                "bdt": bdt_amt,
                "photo_file_id": None,
                "sender_number": None,
            }
        text = (
            "<b>🧾💼 WALLET DEPOSIT SUMMARY</b>\n\n"
            f"👤 <b>{esc(name)}</b>\n\n"
            f"• <b>Wallet Coins:</b> <code>{coins_amt}</code> 💰\n\n"
            f"• <b>Amount:</b> <code>{bdt_amt:.2f} ৳</code> 💸\n\n"
            f"• <b>bKash:</b> <code>{esc(bk)}</code>  |  <b>Nagad:</b> <code>{esc(ng)}</code> 📲\n\n"
            "📸 এবার টাকা পাঠানোর <b>স্ক্রিনশট ছবি</b> আপলোড করুন।"
        )
        if edit_msg_id:
            edit_styled_message(chat_id, edit_msg_id, text)
        else:
            send_styled_message(chat_id, text, reply_markup=get_styled_reply_keyboard_dict())
        return

    with state_lock:
        coin_buy_sessions[uid] = {
            "step": "WAITING_AMOUNT",
            "coins": None,
            "bdt": None,
            "photo_file_id": None,
            "sender_number": None,
        }
    text = (
        "<b>💰💼 ADD MONEY TO WALLET</b>\n\n"
        f"👤 <b>{esc(name)}</b>\n\n"
        f"• <b>Exchange Rate:</b> <code>{c_u} Coins = {b_u:g} ৳</code> 💱\n\n"
        f"• <b>bKash:</b> <code>{esc(bk)}</code> 📲\n\n"
        f"• <b>Nagad:</b> <code>{esc(ng)}</code> 📲\n\n"
        "👉 নিচ থেকে ওয়ালেট প্যাকেজ বেছে নিন অথবা কত <b>Coins</b> নিতে চান সংখ্যায় লিখুন (যেমন: <code>100</code>, <code>200</code>)।"
    )
    if edit_msg_id:
        edit_styled_message(chat_id, edit_msg_id, text, reply_markup=get_quick_coin_packages_markup())
    else:
        send_styled_message(chat_id, text, reply_markup=get_quick_coin_packages_markup())


def build_group_list_text():
    with state_lock:
        grp_list = list(managed_group_ids)
    if not grp_list:
        return "📭 কোনো <code>-100</code> গ্রুপ চ্যাট আইডি যুক্ত নেই।"
    lines = ["📋 <b>Managed Group IDs:</b>\n"]
    for idx, gid in enumerate(grp_list, start=1):
        lines.append(f"{idx}. <code>{esc(gid)}</code>")
    return "\n".join(lines)


def build_group_targets_report_text():
    with state_lock:
        grp_list = list(managed_group_ids)
        sessions_copy = {k: dict(v) for k, v in group_target_sessions.items()}

    if not grp_list:
        return "📭 কোনো গ্রুপ যুক্ত নেই।"

    lines = ["🎯 <b>Group Targets &amp; Stats:</b>\n"]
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
            f"<b>{idx}. Group:</b> <code>{esc(gid)}</code> (<code>{esc(st)}</code>)\n"
            f"• <b>Target:</b> <code>{esc(t_disp)}</code>  |  <b>Signals:</b> <code>{sig_cnt}</code>\n"
            f"• <b>WIN:</b> <code>{w_cnt}</code>  |  <b>LOSS:</b> <code>{l_cnt}</code>  |  <b>Under Step:</b> <code>{max_step}</code> <i>(Cur: {cur_step})</i>\n"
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
        "<b>👥💼 USERS &amp; WALLET DIRECTORY</b>\n",
        f"• <b>Total Users:</b> <code>{len(uids)}</code>  |  <b>Banned:</b> <code>{len(bans_copy)}</code>\n",
    ]
    for idx, uid in enumerate(uids[:60], start=1):
        uname = unames_copy.get(uid)
        handle_str = f"@{uname}" if uname else "no_username"
        disp_str = names_copy.get(uid, f"User {uid}")
        c_bal = coins_copy.get(uid, 0)
        p_key = sub_copy.get(uid) if sub_act_copy.get(uid) else None
        p_lbl = SUBSCRIPTION_PLANS[p_key]["name"] if p_key in SUBSCRIPTION_PLANS else "Free Wallet"
        if uid in bans_copy:
            b_reason = bans_copy[uid].get("reason", "Banned")
            lines.append(
                f"{idx}. <code>{uid}</code> • <b>{esc(handle_str)}</b> ({esc(disp_str)})\n"
                f"   💼 <code>{c_bal}c</code> • <code>{esc(p_lbl)}</code> • 🚫 <code>{esc(b_reason)}</code>\n"
            )
        else:
            lines.append(
                f"{idx}. <code>{uid}</code> • <b>{esc(handle_str)}</b> ({esc(disp_str)})\n"
                f"   💼 <code>{c_bal}c</code> • <code>{esc(p_lbl)}</code>\n"
            )

    if len(uids) > 60:
        lines.append(f"\n... এবং আরও <code>{len(uids) - 60}</code> জন (মোট <code>{len(uids)}</code>)।")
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
            return f"🔍 <code>{esc(query_text)}</code> দিয়ে কোনো ইউজার পাওয়া যায়নি।"

        uname = user_usernames.get(matched_uid)
        handle_str = f"@{uname}" if uname else "No username"
        disp_str = user_display_names.get(matched_uid, f"User {matched_uid}")
        coins_bal = user_coins.get(matched_uid, 0)
        s_key = user_sub_key.get(matched_uid) if user_sub_active.get(matched_uid) else None
        p_name = SUBSCRIPTION_PLANS[s_key]["name"] if s_key in SUBSCRIPTION_PLANS else "Free Wallet"
        owned_ch = list(user_owned_channels.get(matched_uid, []))
        ref_c = user_refer_count.get(matched_uid, 0)
        b_info = banned_users.get(matched_uid)

    ban_line = f"🚫 <b>Banned:</b> <code>YES</code> (<code>{esc(b_info.get('reason', 'N/A'))}</code>)" if b_info else "✅ <b>Status:</b> <code>Active</code>"
    ch_line = ", ".join(esc(get_channel_display(c)) for c in owned_ch) if owned_ch else "None"
    return (
        "<b>🔍💼 USER WALLET PROFILE</b>\n\n"
        f"• <b>ID:</b> <code>{matched_uid}</code>  |  <b>Username:</b> <code>{esc(handle_str)}</code>\n\n"
        f"• <b>Name:</b> <code>{esc(disp_str)}</code>\n\n"
        f"• <b>Wallet:</b> <code>{esc(format_wallet_balance_text(coins_bal))}</code>  |  <b>Plan:</b> <code>{esc(p_name)}</code>\n\n"
        f"• <b>Refers:</b> <code>{ref_c}</code>  |  {ban_line}\n\n"
        f"• <b>Channels/Groups:</b> <code>{ch_line}</code>"
    )


def build_gift_codes_list_text():
    with state_lock:
        items = [
            (k, v.get("bonus_coins", 0), v.get("max_claims", 1), len(v.get("claimed_by", set())))
            for k, v in gift_codes.items()
        ]
    if not items:
        return "📭 কোনো গিফট কোড নেই।"
    lines = ["🎁💰 <b>Active Gift Wallet Codes:</b>\n"]
    for code, bonus, max_c, used_c in items:
        lines.append(f"• <code>{esc(code)}</code> → <b>+{bonus} Coins</b> (<code>{used_c}/{max_c}</code>)")
    return "\n".join(lines)


def build_bot_settings_text():
    with state_lock:
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        sup = SUPPORT_USERNAME
        c_u = COINS_PER_UNIT
        b_u = BDT_PER_UNIT
        ref_b = REFERRAL_REWARD_COINS
        brand_t = BRAND_BUTTON_TEXT
        react_on = SIGNAL_REACTIONS_ENABLED
        react_e = SIGNAL_REACTION_EMOJI
        res_on = SHOW_RESULT_MESSAGES
        f_url = FORCE_CHANNEL_URL
        f_id = FORCE_CHANNEL_ID or "Auto"
        d_ch = detected_channel_id or "None"
        lock_en = ENABLE_PRIVATE_CHANNEL_LOCK
    return (
        "<b>⚙️✏️ EDITABLE BOT &amp; WALLET SETTINGS</b>\n\n"
        f"• <b>bKash:</b> <code>{esc(bk)}</code>  |  <b>Nagad:</b> <code>{esc(ng)}</code> 📲\n\n"
        f"• <b>Support:</b> {esc(sup)} 🎧\n\n"
        f"• <b>Brand Button:</b> <code>{esc(brand_t)}</code> 🏷️\n\n"
        f"• <b>Reaction:</b> <code>{'ON' if react_on else 'OFF'} ({esc(react_e)})</code>  |  <b>WIN/LOSS:</b> <code>{'ON' if res_on else 'OFF'}</code>\n\n"
        f"• <b>Wallet Rate:</b> <code>{c_u} Coins = {b_u:g} ৳</code>  |  <b>Refer:</b> <code>+{ref_b}</code>\n\n"
        f"• <b>Force Channel Lock:</b> <code>{'ON' if lock_en else 'OFF'}</code>\n\n"
        f"• <b>Force URL:</b> <code>{esc(f_url)}</code>\n\n"
        f"• <b>Force ID:</b> <code>{esc(f_id)}</code>  (Detected: <code>{esc(d_ch)}</code>)"
    )


def build_secret_admin_panel_text(admin_uid):
    admin_name = get_user_name(admin_uid)
    coins, _, _, _, _, _, _, refs = get_user_subscription_info(admin_uid)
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
        det_ch_cnt = len(bot_added_channels)
        active_own_ch = sum(1 for v in user_channel_running.values() if v)
        gift_cnt = len(gift_codes)
        bk = BKASH_NUMBER
        ng = NAGAD_NUMBER
        sup = SUPPORT_USERNAME
        brand_t = BRAND_BUTTON_TEXT
        mm = forced_market_mode
        react_str = f"{'ON' if SIGNAL_REACTIONS_ENABLED else 'OFF'}({SIGNAL_REACTION_EMOJI})"
        sub_summary = " | ".join(
            f"{SUBSCRIPTION_PLANS[k]['name']}:{SUBSCRIPTION_PLANS[k]['price_coins']}c"
            for k in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited")
        )
    return (
        "<b>🛡️💼 MASTER ADMIN &amp; WALLET PANEL</b>\n\n"
        f"• <b>Version:</b> <code>{esc(CODE_VERSION)}</code>  |  <b>DB:</b> <code>{esc(os.path.basename(STATE_FILE))}</code>\n\n"
        f"• <b>Admin:</b> <code>{esc(admin_name)}</code> (<code>{admin_uid}</code>)\n\n"
        f"• <b>bKash:</b> <code>{esc(bk)}</code>  |  <b>Nagad:</b> <code>{esc(ng)}</code>\n\n"
        f"• <b>Support:</b> {esc(sup)}  |  <b>Mode:</b> <code>{esc(mm)}</code>\n\n"
        f"• <b>Brand:</b> <code>{esc(brand_t)}</code>\n\n"
        f"• <b>Reaction:</b> <code>{esc(react_str)}</code>\n\n"
        f"• <b>Engine:</b> <code>{'🟢 ON' if sig_on else '🔴 OFF'}</code>  |  <b>Free Mode:</b> <code>{'🟢 ON' if free_on else '🔴 OFF'}</code>\n\n"
        f"• <b>Free Today:</b> <code>{free_cnt_today}</code>  |  <b>Free Target:</b> <code>{esc(free_target_disp)}</code>\n\n"
        f"• <b>Prices:</b> <code>{esc(sub_summary)}</code>\n\n"
        f"• <b>Users:</b> <code>{tot_u}</code>  |  <b>Banned:</b> <code>{ban_u}</code>\n\n"
        f"• <b>Groups:</b> <code>{grp_cnt}</code>  |  <b>Active Ch/Grp:</b> <code>{det_ch_cnt}</code> (Live: <code>{active_own_ch}</code>)\n\n"
        f"• <b>Gifts:</b> <code>{gift_cnt}</code>  |  <b>Pending Deposits:</b> <code>{pending_cnt}</code>\n\n"
        f"• <b>Admin Wallet:</b> <code>{esc(format_wallet_balance_text(coins))}</code>  |  <b>Refers:</b> <code>{refs}</code>\n\n"
        + format_stats_block()
    )


def send_pending_requests_to_admin(chat_id):
    with state_lock:
        reqs = list(pending_coin_requests.values())

    if not reqs:
        send_styled_message(chat_id, "📭💼 বর্তমানে কোনো পেন্ডিং ওয়ালেট ডিপোজিট রিকোয়েস্ট নেই।", reply_markup=with_back_button({}))
        return

    for r in reqs:
        caption = (
            "<b>📥💰 PENDING WALLET DEPOSIT</b>\n\n"
            f"• <b>Req ID:</b> <code>{esc(r['req_id'])}</code>\n\n"
            f"• <b>User:</b> <code>{esc(r['user_name'])}</code> (<code>{r['user_id']}</code>)\n\n"
            f"• <b>Coins:</b> <code>{r['coins']}</code>  |  <b>Amount:</b> <code>{r['bdt']:.2f} ৳</code>\n\n"
            f"• <b>Sender Number:</b> <code>{esc(r['sender_number'])}</code>"
        )
        try:
            if r.get("photo_file_id"):
                bot.send_photo(
                    chat_id,
                    r["photo_file_id"],
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=types.InlineKeyboardMarkup().add(
                        types.InlineKeyboardButton("✅ Approve (+Wallet)", callback_data=f"adm_app_{r['req_id']}"),
                        types.InlineKeyboardButton("❌ Reject (Reason)", callback_data=f"adm_rej_{r['req_id']}"),
                    ),
                )
            else:
                send_styled_message(chat_id, caption, reply_markup=get_admin_request_markup(r["req_id"]))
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
        "<b>📊📈 SESSION &amp; PERFORMANCE REPORT</b>\n\n"
        f"• <b>Pattern:</b> <code>{esc(m_mode)}</code> <i>({esc(m_tag)})</i>\n\n"
        f"• <b>Signals:</b> <code>{t_sig}</code>  |  <b>WIN:</b> <code>{t_win}</code> 🏆  |  <b>LOSS:</b> <code>{t_loss}</code>\n\n"
        f"• <b>Accuracy:</b> <code>{win_rate:.1f}%</code> 🎯\n\n"
        f"• <b>Max Streak:</b> <code>W:{h_win} / L:{h_loss}</code> <i>(Cur: W:{c_win} / L:{c_loss})</i>"
    )


def record_outcome(is_win):
    global total_wins, total_losses, current_win_streak, current_loss_streak
    global highest_win_streak, highest_loss_streak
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


def reset_all_stats():
    global total_signals, total_wins, total_losses
    global current_win_streak, current_loss_streak, highest_win_streak, highest_loss_streak
    with state_lock:
        total_signals = 0
        total_wins = 0
        total_losses = 0
        current_win_streak = 0
        current_loss_streak = 0
        highest_win_streak = 0
        highest_loss_streak = 0


# ==========================================
# API & 4-MARKET PATTERN ENGINE
# ==========================================
def fetch_history():
    global last_history_cache
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }
    try:
        response = requests.get(API_URL, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            list_data = None
            if isinstance(data, dict):
                list_data = data.get("data", {}).get("list") or data.get("data") or data.get("list")
            elif isinstance(data, list):
                list_data = data

            if list_data:
                history = []
                for item in reversed(list_data):
                    issue_number = str(item.get("issueNumber") or item.get("issue") or "")
                    number = int(item.get("number") if item.get("number") is not None else item.get("result", 0))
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
        return None if tot == 0 else ("BIG" if big_to_big >= big_to_small else "SMALL")
    tot = small_to_big + small_to_small
    return None if tot == 0 else ("BIG" if small_to_big >= small_to_small else "SMALL")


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
    alt_ratio = sum(1 for a, b in zip(recent_slice, recent_slice[1:]) if a != b) / (len(recent_slice) - 1)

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
    side_badge = "🟥 <b>BIG</b> 🔥" if prediction == "BIG" else "🟦 <b>SMALL</b> ⚡"

    if free_today_num is not None:
        tgt_part = f" (<code>{esc(free_target_str)}</code>)" if free_target_str else ""
        tier_line = f"🆓🎁 <b>Owner Free Today:</b> <code>#{free_today_num}</code>{tgt_part}\n\n"
    elif plan_label:
        tier_line = f"💎💼 <b>{esc(plan_label)} • Unlimited</b>\n\n"
    elif grp_progress:
        tier_line = f"🎯🏆 <b>Group Target:</b> <code>{esc(grp_progress)}</code>\n\n"
    else:
        tier_line = "👑✨ <b>Classic Signal</b>\n\n"

    return (
        "<b>⚡💼 WINGO 30S PREDICTOR</b>\n\n"
        f"{tier_line}"
        f"• <b>Period:</b> <code>{esc(period_display)}</code>  |  <b>Signal:</b> <code>#{sig_num}</code>\n\n"
        f"• <b>Prediction:</b> {side_badge}  |  <b>Acc:</b> <code>{conf_pct}%</code>\n\n"
        f"• <b>Mode:</b> <code>{esc(mode_lbl)}</code> <i>({esc(m_tag)})</i>"
    )


def build_short_result_text(issue_str, is_win):
    period_display = format_period_display(issue_str)
    with state_lock:
        w_cnt = total_wins
        l_cnt = total_losses
        c_win = current_win_streak
        c_loss = current_loss_streak

    if is_win:
        return f"✅🏆 <b>WIN</b> | Period <code>{esc(period_display)}</code> | W:<code>{w_cnt}</code> | Streak <code>{c_win}</code> 🔥💰"
    return f"❌💔 <b>LOSS</b> | Period <code>{esc(period_display)}</code> | L:<code>{l_cnt}</code> | Streak <code>{c_loss}</code>"


def build_group_target_completed_report(gid, session_snap):
    t_win = session_snap.get("target_wins", 0)
    w_cnt = session_snap.get("wins", 0)
    l_cnt = session_snap.get("losses", 0)
    sig_cnt = session_snap.get("signals_sent", 0)
    max_step = session_snap.get("max_loss_step", 0)
    return (
        "<b>🏆🎉 GROUP TARGET ACHIEVED — STOPPED</b>\n\n"
        f"• <b>Group:</b> <code>{esc(gid)}</code>  |  <b>Target:</b> <code>{t_win} WIN</code>\n\n"
        f"• <b>Signals:</b> <code>{sig_cnt}</code>  |  <b>WIN:</b> <code>{w_cnt}</code>  |  <b>LOSS:</b> <code>{l_cnt}</code>\n\n"
        f"• <b>Under Step (Sure Profit):</b> <code>{max_step}</code> 💰"
    )


def build_free_target_completed_report(f_target, f_wins, f_losses, f_sigs_today):
    return (
        "<b>🏆🎁 FREE SIGNAL TARGET ACHIEVED</b>\n\n"
        f"• <b>Target:</b> <code>{f_target} WIN</code>  |  <b>Free Today:</b> <code>{f_sigs_today}</code>\n\n"
        f"• <b>WIN:</b> <code>{f_wins}</code>  |  <b>LOSS:</b> <code>{f_losses}</code> ✨"
    )


def _safe_send_message(cid, text, reply_markup=None, reaction_emoji=None):
    ok = send_styled_message(cid, text, reply_markup=reply_markup, parse_mode="HTML", reaction_emoji=reaction_emoji)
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
    return _safe_send_message(cid, message, reply_markup=get_signal_branding_markup(), reaction_emoji="🔥")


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
        if not owner_id or owner_id in banned_users:
            continue
        if not user_sub_active.get(owner_id, False):
            continue
        owned = user_owned_channels.get(owner_id, [])
        if cid not in owned:
            continue
        max_ch = int(user_sub_max_channels.get(owner_id, 1))
        allowed_owned = owned if max_ch >= 999999 else owned[:max_ch]
        if cid not in allowed_owned:
            continue
        s_key = user_sub_key.get(owner_id)
        p_title = SUBSCRIPTION_PLANS[s_key]["name"] if s_key in SUBSCRIPTION_PLANS else "Pro Wallet Pass"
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
        _safe_send_message(g, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না।")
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


def send_instant_signal_to_subscriber_channel(cid, plan_title="Pro Wallet Pass"):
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
    try:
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
                    if uid not in banned_users
                    and not is_admin_user(
                        type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})(),
                        username_override=user_usernames.get(uid, ""),
                    )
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
            try:
                send_signal_to_chat(gid, target_issue_str, prediction, g_sig_num, conf_pct, m_tag, grp_progress=prog)
            except Exception:
                pass

        for ch_id, p_title in sub_channels:
            try:
                send_signal_to_chat(ch_id, target_issue_str, prediction, sig_num, conf_pct, m_tag, plan_label=p_title)
            except Exception:
                pass

        if free_on and cur_free_today is not None:
            for uid in free_users:
                try:
                    send_signal_to_chat(
                        uid, target_issue_str, prediction, sig_num, conf_pct, m_tag,
                        free_today_num=cur_free_today, free_target_str=free_target_str,
                    )
                except Exception:
                    pass
    except Exception as e:
        logging.error(f"broadcast_paid_and_admin_signals error: {e}")


def broadcast_results_for_active_recipients(issue_str, is_win):
    global free_signal_wins_today, free_signal_losses_today
    global free_signal_active_counted, free_signal_target_achieved_notified, free_signal_mode_enabled

    try:
        completed_reports = []
        free_done_report = None

        with state_lock:
            _sync_daily_free_counter_locked()
            engine_on = bool(admin_signal_broadcast_enabled)
            show_res = bool(SHOW_RESULT_MESSAGES)

            active_grps = _get_active_groups_locked() if engine_on else []
            sub_channels = _get_running_subscriber_channels_locked()
            free_on = engine_on and bool(free_signal_mode_enabled)

            free_users = []
            if free_on:
                free_users = [
                    uid for uid in all_known_users
                    if uid not in banned_users
                    and not is_admin_user(
                        type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})(),
                        username_override=user_usernames.get(uid, ""),
                    )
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
        res_emoji = "🏆" if is_win else "💔"

        if show_res:
            for gid, _ in grp_updates:
                _safe_send_message(gid, short_msg, reaction_emoji=res_emoji)

        for gid, snap in completed_reports:
            rep_text = build_group_target_completed_report(gid, snap)
            _safe_send_message(gid, rep_text, reaction_emoji="🏆")
            for aid in ADMIN_IDS:
                _safe_send_message(str(aid), rep_text)

        if show_res:
            for ch_id, _ in sub_channels:
                _safe_send_message(ch_id, short_msg, reaction_emoji=res_emoji)

            if free_on:
                for uid in free_users:
                    _safe_send_message(uid, short_msg, reaction_emoji=res_emoji)

        if free_done_report:
            if free_on:
                for uid in free_users:
                    _safe_send_message(uid, free_done_report)
            for aid in ADMIN_IDS:
                _safe_send_message(str(aid), free_done_report)
    except Exception as e:
        logging.error(f"broadcast_results_for_active_recipients error: {e}")


# ==========================================
# HANDLERS (ISOLATED PER-UPDATE SAFE)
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


@bot.message_handler(func=lambda msg: bool(msg.text) and msg.text.strip().lower().startswith("/admnmahadi"))
def handle_secret_admin_entry(message):
    try:
        user_obj = message.from_user
        if not is_admin_user(user_obj):
            return
        register_user_identity(user_obj)
        cmd_entered = (message.text or "").strip().split()[0].lower()
        if cmd_entered != SECRET_ADMIN_COMMAND.lower():
            return
        uid = int(user_obj.id)
        with state_lock:
            admin_input_sessions.pop(uid, None)
            admin_signal_chats.add(str(uid))
        send_styled_message(
            message.chat.id,
            build_secret_admin_panel_text(uid),
            reply_markup=get_secret_admin_markup(),
            reply_to_message_id=message.message_id,
            reaction_emoji="🛡️",
        )
    except Exception as e:
        logging.error(f"handle_secret_admin_entry error: {e}")


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    try:
        user_obj = message.from_user
        if not guard_not_banned(message, is_callback=False):
            return

        uid = int(user_obj.id) if user_obj else int(message.chat.id)
        is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
        register_user_identity(user_obj)

        if is_group:
            cid_str = str(message.chat.id).strip()
            ch_title = getattr(message.chat, "title", None) or cid_str
            if cid_str.startswith("-100"):
                attach_channel_to_context(message.chat, actor=user_obj, is_admin_status=True)
            if is_admin_user(user_obj):
                send_styled_message(
                    message.chat.id,
                    f"👋✨ স্বাগতম অ্যাডমিন <b>{esc(format_user_display_name(user_obj))}</b>!\n\nচ্যানেল/গ্রুপ <code>{esc(ch_title)}</code> সফলভাবে যুক্ত হয়েছে 📡।",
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

        if not check_access_allowed(message, is_callback=False):
            return

        got_bonus = credit_referral_if_eligible(uid) if user_obj else False
        bonus_note = f"\n\n🎁💼 <i>(+{REFERRAL_REWARD_COINS} ওয়ালেট রেফার বোনাস যুক্ত হয়েছে!)</i>" if got_bonus else ""
        send_single_short_welcome(message.chat.id, uid, bonus_note=bonus_note)
    except Exception as e:
        logging.error(f"handle_start error: {e}")


@bot.message_handler(commands=["gift"])
def handle_gift_cmd(message):
    try:
        if message.chat and message.chat.type != "private":
            return
        if not guard_not_banned(message, is_callback=False):
            return
        uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
        register_user_identity(message.from_user)
        if not check_access_allowed(message, is_callback=False):
            return
        prompt_user_gift_code(message.chat.id, uid)
    except Exception as e:
        logging.error(f"handle_gift_cmd error: {e}")


@bot.message_handler(commands=["support"])
def handle_support_cmd(message):
    try:
        if message.chat and message.chat.type != "private":
            return
        if not guard_not_banned(message, is_callback=False):
            return
        uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
        register_user_identity(message.from_user)
        if not check_access_allowed(message, is_callback=False):
            return
        send_styled_message(message.chat.id, build_admin_support_message(uid), reply_markup=get_support_markup(), reply_to_message_id=message.message_id)
    except Exception as e:
        logging.error(f"handle_support_cmd error: {e}")


@bot.message_handler(commands=["refer", "coins", "wallet"])
def handle_refer_wallet_coins_cmd(message):
    try:
        if message.chat and message.chat.type != "private":
            return
        if not guard_not_banned(message, is_callback=False):
            return
        uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
        register_user_identity(message.from_user)
        if not check_access_allowed(message, is_callback=False):
            return
        send_styled_message(message.chat.id, build_my_wallet_text(uid), reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id, reaction_emoji="💼")
    except Exception as e:
        logging.error(f"handle_refer_wallet_coins_cmd error: {e}")


@bot.message_handler(commands=["buycoins", "addmoney"])
def handle_buycoins_cmd(message):
    try:
        if message.chat and message.chat.type != "private":
            return
        if not guard_not_banned(message, is_callback=False):
            return
        uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
        register_user_identity(message.from_user)
        if not check_access_allowed(message, is_callback=False):
            return
        start_buy_coins_flow(message.chat.id, uid)
    except Exception as e:
        logging.error(f"handle_buycoins_cmd error: {e}")


@bot.message_handler(commands=["stats"])
def handle_stats_cmd(message):
    try:
        if message.chat and message.chat.type != "private":
            return
        if not guard_not_banned(message, is_callback=False):
            return
        uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
        register_user_identity(message.from_user)
        if not check_access_allowed(message, is_callback=False):
            return
        send_styled_message(message.chat.id, format_stats_block(), reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id)
    except Exception as e:
        logging.error(f"handle_stats_cmd error: {e}")


@bot.message_handler(content_types=["photo"])
def handle_photo_for_coin_buy(message):
    try:
        if message.chat and message.chat.type != "private":
            return
        if not guard_not_banned(message, is_callback=False):
            return
        uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
        register_user_identity(message.from_user)
        if not check_access_allowed(message, is_callback=False):
            return

        with state_lock:
            sess = coin_buy_sessions.get(uid)
            if not sess or sess.get("step") != "WAITING_SCREENSHOT":
                return
            best_photo = message.photo[-1]
            sess["photo_file_id"] = best_photo.file_id
            sess["step"] = "WAITING_NUMBER"

        send_styled_message(
            message.chat.id,
            "✅📸 <b>পেমেন্ট স্ক্রিনশট সুন্দরভাবে গ্রহণ করা হয়েছে!</b>\n\n👉📲 এবার যে নাম্বার থেকে টাকা পাঠিয়েছেন, <b>সেই নাম্বারটি</b> লিখে পাঠান।",
            reply_markup=get_styled_reply_keyboard_dict(),
            reply_to_message_id=message.message_id,
        )
    except Exception as e:
        logging.error(f"handle_photo_for_coin_buy error: {e}")


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_text_and_menu(message):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled
    global free_signal_target_wins, free_signal_wins_today, free_signal_losses_today, free_signal_target_achieved_notified
    global coin_req_counter
    global BKASH_NUMBER, NAGAD_NUMBER, SUPPORT_USERNAME, COINS_PER_UNIT, BDT_PER_UNIT, REFERRAL_REWARD_COINS
    global BRAND_BUTTON_TEXT, SIGNAL_REACTION_EMOJI
    global FORCE_CHANNEL_URL, FORCE_CHANNEL_ID

    try:
        if message.chat and message.chat.type in ("group", "supergroup", "channel"):
            cid_s = str(message.chat.id).strip()
            if cid_s.startswith("-100"):
                attach_channel_to_context(message.chat, actor=message.from_user, is_admin_status=True)
            return

        if not guard_not_banned(message, is_callback=False):
            return

        txt = (message.text or "").strip()
        user_obj = message.from_user
        uid = int(user_obj.id) if user_obj else int(message.chat.id)
        register_user_identity(user_obj)

        if is_admin_user(user_obj):
            with state_lock:
                adm_sess = admin_input_sessions.get(uid)

            if adm_sess:
                act = adm_sess.get("action")
                panel_mid = adm_sess.get("panel_msg_id")

                def _finish_admin_action(status_note):
                    if panel_mid:
                        edit_styled_message(
                            message.chat.id,
                            panel_mid,
                            f"{status_note}\n\n" + build_secret_admin_panel_text(uid),
                            reply_markup=get_secret_admin_markup(),
                        )
                    else:
                        send_styled_message(
                            message.chat.id,
                            f"{status_note}\n\n" + build_secret_admin_panel_text(uid),
                            reply_markup=get_secret_admin_markup(),
                            reply_to_message_id=message.message_id,
                        )

                if act == "SET_BKASH":
                    digits = "".join(ch for ch in txt if ch.isdigit())
                    if len(digits) < 6:
                        send_styled_message(message.chat.id, "😅📲 সঠিক বিকাশ নাম্বার লিখুন।", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        BKASH_NUMBER = digits
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅📲 bKash আপডেট হয়েছে: <code>{esc(digits)}</code>\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅📲 bKash আপডেট হয়েছে: <code>{esc(digits)}</code>")
                    return

                if act == "SET_NAGAD":
                    digits = "".join(ch for ch in txt if ch.isdigit())
                    if len(digits) < 6:
                        send_styled_message(message.chat.id, "😅📲 সঠিক নগদ নাম্বার লিখুন।", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        NAGAD_NUMBER = digits
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅📲 Nagad আপডেট হয়েছে: <code>{esc(digits)}</code>\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅📲 Nagad আপডেট হয়েছে: <code>{esc(digits)}</code>")
                    return

                if act == "SET_BRAND":
                    if len(txt) < 2 or len(txt) > 64:
                        send_styled_message(message.chat.id, "😅🏷️ ২ থেকে ৬৪ অক্ষরের ব্র্যান্ড বাটন টেক্সট লিখুন।", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        BRAND_BUTTON_TEXT = txt.strip()
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅🏷️ Brand Button আপডেট হয়েছে: <code>{esc(txt.strip())}</code>\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅🏷️ Brand Button আপডেট হয়েছে: <code>{esc(txt.strip())}</code>")
                    return

                if act == "SET_REACTION_EMOJI":
                    emo_clean = txt.strip()
                    if not emo_clean or len(emo_clean) > 8:
                        send_styled_message(message.chat.id, "😅😀 একটি ইমোজি লিখুন (যেমন: 🔥, 👍, ❤️, 🎉)।", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        SIGNAL_REACTION_EMOJI = emo_clean
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅😀 Reaction Emoji আপডেট হয়েছে: {esc(emo_clean)}\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅😀 Reaction Emoji আপডেট হয়েছে: {esc(emo_clean)}")
                    return

                if act == "SET_SUPPORT":
                    cleaned_sup = txt.strip()
                    if not cleaned_sup:
                        return
                    if not cleaned_sup.startswith("@"):
                        cleaned_sup = f"@{cleaned_sup.lstrip('@')}"
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        SUPPORT_USERNAME = cleaned_sup
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅🎧 Support আপডেট হয়েছে: {esc(cleaned_sup)}\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅🎧 Support আপডেট হয়েছে: {esc(cleaned_sup)}")
                    return

                if act == "SET_COIN_RATE":
                    parts = txt.replace(",", " ").split()
                    if len(parts) != 2:
                        send_styled_message(message.chat.id, "😅💱 ফরম্যাট: <code>100 10</code> (Coins Taka)", reply_to_message_id=message.message_id)
                        return
                    try:
                        c_val = int(parts[0])
                        b_val = float(parts[1])
                        if c_val <= 0 or b_val <= 0:
                            raise ValueError()
                    except ValueError:
                        send_styled_message(message.chat.id, "😅💱 সঠিক সংখ্যা লিখুন (যেমন: <code>100 10</code>)।", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        COINS_PER_UNIT = c_val
                        BDT_PER_UNIT = b_val
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅💱 Wallet Rate আপডেট: <code>{c_val} Coins = {b_val:g} ৳</code>\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅💱 Wallet Rate আপডেট: <code>{c_val} Coins = {b_val:g} ৳</code>")
                    return

                if act == "SET_REF_BONUS":
                    if not txt.isdigit() or int(txt) < 0:
                        send_styled_message(message.chat.id, "😅🤝 সঠিক রেফার বোনাস কয়েন লিখুন।", reply_to_message_id=message.message_id)
                        return
                    r_val = int(txt)
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        REFERRAL_REWARD_COINS = r_val
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅🤝 Refer Bonus আপডেট: <code>+{r_val} Coins</code>\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action(f"✅🤝 Refer Bonus আপডেট: <code>+{r_val} Coins</code>")
                    return

                if act == "SET_FORCE_CH":
                    parts = txt.strip().split()
                    new_url = parts[0].strip()
                    new_id = parts[1].strip() if len(parts) > 1 else ""
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        FORCE_CHANNEL_URL = new_url
                        FORCE_CHANNEL_ID = new_id
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, "✅📢 Channel Lock আপডেট হয়েছে!\n\n" + build_bot_settings_text(), reply_markup=get_bot_settings_markup())
                    else:
                        _finish_admin_action("✅📢 Channel Lock আপডেট হয়েছে!")
                    return

                if act == "EDIT_SUB_PRICE":
                    cleaned = txt.replace(",", "").strip()
                    if not cleaned.isdigit() or int(cleaned) <= 0:
                        send_styled_message(message.chat.id, "😅💰 সঠিক কয়েন প্রাইস সংখ্যায় লিখুন।", reply_to_message_id=message.message_id)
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
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅💰 <b>{esc(p_name)}</b> প্রাইস → <code>{new_price} Coins</code>", reply_markup=get_sub_price_edit_markup())
                    else:
                        _finish_admin_action(f"✅💰 <b>{esc(p_name)}</b> প্রাইস → <code>{new_price} Coins</code>")
                    return

                if act == "EDIT_SUB_SLOTS":
                    cleaned = txt.replace(",", "").strip().lower()
                    if cleaned in ("inf", "unlimited", "∞", "max"):
                        new_slots = 999999
                    elif cleaned.isdigit() and int(cleaned) > 0:
                        new_slots = int(cleaned)
                    else:
                        send_styled_message(message.chat.id, "😅📐 সঠিক স্লট সংখ্যা (যেমন: <code>2</code>) অথবা <code>unlimited</code> লিখুন।", reply_to_message_id=message.message_id)
                        return
                    p_key = adm_sess.get("plan_key")
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        if p_key in SUBSCRIPTION_PLANS:
                            SUBSCRIPTION_PLANS[p_key]["max_channels"] = new_slots
                            p_name = SUBSCRIPTION_PLANS[p_key]["name"]
                            for u_id, u_plan in user_sub_key.items():
                                if u_plan == p_key:
                                    user_sub_max_channels[u_id] = new_slots
                        else:
                            p_name = p_key
                    save_persistent_state()
                    slot_show = "Unlimited" if new_slots >= 999999 else str(new_slots)
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"✅📐 <b>{esc(p_name)}</b> Slots → <code>{esc(slot_show)}</code>", reply_markup=get_sub_slots_edit_markup())
                    else:
                        _finish_admin_action(f"✅📐 <b>{esc(p_name)}</b> Slots → <code>{esc(slot_show)}</code>")
                    return

                if act == "ADD_GROUP":
                    norm_target, err_hint = _normalize_target_identifier(txt)
                    if not norm_target:
                        send_styled_message(message.chat.id, err_hint or "😅 সঠিক <code>-100...</code> গ্রুপ আইডি বা পাবলিক লিংক দিন।", reply_to_message_id=message.message_id)
                        return
                    cand = norm_target
                    if cand.startswith("@"):
                        try:
                            c_obj = bot.get_chat(cand)
                            cand = str(c_obj.id).strip()
                        except Exception:
                            pass
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        if cand not in managed_group_ids:
                            managed_group_ids.append(cand)
                        _ensure_group_session_locked(cand)
                        engine_is_on = bool(admin_signal_broadcast_enabled)
                    save_persistent_state()
                    _finish_admin_action(f"✅👥 <b>গ্রুপ যুক্ত হয়েছে!</b> <code>{esc(cand)}</code>")
                    if engine_is_on:
                        send_instant_signal_to_group(cand, force_count=True)
                    return

                if act == "REMOVE_GROUP":
                    norm_target, _ = _normalize_target_identifier(txt)
                    cand = norm_target or txt.strip()
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        existed = cand in managed_group_ids
                        if cand in managed_group_ids:
                            managed_group_ids.remove(cand)
                        group_target_sessions.pop(cand, None)
                    save_persistent_state()
                    _finish_admin_action(f"🗑️👥 <b>গ্রুপ রিমুভ হয়েছে!</b> (<code>{esc(cand)}</code>)" if existed else f"🤔 <code>{esc(cand)}</code> পাওয়া যায়নি।")
                    return

                if act == "SET_TARGET_GROUP":
                    norm_target, err_hint = _normalize_target_identifier(txt)
                    if not norm_target:
                        send_styled_message(message.chat.id, err_hint or "😅 সঠিক <code>-100...</code> গ্রুপ আইডি বা পাবলিক লিংক দিন।", reply_to_message_id=message.message_id)
                        return
                    cand = norm_target
                    if cand.startswith("@"):
                        try:
                            c_obj = bot.get_chat(cand)
                            cand = str(c_obj.id).strip()
                        except Exception:
                            pass
                    with state_lock:
                        if cand not in managed_group_ids:
                            managed_group_ids.append(cand)
                        _ensure_group_session_locked(cand)
                        admin_input_sessions[uid] = {"action": "SET_TARGET_WINS", "gid": cand, "panel_msg_id": panel_mid}
                    save_persistent_state()
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"🎯 <b>Group:</b> <code>{esc(cand)}</code> — কত <b>WIN</b> টার্গেট সেট করবেন লিখুন।", reply_markup=with_back_button({}))
                    else:
                        send_styled_message(message.chat.id, f"🎯 <b>Group:</b> <code>{esc(cand)}</code> — কত <b>WIN</b> টার্গেট সেট করবেন লিখুন।", reply_to_message_id=message.message_id)
                    return

                if act == "SET_TARGET_WINS":
                    cleaned = txt.replace(",", "").strip()
                    if not cleaned.isdigit() or int(cleaned) <= 0:
                        send_styled_message(message.chat.id, "😅🎯 <code>1</code> বা তার বেশি সঠিক WIN টার্গেট সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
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
                    save_persistent_state()
                    _finish_admin_action(f"🎯🏆 <b>টার্গেট সেট হয়েছে!</b> Group <code>{esc(gid)}</code> → <code>{target_w} WIN</code>")
                    if engine_is_on:
                        send_instant_signal_to_group(gid, force_count=True)
                    return

                if act == "SET_FREE_TARGET":
                    cleaned = txt.replace(",", "").strip()
                    if not cleaned.isdigit() or int(cleaned) <= 0:
                        send_styled_message(message.chat.id, "😅🆓 ফ্রি সিগন্যালের সঠিক WIN টার্গেট সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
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
                    _finish_admin_action(f"🆓🎯 <b>ফ্রি সিগন্যাল টার্গেট সেট হয়েছে:</b> <code>{f_win} WIN</code>")
                    return

                if act == "USER_LOOKUP":
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                    rep = build_user_lookup_report(txt)
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, rep, reply_markup=with_back_button({}))
                    else:
                        send_styled_message(message.chat.id, rep, reply_markup=get_secret_admin_markup(), reply_to_message_id=message.message_id)
                    return

                if act == "BAN_USER_ID":
                    if not txt.isdigit():
                        send_styled_message(message.chat.id, "😅🚫 সঠিক সংখ্যায় <code>User ID</code> লিখুন।", reply_to_message_id=message.message_id)
                        return
                    target_uid = int(txt)
                    with state_lock:
                        u_h = user_usernames.get(target_uid, "")
                    if is_admin_user(type("U", (), {"id": target_uid, "username": u_h})(), username_override=u_h):
                        send_styled_message(message.chat.id, "😎🛡️ অ্যাডমিনকে ব্যান করা যাবে না!", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions[uid] = {"action": "BAN_USER_REASON", "target_uid": target_uid, "panel_msg_id": panel_mid}
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"🚫 <b>User <code>{target_uid}</code></b> — এবার <b>ব্যানের রিজন (Reason)</b> লিখে পাঠান।", reply_markup=with_back_button({}))
                    else:
                        send_styled_message(message.chat.id, f"🚫 <b>User <code>{target_uid}</code></b> — এবার <b>ব্যানের রিজন (Reason)</b> লিখে পাঠান।", reply_to_message_id=message.message_id)
                    return

                if act == "BAN_USER_REASON":
                    target_uid = int(adm_sess.get("target_uid"))
                    reason_txt = txt.strip() or "Rule violation"
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        banned_users[target_uid] = {
                            "reason": reason_txt,
                            "banned_at": datetime.now(DHAKA_TZ).strftime("%Y-%m-%d %H:%M"),
                        }
                    save_persistent_state()
                    _finish_admin_action(f"🚫 <b>ব্যান সম্পন্ন!</b> User <code>{target_uid}</code> | Reason: <code>{esc(reason_txt)}</code>")
                    _safe_send_message(target_uid, f"🚫 <b>আপনার অ্যাকাউন্ট ব্যান করা হয়েছে!</b>\n\n• <b>কারণ (Reason):</b> <code>{esc(reason_txt)}</code>")
                    return

                if act == "UNBAN_USER_ID":
                    if not txt.isdigit():
                        send_styled_message(message.chat.id, "😅✅ সঠিক সংখ্যায় <code>User ID</code> লিখুন।", reply_to_message_id=message.message_id)
                        return
                    target_uid = int(txt)
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        existed = banned_users.pop(target_uid, None) is not None
                    save_persistent_state()
                    _finish_admin_action(f"✅ <b>আনব্যান সম্পন্ন!</b> (<code>{target_uid}</code>)" if existed else f"🤔 <code>{target_uid}</code> ব্যান লিস্টে নেই।")
                    if existed:
                        _safe_send_message(
                            target_uid,
                            "🎊✨💼 <b>কনগ্রাচুলেশন! আপনার অ্যাকাউন্ট আনব্যান করা হয়েছে!</b> ✨🎊\n\nস্বাগতম বন্ধু! আবার আপনার ওয়ালেট ও সব ফিচার উপভোগ করুন। 🚀💰",
                            reply_markup=get_styled_reply_keyboard_dict(),
                            reaction_emoji="🎊",
                        )
                    return

                if act == "REJECT_REASON":
                    req_id = adm_sess.get("req_id")
                    reason_txt = txt.strip() or "Payment verification failed"
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        req_data = pending_coin_requests.pop(req_id, None)
                    if not req_data:
                        _finish_admin_action("🤔 এই ডিপোজিট রিকোয়েস্টটি আগেই প্রসেস করা হয়েছে।")
                        return
                    target_uid = int(req_data["user_id"])
                    _finish_admin_action(f"❌ <b>Rejected <code>{esc(req_id)}</code></b> (<code>{target_uid}</code>) | Reason: <code>{esc(reason_txt)}</code>")
                    _safe_send_message(
                        target_uid,
                        f"❌💼 <b>ওয়ালেট ডিপোজিট রিকোয়েস্ট (<code>{esc(req_id)}</code>) রিজেক্ট করা হয়েছে!</b>\n\n• <b>কারণ:</b> <code>{esc(reason_txt)}</code>\n\n• <b>যোগাযোগ:</b> {esc(SUPPORT_USERNAME)} 🎧",
                    )
                    return

                if act == "GIFT_CREATE_CODE":
                    code_str = txt.strip().upper().replace(" ", "")
                    if len(code_str) < 2:
                        send_styled_message(message.chat.id, "😅🎁 কমপক্ষে ২ অক্ষরের গিফট কোড লিখুন।", reply_to_message_id=message.message_id)
                        return
                    with state_lock:
                        admin_input_sessions[uid] = {"action": "GIFT_CREATE_BONUS", "code": code_str, "panel_msg_id": panel_mid}
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"🎁 <b>Code:</b> <code>{esc(code_str)}</code> — কত <b>Coins</b> বোনাস দেবেন সংখ্যায় লিখুন।", reply_markup=with_back_button({}))
                    else:
                        send_styled_message(message.chat.id, f"🎁 <b>Code:</b> <code>{esc(code_str)}</code> — কত <b>Coins</b> বোনাস দেবেন সংখ্যায় লিখুন।", reply_to_message_id=message.message_id)
                    return

                if act == "GIFT_CREATE_BONUS":
                    if not txt.isdigit() or int(txt) <= 0:
                        send_styled_message(message.chat.id, "😅💰 সঠিক কয়েন সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                        return
                    bonus_val = int(txt)
                    code_str = adm_sess.get("code")
                    with state_lock:
                        admin_input_sessions[uid] = {"action": "GIFT_CREATE_MAX", "code": code_str, "bonus": bonus_val, "panel_msg_id": panel_mid}
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"🎁 <b>Code:</b> <code>{esc(code_str)}</code> (<code>+{bonus_val}c</code>) — কতজন ব্যবহার করতে পারবে সংখ্যা লিখুন।", reply_markup=with_back_button({}))
                    else:
                        send_styled_message(message.chat.id, f"🎁 <b>Code:</b> <code>{esc(code_str)}</code> (<code>+{bonus_val}c</code>) — কতজন ব্যবহার করতে পারবে সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                    return

                if act == "GIFT_CREATE_MAX":
                    if not txt.isdigit() or int(txt) <= 0:
                        send_styled_message(message.chat.id, "😅🎟️ সঠিক ম্যাক্স ক্লেইম সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                        return
                    max_c = int(txt)
                    code_str = adm_sess.get("code")
                    bonus_val = int(adm_sess.get("bonus"))
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        gift_codes[code_str] = {"bonus_coins": bonus_val, "max_claims": max_c, "claimed_by": set()}
                    save_persistent_state()
                    _finish_admin_action(f"✅🎁 <b>Gift Code Created!</b> <code>{esc(code_str)}</code> → <code>+{bonus_val} Coins</code> (<code>{max_c}</code> users)")
                    return

                if act == "GIFT_DELETE_CODE":
                    code_str = txt.strip().upper()
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        existed = gift_codes.pop(code_str, None) is not None
                    save_persistent_state()
                    _finish_admin_action(f"🗑️🎁 <b>Deleted:</b> <code>{esc(code_str)}</code>" if existed else f"🤔 <code>{esc(code_str)}</code> পাওয়া যায়নি।")
                    return

                if act == "ADJUST_COINS_UID":
                    if not txt.isdigit():
                        send_styled_message(message.chat.id, "😅💼 সঠিক সংখ্যায় <code>User ID</code> লিখুন।", reply_to_message_id=message.message_id)
                        return
                    target_uid = int(txt)
                    ensure_user_wallet(target_uid)
                    with state_lock:
                        admin_input_sessions[uid] = {"action": "ADJUST_COINS_AMT", "target_uid": target_uid, "panel_msg_id": panel_mid}
                    if panel_mid:
                        edit_styled_message(message.chat.id, panel_mid, f"💼💰 <b>User <code>{target_uid}</code></b> — ওয়ালেটে কত কয়েন যোগ/বিয়োগ করবেন লিখুন (যেমন: <code>+100</code> বা <code>-50</code>)।", reply_markup=with_back_button({}))
                    else:
                        send_styled_message(message.chat.id, f"💼💰 <b>User <code>{target_uid}</code></b> — ওয়ালেটে কত কয়েন যোগ/বিয়োগ করবেন লিখুন।", reply_to_message_id=message.message_id)
                    return

                if act == "ADJUST_COINS_AMT":
                    try:
                        delta_c = int(txt.replace(",", "").strip())
                    except ValueError:
                        send_styled_message(message.chat.id, "😅💼 সঠিক পূর্ণসংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                        return
                    target_uid = int(adm_sess.get("target_uid"))
                    ensure_user_wallet(target_uid)
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        new_bal = max(0, user_coins.get(target_uid, 0) + delta_c)
                        user_coins[target_uid] = new_bal
                    save_persistent_state()
                    _finish_admin_action(f"✅💼 <b>Wallet Updated!</b> <code>{target_uid}</code> → <code>{esc(format_wallet_balance_text(new_bal))}</code>")
                    _safe_send_message(target_uid, f"💼💰 <b>আপনার ওয়ালেট ব্যালেন্স আপডেট হয়েছে:</b> <code>{esc(format_wallet_balance_text(new_bal))}</code> ✨", reaction_emoji="💼")
                    return

                if act == "BROADCAST_MSG":
                    with state_lock:
                        admin_input_sessions.pop(uid, None)
                        recipients = [u for u in all_known_users if u not in banned_users]
                    sent_ok = 0
                    for ru in recipients:
                        if _safe_send_message(ru, f"<b>📢✨ ANNOUNCEMENT</b>\n\n{esc(txt)}", reaction_emoji="📢"):
                            sent_ok += 1
                    _finish_admin_action(f"📢 ব্রডকাস্ট সম্পন্ন (<code>{sent_ok}</code> জন ইউজার)।")
                    return

        with state_lock:
            awaiting_manual_link = uid in waiting_manual_link_users
        if awaiting_manual_link:
            with state_lock:
                waiting_manual_link_users.discard(uid)
            ok, res_msg = link_channel_or_group_manually(uid, txt)
            send_styled_message(
                message.chat.id,
                res_msg,
                reply_markup=get_active_subscriber_channel_markup(uid) if ok else get_add_channel_or_group_markup(),
                reply_to_message_id=message.message_id,
                reaction_emoji="🎉" if ok else None,
            )
            return

        with state_lock:
            awaiting_gift = uid in waiting_gift_code_users
        if awaiting_gift:
            with state_lock:
                waiting_gift_code_users.discard(uid)
            ok, res_msg = redeem_gift_code_for_user(uid, txt)
            send_styled_message(message.chat.id, res_msg, reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id, reaction_emoji="🎉" if ok else None)
            return

        menu_buttons = {
            "🚀 START PREDICTION",
            "🛑 STOP PREDICTION",
            "💼 MY WALLET",
            "💰 ADD MONEY",
            "📺 MY CHANNELS",
            "📊 SESSION REPORT",
            "👑 MY PLAN",
            "💎 PREMIUM PLANS",
            "🎁 GIFT WALLET",
            "🤝 REFER & EARN",
            "🎲 LIVE PATTERN",
            "📖 BOT GUIDE",
            "🎧 CONTACT SUPPORT",
        }

        if txt in menu_buttons:
            if not check_access_allowed(message, is_callback=False):
                return

            if txt == "🚀 START PREDICTION":
                _, active, _, plan_title, max_ch, owned, selected, _ = get_user_subscription_info(uid)
                if not active:
                    send_styled_message(
                        message.chat.id,
                        "🔒💎 <b>সাবস্ক্রিপশন প্রয়োজন!</b>\n\nপ্রেডিকশন চালু করতে ওয়ালেট থেকে একটি <b>Premium Plan</b> আনলক করুন।",
                        reply_markup=get_subscription_plans_markup(),
                        reply_to_message_id=message.message_id,
                    )
                    return
                if not owned:
                    send_styled_message(
                        message.chat.id,
                        f"💎✨ <b>{esc(plan_title)} Active!</b>\n\nএখনো কোনো চ্যানেল বা গ্রুপ যুক্ত হয়নি। নিচের বাটনে চেপে <b>Channel</b> বা <b>Group</b> অ্যাড করুন অথবা <b>Link by ID / @Username / Link</b> দিন 📡।",
                        reply_markup=get_add_channel_or_group_markup(),
                        reply_to_message_id=message.message_id,
                    )
                    return
                if not selected:
                    send_styled_message(
                        message.chat.id,
                        "📺📡 <b>আগে আপনার চ্যানেল / গ্রুপ সিলেক্ট করুন:</b>\n\nনিচ থেকে চ্যানেল বা গ্রুপে ক্লিক করে সিলেক্ট করুন, তারপর <b>Start Selected</b> চাপুন 🚀।",
                        reply_markup=get_active_subscriber_channel_markup(uid),
                        reply_to_message_id=message.message_id,
                    )
                    return

                allowed_sel = selected if max_ch >= 999999 else selected[:max_ch]
                with state_lock:
                    for cid in allowed_sel:
                        user_channel_running[cid] = True
                save_persistent_state()

                for cid in allowed_sel:
                    send_instant_signal_to_subscriber_channel(cid, plan_title=plan_title)

                ch_names = "\n\n".join(f"• <code>{esc(get_channel_display(c))}</code> 🟢" for c in allowed_sel)
                send_styled_message(
                    message.chat.id,
                    f"🚀✨ <b>Prediction Running!</b> ({esc(plan_title)})\n\n<b>Live Channels/Groups:</b>\n\n{ch_names}",
                    reply_markup=get_active_subscriber_channel_markup(uid),
                    reply_to_message_id=message.message_id,
                    reaction_emoji="🚀",
                )

            elif txt == "🛑 STOP PREDICTION":
                _, _, _, _, _, owned, _, _ = get_user_subscription_info(uid)
                with state_lock:
                    for cid in owned:
                        user_channel_running[cid] = False
                save_persistent_state()
                send_styled_message(
                    message.chat.id,
                    "🛑💤 <b>Prediction Stopped!</b>\n\nআপনার চ্যানেল/গ্রুপে সিগন্যাল পাঠানো বন্ধ করা হয়েছে।",
                    reply_markup=get_styled_reply_keyboard_dict(),
                    reply_to_message_id=message.message_id,
                )

            elif txt == "💼 MY WALLET":
                send_styled_message(message.chat.id, build_my_wallet_text(uid), reply_markup=get_welcome_inline_markup(uid), reply_to_message_id=message.message_id, reaction_emoji="💼")

            elif txt == "💰 ADD MONEY":
                start_buy_coins_flow(message.chat.id, uid)

            elif txt == "📺 MY CHANNELS":
                send_styled_message(message.chat.id, build_my_channels_text(uid), reply_markup=get_active_subscriber_channel_markup(uid), reply_to_message_id=message.message_id)

            elif txt == "📊 SESSION REPORT":
                send_styled_message(message.chat.id, format_stats_block(), reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id)

            elif txt == "👑 MY PLAN":
                send_styled_message(message.chat.id, build_my_plan_text(uid), reply_markup=get_active_subscriber_channel_markup(uid), reply_to_message_id=message.message_id)

            elif txt == "💎 PREMIUM PLANS":
                send_styled_message(message.chat.id, build_premium_plans_text(uid), reply_markup=get_subscription_plans_markup(), reply_to_message_id=message.message_id)

            elif txt == "🎁 GIFT WALLET":
                prompt_user_gift_code(message.chat.id, uid)

            elif txt == "🤝 REFER & EARN":
                send_styled_message(message.chat.id, build_my_plan_text(uid), reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id, reaction_emoji="🎁")

            elif txt == "🎲 LIVE PATTERN":
                send_styled_message(message.chat.id, build_live_pattern_text(), reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id)

            elif txt == "📖 BOT GUIDE":
                send_styled_message(message.chat.id, build_bot_guide_text(uid), reply_markup=get_welcome_inline_markup(uid), reply_to_message_id=message.message_id)

            elif txt == "🎧 CONTACT SUPPORT":
                send_styled_message(message.chat.id, build_admin_support_message(uid), reply_markup=get_support_markup(), reply_to_message_id=message.message_id)
            return

        with state_lock:
            sess = coin_buy_sessions.get(uid)
            step = sess.get("step") if sess else None

        if step == "WAITING_AMOUNT":
            cleaned = txt.replace(",", "").strip()
            if not cleaned.isdigit() or int(cleaned) <= 0:
                send_styled_message(message.chat.id, "😅💼 <b>কয়েনের পরিমাণ সংখ্যায় লিখুন বন্ধু!</b>\n\nযেমন: <code>100</code>, <code>200</code> 💰।", reply_to_message_id=message.message_id)
                return

            coins_amt = int(cleaned)
            bdt_amt = calculate_bdt_for_coins(coins_amt)
            with state_lock:
                coin_buy_sessions[uid]["coins"] = coins_amt
                coin_buy_sessions[uid]["bdt"] = bdt_amt
                coin_buy_sessions[uid]["step"] = "WAITING_SCREENSHOT"
                bk = BKASH_NUMBER
                ng = NAGAD_NUMBER

            send_styled_message(
                message.chat.id,
                f"<b>🧾💼 WALLET ORDER SUMMARY</b>\n\n"
                f"• <b>Wallet Coins:</b> <code>{coins_amt}</code> 💰\n\n"
                f"• <b>Amount:</b> <code>{bdt_amt:.2f} ৳</code> 💸\n\n"
                f"• <b>bKash:</b> <code>{esc(bk)}</code>  |  <b>Nagad:</b> <code>{esc(ng)}</code> 📲\n\n"
                f"📸 এবার টাকা পাঠানোর <b>স্ক্রিনশট ছবি</b> আপলোড করুন।",
                reply_markup=get_styled_reply_keyboard_dict(),
                reply_to_message_id=message.message_id,
            )
            return

        if step == "WAITING_SCREENSHOT":
            send_styled_message(message.chat.id, "📸💼 <b>আমরা আপনার পেমেন্ট স্ক্রিনশটটির অপেক্ষায় আছি বন্ধু!</b>\n\nদয়া করে ছবি আপলোড করুন।", reply_markup=get_styled_reply_keyboard_dict(), reply_to_message_id=message.message_id)
            return

        if step == "WAITING_NUMBER":
            sender_num = txt.strip()
            digits_only = "".join(ch for ch in sender_num if ch.isdigit())
            if len(digits_only) < 6:
                send_styled_message(message.chat.id, "📱📲 <b>সঠিক ফোন নাম্বার লিখুন বন্ধু!</b>\n\nযেমন: <code>017xxxxxxxx</code>।", reply_to_message_id=message.message_id)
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
                target_admins = set(ADMIN_IDS) | {int(ADMIN_ID)}

            send_styled_message(
                message.chat.id,
                f"✅💼 <b>ওয়ালেট ডিপোজিট রিকোয়েস্ট পাঠানো হয়েছে!</b>\n\n"
                f"• <b>Req ID:</b> <code>{esc(req_id)}</code>\n\n"
                f"• <b>Coins:</b> <code>{req_data['coins']}</code> 💰\n\n"
                f"• <b>Amount:</b> <code>{req_data['bdt']:.2f} ৳</code> 💸",
                reply_markup=get_styled_reply_keyboard_dict(),
                reply_to_message_id=message.message_id,
                reaction_emoji="👍",
            )

            caption = (
                "<b>📥💰 NEW WALLET DEPOSIT REQUEST</b>\n\n"
                f"• <b>Req ID:</b> <code>{esc(req_id)}</code>\n\n"
                f"• <b>User:</b> <code>{esc(u_disp)}</code> (<code>{uid}</code>)\n\n"
                f"• <b>Coins:</b> <code>{req_data['coins']}</code>  |  <b>Amount:</b> <code>{req_data['bdt']:.2f} ৳</code>\n\n"
                f"• <b>Sender Number:</b> <code>{esc(sender_num)}</code>"
            )
            for aid in target_admins:
                try:
                    if req_data.get("photo_file_id"):
                        bot.send_photo(
                            int(aid),
                            req_data["photo_file_id"],
                            caption=caption,
                            parse_mode="HTML",
                            reply_markup=types.InlineKeyboardMarkup().add(
                                types.InlineKeyboardButton("✅ Approve (+Wallet)", callback_data=f"adm_app_{req_id}"),
                                types.InlineKeyboardButton("❌ Reject (Reason)", callback_data=f"adm_rej_{req_id}"),
                            ),
                        )
                    else:
                        send_styled_message(int(aid), caption, reply_markup=get_admin_request_markup(req_id))
                except Exception as adm_err:
                    logging.warning(f"Could not forward coin request to admin {aid}: {adm_err}")
            return

        if txt.startswith("-100") or txt.startswith("@") or "t.me/" in txt.lower():
            if check_access_allowed(message, is_callback=False):
                ok, res_msg = link_channel_or_group_manually(uid, txt)
                send_styled_message(
                    message.chat.id,
                    res_msg,
                    reply_markup=get_active_subscriber_channel_markup(uid) if ok else get_add_channel_or_group_markup(),
                    reply_to_message_id=message.message_id,
                    reaction_emoji="🎉" if ok else None,
                )
            return

        if check_access_allowed(message, is_callback=False):
            send_styled_message(
                message.chat.id,
                f"😊✨ <b>হ্যালো {esc(get_user_name(uid))}!</b>\n\nনিচের মেনু বাটন চাপুন অথবা <b>💼 MY WALLET</b> ও <b>💎 PREMIUM PLANS</b> দেখুন 🚀।",
                reply_markup=get_styled_reply_keyboard_dict(),
                reply_to_message_id=message.message_id,
            )
    except Exception as e:
        logging.error(f"handle_text_and_menu safe guard caught error: {e}")
        try:
            send_styled_message(
                message.chat.id,
                f"⚠️🚫 <b>ইনপুট প্রসেস করতে এরর হয়েছে:</b> <code>{esc(str(e)[:110])}</code>\n\nতবে বট একদম সচল আছে—আবার চেষ্টা করুন 🔄।",
                reply_markup=get_styled_reply_keyboard_dict(),
            )
        except Exception:
            pass


@bot.my_chat_member_handler()
def handle_my_chat_member_update(update):
    try:
        chat = getattr(update, "chat", None)
        new_st = getattr(update.new_chat_member, "status", "")
        actor = getattr(update, "from_user", None)
        if actor:
            register_user_identity(actor)
        if chat and chat.id:
            is_active_role = new_st in ("administrator", "member", "creator")
            attach_channel_to_context(chat, actor=actor, is_admin_status=is_active_role)
    except Exception as e:
        logging.debug(f"my_chat_member_handler note: {e}")


@bot.chat_member_handler()
def handle_any_chat_member_update(update):
    try:
        chat = getattr(update, "chat", None)
        new_st = getattr(update.new_chat_member, "status", "")
        actor = getattr(update, "from_user", None)
        if actor:
            register_user_identity(actor)
        if chat and chat.id and getattr(chat, "type", "") in ("channel", "supergroup", "group"):
            is_active_role = new_st in ("administrator", "member", "creator") if new_st else True
            attach_channel_to_context(chat, actor=actor, is_admin_status=is_active_role)
    except Exception as e:
        logging.debug(f"chat_member_handler note: {e}")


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
            save_persistent_state()
            credit_referral_if_eligible(uid)
    except Exception as e:
        logging.debug(f"chat_join_request_handler note: {e}")


@bot.channel_post_handler(func=lambda msg: True)
def handle_channel_post(message):
    try:
        if message and message.chat and message.chat.id:
            set_detected_channel(message.chat.id)
            attach_channel_to_context(message.chat, actor=None, is_admin_status=True)
    except Exception as e:
        logging.debug(f"channel_post_handler note: {e}")


@bot.edited_channel_post_handler(func=lambda msg: True)
def handle_edited_channel_post(message):
    try:
        if message and message.chat and message.chat.id:
            set_detected_channel(message.chat.id)
            attach_channel_to_context(message.chat, actor=None, is_admin_status=True)
    except Exception as e:
        logging.debug(f"edited_channel_post_handler note: {e}")


def _purchase_subscription_plan(call, plan_key):
    uid = int(call.from_user.id)
    chat_id = call.message.chat.id if call.message else uid
    msg_id = call.message.message_id if call.message else None
    ensure_user_wallet(uid)

    with state_lock:
        plan = SUBSCRIPTION_PLANS.get(plan_key)
        if not plan or not plan.get("enabled", True):
            bot.answer_callback_query(call.id, "⚠️ এই প্ল্যানটি আপাতত বন্ধ আছে।", show_alert=True)
            return
        cost = int(plan.get("price_coins", 0))
        max_ch = int(plan.get("max_channels", 1))
        p_name = plan.get("name", plan_key)
        bal = user_coins.get(uid, 0)
        if bal < cost:
            bot.answer_callback_query(call.id, f"❌💼 ওয়ালেটে কয়েন কম আছে! {p_name} নিতে {cost} Coins দরকার, আছে {bal} Coins।", show_alert=True)
            return
        user_coins[uid] = bal - cost
        user_sub_key[uid] = plan_key
        user_sub_active[uid] = True
        user_sub_max_channels[uid] = max_ch
        _claim_unclaimed_for_user_locked(uid)
        new_bal = user_coins[uid]
        owned_now = list(user_owned_channels.get(uid, []))

    save_persistent_state()
    bot.answer_callback_query(call.id, f"✅🎉 {p_name} Activated!")
    ch_cap_txt = "Unlimited" if max_ch >= 999999 else str(max_ch)
    extra_hint = (
        "✅📡 আপনার চ্যানেল/গ্রুপ যুক্ত আছে! নিচ থেকে সিলেক্ট করে <b>Start Selected</b> চাপুন।"
        if owned_now else
        "👉📡 নিচের <b>Add Channel / Group</b> বাটনে চেপে <b>Channel</b> বা <b>Group</b> অ্যাড করুন অথবা <b>Link ID / @User</b> দিন।"
    )
    txt = (
        f"<b>🎉💎 {esc(p_name)} ACTIVATED!</b>\n\n"
        f"👤 <b>{esc(get_user_name(uid))}</b>\n\n"
        f"• <b>Wallet Paid:</b> <code>{cost} Coins</code>  |  <b>Wallet Left:</b> <code>{esc(format_wallet_balance_text(new_bal))}</code> 💰\n\n"
        f"• <b>Unlimited Signals:</b> <code>YES</code>  |  <b>Slots:</b> <code>{ch_cap_txt}</code>\n\n{extra_hint}"
    )
    edit_styled_message(chat_id, msg_id, txt, reply_markup=get_active_subscriber_channel_markup(uid))


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled
    global free_signal_target_achieved_notified, ENABLE_PRIVATE_CHANNEL_LOCK
    global SIGNAL_REACTIONS_ENABLED, SHOW_RESULT_MESSAGES, forced_market_mode

    try:
        user_obj = call.from_user
        if not guard_not_banned(call, is_callback=True):
            return

        user_id = int(user_obj.id)
        register_user_identity(user_obj)
        chat = call.message.chat if call.message else None
        msg_id = call.message.message_id if call.message else None
        chat_id = chat.id if chat else user_id

        if call.data and (call.data.startswith("adm_app_") or call.data.startswith("adm_rej_")):
            if not is_admin_user(user_obj):
                return
            is_approve = call.data.startswith("adm_app_")
            req_id = call.data.replace("adm_app_", "", 1) if is_approve else call.data.replace("adm_rej_", "", 1)

            if is_approve:
                with state_lock:
                    req_data = pending_coin_requests.pop(req_id, None)
                if not req_data:
                    bot.answer_callback_query(call.id, "⚠️ আগেই প্রসেস করা হয়েছে।", show_alert=True)
                    return
                target_uid = int(req_data["user_id"])
                req_coins = int(req_data["coins"])
                ensure_user_wallet(target_uid)
                with state_lock:
                    user_coins[target_uid] = user_coins.get(target_uid, 0) + req_coins
                    new_bal = user_coins[target_uid]
                save_persistent_state()
                bot.answer_callback_query(call.id, f"✅ +{req_coins} Coins added to wallet!")
                _safe_send_message(
                    target_uid,
                    f"🎉💼 <b>ওয়ালেট ডিপোজিট অ্যাপ্রুভ হয়েছে!</b>\n\n• <b>Req ID:</b> <code>{esc(req_id)}</code>\n\n• <b>Added:</b> <code>+{req_coins} Coins</code> 💰\n\n• <b>Wallet Balance:</b> <code>{esc(format_wallet_balance_text(new_bal))}</code>",
                    reply_markup=get_styled_reply_keyboard_dict(),
                    reaction_emoji="🎉",
                )
                edit_styled_message(chat_id, msg_id, f"✅ Approved <code>{esc(req_id)}</code> (<code>+{req_coins}</code> to <code>{target_uid}</code>).", reply_markup=with_back_button({}))
            else:
                with state_lock:
                    exists = req_id in pending_coin_requests
                    if exists:
                        admin_input_sessions[user_id] = {"action": "REJECT_REASON", "req_id": req_id, "panel_msg_id": msg_id}
                if not exists:
                    bot.answer_callback_query(call.id, "⚠️ আগেই প্রসেস করা হয়েছে।", show_alert=True)
                    return
                bot.answer_callback_query(call.id, "❌ Enter rejection reason...")
                edit_styled_message(chat_id, msg_id, f"❌ <b>Reject <code>{esc(req_id)}</code></b>\n\nরিজেক্টের <b>কারণ (Reason)</b> লিখে পাঠান।", reply_markup=with_back_button({}))
            return

        if call.data and call.data.startswith("sec_"):
            if not is_admin_user(user_obj):
                return

            if call.data == "sec_back_panel":
                with state_lock:
                    admin_input_sessions.pop(user_id, None)
                bot.answer_callback_query(call.id, "⬅️ Admin Panel")
                edit_styled_message(chat_id, msg_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())

            elif call.data == "sec_start_all_user_ch":
                with state_lock:
                    started_cids = []
                    for cid, own_id in channel_owner_map.items():
                        if user_sub_active.get(own_id, False) and own_id not in banned_users:
                            user_channel_running[cid] = True
                            started_cids.append(cid)
                save_persistent_state()
                bot.answer_callback_query(call.id, f"🚀 {len(started_cids)} channel/group started!")
                edit_styled_message(
                    chat_id,
                    msg_id,
                    f"🚀 <b>{len(started_cids)}টি সাবস্ক্রাইবার চ্যানেল/গ্রুপ চালু করা হয়েছে!</b>\n\n" + build_secret_admin_panel_text(user_id),
                    reply_markup=get_secret_admin_markup(),
                )

            elif call.data == "sec_stop_all_user_ch":
                with state_lock:
                    stopped_cids = [cid for cid, r in user_channel_running.items() if r]
                    for cid in stopped_cids:
                        user_channel_running[cid] = False
                save_persistent_state()
                bot.answer_callback_query(call.id, f"🛑 {len(stopped_cids)} channel/group stopped!")
                edit_styled_message(
                    chat_id,
                    msg_id,
                    f"🛑 <b>{len(stopped_cids)}টি সাবস্ক্রাইবার চ্যানেল/গ্রুপ বন্ধ করা হয়েছে!</b>\n\n" + build_secret_admin_panel_text(user_id),
                    reply_markup=get_secret_admin_markup(),
                )

            elif call.data == "sec_force_signal_all":
                hist = fetch_history()
                if hist:
                    iss_n = get_next_issue_str(hist[-1][0])
                    p_side, c_pct, m_t = analyze_patterns(hist)
                    broadcast_paid_and_admin_signals(iss_n, p_side, c_pct, m_t)
                    bot.answer_callback_query(call.id, "⚡ Force signal sent to active targets!")
                else:
                    bot.answer_callback_query(call.id, "⚠️ API history unavailable", show_alert=True)
                edit_styled_message(chat_id, msg_id, "⚡ <b>Force Signal Broadcast Triggered!</b>\n\n" + build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())

            elif call.data == "sec_refresh_channels":
                cnt = refresh_bot_channels_safe()
                bot.answer_callback_query(call.id, f"🔄 Checked {cnt} channel(s)/group(s)")
                edit_styled_message(chat_id, msg_id, build_all_detected_channels_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_send_update_notice":
                bot.answer_callback_query(call.id, "🔄 Sending update notice to users...")
                sent_n = broadcast_bot_updated_start_notice(force=True)
                edit_styled_message(
                    chat_id,
                    msg_id,
                    f"🔄 <b>Update Notice Sent!</b> (<code>{sent_n}</code> জন ইউজারের কাছে <code>/start</code> মেসেজ পাঠানো হয়েছে)\n\n" + build_secret_admin_panel_text(user_id),
                    reply_markup=get_secret_admin_markup(),
                )

            elif call.data == "sec_backup_now":
                save_persistent_state(make_backup=True)
                bot.answer_callback_query(call.id, "💾 Wallet & state backup saved!")
                edit_styled_message(
                    chat_id,
                    msg_id,
                    "💾💼 <b>Wallet &amp; State Backup Saved!</b>\n\n" + build_secret_admin_panel_text(user_id),
                    reply_markup=get_secret_admin_markup(),
                )

            elif call.data == "sec_bot_settings":
                with state_lock:
                    admin_input_sessions.pop(user_id, None)
                bot.answer_callback_query(call.id, "⚙️ Editable Settings")
                edit_styled_message(chat_id, msg_id, build_bot_settings_text(), reply_markup=get_bot_settings_markup())

            elif call.data == "sec_market_mode_menu":
                bot.answer_callback_query(call.id, "🧠 Select Signal Mode")
                edit_styled_message(chat_id, msg_id, f"🧠 <b>বর্তমান মোড:</b> <code>{esc(forced_market_mode)}</code>\n\nনতুন সিগন্যাল মোড বেছে নিন:", reply_markup=get_market_mode_markup())

            elif call.data.startswith("sec_set_mmode_"):
                new_m = call.data.replace("sec_set_mmode_", "", 1)
                if new_m in ("AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"):
                    with state_lock:
                        forced_market_mode = new_m
                    save_persistent_state()
                    bot.answer_callback_query(call.id, f"✅ Mode → {new_m}")
                    edit_styled_message(chat_id, msg_id, f"🧠 <b>বর্তমান মোড:</b> <code>{esc(new_m)}</code>\n\nনতুন সিগন্যাল মোড বেছে নিন:", reply_markup=get_market_mode_markup())

            elif call.data == "sec_toggle_result_msg":
                with state_lock:
                    SHOW_RESULT_MESSAGES = not SHOW_RESULT_MESSAGES
                save_persistent_state()
                bot.answer_callback_query(call.id, "🔄 WIN/LOSS message toggled!")
                edit_styled_message(chat_id, msg_id, build_bot_settings_text(), reply_markup=get_bot_settings_markup())

            elif call.data == "sec_set_bkash":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_BKASH", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "📲 Enter bKash Number")
                edit_styled_message(chat_id, msg_id, f"📲 <b>বর্তমান বিকাশ:</b> <code>{esc(BKASH_NUMBER)}</code>\n\nনতুন বিকাশ নাম্বার লিখে পাঠান:", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_set_nagad":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_NAGAD", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "📲 Enter Nagad Number")
                edit_styled_message(chat_id, msg_id, f"📲 <b>বর্তমান নগদ:</b> <code>{esc(NAGAD_NUMBER)}</code>\n\nনতুন নগদ নাম্বার লিখে পাঠান:", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_set_brand":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_BRAND", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🏷️ Enter Brand Text")
                edit_styled_message(chat_id, msg_id, f"🏷️ <b>বর্তমান ব্র্যান্ড বাটন:</b> <code>{esc(BRAND_BUTTON_TEXT)}</code>\n\nনতুন বাটন টেক্সট লিখে পাঠান:", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_toggle_reaction":
                with state_lock:
                    SIGNAL_REACTIONS_ENABLED = not SIGNAL_REACTIONS_ENABLED
                save_persistent_state()
                bot.answer_callback_query(call.id, "🔄 Reaction toggled!")
                edit_styled_message(chat_id, msg_id, build_bot_settings_text(), reply_markup=get_bot_settings_markup())

            elif call.data == "sec_set_reaction_emoji":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_REACTION_EMOJI", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "😀 Enter Reaction Emoji")
                edit_styled_message(chat_id, msg_id, f"😀 <b>বর্তমান রিঅ্যাকশন ইমোজি:</b> {esc(SIGNAL_REACTION_EMOJI)}\n\nনতুন ইমোজি লিখে পাঠান:", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_set_support":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_SUPPORT", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🎧 Enter Support Username")
                edit_styled_message(chat_id, msg_id, f"🎧 <b>বর্তমান সাপোর্ট:</b> {esc(SUPPORT_USERNAME)}\n\nনতুন <code>@username</code> লিখে পাঠান:", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_set_coin_rate":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_COIN_RATE", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "💱 Set Wallet Rate")
                edit_styled_message(chat_id, msg_id, f"💱 <b>বর্তমান রেট:</b> <code>{COINS_PER_UNIT} Coins = {BDT_PER_UNIT:g} ৳</code>\n\nনতুন রেট লিখুন (যেমন: <code>100 10</code>):", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_set_ref_bonus":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_REF_BONUS", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🤝 Set Refer Bonus")
                edit_styled_message(chat_id, msg_id, f"🤝 <b>বর্তমান রেফার বোনাস:</b> <code>+{REFERRAL_REWARD_COINS} Coins</code>\n\nনতুন বোনাস কয়েন সংখ্যা লিখুন:", reply_markup=with_back_button({}, "sec_bot_settings"))

            elif call.data == "sec_set_force_ch":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_FORCE_CH", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "📢 Set Force Channel")
                edit_styled_message(
                    chat_id,
                    msg_id,
                    f"📢 <b>বর্তমান URL:</b> <code>{esc(FORCE_CHANNEL_URL)}</code>\n<b>বর্তমান ID:</b> <code>{esc(FORCE_CHANNEL_ID or 'Auto')}</code>\n\nনতুন URL ও (ঐচ্ছিক) <code>-100</code> ID লিখুন:",
                    reply_markup=with_back_button({}, "sec_bot_settings"),
                )

            elif call.data == "sec_toggle_ch_lock":
                with state_lock:
                    ENABLE_PRIVATE_CHANNEL_LOCK = not ENABLE_PRIVATE_CHANNEL_LOCK
                save_persistent_state()
                bot.answer_callback_query(call.id, "🔄 Channel Lock toggled!")
                edit_styled_message(chat_id, msg_id, build_bot_settings_text(), reply_markup=get_bot_settings_markup())

            elif call.data == "sec_all_channels":
                bot.answer_callback_query(call.id, "📺 Loading channels...")
                edit_styled_message(chat_id, msg_id, build_all_detected_channels_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_test_signal":
                hist = fetch_history()
                iss_n = get_next_issue_str(hist[-1][0]) if hist else "202600001"
                p_side, c_pct, m_t = analyze_patterns(hist)
                send_signal_to_chat(chat_id, iss_n, p_side, 1, c_pct, m_t, plan_label="Test Preview")
                bot.answer_callback_query(call.id, "🧪 Test Signal Sent!")

            elif call.data == "sec_sub_prices_menu":
                bot.answer_callback_query(call.id, "💰 Select plan to edit price")
                edit_styled_message(chat_id, msg_id, "💰 <b>যে সাবস্ক্রিপশন প্ল্যানের প্রাইস বদলাতে চান সেটি বেছে নিন:</b>", reply_markup=get_sub_price_edit_markup())

            elif call.data == "sec_sub_slots_menu":
                bot.answer_callback_query(call.id, "📐 Select plan to edit slots")
                edit_styled_message(chat_id, msg_id, "📐 <b>যে প্ল্যানের চ্যানেল/গ্রুপ স্লট বদলাতে চান সেটি বেছে নিন:</b>", reply_markup=get_sub_slots_edit_markup())

            elif call.data == "sec_sub_toggle_menu":
                bot.answer_callback_query(call.id, "🔒 Toggle plan ON/OFF")
                edit_styled_message(chat_id, msg_id, "🔒 <b>কোন প্ল্যান চালু বা বন্ধ করতে চান চাপুন:</b>", reply_markup=get_sub_toggle_markup())

            elif call.data.startswith("sec_edit_price_"):
                p_key = call.data.replace("sec_edit_price_", "", 1)
                with state_lock:
                    p_info = SUBSCRIPTION_PLANS.get(p_key)
                    if not p_info:
                        return
                    admin_input_sessions[user_id] = {"action": "EDIT_SUB_PRICE", "plan_key": p_key, "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, f"✏️ Edit {p_info['name']} price")
                edit_styled_message(
                    chat_id,
                    msg_id,
                    f"✏️ <b>{esc(p_info['name'])}</b> (বর্তমান: <code>{p_info['price_coins']} Coins</code>)\n\nনতুন <b>Coins Price</b> সংখ্যায় লিখুন:",
                    reply_markup=with_back_button({}, "sec_sub_prices_menu"),
                )

            elif call.data.startswith("sec_edit_slots_"):
                p_key = call.data.replace("sec_edit_slots_", "", 1)
                with state_lock:
                    p_info = SUBSCRIPTION_PLANS.get(p_key)
                    if not p_info:
                        return
                    admin_input_sessions[user_id] = {"action": "EDIT_SUB_SLOTS", "plan_key": p_key, "panel_msg_id": msg_id}
                cur_s = "Unlimited" if int(p_info.get("max_channels", 1)) >= 999999 else str(p_info.get("max_channels", 1))
                bot.answer_callback_query(call.id, f"📐 Edit {p_info['name']} slots")
                edit_styled_message(
                    chat_id,
                    msg_id,
                    f"📐 <b>{esc(p_info['name'])}</b> (বর্তমান Slots: <code>{esc(cur_s)}</code>)\n\nনতুন স্লট সংখ্যা (যেমন: <code>2</code>) বা <code>unlimited</code> লিখুন:",
                    reply_markup=with_back_button({}, "sec_sub_slots_menu"),
                )

            elif call.data.startswith("sec_toggle_plan_"):
                p_key = call.data.replace("sec_toggle_plan_", "", 1)
                with state_lock:
                    if p_key in SUBSCRIPTION_PLANS:
                        SUBSCRIPTION_PLANS[p_key]["enabled"] = not SUBSCRIPTION_PLANS[p_key].get("enabled", True)
                save_persistent_state()
                bot.answer_callback_query(call.id, "🔄 Plan status updated!")
                edit_styled_message(chat_id, msg_id, "🔒 <b>Updated Plan Status:</b>", reply_markup=get_sub_toggle_markup())

            elif call.data == "sec_sig_on":
                with state_lock:
                    admin_signal_broadcast_enabled = True
                bot.answer_callback_query(call.id, "🟢 Signal Engine ON!")
                edit_styled_message(chat_id, msg_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())

            elif call.data == "sec_sig_off":
                with state_lock:
                    admin_signal_broadcast_enabled = False
                bot.answer_callback_query(call.id, "🔴 Signal Engine OFF!")
                edit_styled_message(chat_id, msg_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())

            elif call.data == "sec_toggle_free":
                with state_lock:
                    free_signal_mode_enabled = not free_signal_mode_enabled
                    if free_signal_mode_enabled:
                        free_signal_target_achieved_notified = False
                    now_free = free_signal_mode_enabled
                bot.answer_callback_query(call.id, f"🆓 Free Mode {'ON' if now_free else 'OFF'}!")
                edit_styled_message(chat_id, msg_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())

            elif call.data == "sec_set_free_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_FREE_TARGET", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🎯 Set Free Target WIN...")
                edit_styled_message(chat_id, msg_id, "🆓 ফ্রি সিগন্যালের <b>Target WIN</b> সংখ্যা লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_add_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADD_GROUP", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "➕ Send -100 Group ID or link...")
                edit_styled_message(chat_id, msg_id, "➕ গ্রুপের <code>-100...</code> ID, <code>@username</code> অথবা পাবলিক লিংক লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_rem_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "REMOVE_GROUP", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "➖ Send Group ID or link to remove...")
                edit_styled_message(chat_id, msg_id, "➖ রিমুভ করার গ্রুপ আইডি বা লিংক লিখুন:\n\n" + build_group_list_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_set_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_TARGET_GROUP", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🎯 Select Group for Target...")
                edit_styled_message(chat_id, msg_id, "🎯 টার্গেট সেট করার গ্রুপ আইডি বা লিংক লিখুন:\n\n" + build_group_list_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_grp_targets":
                bot.answer_callback_query(call.id, "📊 Loading Group Targets...")
                edit_styled_message(chat_id, msg_id, build_group_targets_report_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_users_list":
                bot.answer_callback_query(call.id, "👥 Total Users Loaded!")
                edit_styled_message(chat_id, msg_id, build_users_overview_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_user_lookup":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "USER_LOOKUP", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🔍 Enter ID or @username...")
                edit_styled_message(chat_id, msg_id, "🔍 ইউজারের <code>User ID</code> বা <code>@username</code> লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_ban_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "BAN_USER_ID", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🚫 Enter User ID to ban...")
                edit_styled_message(chat_id, msg_id, "🚫 যে ইউজারকে ব্যান করবেন তার <code>User ID</code> লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_unban_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "UNBAN_USER_ID", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "✅ Enter User ID to unban...")
                edit_styled_message(chat_id, msg_id, "✅ যে ইউজারকে আনব্যান করবেন তার <code>User ID</code> লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_gift_create":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "GIFT_CREATE_CODE", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🎁 Create Gift Code...")
                edit_styled_message(chat_id, msg_id, "🎁 নতুন গিফট কোড নাম লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_gift_list":
                bot.answer_callback_query(call.id, "📋 Gift Codes Loaded!")
                edit_styled_message(chat_id, msg_id, build_gift_codes_list_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_gift_del":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "GIFT_DELETE_CODE", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "🗑️ Delete Gift Code...")
                edit_styled_message(chat_id, msg_id, "🗑️ যে গিফট কোড ডিলিট করবেন সেটি লিখুন:\n\n" + build_gift_codes_list_text(), reply_markup=with_back_button({}))

            elif call.data == "sec_adj_coins":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADJUST_COINS_UID", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "💼 Adjust Wallet Coins...")
                edit_styled_message(chat_id, msg_id, "💼 যার ওয়ালেট কয়েন বদলাবেন তার <code>User ID</code> লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_pending_reqs":
                bot.answer_callback_query(call.id, "📥 Loading deposits...")
                send_pending_requests_to_admin(chat_id)

            elif call.data == "sec_broadcast":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "BROADCAST_MSG", "panel_msg_id": msg_id}
                bot.answer_callback_query(call.id, "📢 Type broadcast...")
                edit_styled_message(chat_id, msg_id, "📢 সকল ইউজারকে পাঠানোর নোটিস লিখুন।", reply_markup=with_back_button({}))

            elif call.data == "sec_reset_stats":
                reset_all_stats()
                bot.answer_callback_query(call.id, "♻️ Stats reset!")
                edit_styled_message(chat_id, msg_id, build_secret_admin_panel_text(user_id), reply_markup=get_secret_admin_markup())
            return

        if call.data == "verify_channel":
            if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=True):
                got_bonus = credit_referral_if_eligible(user_id)
                bot.answer_callback_query(call.id, f"✅ ভেরিফাই সফল! স্বাগতম {get_user_name(user_id)}")
                try:
                    if call.message:
                        bot.delete_message(chat_id, call.message.message_id)
                except Exception:
                    pass
                bonus_note = f"\n\n🎁💼 <i>(+{REFERRAL_REWARD_COINS} ওয়ালেট রেফার বোনাস যুক্ত হয়েছে!)</i>" if got_bonus else ""
                send_single_short_welcome(chat_id, user_id, bonus_note=bonus_note)
            else:
                bot.answer_callback_query(call.id, "❌ আগে চ্যানেলে জয়েন করে ভেরিফাই করুন!", show_alert=True)
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data == "inline_sub_menu":
            bot.answer_callback_query(call.id, "💎 Premium Plans...")
            edit_styled_message(chat_id, msg_id, build_premium_plans_text(user_id), reply_markup=get_subscription_plans_markup())
        elif call.data == "inline_buy_coins":
            bot.answer_callback_query(call.id, "💰 Add Money...")
            start_buy_coins_flow(chat_id, user_id, edit_msg_id=msg_id)
        elif call.data == "inline_buy_coins_custom":
            bot.answer_callback_query(call.id, "✏️ Enter custom wallet amount")
            edit_styled_message(
                chat_id,
                msg_id,
                f"<b>💰💼 CUSTOM WALLET AMOUNT</b>\n\n• <b>Rate:</b> <code>{COINS_PER_UNIT} Coins = {BDT_PER_UNIT:g} ৳</code>\n\n👉 কত <b>Coins</b> ওয়ালেটে নিতে চান সংখ্যায় লিখে পাঠান।",
            )
        elif call.data and call.data.startswith("quick_coins_"):
            q_amt = int(call.data.replace("quick_coins_", "", 1))
            bot.answer_callback_query(call.id, f"💼 Selected {q_amt} Coins")
            start_buy_coins_flow(chat_id, user_id, edit_msg_id=msg_id, preset_coins=q_amt)
        elif call.data == "inline_gift":
            bot.answer_callback_query(call.id, "🎁 Gift Wallet...")
            prompt_user_gift_code(chat_id, user_id, edit_msg_id=msg_id)
        elif call.data == "inline_refer_info":
            bot.answer_callback_query(call.id, "🤝 Refer & Earn")
            edit_styled_message(chat_id, msg_id, build_my_plan_text(user_id), reply_markup=get_active_subscriber_channel_markup(user_id))
        elif call.data == "inline_live_pattern":
            bot.answer_callback_query(call.id, "🎲 Live Pattern")
            edit_styled_message(chat_id, msg_id, build_live_pattern_text(), reply_markup=get_welcome_inline_markup(user_id))
        elif call.data == "inline_bot_guide":
            bot.answer_callback_query(call.id, "📖 Bot Guide")
            edit_styled_message(chat_id, msg_id, build_bot_guide_text(user_id), reply_markup=get_welcome_inline_markup(user_id))
        elif call.data == "inline_support":
            bot.answer_callback_query(call.id, "🎧 Support Center...")
            edit_styled_message(chat_id, msg_id, build_admin_support_message(user_id), reply_markup=get_support_markup())
        elif call.data == "user_add_ch_or_grp_menu":
            bot.answer_callback_query(call.id, "➕ Add Channel or Group")
            edit_styled_message(
                chat_id,
                msg_id,
                "<b>➕📡 ADD CHANNEL OR GROUP</b>\n\n"
                "• <b>📢 Add to Channel</b> চাপলে চ্যানেলে অ্যাড করার অপশন আসবে।\n\n"
                "• <b>👥 Add to Group</b> চাপলে গ্রুপে অ্যাড করার অপশন আসবে।\n\n"
                "• <b>🔗 Link by ID / @Username / Link</b> চাপলে সরাসরি <code>-100...</code> ID, <code>@username</code> বা পাবলিক লিংক দিয়ে যুক্ত করতে পারবেন।",
                reply_markup=get_add_channel_or_group_markup(),
            )
        elif call.data == "user_manual_link_prompt":
            with state_lock:
                waiting_manual_link_users.add(user_id)
            bot.answer_callback_query(call.id, "🔗 Enter ID, @username or public link")
            edit_styled_message(
                chat_id,
                msg_id,
                "<b>🔗📡 LINK CHANNEL OR GROUP</b>\n\n"
                "আপনার চ্যানেল বা গ্রুপের <code>-100...</code> ID, <code>@username</code> অথবা পাবলিক লিংক লিখে পাঠান।\n\n"
                "<i>(বটকে সেখানে <b>Admin</b> দিয়ে রাখলে সাথে সাথে কানেক্ট হয়ে যাবে ✨।)</i>",
                reply_markup=with_back_button({}, "user_my_channels_view"),
            )
        elif call.data == "user_refresh_channels":
            cnt = refresh_bot_channels_safe()
            bot.answer_callback_query(call.id, f"🔄 Refreshed ({cnt} checked)")
            edit_styled_message(chat_id, msg_id, build_my_channels_text(user_id), reply_markup=get_active_subscriber_channel_markup(user_id))
        elif call.data in ("user_auto_channel_guide", "user_my_channels_view"):
            bot.answer_callback_query(call.id, "📺 My Channels & Groups")
            edit_styled_message(chat_id, msg_id, build_my_channels_text(user_id), reply_markup=get_active_subscriber_channel_markup(user_id))
        elif call.data == "user_start_pred_menu":
            _, active, _, plan_title, _, owned, _, _ = get_user_subscription_info(user_id)
            if not active:
                bot.answer_callback_query(call.id, "🔒 আগে Premium Plan আনলক করুন!", show_alert=True)
                return
            if not owned:
                bot.answer_callback_query(call.id, "📺 আগে Channel বা Group অ্যাড করুন!", show_alert=True)
                edit_styled_message(chat_id, msg_id, "➕📡 <b>Channel অথবা Group বেছে নিন:</b>", reply_markup=get_add_channel_or_group_markup())
                return
            bot.answer_callback_query(call.id, "📺 চ্যানেল/গ্রুপ সিলেক্ট করুন...")
            edit_styled_message(chat_id, msg_id, build_my_channels_text(user_id), reply_markup=get_active_subscriber_channel_markup(user_id))
        elif call.data and call.data.startswith("user_toggle_ch_"):
            target_cid = call.data.replace("user_toggle_ch_", "", 1)
            _, _, _, _, max_ch, owned, selected, _ = get_user_subscription_info(user_id)
            if target_cid in owned:
                new_sel = list(selected)
                if target_cid in new_sel:
                    new_sel.remove(target_cid)
                    with state_lock:
                        user_channel_running[target_cid] = False
                    note = "⬜ Unselected"
                else:
                    if max_ch < 999999 and len(new_sel) >= max_ch:
                        bot.answer_callback_query(call.id, f"⚠️ আপনার প্ল্যানে সর্বোচ্চ {max_ch}টি সিলেক্ট করা যাবে!", show_alert=True)
                        return
                    new_sel.append(target_cid)
                    note = "✅ Selected"
                with state_lock:
                    user_selected_channels[user_id] = new_sel
                save_persistent_state()
                bot.answer_callback_query(call.id, note)
                edit_styled_message(chat_id, msg_id, build_my_channels_text(user_id), reply_markup=get_active_subscriber_channel_markup(user_id))
        elif call.data == "user_start_selected_now":
            _, active, _, plan_title, max_ch, _, selected, _ = get_user_subscription_info(user_id)
            if not active:
                bot.answer_callback_query(call.id, "🔒 আগে Premium Plan আনলক করুন!", show_alert=True)
                return
            if not selected:
                bot.answer_callback_query(call.id, "⚠️ আগে অন্তত একটি চ্যানেল বা গ্রুপ সিলেক্ট করুন!", show_alert=True)
                return
            allowed_sel = selected if max_ch >= 999999 else selected[:max_ch]
            with state_lock:
                for cid in allowed_sel:
                    user_channel_running[cid] = True
            save_persistent_state()
            for cid in allowed_sel:
                send_instant_signal_to_subscriber_channel(cid, plan_title=plan_title)
            bot.answer_callback_query(call.id, "🚀 Prediction Running!")
            ch_names = "\n\n".join(f"• <code>{esc(get_channel_display(c))}</code> 🟢" for c in allowed_sel)
            edit_styled_message(
                chat_id,
                msg_id,
                f"<b>🚀✨ PREDICTION STARTED &amp; RUNNING!</b> ({esc(plan_title)})\n\n<b>Live:</b>\n\n{ch_names}",
                reply_markup=get_active_subscriber_channel_markup(user_id),
            )
        elif call.data == "user_stop_all_now":
            _, _, _, _, _, owned, _, _ = get_user_subscription_info(user_id)
            with state_lock:
                for cid in owned:
                    user_channel_running[cid] = False
            save_persistent_state()
            bot.answer_callback_query(call.id, "🛑 Stopped All!")
            edit_styled_message(
                chat_id,
                msg_id,
                "<b>🛑💤 ALL PREDICTIONS STOPPED!</b>",
                reply_markup=get_active_subscriber_channel_markup(user_id),
            )
        elif call.data and call.data.startswith("sub_buy_"):
            p_key = call.data.replace("sub_buy_", "", 1)
            _purchase_subscription_plan(call, p_key)

    except Exception as cb_err:
        logging.error(f"Callback error: {cb_err}")
        try:
            bot.answer_callback_query(call.id, f"⚠️ Error: {str(cb_err)[:80]}", show_alert=True)
        except Exception:
            pass


# ==========================================
# POLLING & 24/7 LOOP
# ==========================================
def _register_bot_commands_bg():
    try:
        bot.set_my_commands([
            types.BotCommand("start", "Start & quick wallet dashboard"),
            types.BotCommand("wallet", "Check wallet balance & money rate"),
            types.BotCommand("addmoney", "Add money to wallet via bKash/Nagad"),
            types.BotCommand("gift", "Redeem a gift code for wallet coins"),
            types.BotCommand("refer", "Get referral link & earn bonus coins"),
            types.BotCommand("support", "Contact wallet & bot support"),
            types.BotCommand("stats", "Show session report & accuracy"),
        ])
    except Exception as cmd_err:
        logging.warning(f"Could not register slash commands: {cmd_err}")


def start_telegram_polling():
    logging.info("Telegram polling thread started immediately.")
    conflict_wait = 5
    while True:
        try:
            reset_webhook_cleanly()
            bot.polling(
                none_stop=True,
                interval=0,
                timeout=20,
                long_polling_timeout=15,
                skip_pending=False,
                allowed_updates=[
                    "message",
                    "callback_query",
                    "my_chat_member",
                    "chat_member",
                    "chat_join_request",
                    "channel_post",
                    "edited_channel_post",
                ],
            )
            conflict_wait = 5
        except ApiTelegramException as e:
            err_str = str(e)
            if "409" in err_str or "conflict" in err_str.lower():
                logging.warning(f"Polling session refreshing in {conflict_wait}s...")
                time.sleep(conflict_wait)
                reset_webhook_cleanly()
                conflict_wait = min(20, conflict_wait + 4)
            else:
                logging.error(f"Telegram polling error: {e}. Retrying in 2s...")
                time.sleep(2)
        except Exception as e:
            logging.error(f"Polling unexpected error: {e}. Retrying in 2s...")
            time.sleep(2)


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
                    uid not in banned_users
                    and not is_admin_user(
                        type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})(),
                        username_override=user_usernames.get(uid, ""),
                    )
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
                        record_outcome(is_win)
                        broadcast_results_for_active_recipients(issue_number, is_win)

                    pred, conf_pct, m_tag = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred
                    broadcast_paid_and_admin_signals(next_issue, pred, conf_pct, m_tag)

        except ApiTelegramException as tele_err:
            logging.error(f"Telegram API Exception: {tele_err}")
        except Exception as err:
            logging.error(f"Unexpected Loop Error: {err}")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    reset_webhook_cleanly()
    threading.Thread(target=start_web_server, daemon=True).start()
    threading.Thread(target=start_self_keepalive, daemon=True).start()
    threading.Thread(target=start_telegram_polling, daemon=True).start()
    threading.Thread(target=_register_bot_commands_bg, daemon=True).start()
    threading.Thread(target=broadcast_bot_updated_start_notice, kwargs={"force": False}, daemon=True).start()

    while True:
        try:
            run_auto_system()
        except KeyboardInterrupt:
            logging.info("Bot manually stopped.")
            break
        except Exception as fatal_err:
            logging.critical("Fatal connection error: %s. Restarting in 3 seconds...", fatal_err)
            time.sleep(3)
