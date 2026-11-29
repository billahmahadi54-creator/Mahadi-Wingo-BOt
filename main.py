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

# Private channel invite link & ID (required for private bot users ONLY; never for groups)
FORCE_CHANNEL_URL = "https://t.me/+KiTyaxnZGzs5NTNl"
FORCE_CHANNEL_ID = ""  # Auto-detected when bot is Admin in channel, or put "-100..." here
ENABLE_PRIVATE_CHANNEL_LOCK = True

API_URL = "https://sky-predictor-1012593186417.asia-southeast1.run.app/api/wingo-history-30s-100"
CHECK_INTERVAL = 3

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

if not BOT_TOKEN or BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
    raise RuntimeError("Set BOT_TOKEN in this file using a NEW token from @BotFather.")

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=8)


def cleanup_webhook_safely():
    try:
        bot.remove_webhook(drop_pending_updates=True)
        time.sleep(1)
        logging.info("Webhook removed and pending updates cleared.")
    except Exception as wh_err:
        logging.warning(f"Webhook cleanup warning: {wh_err}")


cleanup_webhook_safely()

try:
    bot.set_my_commands([
        types.BotCommand("start", "Start bot & verify channel (private)"),
        types.BotCommand("on", "Turn ON auto signals in this chat/group"),
        types.BotCommand("off", "Turn OFF auto signals in this chat/group"),
        types.BotCommand("signal", "Get live WinGo 30S signal now"),
        types.BotCommand("last10", "Show last 10 results & market strip"),
        types.BotCommand("stats", "Show total signals, win/loss & streaks"),
        types.BotCommand("mode", "Switch ZigZag / Trend / Flow / Markov"),
    ])
    logging.info("Bot slash commands registered.")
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
    time.sleep(20)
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
# GLOBAL STATE & STATS VARIABLES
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

# Verified private user IDs (who completed channel join + verify)
verified_private_users = set()
if ADMIN_ID:
    verified_private_users.add(int(ADMIN_ID))

# Chats that have actually interacted with THIS bot instance
interacted_chats = set()

# Per-chat signal ON/OFF state: {chat_id_str: bool}
chat_signal_enabled = {}
if GROUP_ID and str(GROUP_ID).strip():
    chat_signal_enabled[str(GROUP_ID).strip()] = True
if ADMIN_ID:
    chat_signal_enabled[str(ADMIN_ID).strip()] = True


# ==========================================
# PRIVATE CHANNEL LOCK (ONLY FOR PRIVATE USERS)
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
        with state_lock:
            verified_private_users.discard(uid)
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
        types.InlineKeyboardButton("📢 প্রাইভেট চ্যানেল জয়েন করুন", url=ch_url),
        types.InlineKeyboardButton("✅ ভেরিফাই করুন", callback_data="verify_channel"),
    )
    return markup


def send_lock_prompt(chat_id, reply_to_msg=None):
    text = (
        "╔══════════════════════════════╗\n"
        "       🔒 *বট লকড — CHANNEL LOCK* 🔒\n"
        "╚══════════════════════════════╝\n\n"
        "নিচের *প্রাইভেট চ্যানেলটি জয়েন করে ভেরিফাই ক্লিক করো*।\n"
        "ভেরিফাই না করা পর্যন্ত প্রাইভেট বটে কোনো সিগন্যাল যাবে না!\n\n"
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
            "🔒 আগে চ্যানেল জয়েন করে ভেরিফাই করুন!",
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


def get_control_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🟢 Signal ON", callback_data="signal_on"),
        types.InlineKeyboardButton("🔴 Signal OFF", callback_data="signal_off"),
        types.InlineKeyboardButton("🎯 Live Signal", callback_data="get_signal"),
        types.InlineKeyboardButton("📜 Last 10", callback_data="show_last10"),
        types.InlineKeyboardButton("📊 Stats & Streak", callback_data="check_status"),
        types.InlineKeyboardButton("🔀 Switch Mode", callback_data="cycle_mode"),
    )
    return markup


