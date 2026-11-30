import os
import time
import logging
import threading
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

# Paid Guaranteed WIN packages (coins -> guaranteed WIN count)
PAID_WIN_PACKAGES = {
    "win_5": {"wins": 5, "cost": 50, "title": "5 Guaranteed WIN Signals"},
    "win_10": {"wins": 10, "cost": 100, "title": "10 Guaranteed WIN Signals"},
    "win_20": {"wins": 20, "cost": 180, "title": "20 Guaranteed WIN Signals"},
}

# Private channel invite link & ID (for private bot users ONLY)
FORCE_CHANNEL_URL = "https://t.me/+KiTyaxnZGzs5NTNl"
FORCE_CHANNEL_ID = ""  # Auto-detected when bot is Admin or receives join request/post
ENABLE_PRIVATE_CHANNEL_LOCK = True

REFERRAL_REWARD_COINS = 50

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
    """Generates a clean display name/username from Telegram user object automatically."""
    if not user:
        return "বন্ধু"
    first = (getattr(user, "first_name", None) or "").strip()
    last = (getattr(user, "last_name", None) or "").strip()
    username = (getattr(user, "username", None) or "").strip().lstrip("@")

    full_name = f"{first} {last}".strip()
    if full_name and username:
        return f"{full_name} (@{username})"
    if full_name:
        return full_name
    if username:
        return f"@{username}"
    return f"User {getattr(user, 'id', '')}".strip()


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

# Public slash commands only (secret admin command is completely hidden)
try:
    bot.set_my_commands([
        types.BotCommand("start", "Welcome & verify channel"),
        types.BotCommand("refer", "Get referral link & earn 50 coins"),
        types.BotCommand("coins", "Check coin balance & paid WIN credits"),
        types.BotCommand("buycoins", "Buy coins via Bkash (100 = 10 Taka)"),
        types.BotCommand("support", "Contact admin support"),
        types.BotCommand("stats", "Show live signal stats"),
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
        self.wfile.write(b"Mahadi NX DRK Paid Signal Bot is running 24/7!")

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
# GLOBAL STATE, WALLET, GROUPS & TARGETS
# ==========================================
state_lock = threading.Lock()
last_processed_issue = None
last_history_count = 0
last_history_cache = []
pending_prediction = None
pending_confidence = 78
target_issue = None

detected_channel_id = str(FORCE_CHANNEL_ID).strip() if FORCE_CHANNEL_ID else ""

# Market mode: "AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"
forced_market_mode = "AUTO"
active_market_mode = "AUTO"
last_market_tag = "Smart Hybrid"

# Signal & streak statistics
total_signals = 0
total_wins = 0
total_losses = 0
current_win_streak = 0
current_loss_streak = 0
highest_win_streak = 0
highest_loss_streak = 0

# Verified private user IDs & cached user display names
verified_private_users = set()
join_requested_users = set()
for aid in ADMIN_IDS:
    verified_private_users.add(int(aid))

user_display_names = {}      # {user_id_int: str}

# Referral & Paid Coin Economy state
user_coins = {}              # {user_id_int: int}
user_paid_wins = {}          # {user_id_int: int} remaining guaranteed WIN signals
user_paid_active = {}        # {user_id_int: bool} active guaranteed-WIN pack
pending_referrer_of = {}     # {referred_user_id_int: referrer_user_id_int}
rewarded_referrals = set()   # set of referred_user_id_int already rewarded
user_refer_count = {}        # {referrer_user_id_int: int}

# Step-by-step coin purchase flow
coin_buy_sessions = {}       # {user_id_int: dict}
pending_coin_requests = {}   # {req_id_str: dict}
coin_req_counter = 0

# Admin interactive flows:
# action: "ADD_GROUP" | "REMOVE_GROUP" | "SET_TARGET_GROUP" | "SET_TARGET_WINS"
admin_input_sessions = {}    # {admin_uid: dict}

# Admin-only signal broadcast control (NO free signal for normal users)
admin_signal_broadcast_enabled = False
managed_group_ids = []       # ordered list of "-100..." group/channel IDs
admin_signal_chats = set()   # active admin/group signal target chats

# Per-group target & session tracker:
# {group_id_str: {
#   "target_wins": int or None,
#   "wins": int,
#   "losses": int,
#   "signals_sent": int,
#   "active_signal_counted": bool,
#   "current_loss_step": int,
#   "max_loss_step": int,
#   "status": "RUNNING" | "ACHIEVED" | "STOPPED"
# }}
group_target_sessions = {}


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
    admin_signal_chats.add(_gid0)
    _ensure_group_session_locked(_gid0)

for aid in ADMIN_IDS:
    admin_signal_chats.add(str(aid).strip())


def register_user_identity(user):
    if not user or not getattr(user, "id", None):
        return
    uid = int(user.id)
    disp = format_user_display_name(user)
    with state_lock:
        user_display_names[uid] = disp
        if is_admin_user(user):
            verified_private_users.add(uid)
            admin_signal_chats.add(str(uid))
        if uid not in user_coins:
            user_coins[uid] = 0
        if uid not in user_paid_wins:
            user_paid_wins[uid] = 0
        if uid not in user_paid_active:
            user_paid_active[uid] = False
        if uid not in user_refer_count:
            user_refer_count[uid] = 0


def ensure_user_wallet(user_id):
    uid = int(user_id)
    with state_lock:
        if uid not in user_display_names:
            user_display_names[uid] = f"User {uid}"
        if uid not in user_coins:
            user_coins[uid] = 0
        if uid not in user_paid_wins:
            user_paid_wins[uid] = 0
        if uid not in user_paid_active:
            user_paid_active[uid] = False
        if uid not in user_refer_count:
            user_refer_count[uid] = 0


def get_user_name(user_id):
    uid = int(user_id)
    with state_lock:
        return user_display_names.get(uid, f"User {uid}")


def get_user_wallet(user_id):
    ensure_user_wallet(user_id)
    uid = int(user_id)
    with state_lock:
        return (
            user_coins.get(uid, 0),
            user_paid_wins.get(uid, 0),
            user_refer_count.get(uid, 0),
            bool(user_paid_active.get(uid, False)),
        )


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
        if referrer_id and int(referrer_id) != ref_uid:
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
                "🎉 *দারুণ খবর! নতুন রেফার বোনাস যুক্ত হয়েছে!*\n"
                f"• *Referred Friend:* `{ref_name}`\n"
                f"• *Bonus:* `+{REFERRAL_REWARD_COINS} Coins`\n"
                f"• *New Balance:* `{new_bal} Coins`",
                parse_mode="Markdown",
                reply_markup=get_user_reply_keyboard()
            )
        except Exception:
            pass
    return awarded


# ==========================================
# USER KEYBOARD & SUPPORT (NO FREE SIGNAL)
# ==========================================

def get_user_reply_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("💳 Buy Coins"),
        types.KeyboardButton("💎 Paid WIN Packs"),
    )
    kb.add(
        types.KeyboardButton("🪙 My Coins"),
        types.KeyboardButton("🔗 Get Refer Link"),
    )
    kb.add(
        types.KeyboardButton("🆘 Admin Support"),
        types.KeyboardButton("📊 Stats"),
    )
    return kb


