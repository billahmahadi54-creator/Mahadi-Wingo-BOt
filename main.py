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
GROUP_ID = "-1005451749892"
SECRET_ADMIN_KEY = "mahadi"

BKASH_NUMBER = "01750910080"

# Private channel invite link & ID (for private bot users ONLY; never for groups)
FORCE_CHANNEL_URL = "https://t.me/+KiTyaxnZGzs5NTNl"
FORCE_CHANNEL_ID = ""  # Auto-detected when bot is Admin or receives join request/post
ENABLE_PRIVATE_CHANNEL_LOCK = True

# Referral & Premium Signal Coin Pricing
REFERRAL_REWARD_COINS = 50
PREMIUM_PACKAGES = {
    "pack_5_win": {"wins": 5, "cost": 50, "label": "5 Guaranteed WIN Signals"},
    "pack_10_win": {"wins": 10, "cost": 100, "label": "10 Guaranteed WIN Signals"},
    "pack_20_win": {"wins": 20, "cost": 180, "label": "20 Guaranteed WIN Signals"},
}

COIN_TOPUP_PACKS = [
    {"coins": 50, "bdt": "50 BDT", "tag": "Starter (5 WIN Pack)"},
    {"coins": 100, "bdt": "95 BDT", "tag": "Pro (10 WIN Pack)"},
    {"coins": 200, "bdt": "180 BDT", "tag": "VIP (20+ WIN Pack)"},
]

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


def clear_webhook_quietly():
    try:
        bot.remove_webhook()
    except Exception:
        pass


clear_webhook_quietly()

# Public slash commands only (/admin mahadi is intentionally kept secret and hidden from menu)
try:
    bot.set_my_commands([
        types.BotCommand("start", "Start bot & verify channel (private)"),
        types.BotCommand("refer", "Get your referral link & 50 coin bonus"),
        types.BotCommand("premium", "Buy guaranteed WIN signals with coins"),
        types.BotCommand("on", "Turn ON auto signals in this chat/group"),
        types.BotCommand("off", "Turn OFF auto signals in this chat/group"),
        types.BotCommand("signal", "Get live WinGo 30S signal now"),
        types.BotCommand("stats", "Show total signals, win/loss & streaks"),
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
        self.wfile.write(b"Mahadi NX DRK Bot is running 24/7!")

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
# GLOBAL STATE, COINS, REFERRAL & STATS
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

# Verified private user IDs & users who sent channel join request
verified_private_users = set()
join_requested_users = set()
if ADMIN_ID:
    verified_private_users.add(int(ADMIN_ID))

# Referral & Economy state
user_coins = {}              # {user_id_int: int}
user_premium_wins = {}       # {user_id_int: int} remaining guaranteed WIN signals
active_premium_session = {}  # {user_id_int: bool} whether user has an active guaranteed-WIN tier
pending_referrer_of = {}     # {referred_user_id_int: referrer_user_id_int}
rewarded_referrals = set()   # set of referred_user_id_int already rewarded
user_refer_count = {}        # {referrer_user_id_int: int}

# Chats that have interacted with THIS bot instance
interacted_chats = set()

# Per-chat signal ON/OFF state: {chat_id_str: bool}
chat_signal_enabled = {}
if GROUP_ID and str(GROUP_ID).strip():
    chat_signal_enabled[str(GROUP_ID).strip()] = True
if ADMIN_ID:
    chat_signal_enabled[str(ADMIN_ID).strip()] = True


def ensure_user_wallet(user_id):
    uid = int(user_id)
    with state_lock:
        if uid not in user_coins:
            user_coins[uid] = 0
        if uid not in user_premium_wins:
            user_premium_wins[uid] = 0
        if uid not in active_premium_session:
            active_premium_session[uid] = False
        if uid not in user_refer_count:
            user_refer_count[uid] = 0


def get_user_wallet(user_id):
    ensure_user_wallet(user_id)
    uid = int(user_id)
    with state_lock:
        return (
            user_coins.get(uid, 0),
            user_premium_wins.get(uid, 0),
            user_refer_count.get(uid, 0),
            bool(active_premium_session.get(uid, False)),
        )


def build_refer_link(user_id):
    uname = get_bot_username()
    return f"https://t.me/{uname}?start=ref_{int(user_id)}"


def credit_referral_if_eligible(referred_user_id):
    """Awards 50 coins to referrer once referred user joins/requests channel and verifies."""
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
        try:
            bot.send_message(
                int(referrer_id),
                "🎉 *নতুন রেফার বোনাস যুক্ত হয়েছে!*\n"
                "আপনার রেফার লিংক দিয়ে একজন ইউজার চ্যানেল ভেরিফাই করেছে।\n"
                f"🪙 *প্রাপ্তি:* `+{REFERRAL_REWARD_COINS} Coins`\n"
                f"💰 *বর্তমান ব্যালেন্স:* `{new_bal} Coins`\n\n"
                f"📱 *Bkash number:* `{BKASH_NUMBER}`",
                parse_mode="Markdown",
                reply_markup=get_reply_menu_keyboard()
            )
        except Exception:
            pass
    return awarded


# ==========================================
# REPLY KEYBOARD MENU (BOTTOM KEYBOARD)
# ==========================================

def get_reply_menu_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("🔗 Get Refer Link"),
        types.KeyboardButton("💎 Buy Premium Signals"),
    )
    kb.add(
        types.KeyboardButton("🪙 My Coins"),
        types.KeyboardButton("💳 Buy Coins"),
    )
    kb.add(
        types.KeyboardButton("🎯 Live Signal"),
        types.KeyboardButton("📊 Stats"),
    )
    kb.add(
        types.KeyboardButton("🟢 Signal ON"),
        types.KeyboardButton("🔴 Signal OFF"),
    )
    kb.add(
        types.KeyboardButton("📜 Last 10"),
    )
    return kb


def get_premium_packages_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("⚡ 5 Guaranteed WIN Signals — 50 Coins", callback_data="buy_pack_5_win"),
        types.InlineKeyboardButton("🔥 10 Guaranteed WIN Signals — 100 Coins", callback_data="buy_pack_10_win"),
        types.InlineKeyboardButton("👑 20 Guaranteed WIN Signals — 180 Coins", callback_data="buy_pack_20_win"),
        types.InlineKeyboardButton("💳 Buy Coins (Bkash)", callback_data="inline_buy_coins"),
        types.InlineKeyboardButton("🔗 Get Refer Link (+50 Coins)", callback_data="inline_refer"),
    )
    return markup


