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
BOT_TOKEN = (
    os.environ.get("BOT_TOKEN")
    or "9070783363:AAFeb0--wqjNuknmZyZ1L-7Q6mybpsG-JkQ"
).strip()

ADMIN_ID = 5451749892
ADMIN_IDS = {5451749892}
ADMIN_USERNAMES = {"nx_drk_onr"}

SUPPORT_USERNAME = "@ONR_DARK_AI"
SUPPORT_PHONE = "01750910080"
GROUP_ID = "-1005451749892"
SECRET_ADMIN_COMMAND = "/admnmahadi22110"

BKASH_NUMBER = "01750910080"
NAGAD_NUMBER = "01750910080"
COINS_PER_UNIT = 100
BDT_PER_UNIT = 10.0

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_data.json")
FREE_CHANNEL_LIMIT = 1
DAILY_BONUS_COINS = 20
REFERRAL_REWARD_COINS = 50

SUBSCRIPTION_PLANS = {
    "pro": {
        "key": "pro",
        "name": "Pro",
        "badge": "⚡",
        "price_coins": 100,
        "max_channels": 3,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "আনলিমিটেড সিগন্যাল এবং সর্বোচ্চ ৩টি চ্যানেল কানেক্ট সুবিধা",
    },
    "pro_plan_two": {
        "key": "pro_plan_two",
        "name": "Pro Plan Two",
        "badge": "🔥",
        "price_coins": 180,
        "max_channels": 5,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "আনলিমিটেড সিগন্যাল এবং সর্বোচ্চ ৫টি চ্যানেল কানেক্ট সুবিধা",
    },
    "pro_plan_three": {
        "key": "pro_plan_three",
        "name": "Pro Plan Three",
        "badge": "👑",
        "price_coins": 260,
        "max_channels": 8,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "আনলিমিটেড সিগন্যাল এবং সর্বোচ্চ ৮টি চ্যানেল কানেক্ট সুবিধা",
    },
    "pro_plan_unlimited": {
        "key": "pro_plan_unlimited",
        "name": "Pro Plan Unlimited",
        "badge": "♾️",
        "price_coins": 400,
        "max_channels": 999999,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "আনলিমিটেড সিগন্যাল এবং আনলিমিটেড চ্যানেল সুবিধা",
    },
}

FORCE_CHANNEL_URL = "https://t.me/+KiTyaxnZGzs5NTNl"
FORCE_CHANNEL_ID = ""
ENABLE_PRIVATE_CHANNEL_LOCK = True

DHAKA_TZ = timezone(timedelta(hours=6))
API_URL = "https://sky-predictor-1012593186417.asia-southeast1.run.app/api/wingo-history-30s-100"
CHECK_INTERVAL = 3

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN missing.")

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML", threaded=True, num_threads=6)
BOT_USERNAME_CACHE = None
state_lock = threading.Lock()


def esc(val):
    return html.escape(str(val if val is not None else ""))


def get_dhaka_date_str():
    return datetime.now(DHAKA_TZ).strftime("%Y-%m-%d")


def get_dhaka_now_str():
    return datetime.now(DHAKA_TZ).strftime("%d %b %Y, %I:%M:%S %p")


def is_admin_user(user):
    if not user:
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


def is_admin_id(uid):
    try:
        i = int(uid)
        if i in ADMIN_IDS or i == int(ADMIN_ID):
            return True
    except (ValueError, TypeError):
        pass
    with state_lock:
        uname = (user_usernames.get(int(uid)) or "").strip().lstrip("@").lower()
    return bool(uname and uname in ADMIN_USERNAMES)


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
    if not chat_id or not message_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/setMessageReaction",
            json={
                "chat_id": chat_id,
                "message_id": int(message_id),
                "reaction": [{"type": "emoji", "emoji": emoji}],
                "is_big": False,
            },
            timeout=2,
        )
    except Exception:
        pass


def reset_webhook_cleanly():
    try:
        bot.delete_webhook(drop_pending_updates=False)
    except Exception:
        pass


reset_webhook_cleanly()

# ==========================================
# WEB SERVER & KEEPALIVE
# ==========================================
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"OK")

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
    time.sleep(20)
    while True:
        try:
            requests.get(target_url, timeout=8)
        except Exception:
            pass
        time.sleep(240)


# ==========================================
# STATE & PERSISTENCE
# ==========================================
last_processed_issue = None
last_history_count = 0
last_history_cache = []
recent_outcome_logs = []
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
channel_titles = {}
user_channel_running = {}
channel_owner_map = {}
bot_added_channels = set()
last_daily_bonus_date = {}

pending_referrer_of = {}
rewarded_referrals = set()
user_refer_count = {}

gift_codes = {
    "NXDRK100": {"bonus_coins": 100, "max_claims": 50, "claimed_by": set()},
}
waiting_gift_code_users = set()
waiting_calc_users = set()
transfer_coin_sessions = {}
coin_buy_sessions = {}
pending_coin_requests = {}
coin_req_counter = 0
admin_input_sessions = {}

admin_signal_broadcast_enabled = False
free_signal_mode_enabled = False
managed_group_ids = []
admin_signal_chats = set()
group_target_sessions = {}
update_notice_sent_this_run = False


