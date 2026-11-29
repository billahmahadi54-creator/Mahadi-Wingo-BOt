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

SECRET_ADMIN_CMD = "/admnmahadi"
SECRET_ADMIN_PIN = "22110"

BKASH_NUMBER = "01750910080"
COINS_PER_UNIT = 100
BDT_PER_UNIT = 10.0  # 100 coins = 10 taka

# Private channel invite link & ID (for private bot users ONLY; never for groups)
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

# Public slash commands only (secret admin command & pin are intentionally hidden)
try:
    bot.set_my_commands([
        types.BotCommand("start", "Welcome & verify channel (private)"),
        types.BotCommand("refer", "Get your referral link & 50 coin bonus"),
        types.BotCommand("on", "Turn ON auto signals"),
        types.BotCommand("off", "Turn OFF auto signals"),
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
# GLOBAL STATE, COINS, PURCHASE & STATS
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
pending_referrer_of = {}     # {referred_user_id_int: referrer_user_id_int}
rewarded_referrals = set()   # set of referred_user_id_int already rewarded
user_refer_count = {}        # {referrer_user_id_int: int}

# Step-by-step coin purchase flow:
# step: "WAITING_AMOUNT" | "WAITING_SCREENSHOT" | "WAITING_NUMBER"
coin_buy_sessions = {}       # {user_id_int: dict}
pending_coin_requests = {}   # {req_id_str: dict}
coin_req_counter = 0

# Chats that have interacted with THIS bot instance
interacted_chats = set()

# Per-chat signal ON/OFF state: default False until user/group turns ON
chat_signal_enabled = {}


def ensure_user_wallet(user_id):
    uid = int(user_id)
    with state_lock:
        if uid not in user_coins:
            user_coins[uid] = 0
        if uid not in user_refer_count:
            user_refer_count[uid] = 0


def get_user_wallet(user_id):
    ensure_user_wallet(user_id)
    uid = int(user_id)
    with state_lock:
        return user_coins.get(uid, 0), user_refer_count.get(uid, 0)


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
        try:
            bot.send_message(
                int(referrer_id),
                "🎉 *নতুন রেফার বোনাস যুক্ত হয়েছে!*\n"
                "আপনার রেফার লিংক দিয়ে একজন ইউজার চ্যানেল ভেরিফাই করেছে।\n"
                f"🪙 *প্রাপ্তি:* `+{REFERRAL_REWARD_COINS} Coins`\n"
                f"💰 *বর্তমান ব্যালেন্স:* `{new_bal} Coins`",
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
        types.KeyboardButton("💳 Buy Coins"),
        types.KeyboardButton("🪙 My Coins"),
    )
    kb.add(
        types.KeyboardButton("🔗 Get Refer Link"),
        types.KeyboardButton("🎯 Live Signal"),
    )
    kb.add(
        types.KeyboardButton("🟢 Signal ON"),
        types.KeyboardButton("🔴 Signal OFF"),
    )
    kb.add(
        types.KeyboardButton("📜 Last 10"),
        types.KeyboardButton("📊 Stats"),
    )
    return kb


def get_control_inline_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("💳 Buy Coins", callback_data="inline_buy_coins"),
        types.InlineKeyboardButton("🔗 Get Refer Link", callback_data="inline_refer"),
        types.InlineKeyboardButton("🟢 Signal ON", callback_data="signal_on"),
        types.InlineKeyboardButton("🔴 Signal OFF", callback_data="signal_off"),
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
        types.InlineKeyboardButton("📥 Pending Requests", callback_data="sec_pending_reqs"),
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
        "ভেরিফাই হলে প্রথমে ওয়েলকাম মেসেজ ও গুরুত্বপূর্ণ তথ্য দেখতে পাবেন।"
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

def mark_chat_interacted(chat_id, enable_signals=False):
    cid = str(chat_id).strip()
    if cid:
        with state_lock:
            interacted_chats.add(cid)
            if cid not in chat_signal_enabled:
                chat_signal_enabled[cid] = bool(enable_signals)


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
        return (
            "╔══════════════════════════════╗\n"
            "     ✨ *MAHADI NX DRK BOT — WELCOME* ✨\n"
            "╚══════════════════════════════╝\n\n"
            "স্বাগতম! এই বটে রয়েছে *WinGo 30S* অটো সিগন্যাল ও লাইভ স্ট্যাটাস সিস্টেম।\n\n"
            "📌 *গুরুত্বপূর্ণ তথ্য:*\n"
            "• অটো সিগন্যাল পেতে *🟢 Signal ON* অথবা `/on` চাপুন।\n"
            "• বন্ধ করতে *🔴 Signal OFF* অথবা `/off` চাপুন।"
        )

    coins, ref_cnt = get_user_wallet(user_id or ADMIN_ID)
    sig_on = is_chat_signal_enabled(user_id or ADMIN_ID)
    sig_txt = "🟢 ON" if sig_on else "🔴 OFF (চালু করতে 🟢 Signal ON চাপুন)"

    return (
        "╔══════════════════════════════╗\n"
        "     ✨ *MAHADI NX DRK BOT — WELCOME* ✨\n"
        "╚══════════════════════════════╝\n\n"
        "স্বাগতম মাহাদি ভাইয়ের প্রিমিয়াম বটে! আমি হচ্ছি মাহাদি ভাইয়ের ছোট ভাই *মাহাদি এনএক্স ডিআরকে বট*।\n\n"
        "📌 *গুরুত্বপূর্ণ তথ্য:*\n"
        f"• *Auto Signal:* `{sig_txt}`\n"
        f"• *Your Coins:* `{coins}`  |  *Referrals:* `{ref_cnt}`\n"
        f"• *Coin Rate:* `100 Coins = 10 Taka`\n"
        f"• *Bkash number:* `{BKASH_NUMBER}`\n\n"
        "নিচের মেনু থেকে *💳 Buy Coins*, *🔗 Get Refer Link* ও *🟢 Signal ON* ব্যবহার করুন।"
    )


def start_buy_coins_flow(chat_id, user_id):
    uid = int(user_id)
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
        f"📱 *Bkash number:* `{BKASH_NUMBER}`\n"
        f"💰 *Price Rate:* `100 Coins = 10 Taka`\n\n"
        "👉 *এন্টার অ্যামাউন্ট:* আপনি কত কয়েন নিতে চান, সেই অ্যামাউন্ট লিখে বটকে পাঠিয়ে দিন (যেমন: `100`, `200`, `500`)।"
    )
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())