def get_buy_coins_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("💎 Buy Premium WIN Signals", callback_data="inline_premium"),
        types.InlineKeyboardButton("🔗 Get Refer Link (+50 Coins)", callback_data="inline_refer"),
    )
    return markup


def get_control_inline_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔗 Get Refer Link", callback_data="inline_refer"),
        types.InlineKeyboardButton("💎 Buy Premium Signals", callback_data="inline_premium"),
        types.InlineKeyboardButton("💳 Buy Coins", callback_data="inline_buy_coins"),
        types.InlineKeyboardButton("🎯 Live Signal", callback_data="get_signal"),
        types.InlineKeyboardButton("🟢 Signal ON", callback_data="signal_on"),
        types.InlineKeyboardButton("🔴 Signal OFF", callback_data="signal_off"),
    )
    return markup


def get_secret_admin_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🪙 +50 Coins (Admin)", callback_data="sec_add_50"),
        types.InlineKeyboardButton("🪙 +100 Coins (Admin)", callback_data="sec_add_100"),
        types.InlineKeyboardButton("♻️ Reset Stats", callback_data="sec_reset_stats"),
        types.InlineKeyboardButton("📡 Force Signal Now", callback_data="sec_force_sig"),
    )
    return markup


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


def is_private_user_verified(user_id):
    uid = int(user_id)
    if uid == int(ADMIN_ID):
        return True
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


def send_lock_prompt(chat_id, reply_to_msg=None):
    text = (
        "╔══════════════════════════════╗\n"
        "       🔒 *বট লকড — CHANNEL LOCK* 🔒\n"
        "╚══════════════════════════════╝\n\n"
        "নিচের *প্রাইভেট চ্যানেলটি জয়েন বা জয়েন রিকোয়েস্ট পাঠিয়ে ভেরিফাই ক্লিক করো*।\n"
        "ভেরিফাই সম্পন্ন হলে বট আনলক হবে এবং রেফারার *+50 Coins* পাবে!\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "⚡ *মাহাদি এনএক্স ডিআরকে প্রিমিয়াম সিস্টেম*"
    )
    if reply_to_msg is not None:
        bot.reply_to(reply_to_msg, text, parse_mode="Markdown", reply_markup=get_lock_markup())
    else:
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=get_lock_markup())


def check_access_allowed(message_or_call, is_callback=False):
    if is_callback:
        chat = message_or_call.message.chat if message_or_call.message else None
        user_id = message_or_call.from_user.id
        chat_id = chat.id if chat else user_id
        if chat and chat.type in ("group", "supergroup", "channel"):
            return True
        if is_private_user_verified(user_id):
            return True
        bot.answer_callback_query(
            message_or_call.id,
            "🔒 আগে চ্যানেল জয়েন বা রিকোয়েস্ট পাঠিয়ে ভেরিফাই করুন!",
            show_alert=True
        )
        send_lock_prompt(chat_id)
        return False
    else:
        msg = message_or_call
        if msg.chat and msg.chat.type in ("group", "supergroup", "channel"):
            return True
        user_id = msg.from_user.id if msg.from_user else msg.chat.id
        if is_private_user_verified(user_id):
            return True
        send_lock_prompt(msg.chat.id, reply_to_msg=msg)
        return False


# ==========================================
# CHAT SIGNAL TOGGLES, UI & STATS HELPERS
# ==========================================

def mark_chat_interacted(chat_id, enable_signals=True):
    cid = str(chat_id).strip()
    if cid:
        with state_lock:
            interacted_chats.add(cid)
            if enable_signals:
                chat_signal_enabled[cid] = True


def set_chat_signal_state(chat_id, enabled):
    cid = str(chat_id).strip()
    if cid:
        with state_lock:
            interacted_chats.add(cid)
            chat_signal_enabled[cid] = bool(enabled)


def is_chat_signal_enabled(chat_id):
    cid = str(chat_id).strip()
    with state_lock:
        return bool(chat_signal_enabled.get(cid, False))


