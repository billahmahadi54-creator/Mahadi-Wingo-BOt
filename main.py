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

API_URL = "https://sky-predictor-1012593186417.asia-southeast1.run.app/api/wingo-history-30s-100"
CHECK_INTERVAL = 3

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

if not BOT_TOKEN or BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
    raise RuntimeError("Set BOT_TOKEN in this file using a NEW token from @BotFather.")

bot = telebot.TeleBot(BOT_TOKEN)


def cleanup_webhook_safely():
    try:
        bot.remove_webhook()
        time.sleep(1)
        logging.info("Webhook removed successfully.")
    except Exception as wh_err:
        logging.warning(f"Webhook cleanup warning: {wh_err}")


cleanup_webhook_safely()

try:
    bot.set_my_commands([
        types.BotCommand("start", "Start bot & unlimited auto signals"),
        types.BotCommand("signal", "Send live signal right now"),
        types.BotCommand("status", "Show full signal stats & bot status"),
        types.BotCommand("stop", "Pause auto signals"),
    ])
    logging.info("Bot slash commands registered.")
except Exception as cmd_err:
    logging.warning(f"Could not register slash commands: {cmd_err}")


# ==========================================
# WEB SERVER FOR RENDER PORT BINDING
# ==========================================
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Mahadi NX DRK Bot is running 24/7!")

    def log_message(self, format, *args):
        pass


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    logging.info(f"Health-check web server running on port {port}")
    server.serve_forever()


# ==========================================
# GLOBAL STATE & STATS VARIABLES
# ==========================================
state_lock = threading.Lock()
last_processed_issue = None
last_history_count = 0
pending_prediction = None
target_issue = None
signal_message_ids = {}  # {chat_id: message_id}
signals_enabled = True
active_market_mode = "AUTO"

# Signal & streak statistics
total_signals = 0
total_wins = 0
total_losses = 0
current_win_streak = 0
current_loss_streak = 0
highest_win_streak = 0
highest_loss_streak = 0

# Active chats (private bot chats & groups)
active_chats = set()
verified_chats = set()
if str(ADMIN_ID).strip():
    active_chats.add(str(ADMIN_ID).strip())
if GROUP_ID and str(GROUP_ID).strip():
    active_chats.add(str(GROUP_ID).strip())


# ==========================================
# HELPER FUNCTIONS & 4-MARKET PATTERN ENGINE
# ==========================================

def register_chat(chat_id):
    if chat_id is not None:
        cid = str(chat_id).strip()
        if cid:
            with state_lock:
                active_chats.add(cid)
                verified_chats.add(cid)


def get_control_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("▶️ Start Auto", callback_data="start_signal"),
        types.InlineKeyboardButton("⏸ Stop Auto", callback_data="stop_signal"),
        types.InlineKeyboardButton("🎯 Live Signal", callback_data="get_signal"),
        types.InlineKeyboardButton("📊 Stats & Status", callback_data="check_status"),
    )
    return markup