def build_wallet_and_refer_text(user_id):
    coins, ref_cnt = get_user_wallet(user_id)
    link = build_refer_link(user_id)
    return (
        "╔══════════════════════════════╗\n"
        "      🔗 *REFER & EARN 50 COINS* 🔗\n"
        "╚══════════════════════════════╝\n\n"
        f"🪙 *Your Balance:* `{coins} Coins`\n"
        f"👥 *Verified Referrals:* `{ref_cnt}`\n"
        f"💰 *Coin Rate:* `100 Coins = 10 Taka`\n\n"
        "📌 *আপনার রেফার লিংক:*\n"
        f"`{link}`\n\n"
        "• লিংকে ক্লিক করে নতুন ইউজার চ্যানেলে জয়েন বা রিকোয়েস্ট দিয়ে ভেরিফাই করলেই আপনি পাবেন *+50 Coins*!"
    )


def build_secret_admin_panel_text(admin_uid):
    coins, ref_cnt = get_user_wallet(admin_uid)
    with state_lock:
        pending_cnt = len(pending_coin_requests)
        v_users = len(verified_private_users)
        j_reqs = len(join_requested_users)
        active_c = len([k for k, v in chat_signal_enabled.items() if v])
        ch_id = detected_channel_id or "Auto-detecting"
    return (
        "╔══════════════════════════════╗\n"
        "       🕵️ *SECRET ADMIN CONSOLE* 🕵️\n"
        "╚══════════════════════════════╝\n\n"
        f"• *Admin ID:* `{admin_uid}` | *Coins:* `{coins}` | *Refers:* `{ref_cnt}`\n"
        f"• *Pending Coin Requests:* `{pending_cnt}`\n"
        f"• *Verified Users:* `{v_users}` | *Join Reqs:* `{j_reqs}`\n"
        f"• *Active Signal Chats:* `{active_c}`\n"
        f"• *Channel ID:* `{ch_id}`\n"
        f"• *Bkash number:* `{BKASH_NUMBER}`\n\n"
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
            f"• *User ID:* `{r['user_id']}` (@{r['username']})\n"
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


def build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag):
    period_display = format_period_display(target_issue_str)
    with state_lock:
        mode_lbl = active_market_mode
    side_badge = "🔴 *BIG*" if prediction == "BIG" else "🟢 *SMALL*"
    return (
        "╔══════════════════════════════╗\n"
        "      🎯 *WINGO 30S LIVE SIGNAL* 🎯\n"
        "╚══════════════════════════════╝\n\n"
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


def send_signal_to_chat(chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag):
    cid = str(chat_id).strip()
    message = build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag)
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
        if is_chat_signal_enabled(cid):
            send_signal_to_chat(cid, target_issue_str, prediction, sig_num, conf_pct, m_tag)