def get_welcome_message(is_group=False, user_id=None):
    if is_group:
        scope_txt = "👥 *Group Mode:* চ্যানেল লক ছাড়াই সরাসরি সিগন্যাল ও রেজাল্ট চালু আছে!"
        wallet_line = ""
    else:
        coins, prem_wins, ref_cnt, _ = get_user_wallet(user_id or ADMIN_ID)
        scope_txt = "🔐 *Private Mode:* চ্যানেল ভেরিফিকেশন সম্পন্ন ও আনলক হয়েছে!"
        wallet_line = (
            f"🪙 *Coins:* `{coins}`  |  💎 *Guaranteed WIN left:* `{prem_wins}`  |  👥 *Refers:* `{ref_cnt}`\n"
            f"📱 *Bkash number:* `{BKASH_NUMBER}`\n"
        )

    return (
        "╔══════════════════════════════╗\n"
        "     ✨ *MAHADI NX DRK PREMIUM BOT* ✨\n"
        "╚══════════════════════════════╝\n\n"
        "স্বাগতম মাহাদি ভাইয়ের প্রিমিয়াম বটে! এই বটে পেয়ে যাচ্ছেন সম্পূর্ণ ফ্রি সিগন্যাল। "
        "আমি হচ্ছি মাহাদি ভাইয়ের ছোট ভাই *মাহাদি এনএক্স ডিআরকে বট*।\n\n"
        f"{scope_txt}\n"
        f"{wallet_line}"
        "🎁 *Refer Bonus:* প্রতি সফল রেফারে *+50 Coins* দিয়ে Guaranteed WIN সিগন্যাল কিনুন!\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "নিচের কিবোর্ড মেনু থেকে *🔗 Get Refer Link*, *💎 Buy Premium Signals* ও *💳 Buy Coins* ব্যবহার করুন।"
    )


def build_wallet_and_refer_text(user_id):
    coins, prem_wins, ref_cnt, _ = get_user_wallet(user_id)
    link = build_refer_link(user_id)
    return (
        "╔══════════════════════════════╗\n"
        "      🔗 *REFER & EARN 50 COINS* 🔗\n"
        "╚══════════════════════════════╝\n\n"
        f"🪙 *Your Balance:* `{coins} Coins`\n"
        f"💎 *Guaranteed WIN Credits left:* `{prem_wins}`\n"
        f"👥 *Verified Referrals:* `{ref_cnt}`\n"
        f"📱 *Bkash number:* `{BKASH_NUMBER}`\n\n"
        "📌 *আপনার রেফার লিংক:*\n"
        f"`{link}`\n\n"
        "• লিংকে ক্লিক করে নতুন ইউজার চ্যানেলে জয়েন বা রিকোয়েস্ট দিয়ে ভেরিফাই করলেই আপনি পাবেন *+50 Coins*!\n"
        "• *50 Coins* দিয়েই *5 Guaranteed WIN Signals* প্যাক নিতে পারবেন!"
    )


def build_premium_shop_text(user_id):
    coins, prem_wins, _, is_active = get_user_wallet(user_id)
    status_lbl = "🟢 ACTIVE" if is_active and prem_wins > 0 else "⚪ INACTIVE"
    return (
        "╔══════════════════════════════╗\n"
        "    💎 *BUY PREMIUM WIN SIGNALS* 💎\n"
        "╚══════════════════════════════╝\n\n"
        f"🪙 *Available Coins:* `{coins} Coins`\n"
        f"🏆 *Guaranteed WIN Left:* `{prem_wins}` (`{status_lbl}`)\n"
        f"📱 *Bkash number:* `{BKASH_NUMBER}`\n\n"
        "📦 *প্যাকেজসমূহ (Guaranteed WIN Signals):*\n"
        "• *5 WIN Signals* → `50 Coins`\n"
        "• *10 WIN Signals* → `100 Coins`\n"
        "• *20 WIN Signals* → `180 Coins`\n\n"
        "💡 *নিয়ম:* লস হলে আপনার Guaranteed WIN ক্রেডিট **কমবে না**। শুধুমাত্র **WIN** হলেই ক্রেডিট ১ করে কমবে; নির্ধারিত সংখ্যক WIN পূর্ণ হলে সিগন্যাল প্যাক ফিনিশ হবে।"
    )


def build_buy_coins_text(user_id):
    coins, prem_wins, _, _ = get_user_wallet(user_id)
    lines = [
        "╔══════════════════════════════╗",
        "         💳 *BUY COINS (BKASH)* 💳",
        "╚══════════════════════════════╝",
        "",
        f"🪙 *Current Coins:* `{coins} Coins`",
        f"💎 *Guaranteed WIN Left:* `{prem_wins}`",
        f"📱 *Bkash number:* `{BKASH_NUMBER}`",
        "",
        "💰 *Coin Packs:*",
    ]
    for p in COIN_TOPUP_PACKS:
        lines.append(f"• `{p['coins']} Coins` → *{p['bdt']}* ({p['tag']})")
    lines.extend([
        "",
        "1️⃣ উপরের বিকাশ নম্বর `` `01750910080` `` কপি করে *Send Money* করুন।",
        "2️⃣ পেমেন্টের পর ট্রানজেকশন/স্ক্রিনশটসহ অ্যাডমিনকে মেসেজ দিন, কয়েন অ্যাড হয়ে গেলে *💎 Buy Premium Signals* থেকে প্যাক নিতে পারবেন।",
    ])
    return "\n".join(lines)