def save_persistent_data_locked():
    try:
        payload = {
            "SUPPORT_USERNAME": SUPPORT_USERNAME,
            "SUPPORT_PHONE": SUPPORT_PHONE,
            "BKASH_NUMBER": BKASH_NUMBER,
            "NAGAD_NUMBER": NAGAD_NUMBER,
            "COINS_PER_UNIT": COINS_PER_UNIT,
            "BDT_PER_UNIT": BDT_PER_UNIT,
            "FREE_CHANNEL_LIMIT": FREE_CHANNEL_LIMIT,
            "DAILY_BONUS_COINS": DAILY_BONUS_COINS,
            "REFERRAL_REWARD_COINS": REFERRAL_REWARD_COINS,
            "SUBSCRIPTION_PLANS": SUBSCRIPTION_PLANS,
            "all_known_users": sorted(int(x) for x in all_known_users),
            "verified_private_users": sorted(int(x) for x in verified_private_users),
            "join_requested_users": sorted(int(x) for x in join_requested_users),
            "banned_users": {str(k): v for k, v in banned_users.items()},
            "user_display_names": {str(k): v for k, v in user_display_names.items()},
            "user_usernames": {str(k): v for k, v in user_usernames.items()},
            "user_coins": {str(k): int(v) for k, v in user_coins.items()},
            "last_daily_bonus_date": {str(k): str(v) for k, v in last_daily_bonus_date.items()},
            "user_sub_key": {str(k): v for k, v in user_sub_key.items() if v is not None},
            "user_sub_active": {str(k): bool(v) for k, v in user_sub_active.items()},
            "user_sub_max_channels": {str(k): int(v) for k, v in user_sub_max_channels.items()},
            "user_owned_channels": {str(k): list(v) for k, v in user_owned_channels.items()},
            "channel_titles": dict(channel_titles),
            "user_channel_running": {str(k): bool(v) for k, v in user_channel_running.items()},
            "channel_owner_map": {str(k): int(v) for k, v in channel_owner_map.items()},
            "bot_added_channels": sorted(str(x) for x in bot_added_channels),
            "pending_referrer_of": {str(k): int(v) for k, v in pending_referrer_of.items()},
            "rewarded_referrals": sorted(int(x) for x in rewarded_referrals),
            "user_refer_count": {str(k): int(v) for k, v in user_refer_count.items()},
            "gift_codes": {
                code: {
                    "bonus_coins": int(info.get("bonus_coins", 0)),
                    "max_claims": int(info.get("max_claims", 1)),
                    "claimed_by": sorted(int(u) for u in info.get("claimed_by", set())),
                }
                for code, info in gift_codes.items()
            },
            "managed_group_ids": list(managed_group_ids),
            "group_target_sessions": group_target_sessions,
            "admin_signal_broadcast_enabled": bool(admin_signal_broadcast_enabled),
            "free_signal_mode_enabled": bool(free_signal_mode_enabled),
            "forced_market_mode": str(forced_market_mode),
            "recent_outcome_logs": list(recent_outcome_logs[-20:]),
            "total_signals": int(total_signals),
            "total_wins": int(total_wins),
            "total_losses": int(total_losses),
            "current_win_streak": int(current_win_streak),
            "current_loss_streak": int(current_loss_streak),
            "highest_win_streak": int(highest_win_streak),
            "highest_loss_streak": int(highest_loss_streak),
        }
        tmp_path = f"{DATA_FILE}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, DATA_FILE)
    except Exception as e:
        logging.warning(f"Save data error: {e}")


def load_persistent_data():
    global SUPPORT_USERNAME, SUPPORT_PHONE, BKASH_NUMBER, NAGAD_NUMBER
    global COINS_PER_UNIT, BDT_PER_UNIT, FREE_CHANNEL_LIMIT, DAILY_BONUS_COINS, REFERRAL_REWARD_COINS
    global admin_signal_broadcast_enabled, free_signal_mode_enabled, forced_market_mode, recent_outcome_logs
    global total_signals, total_wins, total_losses
    global current_win_streak, current_loss_streak, highest_win_streak, highest_loss_streak

    if not os.path.exists(DATA_FILE):
        return
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return
        with state_lock:
            if data.get("SUPPORT_USERNAME"):
                SUPPORT_USERNAME = str(data["SUPPORT_USERNAME"]).strip()
            if data.get("SUPPORT_PHONE"):
                SUPPORT_PHONE = str(data["SUPPORT_PHONE"]).strip()
            if data.get("BKASH_NUMBER"):
                BKASH_NUMBER = str(data["BKASH_NUMBER"]).strip()
            if data.get("NAGAD_NUMBER"):
                NAGAD_NUMBER = str(data["NAGAD_NUMBER"]).strip()
            if data.get("COINS_PER_UNIT"):
                COINS_PER_UNIT = int(data["COINS_PER_UNIT"])
            if data.get("BDT_PER_UNIT"):
                BDT_PER_UNIT = float(data["BDT_PER_UNIT"])
            if data.get("FREE_CHANNEL_LIMIT"):
                FREE_CHANNEL_LIMIT = int(data["FREE_CHANNEL_LIMIT"])
            if data.get("DAILY_BONUS_COINS"):
                DAILY_BONUS_COINS = int(data["DAILY_BONUS_COINS"])
            if data.get("REFERRAL_REWARD_COINS"):
                REFERRAL_REWARD_COINS = int(data["REFERRAL_REWARD_COINS"])

            saved_plans = data.get("SUBSCRIPTION_PLANS")
            if isinstance(saved_plans, dict):
                for pk, pv in saved_plans.items():
                    if pk in SUBSCRIPTION_PLANS and isinstance(pv, dict):
                        if "price_coins" in pv:
                            SUBSCRIPTION_PLANS[pk]["price_coins"] = int(pv["price_coins"])
                        if "enabled" in pv:
                            SUBSCRIPTION_PLANS[pk]["enabled"] = bool(pv["enabled"])
                        if "max_channels" in pv:
                            SUBSCRIPTION_PLANS[pk]["max_channels"] = int(pv["max_channels"])

            for u in data.get("all_known_users", []):
                all_known_users.add(int(u))
            for u in data.get("verified_private_users", []):
                verified_private_users.add(int(u))
            for u in data.get("join_requested_users", []):
                join_requested_users.add(int(u))
            for k, v in (data.get("banned_users") or {}).items():
                banned_users[int(k)] = v
            for k, v in (data.get("user_display_names") or {}).items():
                user_display_names[int(k)] = str(v)
            for k, v in (data.get("user_usernames") or {}).items():
                user_usernames[int(k)] = str(v)
            for k, v in (data.get("user_coins") or {}).items():
                user_coins[int(k)] = int(v)
            for k, v in (data.get("last_daily_bonus_date") or {}).items():
                last_daily_bonus_date[int(k)] = str(v)
            for k, v in (data.get("user_sub_key") or {}).items():
                user_sub_key[int(k)] = v
            for k, v in (data.get("user_sub_active") or {}).items():
                user_sub_active[int(k)] = bool(v)
            for k, v in (data.get("user_sub_max_channels") or {}).items():
                user_sub_max_channels[int(k)] = int(v)
            for k, v in (data.get("user_owned_channels") or {}).items():
                if isinstance(v, list):
                    user_owned_channels[int(k)] = [str(c) for c in v]
            for k, v in (data.get("channel_titles") or {}).items():
                channel_titles[str(k)] = str(v)
            for k, v in (data.get("user_channel_running") or {}).items():
                user_channel_running[str(k)] = bool(v)
            for k, v in (data.get("channel_owner_map") or {}).items():
                channel_owner_map[str(k)] = int(v)
            for c in data.get("bot_added_channels", []):
                bot_added_channels.add(str(c))
            for k, v in (data.get("pending_referrer_of") or {}).items():
                pending_referrer_of[int(k)] = int(v)
            for u in data.get("rewarded_referrals", []):
                rewarded_referrals.add(int(u))
            for k, v in (data.get("user_refer_count") or {}).items():
                user_refer_count[int(k)] = int(v)

            saved_gifts = data.get("gift_codes")
            if isinstance(saved_gifts, dict):
                for code, info in saved_gifts.items():
                    if isinstance(info, dict):
                        gift_codes[str(code).upper()] = {
                            "bonus_coins": int(info.get("bonus_coins", 0)),
                            "max_claims": int(info.get("max_claims", 1)),
                            "claimed_by": {int(x) for x in info.get("claimed_by", [])},
                        }

            for g in data.get("managed_group_ids", []):
                gs = str(g).strip()
                if gs and gs not in managed_group_ids:
                    managed_group_ids.append(gs)
            for g, sess in (data.get("group_target_sessions") or {}).items():
                if isinstance(sess, dict):
                    group_target_sessions[str(g)] = sess

            admin_signal_broadcast_enabled = bool(data.get("admin_signal_broadcast_enabled", False))
            free_signal_mode_enabled = bool(data.get("free_signal_mode_enabled", False))
            if data.get("forced_market_mode"):
                forced_market_mode = str(data["forced_market_mode"]).upper()
            if isinstance(data.get("recent_outcome_logs"), list):
                recent_outcome_logs = list(data["recent_outcome_logs"][-20:])

            total_signals = int(data.get("total_signals", 0))
            total_wins = int(data.get("total_wins", 0))
            total_losses = int(data.get("total_losses", 0))
            current_win_streak = int(data.get("current_win_streak", 0))
            current_loss_streak = int(data.get("current_loss_streak", 0))
            highest_win_streak = int(data.get("highest_win_streak", 0))
            highest_loss_streak = int(data.get("highest_loss_streak", 0))
    except Exception as e:
        logging.warning(f"Load data error: {e}")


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