def broadcast_short_result(issue_str, is_win):
    eligible_chats = get_eligible_signal_chats()
    if not eligible_chats:
        return

    short_msg = build_short_result_text(issue_str, is_win)
    for cid in eligible_chats:
        if is_chat_signal_enabled(cid):
            _safe_send_message(cid, short_msg)


def send_instant_signal_to_one(chat_id):
    cid = str(chat_id).strip()
    mark_chat_interacted(cid, enable_signals=False)
    history = fetch_history()
    if not history:
        _safe_send_message(cid, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না, একটু পর আবার চেষ্টা করুন।")
        return

    issue_number, _ = history[-1]
    next_issue = get_next_issue_str(issue_number)
    pred, conf_pct, m_tag = analyze_patterns(history)

    with state_lock:
        cur_sig_num = total_signals if total_signals > 0 else 1

    ok = send_signal_to_chat(cid, next_issue, pred, cur_sig_num, conf_pct, m_tag)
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
        coins, ref_cnt = get_user_wallet(user_id)
        wallet_part = (
            f"• *Coins:* `{coins}` | *Refers:* `{ref_cnt}`\n"
            f"• *Bkash number:* `{BKASH_NUMBER}`\n"
        )

    return (
        "╔══════════════════════════════╗\n"
        "        🤖 *BOT & CHAT STATUS* 🤖\n"
        "╚══════════════════════════════╝\n"
        f"• *Auto Signal:* *{state_badge}*\n"
        f"{wallet_part}"
        f"• *Channel Lock ID:* `{ch_id_disp}`\n"
        f"• *Last Issue:* `{l_issue}`\n"
        f"• *Target Period:* `{t_issue}`\n"
        f"• *API History:* `{h_count}` records\n\n"
        + format_stats_block()
    )


# ==========================================
# SECRET ADMIN, BUY FLOW & COMMAND HANDLERS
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


@bot.message_handler(func=lambda msg: bool(msg.text) and msg.text.strip().lower().startswith(SECRET_ADMIN_CMD.lower()))
def handle_secret_admin_command(message):
    raw = (message.text or "").strip()
    parts = raw.split()
    uid = message.from_user.id if message.from_user else None

    if uid is None or int(uid) != int(ADMIN_ID):
        return
    if len(parts) < 2 or parts[1].strip() != SECRET_ADMIN_PIN:
        return

    mark_chat_interacted(message.chat.id, enable_signals=False)
    bot.reply_to(
        message,
        build_secret_admin_panel_text(uid),
        parse_mode="Markdown",
        reply_markup=get_secret_admin_markup()
    )


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    uid = message.from_user.id if message.from_user else message.chat.id
    mark_chat_interacted(message.chat.id, enable_signals=False)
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

    kb = None if is_group else get_reply_menu_keyboard()
    bot.reply_to(
        message,
        get_welcome_message(is_group=is_group, user_id=uid),
        parse_mode="Markdown",
        reply_markup=kb or get_control_inline_markup()
    )
    if not is_group:
        bot.send_message(
            message.chat.id,
            "⚡ *গুরুত্বপূর্ণ নিয়ম:*\n"
            "• অটো সিগন্যাল চালু করতে *🟢 Signal ON* চাপুন।\n"
            f"• কয়েন কিনতে *💳 Buy Coins* চাপুন (`100 Coins = 10 Taka`, bKash: `{BKASH_NUMBER}`)।",
            parse_mode="Markdown",
            reply_markup=get_control_inline_markup()
        )


@bot.message_handler(commands=["refer"])
def handle_refer_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=False)
    if not check_access_allowed(message, is_callback=False):
        return
    uid = message.from_user.id if message.from_user else message.chat.id
    bot.reply_to(message, build_wallet_and_refer_text(uid), parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())


