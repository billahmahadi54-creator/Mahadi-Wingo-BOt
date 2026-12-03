import os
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
BOT_TOKEN = "9070783363:AAFeb0--wqjNuknmZyZ1L-7Q6mybpsG-JkQ"
ADMIN_ID = 5451749892
ADMIN_IDS = {5451749892}
ADMIN_USERNAMES = {"nx_drk_onr"}
SUPPORT_USERNAME = "@ONR_DARK_AI"
GROUP_ID = "-1005451749892"

# Secret admin slash command without spaces (PIN 22110 attached cleanly)
SECRET_ADMIN_COMMAND = "/admnmahadi22110"

BKASH_NUMBER = "01750910080"
COINS_PER_UNIT = 100
BDT_PER_UNIT = 10.0  # 100 coins = 10 taka

# Editable Subscription Tiers (Admin can edit price_coins & max_channels & enabled)
SUBSCRIPTION_PLANS = {
    "pro": {
        "key": "pro",
        "name": "Pro",
        "badge": "⚡",
        "price_coins": 100,
        "max_channels": 1,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + All Pro Features + 1 Own Channel ('Add Your Own Channel' & Start Prediction)",
    },
    "pro_plan_two": {
        "key": "pro_plan_two",
        "name": "Pro Plan Two",
        "badge": "🔥",
        "price_coins": 180,
        "max_channels": 3,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + Up to 3 Own Channels + Fast Recovery Flow",
    },
    "pro_plan_three": {
        "key": "pro_plan_three",
        "name": "Pro Plan Three",
        "badge": "👑",
        "price_coins": 260,
        "max_channels": 6,
        "unlimited_signals": True,
        "enabled": True,
        "desc": "Unlimited Signals + Up to 6 Own Channels + Priority Multi-Channel Engine",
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

# Private channel invite link & ID
FORCE_CHANNEL_URL = "https://t.me/+KiTyaxnZGzs5NTNl"
FORCE_CHANNEL_ID = ""
ENABLE_PRIVATE_CHANNEL_LOCK = True

REFERRAL_REWARD_COINS = 50
DHAKA_TZ = timezone(timedelta(hours=6))

API_URL = "https://sky-predictor-1012593186417.asia-southeast1.run.app/api/wingo-history-30s-100"
CHECK_INTERVAL = 3

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

if not BOT_TOKEN or BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
    raise RuntimeError("Set BOT_TOKEN in this file using a NEW token from @BotFather.")

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=8)

BOT_USERNAME_CACHE = None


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
    """React to almost every incoming message/command cleanly."""
    if not chat_id or not message_id:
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
        types.BotCommand("buycoins", "Buy coins via Bkash (100 = 10 Taka)"),
        types.BotCommand("support", "Contact admin support"),
        types.BotCommand("stats", "Show session report & accuracy"),
    ])
    logging.info("Public bot slash commands registered.")
except Exception as cmd_err:
    logging.warning(f"Could not register slash commands: {cmd_err}")


# ==========================================
# WEB SERVER & 24/7 SELF-KEEPALIVE
# ==========================================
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


# ==========================================
# GLOBAL STATE, SUBSCRIPTIONS, CHANNELS & BAN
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

# Wallet & Subscription state
user_coins = {}              # {user_id_int: int}
user_sub_key = {}            # {user_id_int: str or None}
user_sub_active = {}         # {user_id_int: bool}
user_sub_max_channels = {}   # {user_id_int: int}
user_owned_channels = {}     # {user_id_int: list[str]}
user_channel_running = {}    # {channel_id_str: bool}
channel_owner_map = {}       # {channel_id_str: user_id_int}
bot_added_channels = set()   # {channel_id_str} where bot is currently added

pending_referrer_of = {}
rewarded_referrals = set()
user_refer_count = {}

gift_codes = {
    "NXDRK100": {"bonus_coins": 100, "max_claims": 50, "claimed_by": set()},
}
waiting_gift_code_users = set()

coin_buy_sessions = {}
pending_coin_requests = {}
coin_req_counter = 0

admin_input_sessions = {}

admin_signal_broadcast_enabled = False
free_signal_mode_enabled = False

managed_group_ids = []
admin_signal_chats = set()
group_target_sessions = {}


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


def register_user_identity(user):
    if not user or not getattr(user, "id", None):
        return
    uid = int(user.id)
    disp = format_user_display_name(user)
    uname = (getattr(user, "username", None) or "").strip().lstrip("@")
    with state_lock:
        all_known_users.add(uid)
        user_display_names[uid] = disp
        if uname:
            user_usernames[uid] = uname
        if is_admin_user(user):
            verified_private_users.add(uid)
            admin_signal_chats.add(str(uid))
            user_sub_active[uid] = True
            user_sub_key[uid] = "pro_plan_unlimited"
            user_sub_max_channels[uid] = 999999
        if uid not in user_coins:
            user_coins[uid] = 0
        if uid not in user_sub_active:
            user_sub_active[uid] = False
        if uid not in user_refer_count:
            user_refer_count[uid] = 0
        if uid not in user_owned_channels:
            user_owned_channels[uid] = []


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


def get_user_name(user_id):
    uid = int(user_id)
    with state_lock:
        return user_display_names.get(uid, f"User {uid}")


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

    reason = ban_info.get("reason") or "Rule violation"
    ban_text = (
        "🟥🟦 *ACCOUNT BANNED* 🟦🟥\n"
        f"• *User:* `{format_user_display_name(user_obj)}`\n"
        f"• *কারণ (Reason):* `{reason}`\n"
        f"• *Support:* {SUPPORT_USERNAME}"
    )
    try:
        if is_callback:
            bot.answer_callback_query(message_or_call.id, f"🚫 Banned! Reason: {reason}", show_alert=True)
            if message_or_call.message:
                bot.send_message(message_or_call.message.chat.id, ban_text, parse_mode="Markdown")
        else:
            bot.reply_to(message_or_call, ban_text, parse_mode="Markdown")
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
        refs = user_refer_count.get(uid, 0)
    return coins, active, s_key, plan_title, max_ch, owned, refs


def calculate_bdt_for_coins(coins_amount):
    return (float(coins_amount) / float(COINS_PER_UNIT)) * BDT_PER_UNIT


def build_refer_link(user_id):
    uname = get_bot_username()
    return f"https://t.me/{uname}?start=ref_{int(user_id)}"


def credit_referral_if_eligible(referred_user_id):
    ref_uid = int(referred_user_id)
    referrer_id = None
    awarded = False

    with state_lock:
        if ref_uid in rewarded_referrals:
            return False
        referrer_id = pending_referrer_of.get(ref_uid)
        if referrer_id and int(referrer_id) != ref_uid and int(referrer_id) not in banned_users:
            rid = int(referrer_id)
            rewarded_referrals.add(ref_uid)
            user_coins[rid] = user_coins.get(rid, 0) + REFERRAL_REWARD_COINS
            user_refer_count[rid] = user_refer_count.get(rid, 0) + 1
            new_bal = user_coins[rid]
            awarded = True

    if awarded and referrer_id:
        ref_name = get_user_name(ref_uid)
        try:
            bot.send_message(
                int(referrer_id),
                f"🎉 *রেফার বোনাস!* `{ref_name}` যুক্ত হয়েছেন → `+{REFERRAL_REWARD_COINS} Coins` (Balance: `{new_bal}`)",
                parse_mode="Markdown",
                reply_markup=get_user_reply_keyboard()
            )
        except Exception:
            pass
    return awarded


def redeem_gift_code_for_user(user_id, raw_code):
    uid = int(user_id)
    ensure_user_wallet(uid)
    cleaned = (raw_code or "").strip().upper()
    if not cleaned or len(cleaned) > 30 or " " in cleaned:
        return (
            False,
            "😅 *এটা ঠিক গিফট কোড নয়!* স্পেস ছাড়া সঠিক **Gift Code** লিখুন (যেমন: `NXDRK100`)।"
        )

    with state_lock:
        g_item = gift_codes.get(cleaned)
        if not g_item:
            return False, f"🙈 *`{cleaned}` নামে কোনো সক্রিয় গিফট কোড পাওয়া যায়নি।*"
        claimed_set = g_item.get("claimed_by")
        if uid in claimed_set:
            return False, f"😄 *আপনি ইতিমধ্যে `{cleaned}` গিফট কোডটি ব্যবহার করেছেন!*"
        max_c = int(g_item.get("max_claims", 1))
        if len(claimed_set) >= max_c:
            return False, f"⏳ *`{cleaned}` গিফট কোডটির সীমা শেষ হয়ে গেছে।*"

        bonus = int(g_item.get("bonus_coins", 0))
        claimed_set.add(uid)
        user_coins[uid] = user_coins.get(uid, 0) + bonus
        new_bal = user_coins[uid]

    return (
        True,
        f"🎉 *গিফট কোড রিডিম হয়েছে!* `{cleaned}` → `+{bonus} Coins` | Balance: `{new_bal} Coins` ✨"
    )


# ==========================================
# SCREENSHOT-STYLED KEYBOARD & SUBSCRIPTION UI
# ==========================================

def get_user_reply_keyboard():
    """Screenshot-inspired action layout with custom brand labels."""
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("🚀 START PREDICTION"),
        types.KeyboardButton("🔴 STOP PREDICTION"),
    )
    kb.add(
        types.KeyboardButton("📺 MY CHANNELS"),
        types.KeyboardButton("📊 SESSION REPORT"),
    )
    kb.add(
        types.KeyboardButton("👑 MY PLAN"),
        types.KeyboardButton("💎 PREMIUM PLANS"),
    )
    kb.add(
        types.KeyboardButton("🎁 GIFT CODE"),
        types.KeyboardButton("📞 CONTACT SUPPORT"),
    )
    return kb