if GROUP_ID and str(GROUP_ID).strip().startswith("-100"):
    _gid0 = str(GROUP_ID).strip()
    managed_group_ids.append(_gid0)
    _ensure_group_session_locked(_gid0)

for aid in ADMIN_IDS:
    admin_signal_chats.add(str(aid).strip())

load_persistent_data()


def get_main_reply_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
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
    kb.row(types.KeyboardButton("📞 CONTACT SUPPORT"))
    return kb


def send_msg(chat_id, text, reply_markup=None, reply_to_message_id=None):
    try:
        bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            reply_to_message_id=reply_to_message_id,
        )
        return True
    except ApiTelegramException as api_err:
        err_s = str(api_err).lower()
        if any(k in err_s for k in ("blocked", "deactivated", "chat not found", "kicked")):
            return False
        logging.warning(f"send_msg error ({chat_id}): {api_err}")
        return False
    except Exception as e:
        logging.warning(f"send_msg exception ({chat_id}): {e}")
        return False


def send_restart_update_notification():
    global update_notice_sent_this_run
    with state_lock:
        if update_notice_sent_this_run:
            return
        update_notice_sent_this_run = True
        recipients = [u for u in all_known_users if u not in banned_users]

    if not recipients:
        return

    notice_text = (
        "<b>বট আপডেট করা হয়েছে</b>\n\n"
        "বট আপডেট করা হয়েছে, দয়া করে <b>/start</b> এ চাপ দিন।"
    )

    def _worker():
        time.sleep(2)
        for uid in recipients:
            try:
                send_msg(uid, notice_text, reply_markup=get_main_reply_keyboard())
                time.sleep(0.05)
            except Exception:
                pass

    threading.Thread(target=_worker, daemon=True).start()


def register_user_identity(user):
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
    if not user or not getattr(user, "id", None) or is_admin_user(user):
        return None
    uid = int(user.id)
    with state_lock:
        info = banned_users.get(uid)
        return dict(info) if info else None


def guard_not_banned(message_or_call, is_callback=False):
    user_obj = getattr(message_or_call, "from_user", None)
    ban_info = get_ban_info(user_obj)
    if not ban_info:
        return True
    reason = ban_info.get("reason") or "নিয়ম ভঙ্গ"
    ban_text = (
        "<b>অ্যাকাউন্ট ব্যান করা হয়েছে</b>\n\n"
        f"ইউজার: <b>{esc(format_user_display_name(user_obj))}</b>\n"
        f"কারণ: <b>{esc(reason)}</b>\n"
        f"সাপোর্ট: {esc(SUPPORT_USERNAME)}"
    )
    try:
        if is_callback:
            bot.answer_callback_query(message_or_call.id, f"অ্যাকাউন্ট ব্যান: {reason}", show_alert=True)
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


def build_refer_link(user_id):
    return f"https://t.me/{get_bot_username()}?start=ref_{int(user_id)}"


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
        send_msg(
            int(referrer_id),
            f"রেফার বোনাস যুক্ত হয়েছে!\n\nনতুন ইউজার: <b>{esc(get_user_name(ref_uid))}</b>\nবোনাস: <b>+{ref_bonus} Coins</b>\nবর্তমান ব্যালেন্স: <b>{new_bal} Coins</b>",
            reply_markup=get_main_reply_keyboard(),
        )
    return awarded


def redeem_gift_code_for_user(user_id, raw_code):
    uid = int(user_id)
    ensure_user_wallet(uid)
    cleaned = (raw_code or "").strip().upper()
    if not cleaned or len(cleaned) > 30 or " " in cleaned:
        return False, "সঠিক গিফট কোড লিখুন বন্ধু (যেমন: <b>NXDRK100</b>)।"
    with state_lock:
        g_item = gift_codes.get(cleaned)
        if not g_item:
            return False, f"<b>{esc(cleaned)}</b> নামে কোনো সক্রিয় গিফট কোড পাওয়া যায়নি।"
        claimed_set = g_item.get("claimed_by")
        if uid in claimed_set:
            return False, f"আপনি ইতিমধ্যে <b>{esc(cleaned)}</b> গিফট কোডটি ব্যবহার করেছেন।"
        if len(claimed_set) >= int(g_item.get("max_claims", 1)):
            return False, f"<b>{esc(cleaned)}</b> গিফট কোডটির ক্লেইম সীমা শেষ হয়ে গেছে।"
        bonus = int(g_item.get("bonus_coins", 0))
        claimed_set.add(uid)
        user_coins[uid] = user_coins.get(uid, 0) + bonus
        new_bal = user_coins[uid]
        save_persistent_data_locked()
    return True, f"গিফট কোড রিডিম হয়েছে!\n\nকোড: <b>{esc(cleaned)}</b>\nবোনাস: <b>+{bonus} Coins</b>\nবর্তমান ব্যালেন্স: <b>{new_bal} Coins</b>"


def _resolve_channel_owner_from_chat(cid_str, fallback_user=None):
    try:
        admins = bot.get_chat_administrators(cid_str)
        me_id = bot.get_me().id
        for adm in admins:
            u = getattr(adm, "user", None)
            if not u or getattr(u, "is_bot", False) or int(u.id) == int(me_id):
                continue
            if not is_admin_user(u):
                register_user_identity(u)
                return int(u.id)
    except Exception:
        pass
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
# MARKUPS (CLEAN)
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
            kb.add(types.InlineKeyboardButton(f"{p['badge']} {p['name']} ({price} Coins • {ch_lbl})", callback_data=f"sub_buy_{p_key}"))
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
        kb.add(types.InlineKeyboardButton("💎 Upgrade to Pro", callback_data="inline_sub_menu"))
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
        types.InlineKeyboardButton("🚫 Ban User", callback_data="sec_ban_user"),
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
            kb.add(types.InlineKeyboardButton(f"✏️ {p['name']} ({p['price_coins']} Coins)", callback_data=f"sec_edit_price_{p_key}"))
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def get_sub_limit_edit_markup():
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            c_cnt = int(p.get("max_channels", 3))
            c_lbl = "Unlimited" if c_cnt >= 999999 else str(c_cnt)
            kb.add(types.InlineKeyboardButton(f"✏️ {p['name']} (Limit: {c_lbl})", callback_data=f"sec_edit_limit_{p_key}"))
    kb.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return kb