def get_paid_packs_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("⚡ 5 Guaranteed WIN Signals — 50 Coins", callback_data="unlock_win_5"),
        types.InlineKeyboardButton("🔥 10 Guaranteed WIN Signals — 100 Coins", callback_data="unlock_win_10"),
        types.InlineKeyboardButton("👑 20 Guaranteed WIN Signals — 180 Coins", callback_data="unlock_win_20"),
        types.InlineKeyboardButton("💳 Buy Coins (100 Coins = 10 Taka)", callback_data="inline_buy_coins"),
    )
    return markup


def get_welcome_inline_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("💳 Buy Coins", callback_data="inline_buy_coins"),
        types.InlineKeyboardButton("💎 Paid WIN Packs", callback_data="inline_paid_packs"),
        types.InlineKeyboardButton("🔗 Get Refer Link", callback_data="inline_refer"),
        types.InlineKeyboardButton("🆘 Admin Support", callback_data="inline_support"),
    )
    return markup


def get_support_markup():
    clean_user = SUPPORT_USERNAME.lstrip("@")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"📩 Contact {SUPPORT_USERNAME}", url=f"https://t.me/{clean_user}")
    )
    return markup


def get_admin_request_markup(req_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Approve (+Coins)", callback_data=f"adm_app_{req_id}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"adm_rej_{req_id}"),
    )
    return markup


def get_secret_admin_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("➕ Add Group (-100)", callback_data="sec_add_group"),
        types.InlineKeyboardButton("➖ Remove Group (-100)", callback_data="sec_rem_group"),
        types.InlineKeyboardButton("🎯 Set Group Target WIN", callback_data="sec_set_target"),
        types.InlineKeyboardButton("📊 Group Targets Status", callback_data="sec_grp_targets"),
        types.InlineKeyboardButton("📋 Group List", callback_data="sec_list_groups"),
        types.InlineKeyboardButton("📥 Pending Requests", callback_data="sec_pending_reqs"),
        types.InlineKeyboardButton("🟢 Signal ON (Admin)", callback_data="sec_sig_on"),
        types.InlineKeyboardButton("🔴 Signal OFF (Admin)", callback_data="sec_sig_off"),
        types.InlineKeyboardButton("📡 Force Signal Now", callback_data="sec_force_sig"),
        types.InlineKeyboardButton("♻️ Reset Stats", callback_data="sec_reset_stats"),
    )
    return markup


def build_admin_support_message(user_id=None):
    name_line = f"👋 প্রিয় *{get_user_name(user_id)}*,\n" if user_id else "👋 প্রিয় বন্ধু,\n"
    return (
        "╔══════════════════════════════╗\n"
        "        🆘 *ADMIN SUPPORT CENTER* 🆘\n"
        "╚══════════════════════════════╝\n\n"
        f"{name_line}"
        "যেকোনো সমস্যায় নিচে দেওয়া ইউজার নেমে *সমস্যাটির স্ক্রিনশট নিয়ে যোগাযোগ করুন*:\n\n"
        f"👉 *Support Username:* `{SUPPORT_USERNAME}`\n\n"
        "📌 *দ্রুত সমাধানের ফ্রেন্ডলি টিপস:*\n"
        "• পেমেন্ট বা কয়েন সংক্রান্ত বিষয়ে লেনদেনের স্ক্রিনশট ও নাম্বার পাঠান।\n"
        "• অন্য যেকোনো সমস্যার স্পষ্ট স্ক্রিনশটসহ মেসেজ দিন—আমরা আনন্দের সাথে সাহায্য করব।"
    )


# ==========================================
# PRIVATE CHANNEL LOCK & JOIN-REQUEST VERIFY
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
                logging.info(f"Auto-detected private channel ID: {detected_channel_id}")


def get_effective_channel_id():
    with state_lock:
        if detected_channel_id:
            return detected_channel_id
    cfg = str(FORCE_CHANNEL_ID or "").strip()
    return cfg if cfg else None


def is_private_user_verified(user_obj_or_id):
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
    if not ch_id:
        return False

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
        return False
    except ApiTelegramException as e:
        logging.warning(f"Channel check error for user {uid} on {ch_id}: {e}")
        return False
    except Exception as e:
        logging.warning(f"Unexpected channel check error: {e}")
        return False


def get_lock_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    ch_url = FORCE_CHANNEL_URL if FORCE_CHANNEL_URL else "https://t.me/+KiTyaxnZGzs5NTNl"
    markup.add(
        types.InlineKeyboardButton("📢 প্রাইভেট চ্যানেল জয়েন / রিকোয়েস্ট করুন", url=ch_url),
        types.InlineKeyboardButton("✅ ভেরিফাই করুন", callback_data="verify_channel"),
    )
    return markup


def send_lock_prompt(chat_id, user_name="বন্ধু", reply_to_msg=None):
    text = (
        "╔══════════════════════════════╗\n"
        "     🔒 *NX DARK™ ACCESS VERIFY* 🔒\n"
        "╚══════════════════════════════╝\n\n"
        f"👋 হ্যালো *{user_name}*! কেমন আছেন?\n"
        "আমাদের প্রিমিয়াম সিস্টেমে যুক্ত হতে নিচের *প্রাইভেট চ্যানেলটি জয়েন বা জয়েন রিকোয়েস্ট পাঠিয়ে ভেরিফাই ক্লিক করুন*।\n\n"
        "✨ ভেরিফাই হলেই আপনার ৩ ধাপের ফ্রেন্ডলি ওয়েলকাম গাইড ও পেইড প্যানেল খুলে যাবে।"
    )
    if reply_to_msg is not None:
        bot.reply_to(reply_to_msg, text, parse_mode="Markdown", reply_markup=get_lock_markup())
    else:
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=get_lock_markup())


