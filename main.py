import os
import time
import logging
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
import telebot
from telebot.apihelper import ApiTelegramException

# ==========================================
# CONFIGURATION
# ==========================================
BOT_TOKEN = "9070783363:AAFeb0--wqjNuknmZyZ1L-7Q6mybpsG-JkQ"
ADMIN_ID = 5451749892
GROUP_ID = "-1005451749892"

# Send signals & results to BOTH private bot chat and group chat
TARGET_CHATS = [str(ADMIN_ID)]
if GROUP_ID and str(GROUP_ID) not in TARGET_CHATS:
    TARGET_CHATS.append(str(GROUP_ID))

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
        pass  # Keep logs clean


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    logging.info(f"Health-check web server running on port {port}")
    server.serve_forever()


# ==========================================
# GLOBAL STATE VARIABLES
# ==========================================
last_processed_issue = None
last_history_count = 0
pending_prediction = None
target_issue = None
signal_message_ids = {}  # {chat_id: message_id}

markov_table = {
    "BIG":   {"BIG": 0, "SMALL": 0},
    "SMALL": {"BIG": 0, "SMALL": 0}
}
markov_table_2nd = {}

SECOND_ORDER_MIN_DATA = 30

# ==========================================
# HELPER FUNCTIONS & PATTERN ENGINE
# ==========================================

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


def send_signal_message(target_issue_str, prediction):
    global signal_message_ids

    signal_message_ids = {}
    period_display = format_period_display(target_issue_str)

    message = (
        "🎯 WINGO 30S LIVE SIGNAL 🎯\n\n"
        f"📡 Period: {period_display}\n"
        f"🎯 Prediction: {prediction}\n"
        "⏳ Waiting for result...\n\n"
        "🔮 YX Trader Ai Prediction"
    )

    for chat_id in TARGET_CHATS:
        try:
            sent = bot.send_message(chat_id, message)
            signal_message_ids[chat_id] = sent.message_id
            logging.info(
                f"SIGNAL SENT -> Chat: {chat_id} | Period: {period_display} | "
                f"Prediction: {prediction} | msg_id: {sent.message_id}"
            )
        except ApiTelegramException as e:
            logging.error(f"Failed to send signal to Chat {chat_id}: {e}")


def send_result_message(issue_str, number, actual_result, status):
    global signal_message_ids

    period_display = format_period_display(issue_str)

    updated_message = (
        "🎯 WINGO 30S LIVE SIGNAL 🎯\n\n"
        f"📡 Period: {period_display}\n"
        f"🎯 Prediction: {pending_prediction}\n"
        f"🔢 Number: {number} ({actual_result})\n"
        f"🔥 STATUS: {status}\n\n"
        "🔮 YX Trader Ai Prediction"
    )

    for chat_id in TARGET_CHATS:
        msg_id = signal_message_ids.get(chat_id)
        if msg_id:
            try:
                bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=msg_id,
                    text=updated_message
                )
                logging.info(
                    f"RESULT EDITED -> Chat: {chat_id} | Period: {period_display} | "
                    f"Result: {number} ({actual_result}) | Status: {status}"
                )
                continue
            except ApiTelegramException as e:
                logging.warning(f"Could not edit message in Chat {chat_id}: {e}. Sending new message.")

        try:
            bot.send_message(chat_id, updated_message)
            logging.info(
                f"RESULT SENT (new) -> Chat: {chat_id} | Period: {period_display} | "
                f"Result: {number} ({actual_result}) | Status: {status}"
            )
        except ApiTelegramException as e:
            logging.error(f"Failed to send result to Chat {chat_id}: {e}")


# ==========================================
# TELEGRAM COMMAND HANDLERS
# ==========================================

@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    bot.reply_to(
        message,
        "🤖 YX Trader Ai Signal Bot is running!\n\n"
        "Signals are sent automatically every period.\n"
        "Commands:\n/start - Show this message\n/status - Check bot status"
    )


@bot.message_handler(commands=["status"])
def handle_status(message):
    status_msg = (
        f"✅ Bot is active\n"
        f"📡 Last Issue: {last_processed_issue or 'N/A'}\n"
        f"🎯 Target Issue: {target_issue or 'N/A'}\n"
        f"📊 Latest results from API: {last_history_count}"
    )
    bot.reply_to(message, status_msg)


# ==========================================
# TELEGRAM POLLING (runs in background thread)
# ==========================================

def start_telegram_polling():
    logging.info("Telegram polling thread started.")
    while True:
        try:
            bot.infinity_polling(timeout=10, long_polling_timeout=5, skip_pending=True)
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
    global last_processed_issue, pending_prediction, target_issue, signal_message_ids, last_history_count

    logging.info("Auto Win/Loss System started monitoring API with Pattern Engine...")

    while True:
        try:
            history = fetch_history()

            if history:
                last_history_count = len(history)
                issue_number, number = history[-1]

                if target_issue is None:
                    last_processed_issue = issue_number

                    numbers = [n for _, n in history]
                    target_issue = get_next_issue_str(issue_number)
                    pending_prediction = analyze_patterns(numbers)
                    logging.info(f"Analysis on latest {len(numbers)} results from API")

                    send_signal_message(target_issue, pending_prediction)

                elif issue_number != last_processed_issue:
                    last_processed_issue = issue_number

                    current_issue_num = issue_to_int(issue_number)
                    target_issue_num = issue_to_int(target_issue)

                    if (
                        current_issue_num is not None
                        and target_issue_num is not None
                        and current_issue_num >= target_issue_num
                    ):
                        actual_result = determine_big_small(number)
                        status = "✅ WIN" if pending_prediction == actual_result else "❌ LOSS"

                        send_result_message(issue_number, number, actual_result, status)

                        numbers = [n for _, n in history]
                        target_issue = get_next_issue_str(issue_number)
                        pending_prediction = analyze_patterns(numbers)
                        logging.info(f"Analysis on latest {len(numbers)} results from API")

                        send_signal_message(target_issue, pending_prediction)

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