def get_sub_toggle_markup():
    kb = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            st_icon = "🟢" if p.get("enabled", True) else "🔴"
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
        "• টাকার হিসাব জানতে শুধু সংখ্যা লিখুন (যেমন: <b>250</b>)\n"
        "• কয়েনের সাথে c লিখুন (যেমন: <b>150c</b>)",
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
        f"<b>কয়েন ট্রান্সফার</b>\n\nব্যালেন্স: <b>{coins} Coins</b>\n\nযাকে কয়েন পাঠাবেন তার <b>User ID</b> সংখ্যায় লিখুন।",
        reply_markup=get_main_reply_keyboard(),
    )


# ==========================================
# CHANNEL VERIFY (SKIP IF ALREADY JOINED)
# ==========================================
def set_detected_channel(cid):
    global detected_channel_id
    if not cid:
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
            if status in ("creator", "administrator", "member") or (
                status == "restricted" and getattr(member, "is_member", False)
            ):
                with state_lock:
                    verified_private_users.add(uid)
                    save_persistent_data_locked()
                return True
        except Exception:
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
    ch_url = FORCE_CHANNEL_URL or "https://t.me/+KiTyaxnZGzs5NTNl"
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
        register_user_identity(user_obj)
        chat_id = chat.id if chat else int(user_obj.id)
        if chat and chat.type in ("group", "supergroup", "channel"):
            return True
        if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=False):
            return True
        bot.answer_callback_query(message_or_call.id, "আগে চ্যানেলে জয়েন করে ভেরিফাই করুন!", show_alert=True)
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
# DASHBOARD & INFORMATION TEXTS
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
        f"চ্যানেল লিমিট: ফ্রি <b>{f_lim}</b> | Pro <b>3</b> | Unlimited <b>∞</b>\n"
        "চ্যানেলে বটকে Admin অ্যাড করলেই অটো-কানেক্ট হয়ে যাবে।\n\n"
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


def build_recent_logs_text():
    with state_lock:
        logs = list(recent_outcome_logs[-10:])
    if not logs:
        return "<b>সাম্প্রতিক আউটকাম লগ</b>\n\nএখনো কোনো রাউন্ডের রেজাল্ট লগ যুক্ত হয়নি বন্ধু।"
    lines = ["<b>সাম্প্রতিক আউটকাম লগ</b>\n"]
    for idx, item in enumerate(reversed(logs), start=1):
        lines.append(f"{idx}. Period <b>{esc(item.get('period'))}</b> • Pred: <b>{esc(item.get('pred'))}</b> → <b>{esc(item.get('outcome'))}</b> ({esc(item.get('time'))})")
    return "\n".join(lines)


def build_quick_guide_text():
    return (
        "<b>বট ব্যবহারের সহজ গাইড</b>\n\n"
        "১. চ্যানেলের Admin লিস্টে বটকে অ্যাড করুন, অটো-কানেক্ট হয়ে যাবে।\n"
        "২. <b>🚀 START PREDICTION</b> বা <b>🔴 STOP PREDICTION</b> চাপুন।\n"
        "৩. <b>🎁 DAILY BONUS</b>, <b>🎁 GIFT CODE</b> বা <b>💳 BUY COINS</b> দিয়ে কয়েন নিন।\n"
        "৪. <b>💸 SEND COINS</b> চেপে অন্য ইউজারের ID-তে কয়েন পাঠান।"
    )


def build_premium_plans_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
    cur_lbl = f"{plan_title} ({len(owned)}/{'∞' if max_ch >= 999999 else max_ch} চ্যানেল)"
    with state_lock:
        lines = [
            "<b>প্রিমিয়াম সাবস্ক্রিপশন প্ল্যানসমূহ</b>\n",
            f"ইউজার: <b>{esc(name)}</b>",
            f"কয়েন ব্যালেন্স: <b>{coins} Coins</b>",
            f"বর্তমান প্ল্যান: <b>{esc(cur_lbl)}</b>",
            f"বিনা প্ল্যানে চ্যানেল লিমিট: <b>{FREE_CHANNEL_LIMIT}</b> চ্যানেল\n",
        ]
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            st_lbl = "" if p.get("enabled", True) else " (বন্ধ)"
            c_cnt = int(p.get("max_channels", 3))
            c_lim = "আনলিমিটেড চ্যানেল" if c_cnt >= 999999 else f"{c_cnt} চ্যানেল"
            lines.append(f"{p['badge']} <b>{esc(p['name'])}</b> — <b>{p['price_coins']} Coins</b> ({esc(c_lim)}){st_lbl}\n   {esc(p['desc'])}\n")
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
        f"রেফার লিংক:\n{esc(link)}"
    )