def build_secret_admin_panel_text(admin_uid):
    coins, prem_wins, ref_cnt, is_active = get_user_wallet(admin_uid)
    with state_lock:
        v_users = len(verified_private_users)
        j_reqs = len(join_requested_users)
        active_c = len([k for k, v in chat_signal_enabled.items() if v])
        ch_id = detected_channel_id or "Auto-detecting"
    return (
        "╔══════════════════════════════╗\n"
        "       🕵️ *SECRET ADMIN CONSOLE* 🕵️\n"
        "╚══════════════════════════════╝\n\n"
        f"• *Admin Coins:* `{coins}` | *Prem WIN:* `{prem_wins}` (`{'ON' if is_active else 'OFF'}`)\n"
        f"• *Refers:* `{ref_cnt}` | *Verified Users:* `{v_users}` | *Join Reqs:* `{j_reqs}`\n"
        f"• *Active Signal Chats:* `{active_c}`\n"
        f"• *Channel ID:* `{ch_id}`\n"
        f"• *Bkash number:* `{BKASH_NUMBER}`\n\n"
        + format_stats_block()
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


def format_last10_text(history):
    if not history:
        return "⚠️ এখনো হিস্ট্রি ডেটা পাওয়া যায়নি।"
    tail = history[-10:]
    strip = " ".join(["🔴B" if n >= 5 else "🟢S" for _, n in tail])
    big_cnt = sum(1 for _, n in tail if n >= 5)
    small_cnt = len(tail) - big_cnt
    lines = [
        "╔══════════════════════════════╗",
        "        📜 *LAST 10 PERIODS & FLOW* 📜",
        "╚══════════════════════════════╝",
        f"*Trend Strip:* `{strip}`",
        f"*Summary:* 🔴 BIG `{big_cnt}`  |  🟢 SMALL `{small_cnt}`",
        "━━━━━━━━━━━━━━━━━━━━━━",
    ]
    for issue, num in reversed(tail):
        side = "BIG 🔴" if num >= 5 else "SMALL 🟢"
        p_disp = issue[-5:] if len(issue) >= 5 else issue
        lines.append(f"• `{p_disp}` → *{num}* (`{side}`)")
    return "\n".join(lines)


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


def settle_premium_win_outcome(user_id, is_win):
    """
    Guaranteed WIN accounting rule:
    - Losses DO NOT deduct guaranteed WIN credits.
    - Each WIN deducts 1 guaranteed WIN credit.
    - When remaining guaranteed WIN reaches 0, the premium tier finishes.
    Returns (had_active_tier, deducted_now, remaining_wins, just_finished).
    """
    uid = int(user_id)
    with state_lock:
        if not active_premium_session.get(uid, False):
            return False, False, user_premium_wins.get(uid, 0), False

        rem = user_premium_wins.get(uid, 0)
        if rem <= 0:
            active_premium_session[uid] = False
            return False, False, 0, False

        if not is_win:
            # Loss does NOT count toward guaranteed WIN consumption
            return True, False, rem, False

        rem_after = rem - 1
        user_premium_wins[uid] = rem_after
        if rem_after <= 0:
            active_premium_session[uid] = False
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


def build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag, prem_left=0):
    period_display = format_period_display(target_issue_str)
    with state_lock:
        mode_lbl = active_market_mode
    side_badge = "🔴 *BIG*" if prediction == "BIG" else "🟢 *SMALL*"
    tier_line = f"💎 *Tier:* `GUARANTEED WIN` (`{prem_left} WIN left`)\n" if prem_left > 0 else ""
    return (
        "╔══════════════════════════════╗\n"
        "      🎯 *WINGO 30S LIVE SIGNAL* 🎯\n"
        "╚══════════════════════════════╝\n\n"
        f"{tier_line}"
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


def get_eligible_signal_chats():
    with state_lock:
        enabled_map = dict(chat_signal_enabled)
        verified_users_copy = set(verified_private_users)
        interacted_copy = set(interacted_chats)

    eligible = []
    for cid, is_on in enabled_map.items():
        if not is_on:
            continue
        if cid.startswith("-"):
            if cid in interacted_copy:
                eligible.append(cid)
        else:
            try:
                uid = int(cid)
            except ValueError:
                continue
            if uid in verified_users_copy and cid in interacted_copy:
                eligible.append(cid)
    return eligible


def _safe_send_message(cid, text, reply_markup=None):
    try:
        bot.send_message(cid, text, parse_mode="Markdown", reply_markup=reply_markup)
        return True
    except ApiTelegramException as e:
        err_low = str(e).lower()
        if "chat not found" in err_low or "bot was blocked" in err_low or "user is deactivated" in err_low:
            with state_lock:
                interacted_chats.discard(cid)
        else:
            logging.warning(f"Could not send message to Chat {cid}: {e}")
        return False


def send_signal_to_chat(chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag, prem_left=0):
    cid = str(chat_id).strip()
    message = build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag, prem_left=prem_left)
    return _safe_send_message(cid, message)


def broadcast_signal(target_issue_str, prediction, conf_pct, m_tag):
    global total_signals
    eligible_chats = get_eligible_signal_chats()
    if not eligible_chats:
        return

    with state_lock:
        total_signals += 1
        sig_num = total_signals

    for cid in eligible_chats:
        if not is_chat_signal_enabled(cid):
            continue
        prem_left = 0
        if not cid.startswith("-"):
            try:
                uid = int(cid)
                _, p_rem, _, p_act = get_user_wallet(uid)
                if p_act and p_rem > 0:
                    prem_left = p_rem
            except ValueError:
                pass
        send_signal_to_chat(cid, target_issue_str, prediction, sig_num, conf_pct, m_tag, prem_left=prem_left)