def get_welcome_message(is_group=False):
    scope_txt = (
        "👥 *Group Mode:* চ্যানেল লক ছাড়াই সরাসরি সিগন্যাল ও রেজাল্ট চালু আছে!"
        if is_group
        else "🔐 *Private Mode:* চ্যানেল ভেরিফিকেশন সম্পন্ন ও আনলক হয়েছে!"
    )
    return (
        "╔══════════════════════════════╗\n"
        "     ✨ *MAHADI NX DRK PREMIUM BOT* ✨\n"
        "╚══════════════════════════════╝\n\n"
        "স্বাগতম মাহাদি ভাইয়ের প্রিমিয়াম বটে! এই বটে পেয়ে যাচ্ছেন সম্পূর্ণ ফ্রি সিগন্যাল। "
        "আমি হচ্ছি মাহাদি ভাইয়ের ছোট ভাই *মাহাদি এনএক্স ডিআরকে বট*।\n\n"
        f"{scope_txt}\n"
        "🧠 *4-Market Engine:* `ZigZag` • `Trend` • `Flow` • `Markov`\n"
        "🏆 *Separate Result Alerts:* প্রতি রেজাল্টে আলাদা WIN/LOSS মেসেজ\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "• `/on` — সিগন্যাল চালু   |   `/off` — সিগন্যাল বন্ধ\n"
        "• `/signal` — সাথে সাথে সিগন্যাল\n"
        "• `/last10` — শেষ ১০ রেজাল্ট   |   `/stats` — স্ট্যাটস\n"
        "• `/mode` — মার্কেট মোড পরিবর্তন"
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

    logging.info(
        f"Market Engine -> Mode: {best_mode} ({market_tag}) | Conf: {conf}% | Pred: {best_pred}"
    )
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


def build_separate_result_text(issue_str, number, actual_result, status, pred_text, sig_num):
    period_display = format_period_display(issue_str)
    with state_lock:
        t_sig = total_signals
        t_win = total_wins
        t_loss = total_losses
        h_win = highest_win_streak
        h_loss = highest_loss_streak
        c_win = current_win_streak
        c_loss = current_loss_streak
        mode_lbl = active_market_mode

    decided = t_win + t_loss
    win_rate = (t_win / decided * 100.0) if decided > 0 else 0.0
    is_win_flag = "WIN" in status
    banner = "🏆 *WIN ALERT — TARGET HIT!* 🏆" if is_win_flag else "💥 *LOSS ALERT — NEXT STEP READY* 💥"
    streak_line = f"🔥 *Win Streak:* `{c_win}` *(Max: {h_win})*" if is_win_flag else f"🛡️ *Loss Streak:* `{c_loss}` *(Max: {h_loss})*"

    return (
        "╔══════════════════════════════╗\n"
        f"   {banner}\n"
        "╚══════════════════════════════╝\n\n"
        f"🔢 *Signal:* `#{sig_num}`   |   🧠 *Mode:* `{mode_lbl}`\n"
        f"📡 *Period:* `{period_display}`\n"
        f"🎯 *Predicted:* `{pred_text}`   |   🎲 *Actual:* `{number} ({actual_result})`\n"
        f"🏅 *Result:* *{status}*\n"
        f"{streak_line}\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 *Total:* `{t_sig}` | ✅ *W:* `{t_win}` | ❌ *L:* `{t_loss}` | 🎯 *Acc:* `{win_rate:.1f}%`\n"
        "🔮 *মাহাদি এনএক্স ডিআরকে বট*"
    )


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
            logging.info(f"Chat {cid} has not started this bot token yet; waiting for user/group activity.")
        else:
            logging.warning(f"Could not send message to Chat {cid}: {e}")
        return False


def send_signal_to_chat(chat_id, target_issue_str, prediction, sig_num, conf_pct, m_tag):
    cid = str(chat_id).strip()
    message = build_signal_text(target_issue_str, prediction, sig_num, conf_pct, m_tag)
    ok = _safe_send_message(cid, message)
    if ok:
        logging.info(
            f"SIGNAL SENT -> Chat: {cid} | Signal #{sig_num} | "
            f"Period: {format_period_display(target_issue_str)} | Prediction: {prediction}"
        )
    return ok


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


def broadcast_separate_result(issue_str, number, actual_result, status, pred_text, sig_num):
    eligible_chats = get_eligible_signal_chats()
    if not eligible_chats:
        return

    result_msg = build_separate_result_text(issue_str, number, actual_result, status, pred_text, sig_num)

    for cid in eligible_chats:
        if not is_chat_signal_enabled(cid):
            continue
        if _safe_send_message(cid, result_msg):
            logging.info(
                f"SEPARATE RESULT SENT -> Chat: {cid} | Period: {format_period_display(issue_str)} | "
                f"Result: {number} ({actual_result}) | Status: {status}"
            )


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

    ok = send_signal_to_chat(cid, next_issue, pred, cur_sig_num, conf_pct, m_tag)
    if not ok:
        _safe_send_message(
            cid,
            "⚠️ এই চ্যাট/গ্রুপে মেসেজ পাঠাতে সমস্যা হচ্ছে। বটকে গ্রুপে অ্যাড করে Send Message পারমিশন দিন।"
        )


def build_full_status_text(chat_id):
    cid = str(chat_id).strip()
    with state_lock:
        chat_on = bool(chat_signal_enabled.get(cid, False))
        l_issue = last_processed_issue or "N/A"
        t_issue = target_issue or "N/A"
        h_count = last_history_count
        ch_id_disp = detected_channel_id or "Not detected yet (Add bot as Admin in channel)"

    state_badge = "🟢 ON" if chat_on else "🔴 OFF"
    return (
        "╔══════════════════════════════╗\n"
        "        🤖 *BOT & CHAT STATUS* 🤖\n"
        "╚══════════════════════════════╝\n"
        f"• *This Chat Signal:* *{state_badge}*\n"
        f"• *Channel Lock ID:* `{ch_id_disp}`\n"
        f"• *Last Issue:* `{l_issue}`\n"
        f"• *Target Period:* `{t_issue}`\n"
        f"• *API History:* `{h_count}` records\n\n"
        + format_stats_block()
    )


# ==========================================
# TELEGRAM COMMAND, CHANNEL & BUTTON HANDLERS
# ==========================================

@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    if not check_access_allowed(message, is_callback=False):
        return

    set_chat_signal_state(message.chat.id, True)
    bot.reply_to(message, get_welcome_message(is_group=is_group), parse_mode="Markdown", reply_markup=get_control_markup())
    send_instant_signal_to_one(message.chat.id)


@bot.message_handler(commands=["on"])
def handle_on_cmd(message):
    mark_chat_interacted(message.chat.id, enable_signals=True)
    is_group = bool(message.chat and message.chat.type in ("group", "supergroup", "channel"))
    if not check_access_allowed(message, is_callback=False):
        return

    set_chat_signal_state(message.chat.id, True)
    scope_note = "এই গ্রুপে" if is_group else "এই বটে"
    bot.reply_to(
        message,
        f"🟢 *{scope_note} অটো সিগন্যাল চালু করা হয়েছে!*",
        parse_mode="Markdown",
        reply_markup=get_control_markup()
    )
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
        f"🔴 *{scope_note} সিগন্যাল বন্ধ করা হয়েছে।* আবার চালু করতে `/on` বা `🟢 Signal ON` চাপুন।",
        parse_mode="Markdown",
        reply_markup=get_control_markup()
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
    bot.reply_to(message, format_last10_text(hist), parse_mode="Markdown", reply_markup=get_control_markup())


@bot.message_handler(commands=["status", "stats"])
def handle_status(message):
    mark_chat_interacted(message.chat.id, enable_signals=False)
    if not check_access_allowed(message, is_callback=False):
        return
    bot.reply_to(message, build_full_status_text(message.chat.id), parse_mode="Markdown", reply_markup=get_control_markup())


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

    bot.reply_to(
        message,
        f"🔀 *মার্কেট প্যাটার্ন মোড সেট হয়েছে:* `{new_m}`",
        parse_mode="Markdown",
        reply_markup=get_control_markup()
    )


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
                    reply_markup=get_control_markup()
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
                with state_lock:
                    verified_private_users.add(int(user.id))
    except Exception as e:
        logging.debug(f"chat_member_handler note: {e}")


@bot.channel_post_handler(func=lambda msg: True)
def handle_channel_post(message):
    if message.chat and message.chat.id:
        set_detected_channel(message.chat.id)


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global forced_market_mode
    user_id = call.from_user.id
    chat = call.message.chat if call.message else None
    chat_id = chat.id if chat else user_id
    is_group = bool(chat and chat.type in ("group", "supergroup", "channel"))
    mark_chat_interacted(chat_id, enable_signals=True)

    try:
        if call.data == "verify_channel":
            if is_private_user_verified(user_id):
                set_chat_signal_state(chat_id, True)
                bot.answer_callback_query(call.id, "✅ চ্যানেল ভেরিফিকেশন সফল! বট আনলক হয়েছে।")
                try:
                    if call.message:
                        bot.delete_message(chat_id, call.message.message_id)
                except Exception:
                    pass
                bot.send_message(chat_id, get_welcome_message(is_group=False), parse_mode="Markdown", reply_markup=get_control_markup())
                send_instant_signal_to_one(chat_id)
            else:
                ch_ready = bool(get_effective_channel_id())
                alert_msg = (
                    "❌ এখনো প্রাইভেট চ্যানেলে জয়েন করা হয়নি! আগে চ্যানেল জয়েন করে ভেরিফাই করুন।"
                    if ch_ready
                    else "🔒 চ্যানেল ভেরিফিকেশন সক্রিয় করতে প্রাইভেট চ্যানেলে বটকে Admin করে চ্যানেলে একটি মেসেজ দিন।"
                )
                bot.answer_callback_query(call.id, alert_msg, show_alert=True)
            return

        if not check_access_allowed(call, is_callback=True):
            return

        if call.data == "signal_on":
            set_chat_signal_state(chat_id, True)
            bot.answer_callback_query(call.id, "🟢 সিগন্যাল চালু করা হয়েছে!")
            scope_note = "এই গ্রুপে" if is_group else "এই বটে"
            bot.send_message(chat_id, f"🟢 *{scope_note} সিগন্যাল চালু আছে!*", parse_mode="Markdown", reply_markup=get_control_markup())
            send_instant_signal_to_one(chat_id)

        elif call.data == "signal_off":
            set_chat_signal_state(chat_id, False)
            bot.answer_callback_query(call.id, "🔴 সিগন্যাল বন্ধ করা হয়েছে!")
            scope_note = "এই গ্রুপে" if is_group else "এই বটে"
            bot.send_message(chat_id, f"🔴 *{scope_note} সিগন্যাল বন্ধ করা হয়েছে।*", parse_mode="Markdown", reply_markup=get_control_markup())

        elif call.data == "get_signal":
            bot.answer_callback_query(call.id, "🎯 লাইভ সিগন্যাল পাঠানো হচ্ছে...")
            send_instant_signal_to_one(chat_id)

        elif call.data == "show_last10":
            bot.answer_callback_query(call.id, "📜 শেষ ১০টি রেজাল্ট...")
            hist = fetch_history()
            bot.send_message(chat_id, format_last10_text(hist), parse_mode="Markdown", reply_markup=get_control_markup())

        elif call.data == "check_status":
            bot.answer_callback_query(call.id, "📊 স্ট্যাটস আপডেট হচ্ছে...")
            bot.send_message(chat_id, build_full_status_text(chat_id), parse_mode="Markdown", reply_markup=get_control_markup())

        elif call.data == "cycle_mode":
            modes = ["AUTO", "ZIGZAG", "TREND", "FLOW", "MARKOV"]
            with state_lock:
                idx = modes.index(forced_market_mode) if forced_market_mode in modes else 0
                forced_market_mode = modes[(idx + 1) % len(modes)]
                new_m = forced_market_mode
            bot.answer_callback_query(call.id, f"🔀 মোড: {new_m}")
            bot.send_message(
                chat_id,
                f"🔀 *মার্কেট প্যাটার্ন মোড সেট হয়েছে:* `{new_m}`",
                parse_mode="Markdown",
                reply_markup=get_control_markup()
            )
    except Exception as cb_err:
        logging.error(f"Callback error: {cb_err}")


# ==========================================
# TELEGRAM POLLING (runs in background thread)
# ==========================================

def start_telegram_polling():
    logging.info("Telegram polling thread started.")
    conflict_wait = 10
    while True:
        try:
            bot.infinity_polling(
                timeout=15,
                long_polling_timeout=10,
                skip_pending=True,
                allowed_updates=["message", "callback_query", "chat_member", "my_chat_member", "channel_post"]
            )
            conflict_wait = 10
        except ApiTelegramException as e:
            err_str = str(e)
            if "409" in err_str or "conflict" in err_str.lower():
                logging.warning(f"Telegram 409 conflict detected; resetting session & waiting {conflict_wait}s...")
                try:
                    bot.stop_polling()
                except Exception:
                    pass
                time.sleep(conflict_wait)
                conflict_wait = min(30, conflict_wait + 5)
                cleanup_webhook_safely()
            else:
                logging.error(f"Telegram polling error: {e}. Retrying in 5s...")
                time.sleep(5)
        except Exception as e:
            logging.error(f"Polling unexpected error: {e}. Retrying in 5s...")
            time.sleep(5)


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
                    cur_sig_num = total_signals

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
                        status = "✅ WIN" if is_win else "❌ LOSS"
                        record_outcome(is_win)
                        broadcast_separate_result(issue_number, number, actual_result, status, cur_pred, cur_sig_num)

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