def build_my_channels_text(user_id):
    _, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)
    with state_lock:
        grp_list = list(managed_group_ids)
        run_map = dict(user_channel_running)
        added_set = set(bot_added_channels)
    lines = [
        "<b>আমার কানেক্টেড চ্যানেলসমূহ</b>\n",
        f"প্ল্যান: <b>{esc(plan_title)}</b>",
        f"চ্যানেল লিমিট: <b>{len(owned)}/{ch_cap}</b>\n",
    ]
    if owned:
        for idx, cid in enumerate(owned, start=1):
            r_st = "RUNNING" if run_map.get(cid) else "STOPPED"
            a_st = "Admin Active" if cid in added_set else "Connected"
            lines.append(f"{idx}. <b>{esc(get_channel_display(cid))}</b> — <b>{r_st}</b> ({a_st})")
    else:
        lines.append("এখনো কোনো চ্যানেল যুক্ত হয়নি বন্ধু। আপনার চ্যানেলে বটকে Admin অ্যাড করুন।")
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
        return f"ওয়ালাইকুম আসসালাম / হ্যালো <b>{esc(name)}</b>!\n\nআমি একদম ভালো আছি বন্ধু। প্রেডিকশন চালু করতে <b>🚀 START PREDICTION</b> চাপুন অথবা {esc(su)} এ যোগাযোগ করুন।"
    if any(w in low for w in ("coin", "কয়েন", "টাকা", "bkash", "বিকাশ", "nagad", "নগদ", "price", "দাম")):
        return f"<b>{esc(name)}</b>, রেট: <b>{cu} Coins = {bu:g} Taka</b>\nবিকাশ: <b>{esc(bk)}</b> | নগদ: <b>{esc(ng)}</b>\nকয়েন নিতে <b>💳 BUY COINS</b> চাপুন।"
    if any(w in low for w in ("channel", "চ্যানেল", "admin", "অ্যাডমিন", "start", "প্রেডিকশন")):
        return f"<b>{esc(name)}</b>, চ্যানেলে বটকে Admin অ্যাড করে <b>🚀 START PREDICTION</b> চাপুন (ফ্রি লিমিট: <b>{f_lim}</b> চ্যানেল)।"
    return f"সুন্দর কথা বলেছেন <b>{esc(name)}</b>!\n\nমেনু বাটন ব্যবহার করুন অথবা {esc(su)} (<b>{esc(sp)}</b>) এ যোগাযোগ করুন।"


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
    send_msg(
        chat_id,
        "<b>কয়েন কেনার নির্দেশনা</b>\n\n"
        f"ইউজার: <b>{esc(name)}</b>\n"
        f"রেট: <b>{cu} Coins = {bu:g} Taka</b>\n"
        f"বিকাশ: <b>{esc(bk)}</b> | নগদ: <b>{esc(ng)}</b>\n\n"
        "কত <b>Coins</b> কিনতে চান সংখ্যায় লিখুন (যেমন: <b>100</b>)।",
        reply_markup=get_main_reply_keyboard(),
    )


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
# PATTERN ENGINE & API
# ==========================================
def fetch_history():
    global last_history_cache
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    try:
        response = requests.get(API_URL, headers=headers, timeout=8)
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
    except Exception:
        pass
    with state_lock:
        return list(last_history_cache)


def determine_big_small(number):
    return "BIG" if number >= 5 else "SMALL"


def _opposite(side):
    return "SMALL" if side == "BIG" else "BIG"


def _pred_zigzag_market(outcomes, idx):
    return _opposite(outcomes[idx - 1]) if idx >= 2 and outcomes[idx - 1] != outcomes[idx - 2] else None


def _pred_trend_market(outcomes, idx):
    return outcomes[idx - 1] if idx >= 2 and outcomes[idx - 1] == outcomes[idx - 2] else None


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
    b2b = b2s = s2b = s2s = 0
    for i in range(1, idx):
        prev, curr = outcomes[i - 1], outcomes[i]
        if prev == "BIG":
            if curr == "BIG":
                b2b += 1
            else:
                b2s += 1
        else:
            if curr == "BIG":
                s2b += 1
            else:
                s2s += 1
    if last_side == "BIG":
        return ("BIG" if b2b >= b2s else "SMALL") if (b2b + b2s) > 0 else None
    return ("BIG" if s2b >= s2s else "SMALL") if (s2b + s2s) > 0 else None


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
    market_tag = "Choppy ZigZag" if alt_ratio >= 0.65 else ("Strong Trend" if alt_ratio <= 0.35 else "Smooth Flow")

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
        hits = total = 0
        for j in range(lookback_start, n):
            p = detector_fn(outcomes, j)
            if p is not None:
                total += 1
                if p == outcomes[j]:
                    hits += 1
        acc = (hits / total) if total > 0 else 0.55
        weight = 0.14 if (mode_name == "ZIGZAG" and alt_ratio >= 0.65) or (mode_name == "TREND" and alt_ratio <= 0.35) else (0.10 if mode_name == "FLOW" and 0.35 < alt_ratio < 0.65 else 0.0)
        cand = detector_fn(outcomes, n)
        if cand is not None and (acc + weight) > best_score:
            best_score = acc + weight
            best_acc = acc
            best_mode = mode_name
            best_pred = cand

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


def build_live_preview_text():
    history = fetch_history()
    if not history:
        return "<b>লাইভ সিগন্যাল প্রিভিউ</b>\n\nAPI থেকে এখন হিস্ট্রি লোড হচ্ছে। কয়েক সেকেন্ড পর আবার চেষ্টা করুন।"
    last_issue, last_num = history[-1]
    next_issue = get_next_issue_str(last_issue)
    pred, conf_pct, m_tag = analyze_patterns(history)
    with state_lock:
        m_mode = active_market_mode
    return (
        "<b>লাইভ সিগন্যাল প্রিভিউ</b>\n\n"
        f"সর্বশেষ পিরিয়ড: <b>{esc(format_period_display(last_issue))}</b> (<b>{last_num} • {determine_big_small(last_num)}</b>)\n"
        f"পরবর্তী পিরিয়ড: <b>{esc(format_period_display(next_issue))}</b>\n"
        f"প্রেডিকশন: <b>{esc(pred)}</b> | অ্যাকুরেসি: <b>{conf_pct}%</b>\n"
        f"মার্কেট মোড: <b>{esc(m_mode)}</b> ({esc(m_tag)})"
    )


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


def build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag, grp_progress=None, free_today_num=None, free_target_str=None, plan_label=None):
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
    return (
        f"<b>WIN</b> | Period <b>{esc(period_display)}</b>\nWIN: <b>{w_cnt}</b> | Streak: <b>{c_win}</b>"
        if is_win else
        f"<b>LOSS</b> | Period <b>{esc(period_display)}</b>\nLOSS: <b>{l_cnt}</b> | Streak: <b>{c_loss}</b>"
    )


def _safe_send_message(cid, text, reply_markup=None):
    return send_msg(cid, text, reply_markup=reply_markup)


def send_signal_to_chat(chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag, grp_progress=None, free_today_num=None, free_target_str=None, plan_label=None):
    msg = build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag, grp_progress=grp_progress, free_today_num=free_today_num, free_target_str=free_target_str, plan_label=plan_label)
    return _safe_send_message(str(chat_id).strip(), msg)


def _get_active_groups_locked():
    return [gid for gid in managed_group_ids if _ensure_group_session_locked(gid).get("status", "RUNNING") == "RUNNING"]


def _get_running_subscriber_channels_locked():
    res = []
    for cid, is_run in user_channel_running.items():
        if not is_run:
            continue
        owner_id = channel_owner_map.get(cid)
        if not owner_id or owner_id in banned_users or cid not in user_owned_channels.get(owner_id, []):
            continue
        active = bool(user_sub_active.get(owner_id, False))
        s_key = user_sub_key.get(owner_id)
        p_title = SUBSCRIPTION_PLANS[s_key]["name"] if (active and s_key in SUBSCRIPTION_PLANS) else "Free"
        res.append((cid, p_title))
    return res


def _is_free_target_reached_locked():
    return free_signal_target_wins is not None and int(free_signal_wins_today) >= int(free_signal_target_wins)