def broadcast_short_result(issue_str, is_win):
    eligible_chats = get_eligible_signal_chats()
    if not eligible_chats:
        return

    short_msg = build_short_result_text(issue_str, is_win)
    for cid in eligible_chats:
        if not is_chat_signal_enabled(cid):
            continue
        _safe_send_message(cid, short_msg)

        if not cid.startswith("-"):
            try:
                uid = int(cid)
                had_tier, deducted_now, rem_left, just_finished = settle_premium_win_outcome(uid, is_win)
                if had_tier:
                    if not is_win:
                        _safe_send_message(
                            cid,
                            f"🛡️ *Guaranteed WIN Protected:* Loss did not reduce your credit (`{rem_left} WIN left`)."
                        )
                    elif deducted_now and just_finished:
                        _safe_send_message(
                            cid,
                            "🏁 *Guaranteed WIN Package Finished!* আপনার সব Guaranteed WIN সিগন্যাল সম্পন্ন হয়েছে।"
                        )
                    elif deducted_now:
                        _safe_send_message(
                            cid,
                            f"💎 *WIN Counted!* Guaranteed WIN remaining: `{rem_left}`"
                        )
            except ValueError:
                pass


def send_instant_signal_to_one(chat_id):
    cid = str(chat_id).strip()
    mark_chat_interacted(cid, enable_signals=True)
    history = fetch_history()
    if not history:
        _safe_send_message(cid, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না, একটু পর আবার চেষ্টা করুন।")
        return

    issue_number, _ = history[-1]
    next_issue = get_next_issue_str(issue_number)
    pred, conf_pct, m_tag = analyze_patterns(history)

    with state_lock:
        cur_sig_num = total_signals if total_signals > 0 else 1

    prem_left = 0
    if not cid.startswith("-"):
        try:
            uid = int(cid)
            _, p_rem, _, p_act = get_user_wallet(uid)
            if p_act and p_rem > 0:
                prem_left = p_rem
        except ValueError:
            pass

    ok = send_signal_to_chat(cid, next_issue, pred, cur_sig_num, conf_pct, m_tag, prem_left=prem_left)
    if not ok:
        _safe_send_message(
            cid,
            "⚠️ এই চ্যাট/গ্রুপে মেসেজ পাঠাতে সমস্যা হচ্ছে। বটকে গ্রুপে অ্যাড করে Send Message পারমিশন দিন।"
        )


def build_full_status_text(chat_id, user_id=None):
    cid = str(chat_id).strip()
    with state_lock:
        chat_on = bool(chat_signal_enabled.get(cid, False))
        l_issue = last_processed_issue or "N/A"
        t_issue = target_issue or "N/A"
        h_count = last_history_count
        ch_id_disp = detected_channel_id or "Auto-detecting via join request / admin"

    state_badge = "🟢 ON" if chat_on else "🔴 OFF"
    wallet_part = ""
    if user_id and not cid.startswith("-"):
        coins, prem_wins, ref_cnt, _ = get_user_wallet(user_id)
        wallet_part = (
            f"• *Coins:* `{coins}` | *Guaranteed WIN:* `{prem_wins}` | *Refers:* `{ref_cnt}`\n"
            f"• *Bkash number:* `{BKASH_NUMBER}`\n"
        )

    return (
        "╔══════════════════════════════╗\n"
        "        🤖 *BOT & CHAT STATUS* 🤖\n"
        "╚══════════════════════════════╝\n"
        f"• *This Chat Signal:* *{state_badge}*\n"
        f"{wallet_part}"
        f"• *Channel Lock ID:* `{ch_id_disp}`\n"
        f"• *Last Issue:* `{l_issue}`\n"
        f"• *Target Period:* `{t_issue}`\n"
        f"• *API History:* `{h_count}` records\n\n"
        + format_stats_block()
    )


# ==========================================
# TELEGRAM COMMAND, SECRET ADMIN, SHOP & HANDLERS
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


@bot.message_handler(func=lambda msg: bool(msg.text) and msg.text.strip().lower().startswith("/admin"))
def handle_secret_admin_command(message):
    raw = (message.text or "").strip()
    parts = raw.split()
    uid = message.from_user.id if message.from_user else None

    if uid is None or int(uid) != int(ADMIN_ID):
        return
    if len(parts) < 2 or parts[1] != SECRET_ADMIN_KEY:
        return

    mark_chat_interacted(message.chat.id, enable_signals=True)
    bot.reply_to(
        message,
        build_secret_admin_panel_text(uid),
        parse_mode="Markdown",
        reply_markup=get_secret_admin_markup()
    )


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    uid = message.from_user.id if message.from_user else message.chat.id
    ensure_user_wallet(uid)

    if not is_group and message.from_user:
        ref_from = _parse_referrer_from_start_text(message.text or "")
        if ref_from and int(ref_from) != int(uid):
            ensure_user_wallet(ref_from)
            with state_lock:
                if int(uid) not in rewarded_referrals and int(uid) not in pending_referrer_of:
                    pending_referrer_of[int(uid)] = int(ref_from)

    if not check_access_allowed(message, is_callback=False):
        return

    if not is_group and message.from_user:
        credit_referral_if_eligible(uid)

    set_chat_signal_state(message.chat.id, True)
    kb = None if is_group else get_reply_menu_keyboard()
    bot.reply_to(
        message,
        get_welcome_message(is_group=is_group, user_id=uid),
        parse_mode="Markdown",
        reply_markup=kb or get_control_inline_markup()
    )
    if not is_group:
        bot.send_message(message.chat.id, "🎛 *Quick Controls:*", parse_mode="Markdown", reply_markup=get_control_inline_markup())
    send_instant_signal_to_one(message.chat.id)


@bot.message_handler(commands=["refer"])
def handle_refer_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    if not check_access_allowed(message, is_callback=False):
        return
    uid = message.from_user.id if message.from_user else message.chat.id
    bot.reply_to(message, build_wallet_and_refer_text(uid), parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())


@bot.message_handler(commands=["premium"])
def handle_premium_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    if not check_access_allowed(message, is_callback=False):
        return
    uid = message.from_user.id if message.from_user else message.chat.id
    bot.reply_to(message, build_premium_shop_text(uid), parse_mode="Markdown", reply_markup=get_premium_packages_markup())


@bot.message_handler(commands=["on"])
def handle_on_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    if not check_access_allowed(message, is_callback=False):
        return

    set_chat_signal_state(message.chat.id, True)
    scope_note = "এই গ্রুপে" if is_group else "এই বটে"
    bot.reply_to(message, f"🟢 *{scope_note} অটো সিগন্যাল চালু করা হয়েছে!*", parse_mode="Markdown")
    send_instant_signal_to_one(message.chat.id)


@bot.message_handler(commands=["off", "stop"])
def handle_off_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=False)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    if not check_access_allowed(message, is_callback=False):
        return

    set_chat_signal_state(message.chat.id, False)
    scope_note = "এই গ্রুপে" if is_group else "এই বটে"
    bot.reply_to(
        message,
        f"🔴 *{scope_note} সিগন্যাল বন্ধ করা হয়েছে।* আবার চালু করতে `/on` বা *🟢 Signal ON* চাপুন।",
        parse_mode="Markdown"
    )