@bot.message_handler(commands=["on"])
def handle_on_cmd(message):
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    mark_chat_interacted(message.chat.id, enable_signals=True)
    if not check_access_allowed(message, is_callback=False):
        return

    set_chat_signal_state(message.chat.id, True)
    scope_note = "এই গ্রুপে" if is_group else "এই বটে"
    bot.reply_to(message, f"🟢 *{scope_note} অটো সিগন্যাল চালু করা হয়েছে!*", parse_mode="Markdown")
    send_instant_signal_to_one(message.chat.id)


@bot.message_handler(commands=["off", "stop"])
def handle_off_cmd(message):
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    mark_chat_interacted(message.chat.id, enable_signals=False)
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
    mark_chat_interacted(message.chat.id, enable_signals=False)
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


@bot.message_handler(content_types=["photo"])
def handle_photo_for_coin_buy(message):
    if message.chat and message.chat.type != "private":
        return
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)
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
        "✅ *স্ক্রিনশট গ্রহণ করা হয়েছে!*\n\n"
        "👉 এখন *আপনার নাম্বারটি দিন* (যে নাম্বার থেকে টাকা পাঠিয়েছেন বা যোগাযোগ নাম্বার)।",
        parse_mode="Markdown",
        reply_markup=get_reply_menu_keyboard()
    )