def send_instant_signal_to_subscriber_channel(cid, plan_title="Pro"):
    history = fetch_history()
    if not history:
        return False
    next_issue = get_next_issue_str(history[-1][0])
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
        free_users = [uid for uid in all_known_users if uid not in banned_users and not is_admin_id(uid)] if free_on else []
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
            prog = f"{s.get('wins', 0)}/{t_win} WIN" if t_win else None
            grp_payload.append((gid, s["signals_sent"], prog))

    for gid, g_sig_num, prog in grp_payload:
        send_signal_to_chat(gid, target_issue_str, prediction, g_sig_num, conf_pct, m_tag, grp_progress=prog)
    for ch_id, p_title in sub_channels:
        send_signal_to_chat(ch_id, target_issue_str, prediction, sig_num, conf_pct, m_tag, plan_label=p_title)
    if free_on and cur_free_today is not None:
        for uid in free_users:
            send_signal_to_chat(uid, target_issue_str, prediction, sig_num, conf_pct, m_tag, free_today_num=cur_free_today, free_target_str=free_target_str)


def broadcast_results_for_active_recipients(issue_str, is_win):
    global free_signal_wins_today, free_signal_losses_today, free_signal_active_counted
    with state_lock:
        _sync_daily_free_counter_locked()
        engine_on = bool(admin_signal_broadcast_enabled)
        active_grps = _get_active_groups_locked() if engine_on else []
        sub_channels = _get_running_subscriber_channels_locked()
        free_on = engine_on and bool(free_signal_mode_enabled)
        free_users = [uid for uid in all_known_users if uid not in banned_users and not is_admin_id(uid)] if free_on else []
        if free_signal_active_counted:
            free_signal_active_counted = False
            if is_win:
                free_signal_wins_today += 1
            else:
                free_signal_losses_today += 1
        for gid in active_grps:
            s = _ensure_group_session_locked(gid)
            if s.get("active_signal_counted", False):
                s["active_signal_counted"] = False
                if is_win:
                    s["wins"] = s.get("wins", 0) + 1
                    s["current_loss_step"] = 0
                else:
                    s["losses"] = s.get("losses", 0) + 1
                    s["current_loss_step"] = s.get("current_loss_step", 0) + 1
    short_msg = build_short_result_text(issue_str, is_win)
    for gid in active_grps:
        _safe_send_message(gid, short_msg)
    for ch_id, _ in sub_channels:
        _safe_send_message(ch_id, short_msg)
    if free_on:
        for uid in free_users:
            _safe_send_message(uid, short_msg)


# ==========================================
# HANDLERS
# ==========================================
def _parse_referrer_from_start_text(text):
    if not text:
        return None
    parts = text.strip().split(maxsplit=1)
    if len(parts) == 2 and parts[1].strip().startswith("ref_"):
        raw_id = parts[1].strip()[4:].strip()
        if raw_id.isdigit():
            return int(raw_id)
    return None


