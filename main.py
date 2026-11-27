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
CHECK_INTERVAL = 5  # Time in seconds between API checks

# Configure Logging
logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# Initialize Bot & Remove Any Active Webhook (Prevents 409 Conflict)
if not BOT_TOKEN or BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
    raise RuntimeError("Set BOT_TOKEN in this file using a NEW token from @BotFather.")

bot = telebot.TeleBot(BOT_TOKEN)

try:
    bot.remove_webhook()
    time.sleep(1)
    logging.info("Webhook removed successfully.")
except Exception as wh_err:
    logging.warning(f"Webhook cleanup warning: {wh_err}")

# Register slash command menu in Telegram
try:
    bot.set_my_commands([
        types.BotCommand("start", "Start bot & show control buttons"),
        types.BotCommand("signal", "Send/refresh live signal now"),
        types.BotCommand("stop", "Pause auto signals"),
        types.BotCommand("status", "Check bot & API status"),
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
        self.wfile.write(b"YX Trader Ai Bot is running 24/7!")

    def log_message(self, format, *args):
        pass


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    logging.info(f"Health-check web server running on port {port}")
    server.serve_forever()


# ==========================================
# GLOBAL STATE VARIABLES
# ==========================================
state_lock = threading.Lock()
last_processed_issue = None
last_history_count = 0
pending_prediction = None
target_issue = None
signal_message_ids = {}  # {chat_id: message_id}
signals_enabled = True

# Active chats (both private bot chats and groups)
active_chats = set()
for initial_id in (str(ADMIN_ID), str(GROUP_ID) if GROUP_ID else ""):
    if initial_id:
        active_chats.add(initial_id)

markov_table = {
    "BIG":   {"BIG": 0, "SMALL": 0},
    "SMALL": {"BIG": 0, "SMALL": 0}
}
markov_table_2nd = {}
SECOND_ORDER_MIN_DATA = 30


# ==========================================
# HELPER FUNCTIONS & PATTERN ENGINE
# ==========================================

def register_chat(chat_id):
    if chat_id is not None:
        cid = str(chat_id)
        with state_lock:
            active_chats.add(cid)


def get_control_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("▶️ Start Signal", callback_data="start_signal"),
        types.InlineKeyboardButton("⏸ Stop Signal", callback_data="stop_signal"),
        types.InlineKeyboardButton("🎯 Get Signal", callback_data="get_signal"),
        types.InlineKeyboardButton("📊 Status", callback_data="check_status"),
    )
    return markup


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


def update_markov(history):
    global markov_table, markov_table_2nd

    markov_table = {
        "BIG":   {"BIG": 0, "SMALL": 0},
        "SMALL": {"BIG": 0, "SMALL": 0}
    }
    markov_table_2nd = {}

    outcomes = [determine_big_small(n) for n in list(history)]

    for i in range(1, len(outcomes)):
        prev = outcomes[i - 1]
        curr = outcomes[i]
        markov_table[prev][curr] += 1

        if i >= 2:
            key = f"{outcomes[i-2]}|{outcomes[i-1]}"
            if key not in markov_table_2nd:
                markov_table_2nd[key] = {"BIG": 0, "SMALL": 0}
            markov_table_2nd[key][curr] += 1


PATTERN_NAMES = ('streak3', 'streak2', 'two_one', 'double', 'zigzag1')
PATTERN_MIN_CASES = 5


def _pattern_pred_at(outcomes, j, name):
    if j < 5:
        return None
    if name == 'streak2':
        return outcomes[j - 1] if outcomes[j - 1] == outcomes[j - 2] else None
    if name == 'streak3':
        if j >= 3 and outcomes[j - 1] == outcomes[j - 2] == outcomes[j - 3]:
            return outcomes[j - 1]
        return None
    if name == 'zigzag1':
        if outcomes[j - 1] != outcomes[j - 2]:
            return 'SMALL' if outcomes[j - 1] == 'BIG' else 'BIG'
        return None
    if name == 'double':
        if (j >= 4 and outcomes[j - 1] == outcomes[j - 2]
                and outcomes[j - 3] == outcomes[j - 4]
                and outcomes[j - 1] != outcomes[j - 3]):
            return outcomes[j - 1]
        return None
    if name == 'two_one':
        if (j >= 3 and outcomes[j - 1] != outcomes[j - 2]
                and outcomes[j - 2] == outcomes[j - 3]):
            return outcomes[j - 1]
        return None
    return None


def _alt_rate_last10(outcomes):
    w = outcomes[-10:]
    if len(w) < 2:
        return 0.5
    return sum(1 for a, b in zip(w, w[1:]) if a != b) / (len(w) - 1)


def _repeat_rate(outcomes):
    if len(outcomes) < 2:
        return 0.5
    return sum(1 for a, b in zip(outcomes, outcomes[1:]) if a == b) / (len(outcomes) - 1)


def analyze_patterns(history):
    if len(history) < 2:
        return "BIG" if (len(history) % 2 == 0) else "SMALL"

    outcomes = [determine_big_small(n) for n in list(history)]
    n = len(outcomes)

    alt10 = _alt_rate_last10(outcomes)
    best_name = None
    best_pred = None
    best_score = 0.5
    lo = max(5, n - 100)
    for name in PATTERN_NAMES:
        hits = tot = 0
        for j in range(lo, n):
            p = _pattern_pred_at(outcomes, j, name)
            if p is None:
                continue
            tot += 1
            hits += (p == outcomes[j])
        if tot < PATTERN_MIN_CASES:
            continue
        score = hits / tot
        if alt10 >= 0.7 and name == 'zigzag1':
            score += 0.05
        if alt10 <= 0.3 and name in ('streak2', 'streak3'):
            score += 0.05
        if score > best_score:
            cur = _pattern_pred_at(outcomes, n, name)
            if cur is not None:
                best_score = score
                best_name = name
                best_pred = cur
    if best_pred is not None:
        logging.info(
            f"Pattern {best_name} | score {best_score:.0%} | "
            f"last10 alt {alt10:.0%} -> {best_pred}"
        )
        return best_pred

    repeat = _repeat_rate(outcomes)
    prediction = outcomes[-1] if repeat >= 0.5 else (
        'SMALL' if outcomes[-1] == 'BIG' else 'BIG')
    logging.info(
        f"RepeatRate | repeat {repeat:.0%} | Last: {outcomes[-1]} -> {prediction}"
    )
    return prediction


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


def build_signal_text(target_issue_str, prediction):
    period_display = format_period_display(target_issue_str)
    return (
        "🎯 WINGO 30S LIVE SIGNAL 🎯\n\n"
        f"📡 Period: {period_display}\n"
        f"🎯 Prediction: {prediction}\n"
        "⏳ Waiting for result...\n\n"
        "🔮 YX Trader Ai Prediction"
    )


def build_result_text(issue_str, number, actual_result, status, pred_text):
    period_display = format_period_display(issue_str)
    return (
        "🎯 WINGO 30S LIVE SIGNAL 🎯\n\n"
        f"📡 Period: {period_display}\n"
        f"🎯 Prediction: {pred_text}\n"
        f"🔢 Number: {number} ({actual_result})\n"
        f"🔥 STATUS: {status}\n\n"
        "🔮 YX Trader Ai Prediction"
    )


def send_signal_to_chat(chat_id, target_issue_str, prediction):
    cid = str(chat_id)
    message = build_signal_text(target_issue_str, prediction)
    try:
        sent = bot.send_message(cid, message)
        with state_lock:
            signal_message_ids[cid] = sent.message_id
        logging.info(
            f"SIGNAL SENT -> Chat: {cid} | Period: {format_period_display(target_issue_str)} | "
            f"Prediction: {prediction} | msg_id: {sent.message_id}"
        )
        return True
    except ApiTelegramException as e:
        logging.warning(f"Could not send signal to Chat {cid}: {e}")
        return False


def send_signal_message(target_issue_str, prediction):
    if not signals_enabled:
        return

    with state_lock:
        chats_snapshot = list(active_chats)
        signal_message_ids.clear()

    for cid in chats_snapshot:
        send_signal_to_chat(cid, target_issue_str, prediction)


def send_result_message(issue_str, number, actual_result, status):
    with state_lock:
        chats_snapshot = list(active_chats)
        msg_map = dict(signal_message_ids)
        pred_text = pending_prediction

    updated_message = build_result_text(issue_str, number, actual_result, status, pred_text)

    for cid in chats_snapshot:
        msg_id = msg_map.get(cid)
        if msg_id:
            try:
                bot.edit_message_text(
                    chat_id=cid,
                    message_id=msg_id,
                    text=updated_message
                )
                logging.info(
                    f"RESULT EDITED -> Chat: {cid} | Period: {format_period_display(issue_str)} | "
                    f"Result: {number} ({actual_result}) | Status: {status}"
                )
                continue
            except ApiTelegramException as e:
                logging.warning(f"Could not edit message in Chat {cid}: {e}. Sending new message.")

        try:
            bot.send_message(cid, updated_message)
            logging.info(
                f"RESULT SENT (new) -> Chat: {cid} | Period: {format_period_display(issue_str)} | "
                f"Result: {number} ({actual_result}) | Status: {status}"
            )
        except ApiTelegramException as e:
            logging.warning(f"Could not send result to Chat {cid}: {e}")


def trigger_immediate_signal(chat_id):
    global target_issue, pending_prediction, last_processed_issue, last_history_count

    cid = str(chat_id)
    register_chat(cid)

    history = fetch_history()
    if not history:
        bot.send_message(cid, "⚠️ API থেকে এখন ডেটা পাওয়া যাচ্ছে না, একটু পর আবার চেষ্টা করুন।")
        return

    with state_lock:
        last_history_count = len(history)
        issue_number, number = history[-1]
        if not target_issue or not pending_prediction:
            last_processed_issue = issue_number
            numbers = [n for _, n in history]
            target_issue = get_next_issue_str(issue_number)
            pending_prediction = analyze_patterns(numbers)
        cur_target = target_issue
        cur_pred = pending_prediction

    ok = send_signal_to_chat(cid, cur_target, cur_pred)
    if not ok:
        bot.send_message(cid, "⚠️ এই চ্যাট/গ্রুপে সিগন্যাল পাঠাতে সমস্যা হচ্ছে। বটকে গ্রুপে অ্যাড করে Send Message পারমিশন দিন।")


# ==========================================
# TELEGRAM COMMAND & BUTTON HANDLERS
# ==========================================

@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    global signals_enabled
    register_chat(message.chat.id)
    with state_lock:
        signals_enabled = True

    text = (
        "🤖 *YX Trader Ai Signal Bot* চালু আছে!\n\n"
        "এই চ্যাট ও যুক্ত গ্রুপে অটোমেটিক WinGo 30S সিগন্যাল যাবে।\n"
        "নিচের বাটন বা কমান্ড ব্যবহার করুন:\n"
        "• `/signal` — সাথে সাথে সিগন্যাল আনুন\n"
        "• `/stop` — অটো সিগন্যাল বিরতি দিন\n"
        "• `/status` — বটের অবস্থা দেখুন"
    )
    bot.reply_to(message, text, parse_mode="Markdown", reply_markup=get_control_markup())
    trigger_immediate_signal(message.chat.id)


@bot.message_handler(commands=["signal"])
def handle_signal_cmd(message):
    global signals_enabled
    register_chat(message.chat.id)
    with state_lock:
        signals_enabled = True
    trigger_immediate_signal(message.chat.id)


@bot.message_handler(commands=["stop"])
def handle_stop_cmd(message):
    global signals_enabled
    register_chat(message.chat.id)
    with state_lock:
        signals_enabled = False
    bot.reply_to(
        message,
        "⏸ অটো সিগন্যাল সাময়িকভাবে বন্ধ করা হয়েছে। আবার চালু করতে `/start` বা নিচের বাটন চাপুন।",
        parse_mode="Markdown",
        reply_markup=get_control_markup()
    )


@bot.message_handler(commands=["status"])
def handle_status(message):
    register_chat(message.chat.id)
    with state_lock:
        chats_list = ", ".join(sorted(active_chats)) if active_chats else "None"
        status_msg = (
            f"✅ Bot is active (Auto Signal: {'ON' if signals_enabled else 'OFF'})\n"
            f"📡 Last Issue: {last_processed_issue or 'N/A'}\n"
            f"🎯 Target Issue: {target_issue or 'N/A'}\n"
            f"📊 Latest results from API: {last_history_count}\n"
            f"💬 Active Chats: {chats_list}"
        )
    bot.reply_to(message, status_msg, reply_markup=get_control_markup())


@bot.message_handler(content_types=["new_chat_members"])
def handle_new_member(message):
    register_chat(message.chat.id)
    for member in message.new_chat_members:
        if member.id == bot.get_me().id:
            bot.send_message(
                message.chat.id,
                "🤖 ধন্যবাদ! এই গ্রুপে *YX Trader Ai Signal Bot* যুক্ত হয়েছে।\n"
                "নিচের বাটন দিয়ে সিগন্যাল কন্ট্রোল করতে পারেন:",
                parse_mode="Markdown",
                reply_markup=get_control_markup()
            )
            trigger_immediate_signal(message.chat.id)


@bot.callback_query_handler(func=lambda call: True)
def handle_callback_buttons(call):
    global signals_enabled
    chat_id = call.message.chat.id if call.message else call.from_user.id
    register_chat(chat_id)

    try:
        if call.data == "start_signal":
            with state_lock:
                signals_enabled = True
            bot.answer_callback_query(call.id, "▶️ সিগন্যাল চালু করা হয়েছে!")
            trigger_immediate_signal(chat_id)

        elif call.data == "stop_signal":
            with state_lock:
                signals_enabled = False
            bot.answer_callback_query(call.id, "⏸ সিগন্যাল বন্ধ করা হয়েছে!")
            bot.send_message(chat_id, "⏸ সিগন্যাল পাঠানো বন্ধ রাখা হয়েছে।", reply_markup=get_control_markup())

        elif call.data == "get_signal":
            with state_lock:
                signals_enabled = True
            bot.answer_callback_query(call.id, "🎯 লাইভ সিগন্যাল পাঠানো হচ্ছে...")
            trigger_immediate_signal(chat_id)

        elif call.data == "check_status":
            bot.answer_callback_query(call.id, "📊 স্ট্যাটাস চেক করা হচ্ছে...")
            with state_lock:
                status_msg = (
                    f"✅ Bot is active (Auto Signal: {'ON' if signals_enabled else 'OFF'})\n"
                    f"📡 Last Issue: {last_processed_issue or 'N/A'}\n"
                    f"🎯 Target Issue: {target_issue or 'N/A'}\n"
                    f"📊 Latest results from API: {last_history_count}"
                )
            bot.send_message(chat_id, status_msg, reply_markup=get_control_markup())
    except Exception as cb_err:
        logging.error(f"Callback error: {cb_err}")


# ==========================================
# TELEGRAM POLLING (runs in background thread)
# ==========================================

def start_telegram_polling():
    logging.info("Telegram polling thread started.")
    while True:
        try:
            bot.infinity_polling(
                timeout=10,
                long_polling_timeout=5,
                skip_pending=True,
                allowed_updates=["message", "callback_query", "chat_member", "my_chat_member"]
            )
        except ApiTelegramException as e:
            logging.error(f"Telegram polling error: {e}. Retrying in 5s...")
            time.sleep(5)
        except Exception as e:
            logging.error(f"Polling unexpected error: {e}. Retrying in 5s...")
            time.sleep(5)


# ==========================================
# MAIN AUTOMATION LOOP
# ==========================================

def run_auto_system():
    global last_processed_issue, pending_prediction, target_issue, last_history_count

    logging.info("Auto Win/Loss System started monitoring API with Pattern Engine...")

    while True:
        try:
            history = fetch_history()

            if history:
                issue_number, number = history[-1]

                with state_lock:
                    last_history_count = len(history)
                    is_first = (target_issue is None)
                    is_new_issue = (issue_number != last_processed_issue)

                if is_first:
                    numbers = [n for _, n in history]
                    next_issue = get_next_issue_str(issue_number)
                    pred = analyze_patterns(numbers)

                    with state_lock:
                        last_processed_issue = issue_number
                        target_issue = next_issue
                        pending_prediction = pred

                    logging.info(f"Analysis on latest {len(numbers)} results from API")
                    send_signal_message(next_issue, pred)

                elif is_new_issue:
                    with state_lock:
                        last_processed_issue = issue_number
                        cur_target = target_issue
                        cur_pred = pending_prediction

                    current_issue_num = issue_to_int(issue_number)
                    target_issue_num = issue_to_int(cur_target)

                    if (
                        current_issue_num is not None
                        and target_issue_num is not None
                        and current_issue_num >= target_issue_num
                    ):
                        actual_result = determine_big_small(number)
                        status = "✅ WIN" if cur_pred == actual_result else "❌ LOSS"

                        send_result_message(issue_number, number, actual_result, status)

                        numbers = [n for _, n in history]
                        next_issue = get_next_issue_str(issue_number)
                        pred = analyze_patterns(numbers)

                        with state_lock:
                            target_issue = next_issue
                            pending_prediction = pred

                        logging.info(f"Analysis on latest {len(numbers)} results from API")
                        send_signal_message(next_issue, pred)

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