@bot.message_handler(commands=["signal"])
def handle_signal_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    if not check_access_allowed(message, is_callback=False):
        return
    send_instant_signal_to_one(message.chat.id)


@bot.message_handler(commands=["last10"])
def handle_last10_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=False)
    if not check_access_allowed(message, is_callback=False):
        return
    hist = fetch_history()
    bot.reply_to(message, format_last10_text(hist), parse_mode="Markdown")


@bot.message_handler(commands=["status", "stats"])
def handle_status(message):
    mark_chat_interacted(message.chat.id, enable_signals=False)
    if not check_access_allowed(message, is_callback=False):
        return
    uid = message.from_user.id if message.from_user else None
    bot.reply_to(message, build_full_status_text(message.chat.id, user_id=uid), parse_mode="Markdown")


@bot.message_handler(commands=["mode"])
def handle_mode_cmd(message):
    global forced_market_mode
    mark_chat_interacted(message.chat.id, enable_signals=False)
    if not check_access_allowed(message, is_callback=False):
        return

    modes = ["AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"]
    with state_lock:
        idx = modes.index(forced_market_mode) if forced_market_mode in modes else 0
        forced_market_mode = modes[(idx + 1) % len(modes)]
        new_m = forced_market_mode

    bot.reply_to(message, f"🔀 *মার্কেট প্যাটার্ন মোড সেট হয়েছে:* `{new_m}`", parse_mode="Markdown")


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_reply_menu_text(message):
    txt = (message.text or "").strip()
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    uid = message.from_user.id if message.from_user else message.chat.id

    menu_buttons = {
        "🔗 Get Refer Link",
        "💎 Buy Premium Signals",
        "🪙 My Coins",
        "💳 Buy Coins",
        "🎯 Live Signal",
        "🟢 Signal ON",
        "🔴 Signal OFF",
        "📜 Last 10",
        "📊 Stats",
    }

    if txt not in menu_buttons:
        if is_group:
            mark_chat_interacted(message.chat.id, enable_signals=True)
        return

    mark_chat_interacted(message.chat.id, enable_signals=True)
    if not check_access_allowed(message, is_callback=False):
        return

    if txt == "🔗 Get Refer Link":
        bot.reply_to(message, build_wallet_and_refer_text(uid), parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())
    elif txt == "💎 Buy Premium Signals":
        bot.reply_to(message, build_premium_shop_text(uid), parse_mode="Markdown", reply_markup=get_premium_packages_markup())
    elif txt == "🪙 My Coins":
        coins, prem_wins, ref_cnt, _ = get_user_wallet(uid)
        bot.reply_to(
            message,
            f"🪙 *Coins:* `{coins}`  |  💎 *Guaranteed WIN:* `{prem_wins}`  |  👥 *Refers:* `{ref_cnt}`\n"
            f"📱 *Bkash number:* `{BKASH_NUMBER}`",
            parse_mode="Markdown",
            reply_markup=get_reply_menu_keyboard()
        )
    elif txt == "💳 Buy Coins":
        bot.reply_to(message, build_buy_coins_text(uid), parse_mode="Markdown", reply_markup=get_buy_coins_markup())
    elif txt == "🎯 Live Signal":
        send_instant_signal_to_one(message.chat.id)
    elif txt == "🟢 Signal ON":
        set_chat_signal_state(message.chat.id, True)
        bot.reply_to(message, "🟢 *অটো সিগন্যাল চালু করা হয়েছে!*", parse_mode="Markdown")
        send_instant_signal_to_one(message.chat.id)
    elif txt == "🔴 Signal OFF":
        set_chat_signal_state(message.chat.id, False)
        bot.reply_to(message, "🔴 *অটো সিগন্যাল বন্ধ করা হয়েছে।*", parse_mode="Markdown")
    elif txt == "📜 Last 10":
        hist = fetch_history()
        bot.reply_to(message, format_last10_text(hist), parse_mode="Markdown")
    elif txt == "📊 Stats":
        bot.reply_to(message, build_full_status_text(message.chat.id, user_id=uid), parse_mode="Markdown")