@bot.message_handler(func=lambda msg: bool(msg.text), content_types=["text"])
def handle_text_and_menu(message):
    txt = (message.text or "").strip()
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    uid = int(message.from_user.id) if message.from_user else int(message.chat.id)

    menu_buttons = {
        "💳 Buy Coins",
        "🪙 My Coins",
        "🔗 Get Refer Link",
        "🎯 Live Signal",
        "🟢 Signal ON",
        "🔴 Signal OFF",
        "📜 Last 10",
        "📊 Stats",
    }

    if txt in menu_buttons:
        mark_chat_interacted(message.chat.id, enable_signals=False)
        if not check_access_allowed(message, is_callback=False):
            return

        if txt == "💳 Buy Coins":
            start_buy_coins_flow(message.chat.id, uid)
        elif txt == "🪙 My Coins":
            coins, ref_cnt = get_user_wallet(uid)
            bot.reply_to(
                message,
                f"🪙 *Coins:* `{coins}`  |  👥 *Referrals:* `{ref_cnt}`\n"
                f"💰 *Coin Rate:* `100 Coins = 10 Taka`\n"
                f"📱 *Bkash number:* `{BKASH_NUMBER}`",
                parse_mode="Markdown",
                reply_markup=get_reply_menu_keyboard()
            )
        elif txt == "🔗 Get Refer Link":
            bot.reply_to(message, build_wallet_and_refer_text(uid), parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())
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
        return

    # Handle step-by-step coin purchase inputs in private chat
    if not is_group:
        with state_lock:
            sess = coin_buy_sessions.get(uid)
            step = sess.get("step") if sess else None

        if step == "WAITING_AMOUNT":
            cleaned = txt.replace(",", "").strip()
            if not cleaned.isdigit() or int(cleaned) <= 0:
                bot.reply_to(
                    message,
                    "⚠️ অনুগ্রহ করে সঠিক *কয়েন অ্যামাউন্ট* সংখ্যায় লিখুন (যেমন: `100` বা `200`)।",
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
                f"• *Bkash number:* `{BKASH_NUMBER}`\n\n"
                "📸 এখন *আপনার টাকা পাঠানোর স্ক্রিনশটটি দিন*।",
                parse_mode="Markdown",
                reply_markup=get_reply_menu_keyboard()
            )
            return

        if step == "WAITING_NUMBER":
            sender_num = txt.strip()
            if len(sender_num) < 6:
                bot.reply_to(message, "⚠️ অনুগ্রহ করে সঠিক নাম্বারটি দিন।", parse_mode="Markdown")
                return

            global coin_req_counter
            with state_lock:
                sess = coin_buy_sessions.pop(uid, {})
                coin_req_counter += 1
                req_id = f"REQ{coin_req_counter}"
                req_data = {
                    "req_id": req_id,
                    "user_id": uid,
                    "username": (message.from_user.username if message.from_user and message.from_user.username else "N/A"),
                    "coins": int(sess.get("coins") or 0),
                    "bdt": float(sess.get("bdt") or 0.0),
                    "photo_file_id": sess.get("photo_file_id"),
                    "sender_number": sender_num,
                }
                pending_coin_requests[req_id] = req_data

            bot.reply_to(
                message,
                "✅ *আপনার রিকোয়েস্টটি অ্যাডমিন প্যানেলে পাঠানো হয়েছে!*\n"
                f"• *Request ID:* `{req_id}`\n"
                f"• *Coins:* `{req_data['coins']}`\n"
                f"• *Amount:* `{req_data['bdt']:.2f} Taka`\n"
                f"• *Number:* `{sender_num}`\n\n"
                "অ্যাডমিন যাচাই করে কয়েন অ্যাড করে দেবেন।",
                parse_mode="Markdown",
                reply_markup=get_reply_menu_keyboard()
            )

            # Forward request to ADMIN_ID
            try:
                caption = (
                    "📥 *NEW COIN BUY REQUEST*\n"
                    f"• *Req ID:* `{req_id}`\n"
                    f"• *User ID:* `{uid}` (@{req_data['username']})\n"
                    f"• *Coins:* `{req_data['coins']}`\n"
                    f"• *Price:* `{req_data['bdt']:.2f} Taka`\n"
                    f"• *Sender Number:* `{sender_num}`"
                )
                if req_data.get("photo_file_id"):
                    bot.send_photo(
                        int(ADMIN_ID),
                        req_data["photo_file_id"],
                        caption=caption,
                        parse_mode="Markdown",
                        reply_markup=get_admin_request_markup(req_id)
                    )
                else:
                    bot.send_message(
                        int(ADMIN_ID),
                        caption,
                        parse_mode="Markdown",
                        reply_markup=get_admin_request_markup(req_id)
                    )
            except Exception as adm_err:
                logging.warning(f"Could not forward coin request to admin: {adm_err}")
            return

    if is_group:
        mark_chat_interacted(message.chat.id, enable_signals=False)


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
        mark_chat_interacted(message.chat.id, enable_signals=False)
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