def check_access_allowed(message_or_call, is_callback=False):
    if is_callback:
        chat = message_or_call.message.chat if message_or_call.message else None
        user_obj = message_or_call.from_user
        user_id = int(user_obj.id)
        register_user_identity(user_obj)
        chat_id = chat.id if chat else user_id
        if chat and chat.type in ("group", "supergroup", "channel"):
            return True
        if is_private_user_verified(user_obj):
            return True
        bot.answer_callback_query(
            message_or_call.id,
            "🔒 আগে চ্যানেল জয়েন বা রিকোয়েস্ট পাঠিয়ে ভেরিফাই করুন!",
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
        if is_private_user_verified(user_obj):
            return True
        send_lock_prompt(msg.chat.id, user_name=format_user_display_name(user_obj), reply_to_msg=msg)
        return False


# ==========================================
# 3-PART FRIENDLY WELCOME, COINS & ADMIN UI
# ==========================================

def send_three_part_welcome(chat_id, user_id, bonus_note=""):
    name = get_user_name(user_id)
    coins, paid_wins, ref_cnt, is_active = get_user_wallet(user_id)
    pack_status = f"🟢 ACTIVE (`{paid_wins}` WIN left)" if is_active and paid_wins > 0 else "⚪ No Active Paid Pack"

    # 1st Message: Friendly Welcome Message with user's name/username
    msg_1 = (
        "╔══════════════════════════════╗\n"
        "     🌟 *1/3 • WELCOME FRIEND* 🌟\n"
        "╚══════════════════════════════╝\n\n"
        f"👋 আন্তরিক স্বাগতম, *{name}*!{bonus_note}\n"
        "মাহাদি এনএক্স ডিআরকে প্রিমিয়াম পরিবারে আপনাকে পেয়ে আমরা অনেক খুশি।"
    )

    # 2nd Message: Core Paid System & Coin Info
    msg_2 = (
        "╔══════════════════════════════╗\n"
        "      💎 *2/3 • MAIN SYSTEM* 💎\n"
        "╚══════════════════════════════╝\n\n"
        "📌 *মূল নিয়মাবলি ও কয়েন তথ্য:*\n"
        "• এই বটে *কোনো ফ্রি সিগন্যাল নেই*; শুধুমাত্র *পেইড Guaranteed WIN সিগন্যাল* দেওয়া হয়।\n"
        f"• *Coin Rate:* `100 Coins = 10 Taka`\n"
        f"• *Bkash Number:* `{BKASH_NUMBER}`\n"
        f"• *Refer Bonus:* প্রতি সফল রেফারে `+{REFERRAL_REWARD_COINS} Coins`\n\n"
        "💼 *আপনার অ্যাকাউন্ট:*\n"
        f"• *Coins:* `{coins}`  |  *Refers:* `{ref_cnt}`\n"
        f"• *Paid WIN Pack:* {pack_status}"
    )

    # 3rd Message: Loss Protection, Friendly Tips & Support
    msg_3 = (
        "╔══════════════════════════════╗\n"
        "    🛡️ *3/3 • PRO TIPS & HELP* 🛡️\n"
        "╚══════════════════════════════╝\n\n"
        "✨ *আপনার বাড়তি সুবিধা:*\n"
        "• *Loss Protection:* Guaranteed WIN প্যাক নিলে **লস হলে ক্রেডিট কাটে না**; শুধু **WIN** হলেই ১ করে কমে।\n"
        "• *Easy Buy:* `💳 Buy Coins` চাপুন, কয়েন অ্যামাউন্ট লিখুন, স্ক্রিনশট ও নাম্বার দিন।\n"
        f"• *Friendly Support:* যেকোনো সমস্যায় স্ক্রিনশট নিয়ে `{SUPPORT_USERNAME}`-এ যোগাযোগ করুন।"
    )

    bot.send_message(chat_id, msg_1, parse_mode="Markdown", reply_markup=get_user_reply_keyboard())
    bot.send_message(chat_id, msg_2, parse_mode="Markdown")
    bot.send_message(chat_id, msg_3, parse_mode="Markdown", reply_markup=get_welcome_inline_markup())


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
        "╔══════════════════════════════╗\n"
        "          💳 *BUY COINS (BKASH)* 💳\n"
        "╚══════════════════════════════╝\n\n"
        f"👤 *Friend:* `{name}`\n"
        f"📱 *Bkash Number:* `{BKASH_NUMBER}`\n"
        f"💰 *Price Rate:* `100 Coins = 10 Taka`\n\n"
        "👉 *এন্টার অ্যামাউন্ট:* আপনি কত কয়েন নিতে চান, সেই অ্যামাউন্ট লিখে পাঠিয়ে দিন (যেমন: `100`, `200`, `500`)।"
    )
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


def build_paid_packs_text(user_id):
    name = get_user_name(user_id)
    coins, paid_wins, _, is_active = get_user_wallet(user_id)
    status_lbl = "🟢 ACTIVE" if is_active and paid_wins > 0 else "⚪ INACTIVE"
    return (
        "╔══════════════════════════════╗\n"
        "      💎 *PAID GUARANTEED WIN PACKS* 💎\n"
        "╚══════════════════════════════╝\n\n"
        f"👤 *Friend:* `{name}`\n"
        f"🪙 *Available Coins:* `{coins} Coins`\n"
        f"🏆 *Guaranteed WIN Left:* `{paid_wins}` (`{status_lbl}`)\n"
        f"💰 *Coin Rate:* `100 Coins = 10 Taka`\n"
        f"📱 *Bkash Number:* `{BKASH_NUMBER}`\n\n"
        "📦 *পেইড প্যাকেজসমূহ:*\n"
        "• *5 Guaranteed WIN Signals* → `50 Coins`\n"
        "• *10 Guaranteed WIN Signals* → `100 Coins`\n"
        "• *20 Guaranteed WIN Signals* → `180 Coins`\n\n"
        "💡 *নিয়ম:* লস হলে আপনার Guaranteed WIN ক্রেডিট **কমবে না**। শুধুমাত্র **WIN** হলেই ক্রেডিট `1` করে কমবে; সব WIN পূর্ণ হলে প্যাকেজ শেষ হবে।"
    )


def build_wallet_and_refer_text(user_id):
    name = get_user_name(user_id)
    coins, paid_wins, ref_cnt, _ = get_user_wallet(user_id)
    link = build_refer_link(user_id)
    return (
        "╔══════════════════════════════╗\n"
        "      🔗 *REFER & EARN 50 COINS* 🔗\n"
        "╚══════════════════════════════╝\n\n"
        f"👤 *Friend:* `{name}`\n"
        f"🪙 *Your Balance:* `{coins} Coins`\n"
        f"💎 *Guaranteed WIN Left:* `{paid_wins}`\n"
        f"👥 *Verified Referrals:* `{ref_cnt}`\n\n"
        "📌 *আপনার রেফার লিংক:*\n"
        f"`{link}`\n\n"
        "• লিংকে ক্লিক করে নতুন বন্ধু চ্যানেলে জয়েন বা রিকোয়েস্ট দিয়ে ভেরিফাই করলেই আপনি পাবেন *+50 Coins*!"
    )


def build_group_list_text():
    with state_lock:
        grp_list = list(managed_group_ids)
    if not grp_list:
        return "📭 বর্তমানে কোনো `-100` গ্রুপ চ্যাট আইডি যুক্ত নেই। *➕ Add Group (-100)* চাপুন।"
    lines = [
        "╔══════════════════════════════╗",
        "      📋 *MANAGED GROUP IDS* 📋",
        "╚══════════════════════════════╝",
    ]
    for idx, gid in enumerate(grp_list, start=1):
        lines.append(f"{idx}. `{gid}`")
    return "\n".join(lines)


def build_group_targets_report_text():
    with state_lock:
        grp_list = list(managed_group_ids)
        sessions_copy = {k: dict(v) for k, v in group_target_sessions.items()}

    if not grp_list:
        return "📭 কোনো গ্রুপ যুক্ত নেই। প্রথমে *➕ Add Group (-100)* দিয়ে গ্রুপ যুক্ত করুন।"

    lines = [
        "╔══════════════════════════════╗",
        "     🎯 *GROUP TARGETS & STATS* 🎯",
        "╚══════════════════════════════╝",
    ]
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
            f"\n*Group {idx}:* `{gid}`\n"
            f"• *Status:* `{st}` | *Target:* `{t_disp}`\n"
            f"• *Signals:* `{sig_cnt}` | *WIN:* `{w_cnt}` | *LOSS:* `{l_cnt}`\n"
            f"• *Under Step (Max Loss):* `{max_step}` *(Cur Step: {cur_step})*"
        )
    return "\n".join(lines)