def get_subscription_plans_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            if not p.get("enabled", True):
                continue
            price = int(p.get("price_coins", 0))
            ch_lbl = "Unlimited Channels" if int(p.get("max_channels", 1)) >= 999999 else f"{p.get('max_channels', 1)} Channel(s)"
            markup.add(
                types.InlineKeyboardButton(
                    f"{p['badge']} Buy {p['name']} ({price} Coins • {ch_lbl})",
                    callback_data=f"sub_buy_{p_key}"
                )
            )
    markup.add(types.InlineKeyboardButton("💳 Buy Coins (100 Coins = 10 Taka)", callback_data="inline_buy_coins"))
    return markup


def get_active_subscriber_channel_markup(user_id):
    """After subscribing: shows Add Your Own Channel + Start/Stop Prediction for user's channel."""
    _, active, _, _, max_ch, owned, _ = get_user_subscription_info(user_id)
    markup = types.InlineKeyboardMarkup(row_width=1)
    if active:
        ch_cap_txt = "Unlimited" if max_ch >= 999999 else f"{len(owned)}/{max_ch}"
        markup.add(
            types.InlineKeyboardButton(f"➕ Add Your Own Channel ({ch_cap_txt})", callback_data="user_add_own_channel")
        )
        with state_lock:
            for gid in owned:
                is_run = bool(user_channel_running.get(gid, False))
                btn_txt = f"🔴 Stop Channel Prediction ({gid})" if is_run else f"🚀 Start Prediction ({gid})"
                cb_act = f"user_stop_ch_{gid}" if is_run else f"user_start_ch_{gid}"
                markup.add(types.InlineKeyboardButton(btn_txt, callback_data=cb_act))
    else:
        markup.add(types.InlineKeyboardButton("💎 Subscribe to Unlock Own Channel", callback_data="inline_sub_menu"))
    return markup


def get_welcome_inline_markup(user_id=None):
    markup = types.InlineKeyboardMarkup(row_width=2)
    _, active, _, _, _, _, _ = get_user_subscription_info(user_id) if user_id else (0, False, None, "None", 0, [], 0)
    if active:
        markup.add(
            types.InlineKeyboardButton("➕ Add Your Own Channel", callback_data="user_add_own_channel"),
            types.InlineKeyboardButton("🚀 Start Prediction", callback_data="user_start_pred_menu"),
        )
    else:
        markup.add(
            types.InlineKeyboardButton("💎 Subscription Plans", callback_data="inline_sub_menu"),
            types.InlineKeyboardButton("💳 Buy Coins", callback_data="inline_buy_coins"),
        )
    markup.add(
        types.InlineKeyboardButton("🎁 Gift Code", callback_data="inline_gift"),
        types.InlineKeyboardButton("📞 Contact Admin", callback_data="inline_support"),
    )
    return markup


def get_support_markup():
    clean_user = SUPPORT_USERNAME.lstrip("@")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"📞 Contact {SUPPORT_USERNAME}", url=f"https://t.me/{clean_user}")
    )
    return markup


def get_admin_request_markup(req_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Approve (+Coins)", callback_data=f"adm_app_{req_id}"),
        types.InlineKeyboardButton("❌ Reject (Reason)", callback_data=f"adm_rej_{req_id}"),
    )
    return markup


def get_secret_admin_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🟢 Engine ON", callback_data="sec_sig_on"),
        types.InlineKeyboardButton("🔴 Engine OFF", callback_data="sec_sig_off"),
        types.InlineKeyboardButton("🆓 Toggle Free Signal", callback_data="sec_toggle_free"),
        types.InlineKeyboardButton("🎯 Set Free Target WIN", callback_data="sec_set_free_target"),
        types.InlineKeyboardButton("🎯 Set Group Target WIN", callback_data="sec_set_target"),
        types.InlineKeyboardButton("➕ Add Group (-100)", callback_data="sec_add_group"),
        types.InlineKeyboardButton("➖ Remove Group (-100)", callback_data="sec_rem_group"),
        types.InlineKeyboardButton("📊 Group Targets", callback_data="sec_grp_targets"),
        types.InlineKeyboardButton("💰 Edit Sub Prices", callback_data="sec_sub_prices_menu"),
        types.InlineKeyboardButton("🔒 Toggle Sub Plans", callback_data="sec_sub_toggle_menu"),
        types.InlineKeyboardButton("👥 Total Users", callback_data="sec_users_list"),
        types.InlineKeyboardButton("🔍 User Lookup", callback_data="sec_user_lookup"),
        types.InlineKeyboardButton("🚫 Ban User (Reason)", callback_data="sec_ban_user"),
        types.InlineKeyboardButton("✅ Unban User", callback_data="sec_unban_user"),
        types.InlineKeyboardButton("🎁 Create Gift Code", callback_data="sec_gift_create"),
        types.InlineKeyboardButton("📋 Gift Codes", callback_data="sec_gift_list"),
        types.InlineKeyboardButton("🗑️ Delete Gift Code", callback_data="sec_gift_del"),
        types.InlineKeyboardButton("🪙 Adjust User Coins", callback_data="sec_adj_coins"),
        types.InlineKeyboardButton("📥 Pending Requests", callback_data="sec_pending_reqs"),
        types.InlineKeyboardButton("📢 Broadcast Notice", callback_data="sec_broadcast"),
        types.InlineKeyboardButton("♻️ Reset Stats", callback_data="sec_reset_stats"),
    )
    return markup


def get_sub_price_edit_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            markup.add(
                types.InlineKeyboardButton(
                    f"✏️ {p['name']} ({p['price_coins']}c)",
                    callback_data=f"sec_edit_price_{p_key}"
                )
            )
    markup.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return markup


def get_sub_toggle_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    with state_lock:
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            st_icon = "🟢" if p.get("enabled", True) else "🔴"
            markup.add(
                types.InlineKeyboardButton(
                    f"{st_icon} {p['name']}",
                    callback_data=f"sec_toggle_plan_{p_key}"
                )
            )
    markup.add(types.InlineKeyboardButton("⬅️ Back to Admin Panel", callback_data="sec_back_panel"))
    return markup


def build_admin_support_message(user_id=None):
    name_line = f"👋 হ্যালো *{get_user_name(user_id)}*,\n" if user_id else "👋 হ্যালো বন্ধু,\n"
    return (
        "🟥🟦 *CONTACT SUPPORT* 🟦🟥\n"
        f"{name_line}"
        f"• *Admin Support:* {SUPPORT_USERNAME}\n"
        f"• *Bkash:* `{BKASH_NUMBER}` (`100 Coins = 10 Taka`)"
    )


def prompt_user_gift_code(chat_id, user_id):
    uid = int(user_id)
    with state_lock:
        waiting_gift_code_users.add(uid)
    bot.send_message(
        chat_id,
        f"🟥🟦 *GIFT CODE* 🟦🟥\n👋 *{get_user_name(uid)}*, আপনার গিফট কোডটি লিখে পাঠান (যেমন: `NXDRK100`)।",
        parse_mode="Markdown",
        reply_markup=get_user_reply_keyboard()
    )


# ==========================================
# CHANNEL VERIFY (INCLUDING EXISTING MEMBERS)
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
        try:
            if int(uid) in ADMIN_IDS or int(uid) == int(ADMIN_ID):
                return True
        except (ValueError, TypeError):
            pass

    if not ENABLE_PRIVATE_CHANNEL_LOCK:
        return True

    with state_lock:
        if uid in join_requested_users or uid in verified_private_users:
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
                return True
            if status == "restricted" and getattr(member, "is_member", False):
                with state_lock:
                    verified_private_users.add(uid)
                return True
        except Exception as e:
            logging.warning(f"Channel get_chat_member check for {uid} on {ch_id}: {e}")
            if allow_existing_member_fallback:
                with state_lock:
                    verified_private_users.add(uid)
                return True
            return False

    if allow_existing_member_fallback:
        with state_lock:
            verified_private_users.add(uid)
        return True

    return False


def get_lock_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    ch_url = FORCE_CHANNEL_URL if FORCE_CHANNEL_URL else "https://t.me/+KiTyaxnZGzs5NTNl"
    markup.add(
        types.InlineKeyboardButton("📢 চ্যানেল জয়েন / রিকোয়েস্ট করুন", url=ch_url),
        types.InlineKeyboardButton("✅ ভেরিফাই করুন", callback_data="verify_channel"),
    )
    return markup


def send_lock_prompt(chat_id, user_name="বন্ধু", reply_to_msg=None):
    text = (
        "🟥🟦 *CHANNEL VERIFICATION* 🟦🟥\n"
        f"👋 হ্যালো *{user_name}*! চ্যানেলে জয়েন করে **ভেরিফাই করুন** বাটনে চাপ দিন।"
    )
    if reply_to_msg is not None:
        bot.reply_to(reply_to_msg, text, parse_mode="Markdown", reply_markup=get_lock_markup())
    else:
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=get_lock_markup())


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
        bot.answer_callback_query(
            message_or_call.id,
            "🔒 চ্যানেল জয়েন করে ভেরিফাই করুন!",
            show_alert=True
        )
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
# SINGLE SHORT WELCOME, PLANS & OWN CHANNELS
# ==========================================