@bot.my_chat_member_handler()
def handle_my_chat_member(update):
    try:
        chat = getattr(update, "chat", None)
        if chat and chat.id:
            if chat.type == "channel":
                set_detected_channel(chat.id)
            elif chat.type in ("group", "supergroup"):
                mark_chat_interacted(chat.id, enable_signals=False)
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


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global forced_market_mode
    user_id = int(call.from_user.id)
    chat = call.message.chat if call.message else None
    chat_id = chat.id if chat else user_id
    is_group = bool(chat and chat.type in ("group", "supergroup", "channel"))
    mark_chat_interacted(chat_id, enable_signals=False)
    ensure_user_wallet(user_id)

    try:
        # Admin approve/reject coin purchase requests
        if call.data and (call.data.startswith("adm_app_") or call.data.startswith("adm_rej_")):
            if int(user_id) != int(ADMIN_ID):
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
                bot.answer_callback_query(call.id, f"✅ +{req_coins} Coins added to {target_uid}!")
                try:
                    bot.send_message(
                        target_uid,
                        "🎉 *আপনার কয়েন রিকোয়েস্ট অ্যাপ্রুভ হয়েছে!*\n"
                        f"• *Request ID:* `{req_id}`\n"
                        f"• *Added Coins:* `+{req_coins}`\n"
                        f"• *Current Balance:* `{new_bal} Coins`",
                        parse_mode="Markdown",
                        reply_markup=get_reply_menu_keyboard()
                    )
                except Exception:
                    pass
                bot.send_message(chat_id, f"✅ Approved `{req_id}` (`+{req_coins}` coins to `{target_uid}`).", parse_mode="Markdown")
            else:
                bot.answer_callback_query(call.id, "❌ Request rejected.")
                try:
                    bot.send_message(
                        target_uid,
                        f"❌ *আপনার কয়েন রিকোয়েস্ট (`{req_id}`) রিজেক্ট করা হয়েছে।* প্রয়োজনে বিকাশ `{BKASH_NUMBER}`-এ যোগাযোগ করুন।",
                        parse_mode="Markdown",
                        reply_markup=get_reply_menu_keyboard()
                    )
                except Exception:
                    pass
                bot.send_message(chat_id, f"❌ Rejected `{req_id}` for `{target_uid}`.", parse_mode="Markdown")
            return

        # Secret admin console callbacks strictly gated to ADMIN_ID
        if call.data and call.data.startswith("sec_"):
            if int(user_id) != int(ADMIN_ID):
                return
            if call.data == "sec_pending_reqs":
                bot.answer_callback_query(call.id, "📥 Loading pending requests...")
                send_pending_requests_to_admin(chat_id)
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
                got_bonus = credit_referral_if_eligible(user_id)
                bot.answer_callback_query(call.id, "✅ ভেরিফিকেশন সফল! ওয়েলকাম মেসেজ দেখানো হচ্ছে।")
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
                bot.send_message(
                    chat_id,
                    "⚡ *গুরুত্বপূর্ণ নিয়ম:*\n"
                    "• অটো সিগন্যাল চালু করতে *🟢 Signal ON* চাপুন।\n"
                    f"• কয়েন কিনতে *💳 Buy Coins* চাপুন (`100 Coins = 10 Taka`, bKash: `{BKASH_NUMBER}`)।",
                    parse_mode="Markdown",
                    reply_markup=get_control_inline_markup()
                )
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

        elif call.data == "inline_refer":
            bot.answer_callback_query(call.id, "🔗 রেফার লিংক প্রস্তুত...")
            bot.send_message(chat_id, build_wallet_and_refer_text(user_id), parse_mode="Markdown", reply_markup=get_reply_menu_keyboard())

        elif call.data == "signal_on":
            set_chat_signal_state(chat_id, True)
            bot.answer_callback_query(call.id, "🟢 সিগন্যাল চালু করা হয়েছে!")
            scope_note = "এই গ্রুপে" if is_group else "এই বটে"
            bot.send_message(chat_id, f"🟢 *{scope_note} অটো সিগন্যাল চালু করা হয়েছে!*", parse_mode="Markdown")
            send_instant_signal_to_one(chat_id)

        elif call.data == "signal_off":
            set_chat_signal_state(chat_id, False)
            bot.answer_callback_query(call.id, "🔴 সিগন্যাল বন্ধ করা হয়েছে!")
            scope_note = "এই গ্রুপে" if is_group else "এই বটে"
            bot.send_message(chat_id, f"🔴 *{scope_note} সিগন্যাল বন্ধ করা হয়েছে।*", parse_mode="Markdown")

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