@bot.message_handler(commands=["start"])
def handle_start_command(message):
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


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_text_and_menu(message):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled, BKASH_NUMBER, NAGAD_NUMBER
    global SUPPORT_USERNAME, SUPPORT_PHONE, COINS_PER_UNIT, BDT_PER_UNIT, FREE_CHANNEL_LIMIT
    global DAILY_BONUS_COINS, REFERRAL_REWARD_COINS, coin_req_counter

    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return

    txt = (message.text or "").strip()
    user_obj = message.from_user
    uid = int(user_obj.id) if user_obj else int(message.chat.id)
    register_user_identity(user_obj)

    if is_admin_user(user_obj) and txt.split()[0].lower() == SECRET_ADMIN_COMMAND.lower():
        with state_lock:
            admin_input_sessions.pop(uid, None)
            admin_signal_chats.add(str(uid))
        send_msg(message.chat.id, "<b>ADMIN PANEL ACTIVE</b>\n\nইঞ্জিন কন্ট্রোল ও সেটিংস আপডেট করুন।", reply_markup=get_secret_admin_markup(), reply_to_message_id=message.message_id)
        return

    with state_lock:
        tr_sess = transfer_coin_sessions.get(uid)
        awaiting_gift = uid in waiting_gift_code_users
        awaiting_calc = uid in waiting_calc_users
        buy_sess = coin_buy_sessions.get(uid)
        buy_step = buy_sess.get("step") if buy_sess else None

    if tr_sess:
        step = tr_sess.get("step")
        if step == "WAITING_UID":
            if not txt.isdigit():
                send_msg(message.chat.id, "সঠিক Receiver User ID লিখুন।", reply_to_message_id=message.message_id)
                return
            rec_uid = int(txt)
            if rec_uid == uid:
                send_msg(message.chat.id, "নিজের ID-তে কয়েন পাঠানো যাবে না।", reply_to_message_id=message.message_id)
                return
            ensure_user_wallet(rec_uid)
            with state_lock:
                transfer_coin_sessions[uid] = {"step": "WAITING_AMT", "rec_uid": rec_uid}
            send_msg(message.chat.id, f"প্রাপক: <b>{esc(get_user_name(rec_uid))}</b> (<b>{rec_uid}</b>)\n\nকত Coins পাঠাতে চান লিখুন।", reply_to_message_id=message.message_id)
            return
        if step == "WAITING_AMT":
            cleaned = txt.replace(",", "").strip()
            if not cleaned.isdigit() or int(cleaned) <= 0:
                send_msg(message.chat.id, "সঠিক কয়েন সংখ্যা লিখুন।", reply_to_message_id=message.message_id)
                return
            amt = int(cleaned)
            rec_uid = int(tr_sess["rec_uid"])
            with state_lock:
                transfer_coin_sessions.pop(uid, None)
                bal = user_coins.get(uid, 0)
                if bal < amt:
                    send_msg(message.chat.id, f"ব্যালেন্স কম আছে ({bal} Coins)।", reply_to_message_id=message.message_id)
                    return
                user_coins[uid] = bal - amt
                user_coins[rec_uid] = user_coins.get(rec_uid, 0) + amt
                s_new, r_new = user_coins[uid], user_coins[rec_uid]
                save_persistent_data_locked()
            send_msg(message.chat.id, f"কয়েন পাঠানো হয়েছে: <b>{amt} Coins</b> → <b>{rec_uid}</b>\nনতুন ব্যালেন্স: <b>{s_new} Coins</b>", reply_to_message_id=message.message_id)
            send_msg(rec_uid, f"আপনি <b>+{amt} Coins</b> পেয়েছেন (প্রেরক: <b>{uid}</b>)\nনতুন ব্যালেন্স: <b>{r_new} Coins</b>")
            return

    if awaiting_gift:
        with state_lock:
            waiting_gift_code_users.discard(uid)
        _, res_msg = redeem_gift_code_for_user(uid, txt)
        send_msg(message.chat.id, res_msg, reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        return

    if awaiting_calc:
        with state_lock:
            waiting_calc_users.discard(uid)
            cu, bu = COINS_PER_UNIT, BDT_PER_UNIT
        low_t = txt.lower().replace(",", "").strip()
        is_c = low_t.endswith("c") or low_t.endswith("coin") or low_t.endswith("coins")
        num_part = "".join(ch for ch in low_t if ch.isdigit() or ch == ".")
        try:
            v = float(num_part)
            if v <= 0:
                raise ValueError()
            if is_c:
                send_msg(message.chat.id, f"<b>ক্যালকুলেটর</b>\n\n<b>{v:g} Coins</b> = <b>{calculate_bdt_for_coins(v):.2f} Taka</b> ({cu}c={bu:g}Tk)", reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
            else:
                send_msg(message.chat.id, f"<b>ক্যালকুলেটর</b>\n\n<b>{v:g} Taka</b> = <b>{calculate_coins_for_bdt(v):.0f} Coins</b> ({cu}c={bu:g}Tk)", reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        except Exception:
            send_msg(message.chat.id, "সঠিক সংখ্যা লিখুন (যেমন: 250 বা 150c)।", reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        return

    menu_actions = {
        "🚀 START PREDICTION", "🔴 STOP PREDICTION", "📺 MY CHANNELS", "📊 SESSION REPORT",
        "👑 MY PLAN", "💎 PREMIUM PLANS", "💳 BUY COINS", "💸 SEND COINS", "🧮 COIN CALCULATOR",
        "🎛️ PATTERN MODE", "🎁 DAILY BONUS", "🎁 GIFT CODE", "👥 REFER & EARN", "👤 MY PROFILE",
        "⚡ LIVE PREVIEW", "📜 RECENT LOGS", "🩺 BOT STATUS", "💡 QUICK GUIDE", "📞 CONTACT SUPPORT",
    }

    if txt in menu_actions:
        if not check_access_allowed(message, is_callback=False):
            return
        if txt == "🚀 START PREDICTION":
            _, _, _, plan_title, max_ch, owned, _ = get_user_subscription_info(uid)
            if not owned:
                send_msg(message.chat.id, "চ্যানেলে বটকে Admin অ্যাড করে আবার <b>🚀 START PREDICTION</b> চাপুন।", reply_markup=get_active_subscriber_channel_markup(uid), reply_to_message_id=message.message_id)
                return
            allowed_owned = owned if max_ch >= 999999 else owned[:max_ch]
            with state_lock:
                for cid in allowed_owned:
                    user_channel_running[cid] = True
                save_persistent_data_locked()
            for cid in allowed_owned:
                send_instant_signal_to_subscriber_channel(cid, plan_title=plan_title)
            send_msg(message.chat.id, f"<b>Prediction Started!</b> ({esc(plan_title)})", reply_markup=get_active_subscriber_channel_markup(uid), reply_to_message_id=message.message_id)
        elif txt == "🔴 STOP PREDICTION":
            _, _, _, _, _, owned, _ = get_user_subscription_info(uid)
            with state_lock:
                for cid in owned:
                    user_channel_running[cid] = False
                save_persistent_data_locked()
            send_msg(message.chat.id, "<b>Prediction Stopped!</b>", reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "📺 MY CHANNELS":
            send_msg(message.chat.id, build_my_channels_text(uid), reply_markup=get_active_subscriber_channel_markup(uid), reply_to_message_id=message.message_id)
        elif txt == "📊 SESSION REPORT":
            send_msg(message.chat.id, format_stats_block(), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "👑 MY PLAN":
            send_msg(message.chat.id, build_my_plan_text(uid), reply_markup=get_active_subscriber_channel_markup(uid), reply_to_message_id=message.message_id)
        elif txt == "💎 PREMIUM PLANS":
            send_msg(message.chat.id, build_premium_plans_text(uid), reply_markup=get_subscription_plans_markup(), reply_to_message_id=message.message_id)
        elif txt == "💳 BUY COINS":
            start_buy_coins_flow(message.chat.id, uid)
        elif txt == "💸 SEND COINS":
            prompt_user_coin_transfer(message.chat.id, uid)
        elif txt == "🧮 COIN CALCULATOR":
            prompt_user_calculator(message.chat.id, uid)
        elif txt == "🎛️ PATTERN MODE":
            with state_lock:
                cur_m = forced_market_mode
            send_msg(message.chat.id, f"<b>প্যাটার্ন মোড</b>\n\nবর্তমান মোড: <b>{esc(cur_m)}</b>", reply_markup=get_pattern_mode_markup(), reply_to_message_id=message.message_id)
        elif txt == "🎁 GIFT CODE":
            prompt_user_gift_code(message.chat.id, uid)
        elif txt == "🎁 DAILY BONUS":
            _, b_msg = claim_daily_bonus(uid)
            send_msg(message.chat.id, b_msg, reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "👥 REFER & EARN":
            send_msg(message.chat.id, build_my_plan_text(uid), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "👤 MY PROFILE":
            send_msg(message.chat.id, build_my_profile_text(uid), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "⚡ LIVE PREVIEW":
            send_msg(message.chat.id, build_live_preview_text(), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "📜 RECENT LOGS":
            send_msg(message.chat.id, build_recent_logs_text(), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "🩺 BOT STATUS":
            send_msg(message.chat.id, build_bot_status_text(uid), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "💡 QUICK GUIDE":
            send_msg(message.chat.id, build_quick_guide_text(), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        elif txt == "📞 CONTACT SUPPORT":
            send_msg(message.chat.id, build_admin_support_message(uid), reply_markup=get_support_markup(), reply_to_message_id=message.message_id)
        return

    if buy_step == "WAITING_AMOUNT":
        cleaned = txt.replace(",", "").strip()
        if not cleaned.isdigit() or int(cleaned) <= 0:
            send_msg(message.chat.id, "কয়েনের পরিমাণ সংখ্যায় লিখুন।", reply_to_message_id=message.message_id)
            return
        c_amt = int(cleaned)
        b_amt = calculate_bdt_for_coins(c_amt)
        with state_lock:
            coin_buy_sessions[uid]["coins"] = c_amt
            coin_buy_sessions[uid]["bdt"] = b_amt
            coin_buy_sessions[uid]["step"] = "WAITING_NUMBER"
            bk, ng = BKASH_NUMBER, NAGAD_NUMBER
        send_msg(message.chat.id, f"<b>অর্ডার সামারি</b>\n\nCoins: <b>{c_amt}</b> | Taka: <b>{b_amt:.2f}</b>\nBkash: <b>{esc(bk)}</b> | Nagad: <b>{esc(ng)}</b>\n\nযে নাম্বার থেকে পাঠিয়েছেন তা লিখুন।", reply_to_message_id=message.message_id)
        return

    if buy_step == "WAITING_NUMBER":
        sender_num = txt.strip()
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
                "sender_number": sender_num,
            }
            pending_coin_requests[req_id] = req_data
            admins = set(ADMIN_IDS) | {int(ADMIN_ID)}
        send_msg(message.chat.id, f"রিকোয়েস্ট পাঠানো হয়েছে: <b>{esc(req_id)}</b>", reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)
        for aid in admins:
            send_msg(int(aid), f"<b>NEW COIN REQUEST</b>\n\nReq: <b>{esc(req_id)}</b>\nUser: <b>{esc(u_disp)}</b> ({uid})\nCoins: <b>{req_data['coins']}</b> | Number: <b>{esc(sender_num)}</b>", reply_markup=get_admin_request_markup(req_id))
        return

    if check_access_allowed(message, is_callback=False):
        send_msg(message.chat.id, build_smart_friendly_reply(uid, txt), reply_markup=get_main_reply_keyboard(), reply_to_message_id=message.message_id)


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global forced_market_mode, admin_signal_broadcast_enabled, free_signal_mode_enabled
    user_obj = call.from_user
    if not guard_not_banned(call, is_callback=True):
        return
    user_id = int(user_obj.id)
    register_user_identity(user_obj)
    chat_id = call.message.chat.id if call.message else user_id

    try:
        if call.data == "verify_channel":
            if verify_and_mark_channel_member(user_obj, allow_existing_member_fallback=True):
                got_bonus = credit_referral_if_eligible(user_id)
                bot.answer_callback_query(call.id, "ভেরিফাই সফল!")
                with state_lock:
                    ref_b = int(REFERRAL_REWARD_COINS)
                bonus_note = f" (<b>+{ref_b}</b> রেফার বোনাস যুক্ত হয়েছে)" if got_bonus else ""
                send_single_short_welcome(chat_id, user_id, bonus_note=bonus_note)
            else:
                bot.answer_callback_query(call.id, "আগে চ্যানেলে জয়েন করুন!", show_alert=True)
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data.startswith("set_pat_"):
            m_choice = call.data.replace("set_pat_", "", 1).upper()
            if m_choice in ("AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"):
                with state_lock:
                    forced_market_mode = m_choice
                    save_persistent_data_locked()
                bot.answer_callback_query(call.id, f"Mode: {m_choice}")
                send_msg(chat_id, f"প্যাটার্ন মোড সেট হয়েছে: <b>{esc(m_choice)}</b>", reply_markup=get_pattern_mode_markup())
        elif call.data == "inline_sub_menu":
            bot.answer_callback_query(call.id, "Plans")
            send_msg(chat_id, build_premium_plans_text(user_id), reply_markup=get_subscription_plans_markup())
        elif call.data == "inline_buy_coins":
            bot.answer_callback_query(call.id, "Buy Coins")
            start_buy_coins_flow(chat_id, user_id)
        elif call.data == "inline_daily_bonus":
            ok, b_msg = claim_daily_bonus(user_id)
            bot.answer_callback_query(call.id, "Bonus!" if ok else "Already claimed", show_alert=not ok)
            send_msg(chat_id, b_msg, reply_markup=get_main_reply_keyboard())
        elif call.data == "inline_gift":
            bot.answer_callback_query(call.id, "Gift Code")
            prompt_user_gift_code(chat_id, user_id)
        elif call.data == "inline_live_preview":
            bot.answer_callback_query(call.id, "Preview")
            send_msg(chat_id, build_live_preview_text(), reply_markup=get_main_reply_keyboard())
        elif call.data == "inline_support":
            bot.answer_callback_query(call.id, "Support")
            send_msg(chat_id, build_admin_support_message(user_id), reply_markup=get_support_markup())
        elif call.data.startswith("sub_buy_"):
            p_key = call.data.replace("sub_buy_", "", 1)
            with state_lock:
                plan = SUBSCRIPTION_PLANS.get(p_key)
                if not plan:
                    return
                cost = int(plan["price_coins"])
                bal = user_coins.get(user_id, 0)
                if bal < cost:
                    bot.answer_callback_query(call.id, f"কয়েন কম আছে ({bal}/{cost})", show_alert=True)
                    return
                user_coins[user_id] = bal - cost
                user_sub_key[user_id] = p_key
                user_sub_active[user_id] = True
                user_sub_max_channels[user_id] = int(plan["max_channels"])
                save_persistent_data_locked()
            bot.answer_callback_query(call.id, f"{plan['name']} Activated!")
            send_msg(chat_id, f"<b>{esc(plan['name'])} Activated!</b>", reply_markup=get_active_subscriber_channel_markup(user_id))
        elif call.data == "sec_sig_on" and is_admin_user(user_obj):
            with state_lock:
                admin_signal_broadcast_enabled = True
                save_persistent_data_locked()
            bot.answer_callback_query(call.id, "Engine ON")
        elif call.data == "sec_sig_off" and is_admin_user(user_obj):
            with state_lock:
                admin_signal_broadcast_enabled = False
                save_persistent_data_locked()
            bot.answer_callback_query(call.id, "Engine OFF")
        elif call.data == "sec_toggle_free" and is_admin_user(user_obj):
            with state_lock:
                free_signal_mode_enabled = not free_signal_mode_enabled
                save_persistent_data_locked()
            bot.answer_callback_query(call.id, "Free Mode Toggled")
    except Exception as e:
        logging.warning(f"Callback error: {e}")


# ==========================================
# BACKGROUND SIGNAL LOOP & MAIN POLLING
# ==========================================
def run_auto_system():
    global last_processed_issue, pending_prediction, target_issue, last_history_count
    while True:
        try:
            with state_lock:
                _sync_daily_free_counter_locked()
                engine_on = bool(admin_signal_broadcast_enabled)
                free_on = engine_on and bool(free_signal_mode_enabled) and (not _is_free_target_reached_locked())
                has_sub_channels = len(_get_running_subscriber_channels_locked()) > 0
                has_free_users = free_on and any(uid not in banned_users and not is_admin_id(uid) for uid in all_known_users)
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
                    c_num = issue_to_int(issue_number)
                    t_num = issue_to_int(cur_target)
                    if cur_pred is not None and (t_num is None or c_num is None or c_num >= t_num):
                        is_win = (cur_pred == determine_big_small(number))
                        record_outcome(is_win, issue_str=issue_number)
                        broadcast_results_for_active_recipients(issue_number, is_win)
                    pred, conf_pct, m_tag = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred
                    broadcast_paid_and_admin_signals(next_issue, pred, conf_pct, m_tag)
        except Exception as e:
            logging.warning(f"Loop error: {e}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    threading.Thread(target=start_web_server, daemon=True).start()
    threading.Thread(target=start_self_keepalive, daemon=True).start()
    threading.Thread(target=run_auto_system, daemon=True).start()
    send_restart_update_notification()
    logging.info("Bot polling started in main thread.")

    while True:
        try:
            reset_webhook_cleanly()
            bot.polling(non_stop=True, interval=1, timeout=20, skip_pending=False)
        except ApiTelegramException as e:
            logging.warning(f"Telegram polling error: {e}")
            time.sleep(3)
        except Exception as e:
            logging.warning(f"Polling exception: {e}")
            time.sleep(3)