def send_single_short_welcome(chat_id, user_id, bonus_note=""):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, refs = get_user_subscription_info(user_id)
    ch_txt = f"{len(owned)}/{'∞' if max_ch >= 999999 else max_ch}"
    sub_lbl = f"{plan_title} ({ch_txt})" if active else "None"
    ref_link = build_refer_link(user_id)

    short_msg = (
        "🟥🟦 *NX DARK™ PREDICTOR* 🟦🟥\n"
        f"👋 স্বাগতম, *{name}*!{bonus_note}\n"
        f"🪙 *Coins:* `{coins}` | 💎 *Plan:* `{sub_lbl}` | 👥 *Refers:* `{refs}`\n\n"
        f"• *Pro & Tiers:* Pro, Pro Plan Two, Pro Plan Three, Pro Plan Unlimited — আনলিমিটেড সিগন্যাল ও নিজস্ব চ্যানেলে **Add Your Own Channel + Start Prediction** সুবিধা।\n"
        f"• *Coins:* `100 Coins = 10 Taka` (Bkash: `{BKASH_NUMBER}`) | *Gift:* `/gift`\n"
        f"• *Refer:* `+{REFERRAL_REWARD_COINS}`/ref → `{ref_link}`\n"
        f"• *Support:* {SUPPORT_USERNAME}"
    )
    bot.send_message(chat_id, short_msg, parse_mode="Markdown", reply_markup=get_user_reply_keyboard())
    bot.send_message(chat_id, "🟥🟦 *QUICK ACTION BAR* 🟦🟥", parse_mode="Markdown", reply_markup=get_welcome_inline_markup(user_id))


def build_premium_plans_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
    cur_lbl = f"{plan_title} ({len(owned)}/{'∞' if max_ch >= 999999 else max_ch} ch)" if active else "None"

    with state_lock:
        lines = [
            "🟥🟦 *PREMIUM SUBSCRIPTION PLANS* 🟦🟥",
            f"👤 *{name}* | 🪙 *Coins:* `{coins}` | 👑 *Active:* `{cur_lbl}`",
            "",
        ]
        for p_key in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited"):
            p = SUBSCRIPTION_PLANS[p_key]
            st_lbl = "" if p.get("enabled", True) else " *(Off)*"
            c_lim = "Unlimited Channels" if int(p.get("max_channels", 1)) >= 999999 else f"{p.get('max_channels', 1)} Channel(s)"
            lines.append(
                f"{p['badge']} *{p['name']}* — `{p['price_coins']} Coins` (`{c_lim}`){st_lbl}\n"
                f"   _{p['desc']}_"
            )
    return "\n".join(lines)


def build_my_plan_text(user_id):
    name = get_user_name(user_id)
    coins, active, _, plan_title, max_ch, owned, refs = get_user_subscription_info(user_id)
    link = build_refer_link(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)
    sub_lbl = f"🟢 {plan_title} (Channels: `{len(owned)}/{ch_cap}`)" if active else "⚪ No Active Subscription"
    return (
        "🟥🟦 *MY PLAN & WALLET* 🟦🟥\n"
        f"👤 *{name}*\n"
        f"• *Plan:* {sub_lbl}\n"
        f"• *Coins:* `{coins}` | *Refers:* `{refs}` (`+{REFERRAL_REWARD_COINS}`/ref)\n"
        f"• *Refer Link:* `{link}`"
    )


def build_my_channels_text(user_id):
    _, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
    ch_cap = "Unlimited" if max_ch >= 999999 else str(max_ch)

    with state_lock:
        grp_list = list(managed_group_ids)
        run_map = dict(user_channel_running)
        added_set = set(bot_added_channels)

    lines = [
        "🟥🟦 *MY CHANNELS* 🟦🟥",
        f"• *Subscription:* `{plan_title if active else 'None'}` | *Slot Limit:* `{len(owned)}/{ch_cap}`",
    ]
    if owned:
        lines.append("\n*আপনার চ্যানেলসমূহ:*")
        for idx, cid in enumerate(owned, start=1):
            r_st = "🟢 RUNNING" if run_map.get(cid) else "⏸️ STOPPED"
            a_st = "Joined" if cid in added_set else "Pending Add"
            lines.append(f"{idx}. `{cid}` — `{r_st}` ({a_st})")
    else:
        lines.append("\n📭 এখনো কোনো নিজস্ব চ্যানেল যুক্ত করা হয়নি।")

    if is_admin_user(type("U", (), {"id": user_id, "username": user_usernames.get(user_id, "")})()) and grp_list:
        lines.append("\n*Admin Managed Groups:* " + ", ".join(f"`{g}`" for g in grp_list))

    return "\n".join(lines)


def start_buy_coins_flow(chat_id, user_id):
    uid = int(user_id)
    name = get_user_name(uid)
    with state_lock:
        coin_buy_sessions[uid] = {
            "step": "WAITING_AMOUNT",
            "coins": None,
            "bdt": None,
            "photo_file_id": None,
            "sender_number": None,
        }
    text = (
        "🟥🟦 *BUY COINS* 🟦🟥\n"
        f"👤 *{name}* | *Rate:* `100 Coins = 10 Taka` | *Bkash:* `{BKASH_NUMBER}`\n"
        "👉 কত **Coins** নিতে চান সংখ্যায় লিখুন (যেমন: `100`, `200`)।"
    )
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


def build_group_list_text():
    with state_lock:
        grp_list = list(managed_group_ids)
    if not grp_list:
        return "📭 কোনো `-100` গ্রুপ চ্যাট আইডি যুক্ত নেই।"
    lines = ["📋 *Managed Group IDs:*"]
    for idx, gid in enumerate(grp_list, start=1):
        lines.append(f"{idx}. `{gid}`")
    return "\n".join(lines)


def build_group_targets_report_text():
    with state_lock:
        grp_list = list(managed_group_ids)
        sessions_copy = {k: dict(v) for k, v in group_target_sessions.items()}

    if not grp_list:
        return "📭 কোনো গ্রুপ যুক্ত নেই।"

    lines = ["🎯 *Group Targets & Stats:*"]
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
            f"\n*{idx}. Group:* `{gid}` (`{st}`)\n"
            f"• *Target:* `{t_disp}` | *Signals:* `{sig_cnt}`\n"
            f"• *WIN:* `{w_cnt}` | *LOSS:* `{l_cnt}` | *Under Step:* `{max_step}` *(Cur: {cur_step})*"
        )
    return "\n".join(lines)


def build_users_overview_text():
    with state_lock:
        uids = sorted(all_known_users)
        unames_copy = dict(user_usernames)
        names_copy = dict(user_display_names)
        coins_copy = dict(user_coins)
        bans_copy = {k: dict(v) for k, v in banned_users.items()}

    lines = [
        "🟥🟦 *TOTAL USERS DIRECTORY* 🟦🟥",
        f"• *Total Users:* `{len(uids)}` | *Banned:* `{len(bans_copy)}`",
        "━━━━━━━━━━━━━━━━━━━━━━",
    ]
    for idx, uid in enumerate(uids[:50], start=1):
        uname = unames_copy.get(uid)
        handle_str = f"@{uname}" if uname else "no_username"
        disp_str = names_copy.get(uid, f"User {uid}")
        c_bal = coins_copy.get(uid, 0)
        if uid in bans_copy:
            b_reason = bans_copy[uid].get("reason", "Banned")
            lines.append(f"{idx}. `{uid}` • *{handle_str}* ({disp_str}) • `{c_bal}`c • 🚫 `{b_reason}`")
        else:
            lines.append(f"{idx}. `{uid}` • *{handle_str}* ({disp_str}) • `{c_bal}`c")

    if len(uids) > 50:
        lines.append(f"... এবং আরও `{len(uids) - 50}` জন (মোট `{len(uids)}`)।")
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
            return f"🔍 `{query_text}` দিয়ে কোনো ইউজার পাওয়া যায়নি।"

        uname = user_usernames.get(matched_uid)
        handle_str = f"@{uname}" if uname else "No username"
        disp_str = user_display_names.get(matched_uid, f"User {matched_uid}")
        coins_bal = user_coins.get(matched_uid, 0)
        s_key = user_sub_key.get(matched_uid)
        p_name = SUBSCRIPTION_PLANS[s_key]["name"] if s_key in SUBSCRIPTION_PLANS else "None"
        ref_c = user_refer_count.get(matched_uid, 0)
        b_info = banned_users.get(matched_uid)

    ban_line = f"🚫 *Banned:* `YES` (`{b_info.get('reason', 'N/A')}`)" if b_info else "✅ *Banned:* `NO`"
    return (
        f"🔍 *User Profile*\n"
        f"• *ID:* `{matched_uid}` | *Username:* `{handle_str}`\n"
        f"• *Name:* `{disp_str}`\n"
        f"• *Coins:* `{coins_bal}` | *Plan:* `{p_name}` | *Refers:* `{ref_c}`\n"
        f"• {ban_line}"
    )


def build_gift_codes_list_text():
    with state_lock:
        items = [
            (k, v.get("bonus_coins", 0), v.get("max_claims", 1), len(v.get("claimed_by", set())))
            for k, v in gift_codes.items()
        ]
    if not items:
        return "📭 কোনো গিফট কোড নেই।"
    lines = ["🎁 *Active Gift Codes:*"]
    for code, bonus, max_c, used_c in items:
        lines.append(f"• `{code}` → *+{bonus} Coins* (`{used_c}/{max_c}`)")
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
        sub_summary = " | ".join(
            f"{SUBSCRIPTION_PLANS[k]['name']}:{SUBSCRIPTION_PLANS[k]['price_coins']}c"
            for k in ("pro", "pro_plan_two", "pro_plan_three", "pro_plan_unlimited")
        )
    return (
        "🟥🟦 *MASTER ADMIN PANEL* 🟦🟥\n"
        f"• *Admin:* `{admin_name}` (`{admin_uid}`)\n"
        f"• *Engine:* `{'🟢 ON' if sig_on else '🔴 OFF'}` | *Free Mode:* `{'🟢 ON' if free_on else '🔴 OFF'}` (`Today: {free_cnt_today} | {free_target_disp}`)\n"
        f"• *Prices:* `{sub_summary}`\n"
        f"• *Users:* `{tot_u}` | *Banned:* `{ban_u}` | *Groups:* `{grp_cnt}` | *User Ch Live:* `{active_own_ch}`\n"
        f"• *Gifts:* `{gift_cnt}` | *Pending Req:* `{pending_cnt}` | *Coins:* `{coins}` | *Refers:* `{refs}`\n\n"
        + format_stats_block()
    )