def get_welcome_message():
    return (
        "স্বাগতম মাহাদি ভাইয়ের প্রিমিয়াম বটে! এই বটে পেয়ে যাচ্ছেন সম্পূর্ণ ফ্রি সিগন্যাল। "
        "আমি হচ্ছি মাহাদি ভাইয়ের ছোট ভাই মাহাদি এনএক্স ডিআরকে বট।\n\n"
        "🔄 *Unlimited Auto WinGo 30S Signals:* Active\n"
        "📈 *Market Engine:* ZigZag • Trend • Flow • Markov\n\n"
        "কমান্ড বা বাটন:\n"
        "• `/signal` — সাথে সাথে সিগন্যাল আনুন\n"
        "• `/status` — টোটাল সিগন্যাল, উইন/লস ও হাইয়েস্ট স্ট্রিক দেখুন\n"
        "• `/stop` — অটো সিগন্যাল বিরতি দিন"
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

    return (
        "📈 *Signal Statistics*\n"
        f"• Market Mode: *{m_mode}*\n"
        f"• Total Signals: *{t_sig}*\n"
        f"• Total Wins: *{t_win}* | Total Losses: *{t_loss}*\n"
        f"• Highest Win Streak: *{h_win}* (Current: {c_win})\n"
        f"• Highest Loss Streak: *{h_loss}* (Current: {c_loss})"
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


def fetch_history():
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
                return history
    except Exception as e:
        logging.error(f"API Fetch Error: {e}")

    return []


def determine_big_small(number):
    return "BIG" if number >= 5 else "SMALL"


def _opposite(side):
    return "SMALL" if side == "BIG" else "BIG"


def _pred_zigzag_market(outcomes, idx):
    """Detects alternating BIG/SMALL zigzag rhythm."""
    if idx < 2:
        return None
    if outcomes[idx - 1] != outcomes[idx - 2]:
        return _opposite(outcomes[idx - 1])
    return None


def _pred_trend_market(outcomes, idx):
    """Detects continuation trend when a side repeats for 2+ steps."""
    if idx < 2:
        return None
    if outcomes[idx - 1] == outcomes[idx - 2]:
        return outcomes[idx - 1]
    return None


def _pred_flow_market(outcomes, idx):
    """Detects local flow/cluster rhythm (double pairs or two-one flow)."""
    if idx < 3:
        return None
    # Double pair flow: e.g. BIG, BIG, SMALL, SMALL -> next SMALL (or continuation)
    if idx >= 4 and outcomes[idx - 1] == outcomes[idx - 2] and outcomes[idx - 3] == outcomes[idx - 4]:
        return _opposite(outcomes[idx - 1])
    # Two-one flow: e.g. BIG, BIG, SMALL -> next SMALL
    if outcomes[idx - 2] == outcomes[idx - 3] and outcomes[idx - 1] != outcomes[idx - 2]:
        return outcomes[idx - 1]
    return None


def _pred_markov_market(outcomes, idx):
    """First-order Markov transition prediction up to index `idx`."""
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
    """
    Evaluates ZIGZAG, TREND, FLOW, and MARKOV detectors across recent history
    and picks the highest-accuracy market pattern for the next period.
    """
    global active_market_mode

    if not history:
        with state_lock:
            active_market_mode = "FLOW"
        return "BIG"

    outcomes = [determine_big_small(n) for _, n in history]
    n = len(outcomes)

    if n < 3:
        pred = _opposite(outcomes[-1])
        with state_lock:
            active_market_mode = "ZIGZAG"
        return pred

    # Recent alternating rate (last 8 outcomes)
    recent_slice = outcomes[-8:]
    alt_ratio = (
        sum(1 for a, b in zip(recent_slice, recent_slice[1:]) if a != b)
        / (len(recent_slice) - 1)
    )

    lookback_start = max(3, n - 40)
    best_mode = "MARKOV"
    best_pred = None
    best_score = -1.0

    for mode_name, detector_fn in MARKET_DETECTORS.items():
        hits = 0
        total = 0
        for j in range(lookback_start, n):
            p = detector_fn(outcomes, j)
            if p is not None:
                total += 1
                if p == outcomes[j]:
                    hits += 1

        accuracy = (hits / total) if total > 0 else 0.5
        # Context weight so ZigZag wins in choppy/alternating markets and Trend/Flow in streaks
        weight = 0.0
        if mode_name == "ZIGZAG" and alt_ratio >= 0.65:
            weight += 0.12
        elif mode_name == "TREND" and alt_ratio <= 0.35:
            weight += 0.12
        elif mode_name == "FLOW" and 0.35 < alt_ratio < 0.65:
            weight += 0.08

        score = accuracy + weight
        candidate_pred = detector_fn(outcomes, n)
        if candidate_pred is not None and score > best_score:
            best_score = score
            best_mode = mode_name
            best_pred = candidate_pred

    if best_pred is None:
        best_pred = _opposite(outcomes[-1]) if alt_ratio >= 0.5 else outcomes[-1]
        best_mode = "ZIGZAG" if alt_ratio >= 0.5 else "TREND"

    with state_lock:
        active_market_mode = best_mode

    logging.info(
        f"Market Engine -> Mode: {best_mode} | Score: {best_score:.2f} | "
        f"AltRatio: {alt_ratio:.0%} | Prediction: {best_pred}"
    )
    return best_pred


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


def build_signal_text(target_issue_str, prediction, sig_num):
    period_display = format_period_display(target_issue_str)
    with state_lock:
        mode_lbl = active_market_mode
    return (
        "🎯 *WINGO 30S LIVE SIGNAL* 🎯\n\n"
        f"🔢 Signal #{sig_num} | 📊 Mode: *{mode_lbl}*\n"
        f"📡 Period: `{period_display}`\n"
        f"🎯 Prediction: *{prediction}*\n"
        "⏳ Waiting for result...\n\n"
        "🔮 মাহাদি এনএক্স ডিআরকে বট"
    )


def build_result_text(issue_str, number, actual_result, status, pred_text, sig_num):
    period_display = format_period_display(issue_str)
    with state_lock:
        t_sig = total_signals
        t_win = total_wins
        t_loss = total_losses
        h_win = highest_win_streak
        h_loss = highest_loss_streak
        mode_lbl = active_market_mode

    return (
        "🎯 *WINGO 30S LIVE SIGNAL* 🎯\n\n"
        f"🔢 Signal #{sig_num} | 📊 Mode: *{mode_lbl}*\n"
        f"📡 Period: `{period_display}`\n"
        f"🎯 Prediction: *{pred_text}*\n"
        f"🔢 Number: *{number}* ({actual_result})\n"
        f"🔥 STATUS: *{status}*\n\n"
        f"📊 Total: {t_sig} | ✅ W: {t_win} | ❌ L: {t_loss}\n"
        f"🏆 Max Win Streak: {h_win} | 💀 Max Loss Streak: {h_loss}\n\n"
        "🔮 মাহাদি এনএক্স ডিআরকে বট"
    )


def send_signal_to_chat(chat_id, target_issue_str, prediction, sig_num, quiet_unverified=False, store_msg_id=True):
    cid = str(chat_id).strip()
    message = build_signal_text(target_issue_str, prediction, sig_num)
    try:
        sent = bot.send_message(cid, message, parse_mode="Markdown")
        with state_lock:
            if store_msg_id:
                signal_message_ids[cid] = sent.message_id
            verified_chats.add(cid)
        logging.info(
            f"SIGNAL SENT -> Chat: {cid} | Signal #{sig_num} | "
            f"Period: {format_period_display(target_issue_str)} | Prediction: {prediction}"
        )
        return True
    except ApiTelegramException as e:
        err_text = str(e)
        if "chat not found" in err_text.lower() and quiet_unverified:
            logging.debug(f"Chat {cid} not yet interacted with bot; waiting for user/group interaction.")
        else:
            logging.warning(f"Could not send signal to Chat {cid}: {e}")
        return False


def broadcast_signal(target_issue_str, prediction):
    global total_signals

    with state_lock:
        total_signals += 1
        sig_num = total_signals
        chats_snapshot = list(active_chats)
        verified_snapshot = set(verified_chats)
        signal_message_ids.clear()

    for cid in chats_snapshot:
        quiet = (cid not in verified_snapshot)
        send_signal_to_chat(cid, target_issue_str, prediction, sig_num, quiet_unverified=quiet, store_msg_id=True)


def broadcast_result(issue_str, number, actual_result, status, pred_text, sig_num):
    with state_lock:
        chats_snapshot = list(active_chats)
        verified_snapshot = set(verified_chats)
        msg_map = dict(signal_message_ids)

    updated_message = build_result_text(issue_str, number, actual_result, status, pred_text, sig_num)

    for cid in chats_snapshot:
        msg_id = msg_map.get(cid)
        if msg_id:
            try:
                bot.edit_message_text(
                    chat_id=cid,
                    message_id=msg_id,
                    text=updated_message,
                    parse_mode="Markdown"
                )
                logging.info(
                    f"RESULT EDITED -> Chat: {cid} | Period: {format_period_display(issue_str)} | "
                    f"Result: {number} ({actual_result}) | Status: {status}"
                )
                continue
            except ApiTelegramException as e:
                logging.warning(f"Could not edit message in Chat {cid}: {e}. Sending new result message.")

        try:
            bot.send_message(cid, updated_message, parse_mode="Markdown")
            with state_lock:
                verified_chats.add(cid)
            logging.info(
                f"RESULT SENT -> Chat: {cid} | Period: {format_period_display(issue_str)} | "
                f"Result: {number} ({actual_result}) | Status: {status}"
            )
        except ApiTelegramException as e:
            if "chat not found" in str(e).lower() and cid not in verified_snapshot:
                logging.debug(f"Result skipped for unverified chat {cid} until interacted.")
            else:
                logging.warning(f"Could not send result to Chat {cid}: {e}")


def send_instant_snapshot(chat_id):
    cid = str(chat_id).strip()
    register_chat(cid)

    history = fetch_history()
    if not history:
        bot.send_message(cid, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না, একটু পর আবার চেষ্টা করুন।")
        return

    issue_number, _ = history[-1]
    next_issue = get_next_issue_str(issue_number)
    pred = analyze_patterns(history)

    with state_lock:
        cur_sig_num = total_signals if total_signals > 0 else 1

    ok = send_signal_to_chat(cid, next_issue, pred, cur_sig_num, quiet_unverified=False, store_msg_id=False)
    if not ok:
        bot.send_message(
            cid,
            "⚠️ এই চ্যাট/গ্রুপে সিগন্যাল পাঠাতে সমস্যা হচ্ছে। বটকে গ্রুপে অ্যাড করে Send Message পারমিশন দিন।"
        )


def build_full_status_text():
    with state_lock:
        active_flag = "ON (Unlimited)" if signals_enabled else "OFF"
        l_issue = last_processed_issue or "N/A"
        t_issue = target_issue or "N/A"
        h_count = last_history_count
        v_list = ", ".join(sorted(verified_chats)) if verified_chats else "None yet"

    return (
        f"✅ *Bot Status:* Active | Auto Signal: *{active_flag}*\n"
        f"📡 Last Completed Issue: `{l_issue}`\n"
        f"🎯 Active Target Period: `{t_issue}`\n"
        f"📊 Latest results from API: *{h_count}*\n"
        f"💬 Connected Chats: `{v_list}`\n\n"
        + format_stats_block()
    )


# ==========================================
# TELEGRAM COMMAND & BUTTON HANDLERS
# ==========================================

@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    global signals_enabled
    register_chat(message.chat.id)
    with state_lock:
        signals_enabled = True

    bot.reply_to(message, get_welcome_message(), parse_mode="Markdown", reply_markup=get_control_markup())
    send_instant_snapshot(message.chat.id)


@bot.message_handler(commands=["signal"])
def handle_signal_cmd(message):
    global signals_enabled
    register_chat(message.chat.id)
    with state_lock:
        signals_enabled = True
    send_instant_snapshot(message.chat.id)


@bot.message_handler(commands=["stop"])
def handle_stop_cmd(message):
    global signals_enabled
    register_chat(message.chat.id)
    with state_lock:
        signals_enabled = False
    bot.reply_to(
        message,
        "⏸ অটো সিগন্যাল সাময়িকভাবে বন্ধ করা হয়েছে। আবার আনলিমিটেড চালু করতে `/start` বা `▶️ Start Auto` চাপুন।",
        parse_mode="Markdown",
        reply_markup=get_control_markup()
    )


@bot.message_handler(commands=["status", "stats"])
def handle_status(message):
    register_chat(message.chat.id)
    bot.reply_to(message, build_full_status_text(), parse_mode="Markdown", reply_markup=get_control_markup())


@bot.message_handler(content_types=["new_chat_members"])
def handle_new_member(message):
    register_chat(message.chat.id)
    try:
        bot_id = bot.get_me().id
    except Exception:
        bot_id = None

    for member in message.new_chat_members:
        if bot_id and member.id == bot_id:
            bot.send_message(
                message.chat.id,
                get_welcome_message(),
                parse_mode="Markdown",
                reply_markup=get_control_markup()
            )
            send_instant_snapshot(message.chat.id)


@bot.message_handler(func=lambda msg: True, content_types=["text"])
def handle_any_group_or_private_message(message):
    if message.chat and message.chat.id is not None:
        cid = str(message.chat.id).strip()
        if cid:
            with state_lock:
                active_chats.add(cid)


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global signals_enabled
    chat_id = call.message.chat.id if call.message else call.from_user.id
    register_chat(chat_id)

    try:
        if call.data == "start_signal":
            with state_lock:
                signals_enabled = True
            bot.answer_callback_query(call.id, "▶️ আনলিমিটেড অটো সিগন্যাল চালু!")
            bot.send_message(chat_id, get_welcome_message(), parse_mode="Markdown", reply_markup=get_control_markup())
            send_instant_snapshot(chat_id)

        elif call.data == "stop_signal":
            with state_lock:
                signals_enabled = False
            bot.answer_callback_query(call.id, "⏸ সিগন্যাল বন্ধ করা হয়েছে!")
            bot.send_message(chat_id, "⏸ অটো সিগন্যাল বন্ধ রাখা হয়েছে।", reply_markup=get_control_markup())

        elif call.data == "get_signal":
            with state_lock:
                signals_enabled = True
            bot.answer_callback_query(call.id, "🎯 লাইভ সিগন্যাল পাঠানো হচ্ছে...")
            send_instant_snapshot(chat_id)

        elif call.data == "check_status":
            bot.answer_callback_query(call.id, "📊 স্ট্যাটস আপডেট হচ্ছে...")
            bot.send_message(chat_id, build_full_status_text(), parse_mode="Markdown", reply_markup=get_control_markup())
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
                timeout=10,
                long_polling_timeout=5,
                skip_pending=True,
                allowed_updates=["message", "callback_query", "chat_member", "my_chat_member"]
            )
            conflict_wait = 10
        except ApiTelegramException as e:
            err_str = str(e)
            if "409" in err_str or "conflict" in err_str.lower():
                logging.warning(f"Telegram 409 conflict detected; waiting {conflict_wait}s before re-syncing...")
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
# MAIN UNLIMITED AUTOMATION LOOP
# ==========================================

def run_auto_system():
    global last_processed_issue, pending_prediction, target_issue, last_history_count

    logging.info("Unlimited Auto Win/Loss System started monitoring API...")

    while True:
        try:
            with state_lock:
                is_enabled = signals_enabled

            if not is_enabled:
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
                    pred = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred

                    logging.info(f"Initial signal -> Last: {issue_number} | Target: {next_issue} | Pred: {pred}")
                    broadcast_signal(next_issue, pred)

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
                        broadcast_result(issue_number, number, actual_result, status, cur_pred, cur_sig_num)

                    pred = analyze_patterns(history)
                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred

                    logging.info(f"Next unlimited signal -> Completed: {issue_number} | Target: {next_issue} | Pred: {pred}")
                    broadcast_signal(next_issue, pred)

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