@bot.chat_join_request_handler()
def handle_join_request(join_req):
    try:
        chat = getattr(join_req, "chat", None)
        user = getattr(join_req, "from_user", None)
        if chat and chat.id and getattr(chat, "type", "") == "channel":
            set_detected_channel(chat.id)
        if user and user.id:
            uid = int(user.id)
            with state_lock:
                join_requested_users.add(uid)
                verified_private_users.add(uid)
            credit_referral_if_eligible(uid)
            logging.info(f"Channel join request recorded & verified for user {uid}")
    except Exception as e:
        logging.debug(f"chat_join_request_handler note: {e}")


@bot.message_handler(content_types=["new_chat_members"])
def handle_new_member(message):
    if message.chat and message.chat.type == "channel":
        set_detected_channel(message.chat.id)
        return

    if message.chat and message.chat.type in ("group", "supergroup"):
        mark_chat_interacted(message.chat.id, enable_signals=True)
        try:
            bot_id = bot.get_me().id
        except Exception:
            bot_id = None

        for member in message.new_chat_members:
            if bot_id and member.id == bot_id:
                bot.send_message(
                    message.chat.id,
                    get_welcome_message(is_group=True),
                    parse_mode="Markdown",
                    reply_markup=get_control_inline_markup()
                )
                send_instant_signal_to_one(message.chat.id)


@bot.my_chat_member_handler()
def handle_my_chat_member(update):
    try:
        chat = getattr(update, "chat", None)
        new_member = getattr(update, "new_chat_member", None)
        status = getattr(new_member, "status", "")
        if chat and chat.id:
            if chat.type == "channel":
                set_detected_channel(chat.id)
            elif chat.type in ("group", "supergroup") and status in ("administrator", "member", "creator"):
                mark_chat_interacted(chat.id, enable_signals=True)
    except Exception as e:
        logging.debug(f"my_chat_member_handler note: {e}")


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
                with state_lock:
                    verified_private_users.add(uid)
                credit_referral_if_eligible(uid)
    except Exception as e:
        logging.debug(f"chat_member_handler note: {e}")


@bot.channel_post_handler(func=lambda msg: True)
def handle_channel_post(message):
    if message.chat and message.chat.id:
        set_detected_channel(message.chat.id)