def send_pending_requests_to_admin(chat_id):
    with state_lock:
        reqs = list(pending_coin_requests.values())

    if not reqs:
        bot.send_message(chat_id, "📭 বর্তমানে কোনো পেন্ডিং কয়েন রিকোয়েস্ট নেই।", parse_mode="Markdown")
        return

    for r in reqs:
        caption = (
            "📥 *PENDING COIN REQUEST*\n"
            f"• *Req ID:* `{r['req_id']}`\n"
            f"• *User:* `{r['user_name']}` (`{r['user_id']}`)\n"
            f"• *Coins:* `{r['coins']}` | *Price:* `{r['bdt']:.2f} Taka`\n"
            f"• *Number:* `{r['sender_number']}`"
        )
        try:
            if r.get("photo_file_id"):
                bot.send_photo(
                    chat_id,
                    r["photo_file_id"],
                    caption=caption,
                    parse_mode="Markdown",
                    reply_markup=get_admin_request_markup(r["req_id"])
                )
            else:
                bot.send_message(
                    chat_id,
                    caption,
                    parse_mode="Markdown",
                    reply_markup=get_admin_request_markup(r["req_id"])
                )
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
        "🟥🟦 *SESSION REPORT* 🟦🟥\n"
        f"• *Pattern:* `{m_mode}` *({m_tag})*\n"
        f"• *Signals:* `{t_sig}` | *WIN:* `{t_win}` | *LOSS:* `{t_loss}`\n"
        f"• *Accuracy:* `{win_rate:.1f}%`\n"
        f"• *Max Streak:* `W:{h_win} / L:{h_loss}` *(Cur: W:{c_win} / L:{c_loss})*"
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
# API & CLASSIC 4-MARKET PATTERN ENGINE
# ==========================================

def fetch_history():
    global last_history_cache
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json"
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
    side_badge = "🟥 *BIG*" if prediction == "BIG" else "🟦 *SMALL*"

    if free_today_num is not None:
        tgt_part = f" (`{free_target_str}`)" if free_target_str else ""
        tier_line = f"🆓 *Owner Free Today:* `#{free_today_num}`{tgt_part}\n"
    elif plan_label:
        tier_line = f"💎 *{plan_label} • Unlimited*\n"
    elif grp_progress:
        tier_line = f"🎯 *Group Target:* `{grp_progress}`\n"
    else:
        tier_line = "👑 *Classic Signal*\n"

    return (
        "🟥🟦 *WINGO 30S PREDICTOR* 🟦🟥\n"
        f"{tier_line}"
        f"• *Period:* `{period_display}`  |  *Signal:* `#{sig_num}`\n"
        f"• *Prediction:* {side_badge}  |  *Acc:* `{conf_pct}%`\n"
        f"• *Mode:* `{mode_lbl}` *({m_tag})*"
    )


def build_short_result_text(issue_str, is_win):
    period_display = format_period_display(issue_str)
    with state_lock:
        w_cnt = total_wins
        l_cnt = total_losses
        c_win = current_win_streak
        c_loss = current_loss_streak

    if is_win:
        return f"✅ *WIN* | Period `{period_display}` | W:`{w_cnt}` | Streak `{c_win}` 🔥"
    else:
        return f"❌ *LOSS* | Period `{period_display}` | L:`{l_cnt}` | Streak `{c_loss}`"


def build_group_target_completed_report(gid, session_snap):
    t_win = session_snap.get("target_wins", 0)
    w_cnt = session_snap.get("wins", 0)
    l_cnt = session_snap.get("losses", 0)
    sig_cnt = session_snap.get("signals_sent", 0)
    max_step = session_snap.get("max_loss_step", 0)

    return (
        "🏆 *GROUP TARGET ACHIEVED — STOPPED*\n"
        f"• *Group:* `{gid}` | *Target:* `{t_win} WIN`\n"
        f"• *Signals:* `{sig_cnt}` | *WIN:* `{w_cnt}` | *LOSS:* `{l_cnt}`\n"
        f"• *Under Step (Sure Profit):* `{max_step}`"
    )


def build_free_target_completed_report(f_target, f_wins, f_losses, f_sigs_today):
    return (
        "🏆 *FREE SIGNAL TARGET ACHIEVED*\n"
        f"• *Target:* `{f_target} WIN` | *Free Today:* `{f_sigs_today}`\n"
        f"• *WIN:* `{f_wins}` | *LOSS:* `{f_losses}`"
    )


def _safe_send_message(cid, text, reply_markup=None):
    try:
        bot.send_message(cid, text, parse_mode="Markdown", reply_markup=reply_markup)
        return True
    except ApiTelegramException as e:
        err_low = str(e).lower()
        if "chat not found" in err_low or "bot was blocked" in err_low or "user is deactivated" in err_low:
            with state_lock:
                admin_signal_chats.discard(str(cid))
        else:
            logging.warning(f"Could not send message to Chat {cid}: {e}")
        return False


def send_signal_to_chat(
    chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag,
    grp_progress=None, free_today_num=None, free_target_str=None, plan_label=None
):
    cid = str(chat_id).strip()
    message = build_signal_text(
        target_issue_str, prediction, sig_num, conf_pct, m_tag,
        grp_progress=grp_progress, free_today_num=free_today_num,
        free_target_str=free_target_str, plan_label=plan_label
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
    """Returns [(channel_id_str, plan_title)] for active subscribers whose channel prediction is started."""
    result = []
    for cid, is_run in user_channel_running.items():
        if not is_run:
            continue
        owner_id = channel_owner_map.get(cid)
        if not owner_id:
            continue
        if owner_id in banned_users:
            continue
        if not user_sub_active.get(owner_id, False):
            continue
        if cid not in user_owned_channels.get(owner_id, []):
            continue
        s_key = user_sub_key.get(owner_id)
        p_title = SUBSCRIPTION_PLANS[s_key]["name"] if s_key in SUBSCRIPTION_PLANS else "Pro"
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


def broadcast_paid_and_admin_signals(target_issue_str, prediction, conf_pct, m_tag):
    global total_signals, owner_free_signals_today, free_signal_active_counted
    with state_lock:
        if not admin_signal_broadcast_enabled:
            return
        _sync_daily_free_counter_locked()

        active_grps = _get_active_groups_locked()
        sub_channels = _get_running_subscriber_channels_locked()
        free_on = bool(free_signal_mode_enabled) and (not _is_free_target_reached_locked())

        free_users = []
        if free_on:
            free_users = [
                uid for uid in all_known_users
                if uid not in banned_users
                and not is_admin_user(type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})())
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
                free_today_num=cur_free_today, free_target_str=free_target_str
            )