def build_secret_admin_panel_text(admin_uid):
    admin_name = get_user_name(admin_uid)
    coins, paid_wins, ref_cnt, _ = get_user_wallet(admin_uid)
    with state_lock:
        sig_on = bool(admin_signal_broadcast_enabled)
        pending_cnt = len(pending_coin_requests)
        v_users = len(verified_private_users)
        j_reqs = len(join_requested_users)
        grp_cnt = len(managed_group_ids)
        grp_preview = ", ".join(f"`{g}`" for g in managed_group_ids) if managed_group_ids else "`None`"
        ch_id = detected_channel_id or "Auto-detecting"
    return (
        "╔══════════════════════════════╗\n"
        "       🕵️ *SECRET ADMIN PANEL* 🕵️\n"
        "╚══════════════════════════════╝\n\n"
        f"• *Admin:* `{admin_name}` (`{admin_uid}`)\n"
        f"• *Signal Engine:* `{'🟢 ON' if sig_on else '🔴 OFF'}`\n"
        f"• *Groups ({grp_cnt}):* {grp_preview}\n"
        f"• *Coins:* `{coins}` | *Paid WIN:* `{paid_wins}` | *Refers:* `{ref_cnt}`\n"
        f"• *Pending Coin Requests:* `{pending_cnt}`\n"
        f"• *Verified Users:* `{v_users}` | *Join Reqs:* `{j_reqs}`\n"
        f"• *Channel ID:* `{ch_id}`\n"
        f"• *Bkash Number:* `{BKASH_NUMBER}`\n\n"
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
            f"• *Friend:* `{r['user_name']}` (`{r['user_id']}`)\n"
            f"• *Coins:* `{r['coins']}`\n"
            f"• *Price:* `{r['bdt']:.2f} Taka`\n"
            f"• *Sender Number:* `{r['sender_number']}`"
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
        f_mode = forced_market_mode
        m_tag = last_market_tag

    decided = t_win + t_loss
    win_rate = (t_win / decided * 100.0) if decided > 0 else 0.0

    return (
        "╔══════════════════════════════╗\n"
        "        📈 *LIVE PERFORMANCE STATS* 📈\n"
        "╚══════════════════════════════╝\n"
        f"• *Engine Mode:* `{m_mode}` (`{m_tag}`) | Pref: `{f_mode}`\n"
        f"• *Total Signals:* `{t_sig}`\n"
        f"• *Total Wins:* `{t_win}`  |  *Total Losses:* `{t_loss}`\n"
        f"• *Win Accuracy:* `{win_rate:.1f}%`\n"
        f"• *Highest Win Streak:* `{h_win}` *(Current: {c_win})*\n"
        f"• *Highest Loss Streak:* `{h_loss}` *(Current: {c_loss})*"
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


def settle_paid_win_for_user(user_id, is_win):
    uid = int(user_id)
    with state_lock:
        if not user_paid_active.get(uid, False):
            return False, False, user_paid_wins.get(uid, 0), False
        rem = user_paid_wins.get(uid, 0)
        if rem <= 0:
            user_paid_active[uid] = False
            return False, False, 0, False
        if not is_win:
            return True, False, rem, False
        rem_after = rem - 1
        user_paid_wins[uid] = rem_after
        if rem_after <= 0:
            user_paid_active[uid] = False
            return True, True, 0, True
        return True, True, rem_after, False


# ==========================================
# API & 4-MARKET PATTERN ENGINE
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
            last_market_tag = "Default Flow"
            pending_confidence = 72
        return "BIG", 72, "Default Flow"

    outcomes = [determine_big_small(n) for _, n in history]
    n = len(outcomes)

    with state_lock:
        preferred = forced_market_mode

    if n < 3:
        pred = _opposite(outcomes[-1])
        with state_lock:
            active_market_mode = "ZIGZAG"
            last_market_tag = "Alternating Rhythm"
            pending_confidence = 74
        return pred, 74, "Alternating Rhythm"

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


def build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag, paid_left=0, grp_progress=None):
    period_display = format_period_display(target_issue_str)
    with state_lock:
        mode_lbl = active_market_mode
    side_badge = "🔴 *BIG*" if prediction == "BIG" else "🟢 *SMALL*"
    if paid_left > 0:
        header_badge = f"💎 *Paid WIN Left:* `{paid_left}`\n"
    elif grp_progress:
        header_badge = f"🎯 *Group Target:* `{grp_progress}`\n"
    else:
        header_badge = "👑 *Admin Signal*\n"

    return (
        "╔══════════════════════════════╗\n"
        "      🎯 *WINGO 30S PAID SIGNAL* 🎯\n"
        "╚══════════════════════════════╝\n\n"
        f"{header_badge}"
        f"🔢 *Signal:* `#{sig_num}`   |   ⚡ *Conf:* `{conf_pct}%`\n"
        f"🧠 *Pattern:* `{mode_lbl}` *({m_tag})*\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📡 *Period:* `{period_display}`\n"
        f"🎯 *Prediction:* {side_badge}\n"
        "⏳ *Status:* `Waiting for result...`\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🔮 *মাহাদি এনএক্স ডিআরকে বট*"
    )


def build_short_result_text(issue_str, is_win):
    period_display = format_period_display(issue_str)
    with state_lock:
        w_cnt = total_wins
        l_cnt = total_losses
        c_win = current_win_streak
        c_loss = current_loss_streak

    if is_win:
        return f"✅ *WIN* | Period `{period_display}` | Win `#{w_cnt}` | Streak `{c_win}`"
    else:
        return f"❌ *LOSS* | Period `{period_display}` | Loss `#{l_cnt}` | Streak `{c_loss}`"


def build_group_target_completed_report(gid, session_snap):
    t_win = session_snap.get("target_wins", 0)
    w_cnt = session_snap.get("wins", 0)
    l_cnt = session_snap.get("losses", 0)
    sig_cnt = session_snap.get("signals_sent", 0)
    max_step = session_snap.get("max_loss_step", 0)

    return (
        "╔══════════════════════════════╗\n"
        "   🏆 *TARGET ACHIEVED — SESSION DONE* 🏆\n"
        "╚══════════════════════════════╝\n\n"
        f"📌 *Group ID:* `{gid}`\n"
        f"🎯 *Target WIN:* `{t_win}`\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📡 *Total Signals:* `{sig_cnt}`\n"
        f"✅ *Total Wins:* `{w_cnt}`\n"
        f"❌ *Total Losses:* `{l_cnt}`\n"
        "🏁 *Result:* *TARGET ACHIEVED — BOT STOPPED FOR GROUP*\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🛡️ *Under Step (Sure Profit):* `{max_step}` Loss Step\n"
        "✨ নির্ধারিত টার্গেট WIN পূর্ণ হওয়ায় এই গ্রুপে সিগন্যাল অটো বন্ধ করা হয়েছে।"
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


def send_signal_to_chat(chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag, paid_left=0, grp_progress=None):
    cid = str(chat_id).strip()
    message = build_signal_text(
        target_issue_str, prediction, sig_num, conf_pct, m_tag,
        paid_left=paid_left, grp_progress=grp_progress
    )
    return _safe_send_message(cid, message)


def _get_active_groups_locked():
    active_grps = []
    for gid in managed_group_ids:
        s = _ensure_group_session_locked(gid)
        if s.get("status", "RUNNING") == "RUNNING":
            active_grps.append(gid)
    return active_grps


def send_instant_signal_to_group(gid, force_count=True):
    g = str(gid).strip()
    history = fetch_history()
    if not history:
        _safe_send_message(g, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না, একটু পর আবার চেষ্টা করুন।")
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

    return send_signal_to_chat(g, next_issue, pred, sig_num, conf_pct, m_tag, paid_left=0, grp_progress=prog)


def broadcast_paid_and_admin_signals(target_issue_str, prediction, conf_pct, m_tag):
    """
    Sends signals ONLY when admin enabled signal engine, and ONLY to:
    1) RUNNING managed -100 groups & admin chats, and
    2) Users who have an ACTIVE paid Guaranteed WIN pack.
    Zero free signals are sent to non-paying users.
    """
    global total_signals
    with state_lock:
        if not admin_signal_broadcast_enabled:
            return
        active_grps = _get_active_groups_locked()
        admin_only_chats = [c for c in admin_signal_chats if not str(c).startswith("-100")]
        paid_users = [
            uid for uid, act in user_paid_active.items()
            if act and user_paid_wins.get(uid, 0) > 0 and uid in verified_private_users
        ]
        if not active_grps and not admin_only_chats and not paid_users:
            return
        total_signals += 1
        sig_num = total_signals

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
        send_signal_to_chat(gid, target_issue_str, prediction, g_sig_num, conf_pct, m_tag, paid_left=0, grp_progress=prog)

    for cid in admin_only_chats:
        send_signal_to_chat(cid, target_issue_str, prediction, sig_num, conf_pct, m_tag, paid_left=0)

    for uid in paid_users:
        if str(uid) in admin_only_chats:
            continue
        _, rem_wins, _, act = get_user_wallet(uid)
        if act and rem_wins > 0:
            send_signal_to_chat(uid, target_issue_str, prediction, sig_num, conf_pct, m_tag, paid_left=rem_wins)


def broadcast_results_for_active_recipients(issue_str, is_win):
    completed_reports = []
    with state_lock:
        if not admin_signal_broadcast_enabled:
            return
        active_grps = _get_active_groups_locked()
        admin_only_chats = [c for c in admin_signal_chats if not str(c).startswith("-100")]
        paid_users = [
            uid for uid, act in user_paid_active.items()
            if act and user_paid_wins.get(uid, 0) > 0 and uid in verified_private_users
        ]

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

    for cid in admin_only_chats:
        _safe_send_message(cid, short_msg)

    for uid in paid_users:
        if str(uid) in admin_only_chats:
            continue
        _safe_send_message(uid, short_msg)
        had_tier, deducted_now, rem_left, just_finished = settle_paid_win_for_user(uid, is_win)
        if had_tier:
            if not is_win:
                _safe_send_message(
                    uid,
                    f"🛡️ *Guaranteed WIN Protected:* Loss did not reduce your credit (`{rem_left} WIN left`)."
                )
            elif deducted_now and just_finished:
                _safe_send_message(
                    uid,
                    "🏁 *Guaranteed WIN Pack Finished!* আপনার সব Guaranteed WIN সিগন্যাল সম্পন্ন হয়েছে।"
                )
            elif deducted_now:
                _safe_send_message(
                    uid,
                    f"💎 *WIN Counted!* Guaranteed WIN remaining: `{rem_left}`"
                )


def send_admin_instant_signal(chat_id):
    history = fetch_history()
    if not history:
        _safe_send_message(chat_id, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না, একটু পর আবার চেষ্টা করুন।")
        return

    issue_number, _ = history[-1]
    next_issue = get_next_issue_str(issue_number)
    pred, conf_pct, m_tag = analyze_patterns(history)

    with state_lock:
        cur_sig_num = total_signals if total_signals > 0 else 1

    send_signal_to_chat(chat_id, next_issue, pred, cur_sig_num, conf_pct, m_tag, paid_left=0)


# ==========================================
# SECRET ADMIN, BUY FLOW & USER HANDLERS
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
    """Spaceless secret admin command /admnmahadi22110 gated to ADMIN_IDS or @NX_DRK_ONR."""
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

    bot.reply_to(
        message,
        build_secret_admin_panel_text(uid),
        parse_mode="Markdown",
        reply_markup=get_secret_admin_markup()
    )


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    user_obj = message.from_user
    uid = int(user_obj.id) if user_obj else int(message.chat.id)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    register_user_identity(user_obj)

    if is_group:
        cid_str = str(message.chat.id).strip()
        if cid_str.startswith("-100"):
            with state_lock:
                if cid_str not in managed_group_ids:
                    managed_group_ids.append(cid_str)
                admin_signal_chats.add(cid_str)
                _ensure_group_session_locked(cid_str)
        if is_admin_user(user_obj):
            bot.reply_to(
                message,
                f"👋 স্বাগতম অ্যাডমিন *{format_user_display_name(user_obj)}*! গ্রুপ `{cid_str}` সিগন্যাল লিস্টে যুক্ত হয়েছে।",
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
    bonus_note = "\n🎁 *রেফারার বন্ধুকে +50 Coins বোনাস পাঠানো হয়েছে!*" if got_bonus else ""
    send_three_part_welcome(message.chat.id, uid, bonus_note=bonus_note)


@bot.message_handler(commands=["support"])
def handle_support_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    if not check_access_allowed(message, is_callback=False):
        return
    bot.reply_to(
        message,
        build_admin_support_message(uid),
        parse_mode="Markdown",
        reply_markup=get_support_markup()
    )


@bot.message_handler(commands=["refer"])
def handle_refer_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    if not check_access_allowed(message, is_callback=False):
        return
    bot.reply_to(message, build_wallet_and_refer_text(uid), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


@bot.message_handler(commands=["coins"])
def handle_coins_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    if not check_access_allowed(message, is_callback=False):
        return
    coins, paid_wins, ref_cnt, is_active = get_user_wallet(uid)
    bot.reply_to(
        message,
        f"👤 *Friend:* `{get_user_name(uid)}`\n"
        f"🪙 *Coins:* `{coins}`  |  💎 *Paid WIN Left:* `{paid_wins}` (`{'ACTIVE' if is_active and paid_wins > 0 else 'INACTIVE'}`)\n"
        f"👥 *Refers:* `{ref_cnt}`  |  💰 *Rate:* `100 Coins = 10 Taka`",
        parse_mode="Markdown",
        reply_markup=get_user_reply_keyboard()
    )


@bot.message_handler(commands=["buycoins"])
def handle_buycoins_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    if not check_access_allowed(message, is_callback=False):
        return
    start_buy_coins_flow(message.chat.id, uid)


@bot.message_handler(commands=["stats"])
def handle_stats_cmd(message):
    if message.chat and message.chat.type != "private":
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
    register_user_identity(message.from_user)
    if not check_access_allowed(message, is_callback=False):
        return
    bot.reply_to(message, format_stats_block(), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())


@bot.message_handler(content_types=["photo"])
def handle_photo_for_coin_buy(message):
    if message.chat and message.chat.type != "private":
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

    bot.reply_to(
        message,
        "✅ *স্ক্রিনশট সুন্দরভাবে গ্রহণ করা হয়েছে!*\n\n"
        "👉 এখন *আপনার নাম্বারটি দিন* (যে নাম্বার থেকে টাকা পাঠিয়েছেন বা যোগাযোগ নাম্বার)।",
        parse_mode="Markdown",
        reply_markup=get_user_reply_keyboard()
    )


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_text_and_menu(message):
    global admin_signal_broadcast_enabled
    if message.chat and message.chat.type != "private":
        return
    txt = (message.text or "").strip()
    user_obj = message.from_user
    uid = int(user_obj.id) if user_obj else int(message.chat.id)
    register_user_identity(user_obj)

    # Admin interactive flows: ADD_GROUP, REMOVE_GROUP, SET_TARGET_GROUP, SET_TARGET_WINS
    if is_admin_user(user_obj):
        with state_lock:
            adm_sess = admin_input_sessions.get(uid)

        if adm_sess:
            act = adm_sess.get("action")

            if act == "ADD_GROUP":
                cand = txt.strip()
                if not cand.startswith("-100") or not cand[4:].isdigit():
                    bot.reply_to(
                        message,
                        "⚠️ সঠিক গ্রুপ/চ্যাট আইডি দিন যা `-100` দিয়ে শুরু হয় (যেমন: `-1001234567890`)।",
                        parse_mode="Markdown"
                    )
                    return
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if cand not in managed_group_ids:
                        managed_group_ids.append(cand)
                    admin_signal_chats.add(cand)
                    _ensure_group_session_locked(cand)
                    admin_signal_broadcast_enabled = True

                bot.reply_to(
                    message,
                    f"✅ *গ্রুপ যুক্ত হয়েছে এবং সিগন্যাল চালু হয়েছে!*\n"
                    f"• *Group ID:* `{cand}`\n"
                    f"• *Signal Engine:* `🟢 ON`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                _safe_send_message(
                    cand,
                    "╔══════════════════════════════╗\n"
                    "    🎉 *NX DARK™ GROUP CONNECTED* 🎉\n"
                    "╚══════════════════════════════╝\n\n"
                    f"এই গ্রুপ (`{cand}`) সফলভাবে যুক্ত হয়েছে! সিগন্যাল সিস্টেম এক্টিভ।"
                )
                send_instant_signal_to_group(cand, force_count=True)
                return

            if act == "REMOVE_GROUP":
                cand = txt.strip()
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    existed = cand in managed_group_ids
                    if cand in managed_group_ids:
                        managed_group_ids.remove(cand)
                    admin_signal_chats.discard(cand)
                    group_target_sessions.pop(cand, None)

                if existed:
                    bot.reply_to(
                        message,
                        f"🗑️ *গ্রুপ রিমুভ করা হয়েছে!* (`{cand}`)",
                        parse_mode="Markdown",
                        reply_markup=get_secret_admin_markup()
                    )
                else:
                    bot.reply_to(
                        message,
                        f"⚠️ লিস্টে `{cand}` গ্রুপ আইডি পাওয়া যায়নি।",
                        parse_mode="Markdown",
                        reply_markup=get_secret_admin_markup()
                    )
                return

            if act == "SET_TARGET_GROUP":
                cand = txt.strip()
                if not cand.startswith("-100") or not cand[4:].isdigit():
                    bot.reply_to(
                        message,
                        "⚠️ অনুগ্রহ করে সঠিক `-100` গ্রুপ চ্যাট আইডি দিন (যেমন: `-1001234567890`)।",
                        parse_mode="Markdown"
                    )
                    return
                with state_lock:
                    if cand not in managed_group_ids:
                        managed_group_ids.append(cand)
                    admin_signal_chats.add(cand)
                    _ensure_group_session_locked(cand)
                    admin_input_sessions[uid] = {"action": "SET_TARGET_WINS", "gid": cand}

                bot.reply_to(
                    message,
                    f"🎯 *Group:* `{cand}`\n\n"
                    "এখন এই গ্রুপের জন্য কতগুলো **WIN** টার্গেট সেট করতে চান, সেই সংখ্যাটি লিখুন (যেমন: `5` বা `10`)।",
                    parse_mode="Markdown"
                )
                return

            if act == "SET_TARGET_WINS":
                cleaned = txt.replace(",", "").strip()
                if not cleaned.isdigit() or int(cleaned) <= 0:
                    bot.reply_to(
                        message,
                        "⚠️ অনুগ্রহ করে `1` বা তার বেশি একটি সঠিক WIN টার্গেট সংখ্যা লিখুন (যেমন: `5`)।",
                        parse_mode="Markdown"
                    )
                    return

                target_w = int(cleaned)
                gid = adm_sess.get("gid")
                with state_lock:
                    admin_input_sessions.pop(uid, None)
                    if gid not in managed_group_ids:
                        managed_group_ids.append(gid)
                    admin_signal_chats.add(gid)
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
                    admin_signal_broadcast_enabled = True

                bot.reply_to(
                    message,
                    f"🚀 *টার্গেট সেট হয়েছে এবং সাথে সাথে সিগন্যাল শুরু হয়েছে!*\n"
                    f"• *Group ID:* `{gid}`\n"
                    f"• *Target WIN:* `{target_w}`\n"
                    f"• *Status:* `RUNNING (0/{target_w} WIN)`",
                    parse_mode="Markdown",
                    reply_markup=get_secret_admin_markup()
                )
                _safe_send_message(
                    gid,
                    "╔══════════════════════════════╗\n"
                    "     🎯 *NEW TARGET STARTED!* 🎯\n"
                    "╚══════════════════════════════╝\n\n"
                    f"• *Group:* `{gid}`\n"
                    f"• *Target WIN:* `{target_w}`\n"
                    "• টার্গেট WIN পূর্ণ হলেই সিগন্যাল অটো বন্ধ হয়ে ফুল রিপোর্ট আসবে!"
                )
                send_instant_signal_to_group(gid, force_count=True)
                return

    menu_buttons = {
        "💳 Buy Coins",
        "💎 Paid WIN Packs",
        "🪙 My Coins",
        "🔗 Get Refer Link",
        "🆘 Admin Support",
        "📊 Stats",
    }

    if txt in menu_buttons:
        if not check_access_allowed(message, is_callback=False):
            return

        if txt == "💳 Buy Coins":
            start_buy_coins_flow(message.chat.id, uid)
        elif txt == "💎 Paid WIN Packs":
            bot.reply_to(message, build_paid_packs_text(uid), parse_mode="Markdown", reply_markup=get_paid_packs_markup())
        elif txt == "🪙 My Coins":
            coins, paid_wins, ref_cnt, is_active = get_user_wallet(uid)
            bot.reply_to(
                message,
                f"👤 *Friend:* `{get_user_name(uid)}`\n"
                f"🪙 *Coins:* `{coins}`  |  💎 *Paid WIN Left:* `{paid_wins}` (`{'ACTIVE' if is_active and paid_wins > 0 else 'INACTIVE'}`)\n"
                f"👥 *Refers:* `{ref_cnt}`  |  💰 *Rate:* `100 Coins = 10 Taka`",
                parse_mode="Markdown",
                reply_markup=get_user_reply_keyboard()
            )
        elif txt == "🔗 Get Refer Link":
            bot.reply_to(message, build_wallet_and_refer_text(uid), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())
        elif txt == "🆘 Admin Support":
            bot.reply_to(
                message,
                build_admin_support_message(uid),
                parse_mode="Markdown",
                reply_markup=get_support_markup()
            )
        elif txt == "📊 Stats":
            bot.reply_to(message, format_stats_block(), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())
        return

    # Step-by-step coin purchase flow
    with state_lock:
        sess = coin_buy_sessions.get(uid)
        step = sess.get("step") if sess else None

    if step == "WAITING_AMOUNT":
        cleaned = txt.replace(",", "").strip()
        if not cleaned.isdigit() or int(cleaned) <= 0:
            bot.reply_to(
                message,
                "⚠️ অনুগ্রহ করে সঠিক *কয়েন অ্যামাউন্ট* সংখ্যায় লিখুন (যেমন: `100`, `200`, `500`)।",
                parse_mode="Markdown"
            )
            return

        coins_amt = int(cleaned)
        bdt_amt = calculate_bdt_for_coins(coins_amt)
        with state_lock:
            coin_buy_sessions[uid]["coins"] = coins_amt
            coin_buy_sessions[uid]["bdt"] = bdt_amt
            coin_buy_sessions[uid]["step"] = "WAITING_SCREENSHOT"

        bot.reply_to(
            message,
            "🧾 *অর্ডার সামারি:*\n"
            f"• *Coins:* `{coins_amt}`\n"
            f"• *Total Price:* `{bdt_amt:.2f} Taka` (`100 Coins = 10 Taka`)\n"
            f"• *Bkash Number:* `{BKASH_NUMBER}`\n\n"
            "📸 এখন *আপনার টাকা পাঠানোর স্ক্রিনশটটি দিন*।",
            parse_mode="Markdown",
            reply_markup=get_user_reply_keyboard()
        )
        return

    if step == "WAITING_NUMBER":
        sender_num = txt.strip()
        if len(sender_num) < 6:
            bot.reply_to(message, "⚠️ অনুগ্রহ করে সঠিক নাম্বারটি দিন।", parse_mode="Markdown")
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

        bot.reply_to(
            message,
            "✅ *আপনার রিকোয়েস্টটি অ্যাডমিন প্যানেলে পাঠানো হয়েছে!*\n"
            f"• *Request ID:* `{req_id}`\n"
            f"• *Friend:* `{u_disp}`\n"
            f"• *Coins:* `{req_data['coins']}`\n"
            f"• *Amount:* `{req_data['bdt']:.2f} Taka`\n"
            f"• *Number:* `{sender_num}`\n\n"
            "অ্যাডমিন যাচাই করে দ্রুত কয়েন অ্যাড করে দেবেন।",
            parse_mode="Markdown",
            reply_markup=get_user_reply_keyboard()
        )

        caption = (
            "📥 *NEW COIN BUY REQUEST*\n"
            f"• *Req ID:* `{req_id}`\n"
            f"• *Friend:* `{u_disp}` (`{uid}`)\n"
            f"• *Coins:* `{req_data['coins']}`\n"
            f"• *Price:* `{req_data['bdt']:.2f} Taka`\n"
            f"• *Sender Number:* `{sender_num}`"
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
            logging.info(f"Channel join request recorded & verified for user {uid}")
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


def _unlock_paid_win_pack(call, pack_key):
    uid = int(call.from_user.id)
    chat_id = call.message.chat.id if call.message else uid
    ensure_user_wallet(uid)
    pkg = PAID_WIN_PACKAGES[pack_key]
    cost = pkg["cost"]
    wins_to_add = pkg["wins"]

    with state_lock:
        bal = user_coins.get(uid, 0)
        if bal < cost:
            bot.answer_callback_query(
                call.id,
                f"❌ পর্যাপ্ত কয়েন নেই! প্রয়োজন {cost} Coins, আপনার আছে {bal} Coins।",
                show_alert=True
            )
            return
        user_coins[uid] = bal - cost
        user_paid_wins[uid] = user_paid_wins.get(uid, 0) + wins_to_add
        user_paid_active[uid] = True
        new_bal = user_coins[uid]
        new_wins = user_paid_wins[uid]

    bot.answer_callback_query(call.id, f"✅ {wins_to_add} Guaranteed WIN Pack Activated!")
    bot.send_message(
        chat_id,
        "🎉 *Paid Guaranteed WIN Pack Activated!*\n"
        f"• *Friend:* `{get_user_name(uid)}`\n"
        f"• *Package:* `{pkg['title']}`\n"
        f"• *Spent Coins:* `{cost}`  |  *Remaining Coins:* `{new_bal}`\n"
        f"• *Guaranteed WIN Credits Left:* `{new_wins}`\n"
        "• *Note:* Loss হলে ক্রেডিট কমবে না; কেবল WIN হলেই ১ করে কমবে।",
        parse_mode="Markdown",
        reply_markup=get_user_reply_keyboard()
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global admin_signal_broadcast_enabled
    user_obj = call.from_user
    user_id = int(user_obj.id)
    register_user_identity(user_obj)
    chat = call.message.chat if call.message else None
    chat_id = chat.id if chat else user_id

    try:
        # Admin approve/reject coin requests
        if call.data and (call.data.startswith("adm_app_") or call.data.startswith("adm_rej_")):
            if not is_admin_user(user_obj):
                return
            is_approve = call.data.startswith("adm_app_")
            req_id = call.data.replace("adm_app_", "", 1) if is_approve else call.data.replace("adm_rej_", "", 1)

            with state_lock:
                req_data = pending_coin_requests.pop(req_id, None)

            if not req_data:
                bot.answer_callback_query(call.id, "⚠️ এই রিকোয়েস্টটি আগেই প্রসেস করা হয়েছে।", show_alert=True)
                return

            target_uid = int(req_data["user_id"])
            req_coins = int(req_data["coins"])
            ensure_user_wallet(target_uid)

            if is_approve:
                with state_lock:
                    user_coins[target_uid] = user_coins.get(target_uid, 0) + req_coins
                    new_bal = user_coins[target_uid]
                bot.answer_callback_query(call.id, f"✅ +{req_coins} Coins added!")
                try:
                    bot.send_message(
                        target_uid,
                        "🎉 *আপনার কয়েন রিকোয়েস্ট অ্যাপ্রুভ হয়েছে!*\n"
                        f"• *Friend:* `{get_user_name(target_uid)}`\n"
                        f"• *Request ID:* `{req_id}`\n"
                        f"• *Added Coins:* `+{req_coins}`\n"
                        f"• *Current Balance:* `{new_bal} Coins`",
                        parse_mode="Markdown",
                        reply_markup=get_user_reply_keyboard()
                    )
                except Exception:
                    pass
                bot.send_message(chat_id, f"✅ Approved `{req_id}` (`+{req_coins}` coins to `{target_uid}`).", parse_mode="Markdown")
            else:
                bot.answer_callback_query(call.id, "❌ Request rejected.")
                try:
                    bot.send_message(
                        target_uid,
                        f"❌ *আপনার কয়েন রিকোয়েস্ট (`{req_id}`) রিজেক্ট করা হয়েছে।* প্রয়োজনে বিকাশ `{BKASH_NUMBER}` অথবা সাপোর্ট `{SUPPORT_USERNAME}`-এ যোগাযোগ করুন।",
                        parse_mode="Markdown",
                        reply_markup=get_user_reply_keyboard()
                    )
                except Exception:
                    pass
                bot.send_message(chat_id, f"❌ Rejected `{req_id}` for `{target_uid}`.", parse_mode="Markdown")
            return

        # Admin-only secret panel actions
        if call.data and call.data.startswith("sec_"):
            if not is_admin_user(user_obj):
                return
            if call.data == "sec_add_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "ADD_GROUP"}
                bot.answer_callback_query(call.id, "➕ Send -100 Group ID...")
                bot.send_message(
                    chat_id,
                    "➕ *গ্রুপ চ্যাট আইডি দিন:*\n"
                    "যে গ্রুপে সিগন্যাল চালু করতে চান, সেটির `-100` দিয়ে শুরু হওয়া চ্যাট আইডি লিখে পাঠান (যেমন: `-1001234567890`)।",
                    parse_mode="Markdown"
                )
            elif call.data == "sec_rem_group":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "REMOVE_GROUP"}
                bot.answer_callback_query(call.id, "➖ Send -100 Group ID to remove...")
                bot.send_message(
                    chat_id,
                    "➖ *রিমুভ করার গ্রুপ চ্যাট আইডি দিন:*\n"
                    "যে গ্রুপটি লিস্ট থেকে বাদ দিতে চান, সেটির `-100` চ্যাট আইডি লিখে পাঠান।\n\n"
                    + build_group_list_text(),
                    parse_mode="Markdown"
                )
            elif call.data == "sec_set_target":
                with state_lock:
                    admin_input_sessions[user_id] = {"action": "SET_TARGET_GROUP"}
                bot.answer_callback_query(call.id, "🎯 Select Group for WIN Target...")
                bot.send_message(
                    chat_id,
                    "🎯 *টার্গেট WIN সেট করার গ্রুপ আইডি দিন:*\n"
                    "কোন গ্রুপের জন্য টার্গেট সেট করতে চান, সেটির `-100` চ্যাট আইডি লিখে পাঠান।\n\n"
                    + build_group_list_text(),
                    parse_mode="Markdown"
                )
            elif call.data == "sec_grp_targets":
                bot.answer_callback_query(call.id, "📊 Loading Group Targets...")
                bot.send_message(chat_id, build_group_targets_report_text(), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_list_groups":
                bot.answer_callback_query(call.id, "📋 Loading group list...")
                bot.send_message(chat_id, build_group_list_text(), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_pending_reqs":
                bot.answer_callback_query(call.id, "📥 Loading pending requests...")
                send_pending_requests_to_admin(chat_id)
            elif call.data == "sec_sig_on":
                with state_lock:
                    admin_signal_broadcast_enabled = True
                    admin_signal_chats.add(str(chat_id).strip())
                    admin_signal_chats.add(str(user_id))
                    for gid in managed_group_ids:
                        s = _ensure_group_session_locked(gid)
                        if s.get("status") != "RUNNING":
                            s["status"] = "RUNNING"
                            s["wins"] = 0
                            s["losses"] = 0
                            s["signals_sent"] = 0
                            s["current_loss_step"] = 0
                            s["max_loss_step"] = 0
                            s["active_signal_counted"] = False
                bot.answer_callback_query(call.id, "🟢 Admin Signal Engine ON!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_sig_off":
                with state_lock:
                    admin_signal_broadcast_enabled = False
                bot.answer_callback_query(call.id, "🔴 Admin Signal Engine OFF!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_force_sig":
                bot.answer_callback_query(call.id, "📡 Sending signal...")
                send_admin_instant_signal(chat_id)
            elif call.data == "sec_reset_stats":
                reset_all_stats()
                bot.answer_callback_query(call.id, "♻️ Stats reset!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            return

        if call.data == "verify_channel":
            if is_private_user_verified(user_obj):
                got_bonus = credit_referral_if_eligible(user_id)
                bot.answer_callback_query(call.id, f"✅ স্বাগতম {get_user_name(user_id)}! ভেরিফিকেশন সফল।")
                try:
                    if call.message:
                        bot.delete_message(chat_id, call.message.message_id)
                except Exception:
                    pass
                bonus_note = "\n🎁 *রেফারার বন্ধুকে +50 Coins বোনাস পাঠানো হয়েছে!*" if got_bonus else ""
                send_three_part_welcome(chat_id, user_id, bonus_note=bonus_note)
            else:
                bot.answer_callback_query(
                    call.id,
                    "❌ এখনো চ্যানেলে জয়েন বা জয়েন রিকোয়েস্ট পাঠিয়ে ভেরিফাই করুন!",
                    show_alert=True
                )
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data == "inline_buy_coins":
            bot.answer_callback_query(call.id, "💳 Buy Coins...")
            start_buy_coins_flow(chat_id, user_id)

        elif call.data == "inline_paid_packs":
            bot.answer_callback_query(call.id, "💎 Paid WIN Packs...")
            bot.send_message(chat_id, build_paid_packs_text(user_id), parse_mode="Markdown", reply_markup=get_paid_packs_markup())

        elif call.data == "inline_refer":
            bot.answer_callback_query(call.id, "🔗 রেফার লিংক প্রস্তুত...")
            bot.send_message(chat_id, build_wallet_and_refer_text(user_id), parse_mode="Markdown", reply_markup=get_user_reply_keyboard())

        elif call.data == "inline_support":
            bot.answer_callback_query(call.id, "🆘 Admin Support...")
            bot.send_message(chat_id, build_admin_support_message(user_id), parse_mode="Markdown", reply_markup=get_support_markup())

        elif call.data in ("unlock_win_5", "unlock_win_10", "unlock_win_20"):
            pack_key = call.data.replace("unlock_", "", 1)
            _unlock_paid_win_pack(call, pack_key)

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
# MAIN 24/7 PAID & ADMIN SIGNAL LOOP
# ==========================================

def run_auto_system():
    global last_processed_issue, pending_prediction, target_issue, last_history_count

    logging.info("24/7 Paid & Admin Signal Engine started.")

    while True:
        try:
            with state_lock:
                engine_on = bool(admin_signal_broadcast_enabled)
                has_paid_users = any(
                    act and user_paid_wins.get(uid, 0) > 0 and uid in verified_private_users
                    for uid, act in user_paid_active.items()
                )
                has_targets = len(_get_active_groups_locked()) > 0 or any(
                    not str(c).startswith("-100") for c in admin_signal_chats
                )

            if not engine_on or (not has_paid_users and not has_targets):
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

                    logging.info(f"Initial paid/admin signal -> Last: {issue_number} | Target: {next_issue} | Pred: {pred}")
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

                    logging.info(f"Next paid/admin signal -> Completed: {issue_number} | Target: {next_issue} | Pred: {pred}")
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