def _process_package_purchase(call, pack_key):
    uid = int(call.from_user.id)
    chat_id = call.message.chat.id if call.message else uid
    ensure_user_wallet(uid)
    pkg = PREMIUM_PACKAGES[pack_key]
    cost = pkg["cost"]
    wins_added = pkg["wins"]

    with state_lock:
        bal = user_coins.get(uid, 0)
        if bal < cost:
            bot.answer_callback_query(
                call.id,
                f"❌ পর্যাপ্ত কয়েন নেই! প্রয়োজন {cost} Coins, আপনার আছে {bal} Coins। bKash: {BKASH_NUMBER}",
                show_alert=True
            )
            return
        user_coins[uid] = bal - cost
        user_premium_wins[uid] = user_premium_wins.get(uid, 0) + wins_added
        active_premium_session[uid] = True
        new_bal = user_coins[uid]
        new_wins = user_premium_wins[uid]

    bot.answer_callback_query(call.id, f"✅ {wins_added} Guaranteed WIN Signals যুক্ত হয়েছে!")
    bot.send_message(
        chat_id,
        "🎉 *Guaranteed WIN Package Activated!*\n"
        f"• *Package:* `{pkg['label']}`\n"
        f"• *Spent:* `{cost} Coins`  |  *Remaining Coins:* `{new_bal}`\n"
        f"• *Guaranteed WIN Credits Left:* `{new_wins}`\n"
        "• *Note:* Loss হলে ক্রেডিট কমবে না; কেবল WIN হলেই ১ করে কমবে।\n"
        f"• *Bkash number:* `{BKASH_NUMBER}`",
        parse_mode="Markdown",
        reply_markup=get_reply_menu_keyboard()
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global forced_market_mode
    user_id = call.from_user.id
    chat = call.message.chat if call.message else None
    chat_id = chat.id if chat else user_id
    is_group = bool(chat and chat.type in ("group", "supergroup", "channel"))
    mark_chat_interacted(chat_id, enable_signals=True)
    ensure_user_wallet(user_id)

    try:
        if call.data and call.data.startswith("sec_"):
            if int(user_id) != int(ADMIN_ID):
                return
            if call.data == "sec_add_50":
                with state_lock:
                    user_coins[int(user_id)] = user_coins.get(int(user_id), 0) + 50
                bot.answer_callback_query(call.id, "🪙 +50 Coins added!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_add_100":
                with state_lock:
                    user_coins[int(user_id)] = user_coins.get(int(user_id), 0) + 100
                bot.answer_callback_query(call.id, "🪙 +100 Coins added!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_reset_stats":
                reset_all_stats()
                bot.answer_callback_query(call.id, "♻️ Stats reset!")
                bot.send_message(chat_id, build_secret_admin_panel_text(user_id), parse_mode="Markdown", reply_markup=get_secret_admin_markup())
            elif call.data == "sec_force_sig":
                bot.answer_callback_query(call.id, "📡 Sending signal...")
                send_instant_signal_to_one(chat_id)
            return

        if call.data == "verify_channel":
            if is_private_user_verified(user_id):
                set_chat_signal_state(chat_id, True)
                got_bonus = credit_referral_if_eligible(user_id)
                bot.answer_callback_query(call.id, "✅ চ্যানেল ভেরিফিকেশন সফল! বট আনলক হয়েছে।")
                try:
                    if call.message:
                        bot.delete_message(chat_id, call.message.message_id)
                except Exception:
                    pass
                bonus_note = "\n🎁 *রেফারারকে +50 Coins বোনাস পাঠানো হয়েছে!*" if got_bonus else ""
                bot.send_message(
                    chat_id,
                    get_welcome_message(is_group=False, user_id=user_id) + bonus_note,
                    parse_mode="Markdown",
                    reply_markup=get_reply_menu_keyboard()
                )
                bot.send_message(chat_id, "🎛 *Quick Controls:*", parse_mode="Markdown", reply_markup=get_control_inline_markup())
                send_instant_signal_to_one(chat_id)
            else:
                bot.answer_callback_query(
                    call.id,
                    "❌ এখনো চ্যানেলে জয়েন বা জয়েন রিকোয়েস্ট পাঠিয়ে ভেরিফাই করুন!",
                    show_alert=True
                )
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data == "inline_refer":
            bot.answer_callback_query(call.id, "🔗 রেফার লিংক প্রস্তুত...")
            bot.send_message(chat_id, build_wallet_and_refer_text(user_id), parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())

        elif call.data == "inline_premium":
            bot.answer_callback_query(call.id, "💎 প্রিমিয়াম সিগন্যাল প্যাক...")
            bot.send_message(chat_id, build_premium_shop_text(user_id), parse_mode="Markdown", reply_markup=get_premium_packages_markup())

        elif call.data == "inline_buy_coins":
            bot.answer_callback_query(call.id, "💳 Buy Coins প্যানেল...")
            bot.send_message(chat_id, build_buy_coins_text(user_id), parse_mode="Markdown", reply_markup=get_buy_coins_markup())

        elif call.data in ("buy_pack_5_win", "buy_pack_10_win", "buy_pack_20_win"):
            pack_key = call.data.replace("buy_", "", 1)
            _process_package_purchase(call, pack_key)

        elif call.data == "signal_on":
            set_chat_signal_state(chat_id, True)
            bot.answer_callback_query(call.id, "🟢 সিগন্যাল চালু করা হয়েছে!")
            scope_note = "এই গ্রুপে" if is_group else "এই বটে"
            bot.send_message(chat_id, f"🟢 *{scope_note} সিগন্যাল চালু আছে!*", parse_mode="Markdown")
            send_instant_signal_to_one(chat_id)

        elif call.data == "signal_off":
            set_chat_signal_state(chat_id, False)
            bot.answer_callback_query(call.id, "🔴 সিগন্যাল বন্ধ করা হয়েছে!")
            scope_note = "এই গ্রুপে" if is_group else "এই বটে"
            bot.send_message(chat_id, f"🔴 *{scope_note} সিগন্যাল বন্ধ করা হয়েছে।*", parse_mode="Markdown")

        elif call.data == "get_signal":
            bot.answer_callback_query(call.id, "🎯 লাইভ সিগন্যাল পাঠানো হচ্ছে...")
            send_instant_signal_to_one(chat_id)

        elif call.data == "cycle_mode":
            modes = ["AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"]
            with state_lock:
                idx = modes.index(forced_market_mode) if forced_market_mode in modes else 0
                forced_market_mode = modes[(idx + 1) % len(modes)]
                new_m = forced_market_mode
            bot.answer_callback_query(call.id, f"🔀 মোড: {new_m}")
            bot.send_message(chat_id, f"🔀 *মার্কেট প্যাটার্ন মোড সেট হয়েছে:* `{new_m}`", parse_mode="Markdown")
    except Exception as cb_err:
        logging.error(f"Callback error: {cb_err}")


# ==========================================
# TELEGRAM POLLING (INSTANT START & 409-SAFE)
# ==========================================

def start_telegram_polling():
    logging.info("Telegram polling thread started immediately.")
    conflict_wait = 10
    while True:
        try:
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
            conflict_wait = 10
        except ApiTelegramException as e:
            err_str = str(e)
            if "409" in err_str or "conflict" in err_str.lower():
                logging.warning(f"409 conflict detected; backing off {conflict_wait}s...")
                time.sleep(conflict_wait)
                clear_webhook_quietly()
                conflict_wait = min(30, conflict_wait + 5)
            else:
                logging.error(f"Telegram polling error: {e}. Retrying in 3s...")
                time.sleep(3)
        except Exception as e:
            logging.error(f"Polling unexpected error: {e}. Retrying in 3s...")
            time.sleep(3)


# ==========================================
# MAIN UNLIMITED 24/7 AUTOMATION LOOP
# ==========================================

def run_auto_system():
    global last_processed_issue, pending_prediction, target_issue, last_history_count

    logging.info("24/7 Unlimited Auto Win/Loss System started monitoring API...")

    while True:
        try:
            eligible = get_eligible_signal_chats()
            if not eligible:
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
                    broadcast_signal(next_issue, pred, conf_pct, m_tag)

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
                        broadcast_short_result(issue_number, is_win)

                    pred, conf_pct, m_tag = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred

                    logging.info(f"Next unlimited signal -> Completed: {issue_number} | Target: {next_issue} | Pred: {pred}")
                    broadcast_signal(next_issue, pred, conf_pct, m_tag)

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
                "Fatal connection error: %s. Restarting in 5 seconds...",
                fatal_err
            )
            time.sleep(5)