def broadcast_results_for_active_recipients(issue_str, is_win):
    global free_signal_wins_today, free_signal_losses_today
    global free_signal_active_counted, free_signal_target_achieved_notified, free_signal_mode_enabled

    completed_reports = []
    free_done_report = None

    with state_lock:
        if not admin_signal_broadcast_enabled:
            return
        _sync_daily_free_counter_locked()

        active_grps = _get_active_groups_locked()
        sub_channels = _get_running_subscriber_channels_locked()
        free_on = bool(free_signal_mode_enabled)

        free_users = []
        if free_on:
            free_users = [
                uid for uid in all_known_users
                if uid not in banned_users
                and not is_admin_user(type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})())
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
                    free_signal_losses_today, owner_free_signals_today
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
# HANDLERS, OWN CHANNEL SETUP & REACTIONS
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
    user_obj = message.from_user
    if not is_admin_user(user_obj):
        return

    register_user_identity(user_obj)
    react_to_message(message.chat.id, message.message_id, "⚡")
    cmd_entered = (message.text or "").strip().split()[0].lower()
    if cmd_entered != SECRET_ADMIN_COMMAND.lower():
        return

    uid = int(user_obj.id)
    with state_lock:
        admin_input_sessions.pop(uid, None)
        admin_signal_chats.add(str(uid))

    bot.reply_to(
        message,
        build_secret_admin_panel_text(uid),
        parse_mode="Markdown",
        reply_markup=get_secret_admin_markup()
    )


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    user_obj = message.from_user
    if not guard_not_banned(message, is_callback=False):
        return

    uid = int(user_obj.id) if user_obj else int(message.chat.id)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    register_user_identity(user_obj)
    react_to_message(message.chat.id, message.message_id, "🎉")

    if is_group:
        cid_str = str(message.chat.id).strip()
        if cid_str.startswith("-100"):
            with state_lock:
                bot_added_channels.add(cid_str)
                if cid_str not in managed_group_ids:
                    managed_group_ids.append(cid_str)
                _ensure_group_session_locked(cid_str)
        if is_admin_user(user_obj):
            bot.reply_to(
                message,
                f"👋 স্বাগতম অ্যাডমিন *{format_user_display_name(user_obj)}*! চ্যানেল/গ্রুপ `{cid_str}` যুক্ত হয়েছে।",
                parse_mode="Markdown"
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
    bonus_note = " 🎁 *(+50 রেফার বোনাস সেন্ড হয়েছে!)*" if got_bonus else ""
    send_single_short_welcome(message.chat.id, uid, bonus_note=bonus_note)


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
    bot.reply_to(message, build_admin_support_message(uid), parse_mode="Markdown", reply_markup=get_support_markup())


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
    bot.reply_to(message, build_my_plan_text(uid), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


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
    bot.reply_to(message, build_my_plan_text(uid), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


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
    bot.reply_to(message, format_stats_block(), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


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

    bot.reply_to(
        message,
        "✅ *স্ক্রিনশট গ্রহণ করা হয়েছে!*\n👉 এখন *আপনার নাম্বারটি* লিখে পাঠান।",
        parse_mode="Markdown",
        reply_markup=get_user_reply_keyboard()
    )


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_text_and_menu(message):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled
    global free_signal_target_wins, free_signal_wins_today, free_signal_losses_today, free_signal_target_achieved_notified

    if message.chat and message.chat.type != "private":
        return
    if not guard_not_banned(message, is_callback=False):
        return

    txt = (message.text or "").strip()
    user_obj = message.from_user
    uid = int(user_obj.id) if user_obj else int(message.chat.id)
    register_user_identity(user_obj)

    # React to every message/command
    react_to_message(message.chat.id, message.message_id, "🔥")

    # Admin interactive flows
    if is_admin_user(user_obj):
        with state_lock:
            adm_sess = admin_input_sessions.get(uid)

        if adm_sess:
            act = adm_sess.get("action")

            if act == "EDIT_SUB_PRICE":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    bot.reply_to(message, "😅 সঠিক কয়েন প্রাইস সংখ্যায় লিখুন (যেমন: `100` বা `250`)।", parse_mode="Markdown")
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
                bot.reply_to(
                    message,
                    f"✅ *{p_name}* প্রাইস আপডেট হয়েছে → `{new_price} Coins`!",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                return

            if act == "ADD_GROUP":
                cand = txt.strip()
                if not cand.startswith("-100") or not cand[4:].isdigit():
                    bot.reply_to(message, "😅 সঠিক `-100` গ্রুপ চ্যাট আইডি দিন।", parse_mode="Markdown")
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if cand not in managed_group_ids:
                        managed_group_ids.append(cand)
                    _ensure_group_session_locked(cand)
                    engine_is_on = bool(admin_signal_broadcast_enabled)

                bot.reply_to(
                    message,
                    f"✅ *গ্রুপ যুক্ত হয়েছে!* `{cand}` | Engine: `{'🟢 ON' if engine_is_on else '🔴 OFF'}`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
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
                bot.reply_to(
                    message,
                    f"🗑️ *গ্রুপ রিমুভ হয়েছে!* (`{cand}`)" if existed else f"🤔 `{cand}` পাওয়া যায়নি।",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                return

            if act == "SET_TARGET_GROUP":
                cand = txt.strip()
                if not cand.startswith("-100") or not cand[4:].isdigit():
                    bot.reply_to(message, "😅 সঠিক `-100` গ্রুপ চ্যাট আইডি দিন।", parse_mode="Markdown")
                    return
                with state_lock:
                    if cand not in managed_group_ids:
                        managed_group_ids.append(cand)
                    _ensure_group_session_locked(cand)
                    admin_input_sessions[uid] = {"action": "SET_TARGET_WINS", "gid": cand}
                bot.reply_to(message, f"🎯 *Group:* `{cand}` — কত **WIN** টার্গেট সেট করবেন লিখুন (যেমন: `5`)।", parse_mode="Markdown")
                return

            if act == "SET_TARGET_WINS":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    bot.reply_to(message, "😅 `1` বা তার বেশি সঠিক WIN টার্গেট সংখ্যা লিখুন।", parse_mode="Markdown")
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

                bot.reply_to(
                    message,
                    f"🎯 *টার্গেট সেট হয়েছে!* Group `{gid}` → `{target_w} WIN` | Engine: `{'🟢 ON' if engine_is_on else '🔴 OFF'}`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                if engine_is_on:
                    send_instant_signal_to_group(gid, force_count=True)
                return

            if act == "SET_FREE_TARGET":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    bot.reply_to(message, "😅 ফ্রি সিগন্যালের সঠিক WIN টার্গেট সংখ্যা লিখুন।", parse_mode="Markdown")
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
                    engine_is_on = bool(admin_signal_broadcast_enabled)

                bot.reply_to(
                    message,
                    f"🆓 *ফ্রি সিগন্যাল টার্গেট সেট হয়েছে:* `{f_win} WIN` | Engine: `{'🟢 ON' if engine_is_on else '🔴 OFF'}`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                return

            if act == "USER_LOOKUP":
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                bot.reply_to(message, build_user_lookup_report(txt), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
                return

            if act == "BAN_USER_ID":
                if not txt.isdigit():
                    bot.reply_to(message, "😅 সঠিক সংখ্যায় `User ID` লিখুন।", parse_mode="Markdown")
                    return
                target_uid = int(txt)
                if is_admin_user(type("U", (), {"id": target_uid, "username": user_usernames.get(target_uid, "")})()):
                    bot.reply_to(message, "😎 অ্যাডমিনকে ব্যান করা যাবে না!", parse_mode="Markdown")
                    return
                with state_lock:
                    admin_input_sessions[uid] = {"action": "BAN_USER_REASON", "target_uid": target_uid}
                bot.reply_to(message, f"🚫 *User `{target_uid}`* — এবার *ব্যানের রিজন (Reason)* লিখে পাঠান।", parse_mode="Markdown")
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
                bot.reply_to(
                    message,
                    f"🚫 *ব্যান সম্পন্ন!* User `{target_uid}` | Reason: `{reason_txt}`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                _safe_send_message(target_uid, f"🚫 *আপনার অ্যাকাউন্ট ব্যান করা হয়েছে!*\n• *কারণ (Reason):* `{reason_txt}`")
                return

            if act == "UNBAN_USER_ID":
                if not txt.isdigit():
                    bot.reply_to(message, "😅 সঠিক সংখ্যায় `User ID` লিখুন।", parse_mode="Markdown")
                    return
                target_uid = int(txt)
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    existed = banned_users.pop(target_uid, None) is not None
                bot.reply_to(
                    message,
                    f"✅ *আনব্যান সম্পন্ন!* (`{target_uid}`)" if existed else f"🤔 `{target_uid}` ব্যান লিস্টে নেই।",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                if existed:
                    _safe_send_message(
                        target_uid,
                        "🎊✨ *কনগ্রাচুলেশন! আপনার অ্যাকাউন্ট আনব্যান করা হয়েছে!* ✨🎊\n"
                        "স্বাগতম বন্ধু! আবার সব ফিচার ও সিগন্যাল উপভোগ করুন। 🚀",
                        reply_markup=get_user_reply_keyboard()
                    )
                return

            if act == "REJECT_REASON":
                req_id = adm_sess.get("req_id")
                reason_txt = txt.strip() or "Payment verification failed"
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    req_data = pending_coin_requests.pop(req_id, None)
                if not req_data:
                    bot.reply_to(message, "🤔 এই রিকোয়েস্টটি আগেই প্রসেস করা হয়েছে।", parse_mode="Markdown", reply_markup=get_secret_admin_markup())
                    return
                target_uid = int(req_data["user_id"])
                bot.reply_to(
                    message,
                    f"❌ *Rejected `{req_id}`* (`{target_uid}`) | Reason: `{reason_txt}`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                _safe_send_message(
                    target_uid,
                    f"❌ *ডিপোজিট রিকোয়েস্ট (`{req_id}`) রিজেক্ট করা হয়েছে!*\n• *কারণ:* `{reason_txt}`\n• যোগাযোগ: {SUPPORT_USERNAME}"
                )
                return

            if act == "GIFT_CREATE_CODE":
                code_str = txt.strip().upper().replace(" ", "")
                if len(code_str) < 2:
                    bot.reply_to(message, "😅 কমপক্ষে ২ অক্ষরের গিফট কোড লিখুন।", parse_mode="Markdown")
                    return
                with state_lock:
                    admin_input_sessions[uid] = {"action": "GIFT_CREATE_BONUS", "code": code_str}
                bot.reply_to(message, f"🎁 *Code:* `{code_str}` — কত **Coins** বোনাস দেবেন সংখ্যায় লিখুন।", parse_mode="Markdown")
                return

            if act == "GIFT_CREATE_BONUS":
                if not txt.isdigit() or int(txt) <= 0:
                    bot.reply_to(message, "😅 সঠিক কয়েন সংখ্যা লিখুন।", parse_mode="Markdown")
                    return
                bonus_val = int(txt)
                code_str = adm_sess.get("code")
                with state_lock:
                    admin_input_sessions[uid] = {"action": "GIFT_CREATE_MAX", "code": code_str, "bonus": bonus_val}
                bot.reply_to(message, f"🎁 *Code:* `{code_str}` (`+{bonus_val}c`) — কতজন ব্যবহার করতে পারবে সংখ্যা লিখুন।", parse_mode="Markdown")
                return

            if act == "GIFT_CREATE_MAX":
                if not txt.isdigit() or int(txt) <= 0:
                    bot.reply_to(message, "😅 সঠিক ম্যাক্স ক্লেইম সংখ্যা লিখুন।", parse_mode="Markdown")
                    return
                max_c = int(txt)
                code_str = adm_sess.get("code")
                bonus_val = int(adm_sess.get("bonus"))
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    gift_codes[code_str] = {"bonus_coins": bonus_val, "max_claims": max_c, "claimed_by": set()}
                bot.reply_to(
                    message,
                    f"✅ *Gift Code Created!* `{code_str}` → `+{bonus_val} Coins` (`{max_c}` users)",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                return

            if act == "GIFT_DELETE_CODE":
                code_str = txt.strip().upper()
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    existed = gift_codes.pop(code_str, None) is not None
                bot.reply_to(
                    message,
                    f"🗑️ *Deleted:* `{code_str}`" if existed else f"🤔 `{code_str}` পাওয়া যায়নি।",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                return

            if act == "ADJUST_COINS_UID":
                if not txt.isdigit():
                    bot.reply_to(message, "😅 সঠিক `User ID` লিখুন।", parse_mode="Markdown")
                    return
                target_uid = int(txt)
                ensure_user_wallet(target_uid)
                with state_lock:
                    admin_input_sessions[uid] = {"action": "ADJUST_COINS_AMT", "target_uid": target_uid}
                bot.reply_to(message, f"🪙 *User `{target_uid}`* — কত কয়েন যোগ/বিয়োগ করবেন লিখুন।", parse_mode="Markdown")
                return

            if act == "ADJUST_COINS_AMT":
                try:
                    delta_c = int(txt.replace(",", "").strip())
                except ValueError:
                    bot.reply_to(message, "😅 সঠিক পূর্ণসংখ্যা লিখুন।", parse_mode="Markdown")
                    return
                target_uid = int(adm_sess.get("target_uid"))
                ensure_user_wallet(target_uid)
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    new_bal = max(0, user_coins.get(target_uid, 0) + delta_c)
                    user_coins[target_uid] = new_bal
                bot.reply_to(
                    message,
                    f"✅ *Coins Updated!* `{target_uid}` → `{new_bal} Coins`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                _safe_send_message(target_uid, f"🪙 *আপনার কয়েন ব্যালেন্স আপডেট হয়েছে:* `{new_bal} Coins`")
                return

            if act == "BROADCAST_MSG":
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    recipients = [u for u in all_known_users if u not in banned_users]
                sent_ok = 0
                for ru in recipients:
                    if _safe_send_message(ru, f"🟥🟦 *ANNOUNCEMENT* 🟦🟥\n\n{txt}"):
                        sent_ok += 1
                bot.reply_to(
                    message,
                    f"📢 ব্রডকাস্ট সম্পন্ন (`{sent_ok}` জন ইউজার)।",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                return

    # Subscriber adding their own channel ID
    with state_lock:
        u_sess = admin_input_sessions.get(uid)
    if u_sess and u_sess.get("action") == "USER_ADD_CHANNEL":
        cand_ch = txt.strip()
        if not cand_ch.startswith("-100") or not cand_ch[4:].isdigit():
            bot.reply_to(
                message,
                "😅 *সঠিক চ্যানেল আইডি দিন বন্ধু!*\n"
                "আপনার চ্যানেলে বটকে অ্যাড করে চ্যানেলের `-100...` ID লিখে পাঠান (যেমন: `-1001234567890`)।",
                parse_mode="Markdown"
            )
            return

        _, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(uid)
        if not active:
            with state_lock:
                admin_input_sessions.pop(uid, None)
            bot.reply_to(
                message,
                "⚠️ নিজস্ব চ্যানেলে সিগন্যাল চালু করতে আগে **Subscription** কিনুন।",
                parse_mode="Markdown",
                reply_markup=get_subscription_plans_markup()
            )
            return

        if cand_ch not in owned and len(owned) >= max_ch and max_ch < 999999:
            with state_lock:
                admin_input_sessions.pop(uid, None)
            bot.reply_to(
                message,
                f"⚠️ আপনার *{plan_title}* প্ল্যানে সর্বোচ্চ `{max_ch}` টি চ্যানেল যুক্ত করা যাবে। আরও চ্যানেল নিতে আপগ্রেড করুন!",
                parse_mode="Markdown",
                reply_markup=get_subscription_plans_markup()
            )
            return

        # Verify bot is in/can post to that channel
        can_access_ch = False
        try:
            me_id = bot.get_me().id
            cm = bot.get_chat_member(cand_ch, me_id)
            if getattr(cm, "status", "") in ("administrator", "creator", "member"):
                can_access_ch = True
        except Exception:
            can_access_ch = cand_ch in bot_added_channels

        with state_lock:
            admin_input_sessions.pop(uid, None)
            if cand_ch not in user_owned_channels.get(uid, []):
                user_owned_channels.setdefault(uid, []).append(cand_ch)
            channel_owner_map[cand_ch] = uid
            if can_access_ch:
                bot_added_channels.add(cand_ch)

        bot.reply_to(
            message,
            f"✅ *চ্যানেল যুক্ত হয়েছে!* `{cand_ch}`\n"
            "এবার নিচের **Start Prediction** বাটনে চাপলেই আপনার চ্যানেলে সিগন্যাল যাওয়া শুরু হবে!",
            parse_mode="Markdown",
            reply_markup=get_active_subscriber_channel_markup(uid)
        )
        return

    # User waiting for gift code input
    with state_lock:
        awaiting_gift = uid in waiting_gift_code_users
    if awaiting_gift:
        with state_lock:
            waiting_gift_code_users.discard(uid)
        ok, res_msg = redeem_gift_code_for_user(uid, txt)
        react_to_message(message.chat.id, message.message_id, "🎉" if ok else "😅")
        bot.reply_to(message, res_msg, parse_mode="Markdown", reply_markup=get_user_reply_keyboard())
        return

    menu_buttons = {
        "🚀 START PREDICTION",
        "🔴 STOP PREDICTION",
        "📺 MY CHANNELS",
        "📊 SESSION REPORT",
        "👑 MY PLAN",
        "💎 PREMIUM PLANS",
        "🎁 GIFT CODE",
        "📞 CONTACT SUPPORT",
    }

    if txt in menu_buttons:
        if not check_access_allowed(message, is_callback=False):
            return

        if txt == "🚀 START PREDICTION":
            _, active, _, plan_title, _, owned, _ = get_user_subscription_info(uid)
            if not active:
                bot.reply_to(
                    message,
                    "🔒 *সাবস্ক্রিপশন প্রয়োজন!*\n"
                    "চ্যানেল বা প্রো ফিচারে প্রেডিকশন চালু করতে আগে একটি **Subscription Plan** নিন।",
                    parse_mode="Markdown",
                    reply_markup=get_subscription_plans_markup()
                )
                return

            if not owned:
                bot.reply_to(
                    message,
                    f"💎 *{plan_title} Active!* প্রথমে আপনার চ্যানেলে বট অ্যাড করে **Add Your Own Channel** চাপুন।",
                    parse_mode="Markdown",
                    reply_markup=get_active_subscriber_channel_markup(uid)
                )
                return

            with state_lock:
                for cid in owned:
                    user_channel_running[cid] = True

            bot.reply_to(
                message,
                f"🚀 *Prediction Started!* ({plan_title}) — আপনার চ্যানেলসমূহে প্রেডিকশন চালু হয়েছে!",
                parse_mode="Markdown",
                reply_markup=get_active_subscriber_channel_markup(uid)
            )
        elif txt == "🔴 STOP PREDICTION":
            _, _, _, _, _, owned, _ = get_user_subscription_info(uid)
            with state_lock:
                for cid in owned:
                    user_channel_running[cid] = False
            bot.reply_to(
                message,
                "🔴 *Prediction Stopped!* আপনার চ্যানেলে সিগন্যাল পাঠানো সাময়িকভাবে বন্ধ করা হয়েছে।",
                parse_mode="Markdown",
                reply_markup=get_user_reply_keyboard()
            )
        elif txt == "📺 MY CHANNELS":
            bot.reply_to(
                message,
                build_my_channels_text(uid),
                parse_mode="Markdown",
                reply_markup=get_active_subscriber_channel_markup(uid)
            )
        elif txt == "📊 SESSION REPORT":
            bot.reply_to(message, format_stats_block(), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())
        elif txt == "👑 MY PLAN":
            bot.reply_to(
                message,
                build_my_plan_text(uid),
                parse_mode="Markdown",
                reply_markup=get_active_subscriber_channel_markup(uid)
            )
        elif txt == "💎 PREMIUM PLANS":
            bot.reply_to(
                message,
                build_premium_plans_text(uid),
                parse_mode="Markdown",
                reply_markup=get_subscription_plans_markup()
            )
        elif txt == "🎁 GIFT CODE":
            prompt_user_gift_code(message.chat.id, uid)
        elif txt == "📞 CONTACT SUPPORT":
            bot.reply_to(message, build_admin_support_message(uid), parse_mode="Markdown", reply_markup=get_support_markup())
        return

    # Step-by-step coin purchase flow
    with state_lock:
        sess = coin_buy_sessions.get(uid)
        step = sess.get("step") if sess else None

    if step == "WAITING_AMOUNT":
        cleaned = txt.replace(",", "").strip()
        if not cleaned.isdigit() or int(cleaned) <= 0:
            bot.reply_to(message, "😅 *কয়েনের পরিমাণ সংখ্যায় লিখুন বন্ধু!* যেমন: `100`, `200`।", parse_mode="Markdown")
            return

        coins_amt = int(cleaned)
        bdt_amt = calculate_bdt_for_coins(coins_amt)
        with state_lock:
            coin_buy_sessions[uid]["coins"] = coins_amt
            coin_buy_sessions[uid]["bdt"] = bdt_amt
            coin_buy_sessions[uid]["step"] = "WAITING_SCREENSHOT"

        bot.reply_to(
            message,
            f"🧾 *Order:* `{coins_amt} Coins` = `{bdt_amt:.2f} Taka` | Bkash: `{BKASH_NUMBER}`\n"
            "📸 এবার টাকা পাঠানোর **স্ক্রিনশট ছবি** দিন।",
            parse_mode="Markdown",
            reply_markup=get_user_reply_keyboard()
        )
        return

    if step == "WAITING_SCREENSHOT":
        bot.reply_to(
            message,
            "📸 *আমরা আপনার পেমেন্ট স্ক্রিনশটটির অপেক্ষায় আছি বন্ধু!* ছবি আপলোড করুন।",
            parse_mode="Markdown",
            reply_markup=get_user_reply_keyboard()
        )
        return

    if step == "WAITING_NUMBER":
        sender_num = txt.strip()
        digits_only = "".join(ch for ch in sender_num if ch.isdigit())
        if len(digits_only) < 6:
            bot.reply_to(message, "📱 *সঠিক ফোন নাম্বার লিখুন বন্ধু!* যেমন: `017xxxxxxxx`।", parse_mode="Markdown")
            return

        global coin_req_counter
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

        react_to_message(message.chat.id, message.message_id, "🎉")
        bot.reply_to(
            message,
            f"✅ *রিকোয়েস্ট পাঠানো হয়েছে!* (`{req_id}`) — `{req_data['coins']} Coins` (`{req_data['bdt']:.2f} Taka`)।",
            parse_mode="Markdown",
            reply_markup=get_user_reply_keyboard()
        )

        caption = (
            "📥 *NEW COIN BUY REQUEST*\n"
            f"• *Req ID:* `{req_id}`\n"
            f"• *User:* `{u_disp}` (`{uid}`)\n"
            f"• *Coins:* `{req_data['coins']}` | *Price:* `{req_data['bdt']:.2f} Taka`\n"
            f"• *Number:* `{sender_num}`"
        )
        for aid in target_admins:
            try:
                if req_data.get("photo_file_id"):
                    bot.send_photo(
                        int(aid),
                        req_data["photo_file_id"],
                        caption=caption,
                        parse_mode="Markdown",
                        reply_markup=get_admin_request_markup(req_id)
                    )
                else:
                    bot.send_message(
                        int(aid),
                        caption,
                        parse_mode="Markdown",
                        reply_markup=get_admin_request_markup(req_id)
                    )
            except Exception as adm_err:
                logging.warning(f"Could not forward coin request to admin {aid}: {adm_err}")
        return

    # Friendly reply for general user messages
    if check_access_allowed(message, is_callback=False):
        bot.reply_to(
            message,
            f"😊 *হ্যালো {get_user_name(uid)}!* নিচের মেনু থেকে বাটন চাপুন অথবা `💎 PREMIUM PLANS` দেখুন।",
            parse_mode="Markdown",
            reply_markup=get_user_reply_keyboard()
        )


@bot.my_chat_member_handler()
def handle_my_chat_member_update(update):
    """Tracks whenever bot is added to or removed from any channel or group."""
    try:
        chat = getattr(update, "chat", None)
        new_st = getattr(update.new_chat_member, "status", "")
        actor = getattr(update, "from_user", None)
        if chat and chat.id:
            cid_str = str(chat.id).strip()
            if actor:
                register_user_identity(actor)
            with state_lock:
                if new_st in ("administrator", "member", "creator"):
                    bot_added_channels.add(cid_str)
                    if actor and not is_admin_user(actor) and cid_str.startswith("-100"):
                        actor_id = int(actor.id)
                        max_c = int(user_sub_max_channels.get(actor_id, 0))
                        owned = user_owned_channels.setdefault(actor_id, [])
                        if cid_str not in owned and (len(owned) < max_c or max_c >= 999999):
                            owned.append(cid_str)
                        channel_owner_map[cid_str] = actor_id
                elif new_st in ("left", "kicked", "banned"):
                    bot_added_channels.discard(cid_str)
                    user_channel_running[cid_str] = False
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
            bot.answer_callback_query(call.id, "⚠️ এই প্ল্যানটি আপাতত বন্ধ আছে।", show_alert=True)
            return
        cost = int(plan.get("price_coins", 0))
        max_ch = int(plan.get("max_channels", 1))
        p_name = plan.get("name", plan_key)
        bal = user_coins.get(uid, 0)
        if bal < cost:
            bot.answer_callback_query(
                call.id,
                f"❌ কয়েন কম আছে! {p_name} নিতে {cost} Coins দরকার, আপনার আছে {bal} Coins।",
                show_alert=True
            )
            return
        user_coins[uid] = bal - cost
        user_sub_key[uid] = plan_key
        user_sub_active[uid] = True
        user_sub_max_channels[uid] = max_ch
        new_bal = user_coins[uid]

    bot.answer_callback_query(call.id, f"✅ {p_name} Activated!")
    ch_cap_txt = "Unlimited" if max_ch >= 999999 else str(max_ch)
    bot.send_message(
        chat_id,
        f"🎉 *{p_name} Activated!* — *{get_user_name(uid)}*\n"
        f"• *Spent:* `{cost} Coins` | *Coins Left:* `{new_bal}`\n"
        f"• *Unlimited Signals:* `YES` | *Channel Slots:* `{ch_cap_txt}`\n\n"
        "👉 নিচের **Add Your Own Channel** বাটনে চাপুন ও আপনার চ্যানেল যুক্ত করে **Start Prediction** শুরু করুন!",
        parse_mode="Markdown",
        reply_markup=get_active_subscriber_channel_markup(uid)
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global admin_signal_broadcast_enabled, free_signal_mode_enabled
    global free_signal_target_achieved_notified

    user_obj = call.from_user
    if not guard_not_banned(call, is_callback=True):
        return

    user_id = int(user_obj.id)
    register_user_identity(user_obj)
    chat = call.message.chat if call.message else None
    chat_id = chat.id if chat else user_id

    try:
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
                bot.answer_callback_query(call.id, f"✅ +{req_coins} Coins added!")
                _safe_send_message(
                    target_uid,
                    f"🎉 *কয়েন অ্যাপ্রুভ হয়েছে!* (`{req_id}`) — `+{req_coins} Coins` | Balance: `{new_bal} Coins`",
                    reply_markup=get_user_reply_keyboard()
                )
                bot.send_message(chat_id, f"✅ Approved `{req_id}` (`+{req_coins}` to `{target_uid}`).", parse_mode="Markdown")
            else:
                with state_lock:
                    exists = req_id in pending_coin_requests
                    if exists:
                        admin_input_sessions[user_id] = {"action": "REJECT_REASON", "req_id": req_id}
                if not exists:
                    bot.answer_callback_query(call.id, "⚠️ আগেই প্রসেস করা হয়েছে।", show_alert=True)
                    return
                bot.answer_callback_query(call.id, "❌ Enter rejection reason...")
                bot.send_message(chat_id, f"❌ *Reject `{req_id}`* — রিজেক্টের **কারণ (Reason)** লিখে পাঠান।", parse_mode="Markdown")
            return

        if call.data and call.data.startswith("sec_"):
            if not is_admin_user(user_obj):
                return
            if call.data == "sec_back_panel":
                with state_lock:
                    admin_input_sessions.pop(user_id, None)
                bot.answer_callback_query(call.id, "⬅️ Admin Panel")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_sub_prices_menu":
                bot.answer_callback_query(call.id, "💰 Select plan to edit price")
                bot.send_message(chat_id, "💰 *যে সাবস্ক্রিপশন প্ল্যানের প্রাইস বদলাতে চান বেছে নিন:*", parse_mode="Markdown", reply_markup=get_sub_price_edit_markup())
            elif call.data == "sec_sub_toggle_menu":
                bot.answer_callback_query(call.id, "🔒 Toggle plan ON/OFF")
                bot.send_message(chat_id, "🔒 *কোন প্ল্যান চালু বা বন্ধ করতে চান চাপুন:*", parse_mode="Markdown", reply_markup=get_sub_toggle_markup())
            elif call.data.startswith("sec_edit_price_"):
                p_key = call.data.replace("sec_edit_price_", "", 1)
                with state_lock:
                    p_info = SUBSCRIPTION_PLANS.get(p_key)
                    if not p_info:
                        return
                    admin_input_sessions[user_id] = {"action": "EDIT_SUB_PRICE", "plan_key": p_key}
                bot.answer_callback_query(call.id, f"✏️ Edit {p_info['name']} price")
                bot.send_message(
                    chat_id,
                    f"✏️ *{p_info['name']}* (বর্তমান: `{p_info['price_coins']} Coins`)\nনতুন **Coins Price** সংখ্যায় লিখুন:",
                    parse_mode="Markdown"
                )
            elif call.data.startswith("sec_toggle_plan_"):
                p_key = call.data.replace("sec_toggle_plan_", "", 1)
                with state_lock:
                    if p_key in SUBSCRIPTION_PLANS:
                        SUBSCRIPTION_PLANS[p_key]["enabled"] = not SUBSCRIPTION_PLANS[p_key].get("enabled", True)
                bot.answer_callback_query(call.id, "🔄 Plan status updated!")
                bot.send_message(chat_id, "🔒 *Updated Plan Status:*", parse_mode="Markdown", reply_markup=get_sub_toggle_markup())
            elif call.data == "sec_sig_on":
                with state_lock:
                    admin_signal_broadcast_enabled = True
                bot.answer_callback_query(call.id, "🟢 Signal Engine ON!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_sig_off":
                with state_lock:
                    admin_signal_broadcast_enabled = False
                bot.answer_callback_query(call.id, "🔴 Signal Engine OFF!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_toggle_free":
                with state_lock:
                    free_signal_mode_enabled = not free_signal_mode_enabled
                    if free_signal_mode_enabled:
                        free_signal_target_achieved_notified = False
                    now_free = free_signal_mode_enabled
                bot.answer_callback_query(call.id, f"🆓 Free Mode {'ON' if now_free else 'OFF'}!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_set_free_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_FREE_TARGET"}
                bot.answer_callback_query(call.id, "🎯 Set Free Target WIN...")
                bot.send_message(chat_id, "🆓 ফ্রি সিগন্যালের **Target WIN** সংখ্যা লিখুন (যেমন: `5`)।", parse_mode="Markdown")
            elif call.data == "sec_add_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADD_GROUP"}
                bot.answer_callback_query(call.id, "➕ Send -100 Group ID...")
                bot.send_message(chat_id, "➕ `-100` দিয়ে শুরু হওয়া গ্রুপ চ্যাট আইডি লিখুন।", parse_mode="Markdown")
            elif call.data == "sec_rem_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "REMOVE_GROUP"}
                bot.answer_callback_query(call.id, "➖ Send -100 Group ID to remove...")
                bot.send_message(chat_id, "➖ রিমুভ করার গ্রুপ আইডি লিখুন:\n\n" + build_group_list_text(), parse_mode="Markdown")
            elif call.data == "sec_set_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_TARGET_GROUP"}
                bot.answer_callback_query(call.id, "🎯 Select Group for Target...")
                bot.send_message(chat_id, "🎯 টার্গেট সেট করার গ্রুপ আইডি লিখুন:\n\n" + build_group_list_text(), parse_mode="Markdown")
            elif call.data == "sec_grp_targets":
                bot.answer_callback_query(call.id, "📊 Loading Group Targets...")
                bot.send_message(chat_id, build_group_targets_report_text(), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_users_list":
                bot.answer_callback_query(call.id, "👥 Loading Total Users...")
                bot.send_message(chat_id, build_users_overview_text(), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_user_lookup":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "USER_LOOKUP"}
                bot.answer_callback_query(call.id, "🔍 Enter ID or @username...")
                bot.send_message(chat_id, "🔍 ইউজারের `User ID` বা `@username` লিখুন।", parse_mode="Markdown")
            elif call.data == "sec_ban_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "BAN_USER_ID"}
                bot.answer_callback_query(call.id, "🚫 Enter User ID to ban...")
                bot.send_message(chat_id, "🚫 যে ইউজারকে ব্যান করবেন তার `User ID` লিখুন।", parse_mode="Markdown")
            elif call.data == "sec_unban_user":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "UNBAN_USER_ID"}
                bot.answer_callback_query(call.id, "✅ Enter User ID to unban...")
                bot.send_message(chat_id, "✅ যে ইউজারকে আনব্যান করবেন তার `User ID` লিখুন।", parse_mode="Markdown")
            elif call.data == "sec_gift_create":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "GIFT_CREATE_CODE"}
                bot.answer_callback_query(call.id, "🎁 Create Gift Code...")
                bot.send_message(chat_id, "🎁 নতুন গিফট কোড নাম লিখুন (যেমন: `WIN50`)।", parse_mode="Markdown")
            elif call.data == "sec_gift_list":
                bot.answer_callback_query(call.id, "📋 Loading Gift Codes...")
                bot.send_message(chat_id, build_gift_codes_list_text(), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_gift_del":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "GIFT_DELETE_CODE"}
                bot.answer_callback_query(call.id, "🗑️ Delete Gift Code...")
                bot.send_message(chat_id, "🗑️ যে গিফট কোড ডিলিট করবেন সেটি লিখুন:\n\n" + build_gift_codes_list_text(), parse_mode="Markdown")
            elif call.data == "sec_adj_coins":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADJUST_COINS_UID"}
                bot.answer_callback_query(call.id, "🪙 Adjust Coins...")
                bot.send_message(chat_id, "🪙 যার কয়েন বদলাবেন তার `User ID` লিখুন।", parse_mode="Markdown")
            elif call.data == "sec_pending_reqs":
                bot.answer_callback_query(call.id, "📥 Loading requests...")
                send_pending_requests_to_admin(chat_id)
            elif call.data == "sec_broadcast":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "BROADCAST_MSG"}
                bot.answer_callback_query(call.id, "📢 Type broadcast...")
                bot.send_message(chat_id, "📢 সকল ইউজারকে পাঠানোর নোটিস লিখুন।", parse_mode="Markdown")
            elif call.data == "sec_reset_stats":
                reset_all_stats()
                bot.answer_callback_query(call.id, "♻️ Stats reset!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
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
                bonus_note = " 🎁 *(+50 রেফার বোনাস সেন্ড হয়েছে!)*" if got_bonus else ""
                send_single_short_welcome(chat_id, user_id, bonus_note=bonus_note)
            else:
                bot.answer_callback_query(
                    call.id,
                    "❌ আগে চ্যানেলে জয়েন করে ভেরিফাই করুন!",
                    show_alert=True
                )
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data == "inline_sub_menu":
            bot.answer_callback_query(call.id, "💎 Subscription Plans...")
            bot.send_message(
                chat_id,
                build_premium_plans_text(user_id),
                parse_mode="Markdown",
                reply_markup=get_subscription_plans_markup()
            )

        elif call.data == "inline_buy_coins":
            bot.answer_callback_query(call.id, "💳 Buy Coins...")
            start_buy_coins_flow(chat_id, user_id)

        elif call.data == "inline_gift":
            bot.answer_callback_query(call.id, "🎁 Gift Code...")
            prompt_user_gift_code(chat_id, user_id)

        elif call.data == "inline_support":
            bot.answer_callback_query(call.id, "📞 Support...")
            bot.send_message(chat_id, build_admin_support_message(user_id), parse_mode="Markdown", reply_markup=get_support_markup())

        elif call.data == "user_add_own_channel":
            _, active, _, plan_title, max_ch, owned, _ = get_user_subscription_info(user_id)
            if not active:
                bot.answer_callback_query(call.id, "🔒 আগে Subscription কিনুন!", show_alert=True)
                bot.send_message(chat_id, build_premium_plans_text(user_id), parse_mode="Markdown", reply_markup=get_subscription_plans_markup())
                return
            if len(owned) >= max_ch and max_ch < 999999:
                bot.answer_callback_query(call.id, f"⚠️ {plan_title} লিমিট ({max_ch} চ্যানেল) পূর্ণ!", show_alert=True)
                return
            with state_lock:
                admin_input_sessions[user_id] = {"action": "USER_ADD_CHANNEL"}
            bot.answer_callback_query(call.id, "➕ Send your -100 Channel ID")
            bot.send_message(
                chat_id,
                "➕ *Add Your Own Channel*\n"
                "১. আপনার চ্যানেলে এই বটকে **Admin / Member** হিসেবে অ্যাড করুন।\n"
                "২. এবার আপনার চ্যানেলের `-100` দিয়ে শুরু হওয়া **Channel ID** লিখে পাঠান।",
                parse_mode="Markdown"
            )

        elif call.data == "user_start_pred_menu":
            _, active, _, plan_title, _, owned, _ = get_user_subscription_info(user_id)
            if not active:
                bot.answer_callback_query(call.id, "🔒 আগে Subscription কিনুন!", show_alert=True)
                return
            if not owned:
                bot.answer_callback_query(call.id, "➕ আগে Add Your Own Channel করুন!", show_alert=True)
                return
            with state_lock:
                for cid in owned:
                    user_channel_running[cid] = True
            bot.answer_callback_query(call.id, "🚀 Channel Prediction Started!")
            bot.send_message(
                chat_id,
                f"🚀 *Prediction Started!* ({plan_title}) — আপনার চ্যানেলে সিগন্যাল চালু হয়েছে!",
                parse_mode="Markdown",
                reply_markup=get_active_subscriber_channel_markup(user_id)
            )

        elif call.data and call.data.startswith("user_start_ch_"):
            target_cid = call.data.replace("user_start_ch_", "", 1)
            _, active, _, _, _, owned, _ = get_user_subscription_info(user_id)
            if active and target_cid in owned:
                with state_lock:
                    user_channel_running[target_cid] = True
                bot.answer_callback_query(call.id, f"🚀 Started {target_cid}")
                bot.send_message(
                    chat_id,
                    f"🚀 *Prediction Started* for `{target_cid}`!",
                    parse_mode="Markdown",
                    reply_markup=get_active_subscriber_channel_markup(user_id)
                )

        elif call.data and call.data.startswith("user_stop_ch_"):
            target_cid = call.data.replace("user_stop_ch_", "", 1)
            _, _, _, _, _, owned, _ = get_user_subscription_info(user_id)
            if target_cid in owned:
                with state_lock:
                    user_channel_running[target_cid] = False
                bot.answer_callback_query(call.id, f"🔴 Stopped {target_cid}")
                bot.send_message(
                    chat_id,
                    f"🔴 *Prediction Stopped* for `{target_cid}`!",
                    parse_mode="Markdown",
                    reply_markup=get_active_subscriber_channel_markup(user_id)
                )

        elif call.data and call.data.startswith("sub_buy_"):
            p_key = call.data.replace("sub_buy_", "", 1)
            _purchase_subscription_plan(call, p_key)

    except Exception as cb_err:
        logging.error(f"Callback error: {cb_err}")


# ==========================================
# TELEGRAM POLLING (INSTANT START & 409-SAFE)
# ==========================================

def start_telegram_polling():
    logging.info("Telegram polling thread started immediately.")
    conflict_wait = 6
    while True:
        try:
            reset_webhook_cleanly()
            bot.infinity_polling(
                timeout=15,
                long_polling_timeout=10,
                skip_pending=False,
                allowed_updates=[
                    "message",
                    "callback_query",
                    "chat_member",
                    "my_chat_member",
                    "channel_post",
                    "chat_join_request",
                ]
            )
            conflict_wait = 6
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
                free_on = bool(free_signal_mode_enabled) and (not _is_free_target_reached_locked())
                has_sub_channels = len(_get_running_subscriber_channels_locked()) > 0
                has_free_users = free_on and any(
                    uid not in banned_users and not is_admin_user(type("U", (), {"id": uid, "username": user_usernames.get(uid, "")})())
                    for uid in all_known_users
                )
                has_active_groups = len(_get_active_groups_locked()) > 0

            if not engine_on or (not has_sub_channels and not has_free_users and not has_active_groups):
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
                        record_outcome(is_win)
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
                fatal_err
            )
            time.sleep(3)
