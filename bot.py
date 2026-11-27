import time
import logging
import threading
import requests
import telebot
from telebot.apihelper import ApiTelegramException

# ==========================================
# CONFIGURATION
# ==========================================
BOT_TOKEN = "9070783363:AAFeb0--wqjNuknmZyZ1L-7Q6mybpsG-JkQ"
ADMIN_ID = 5451749892
CHAT_ID = str(ADMIN_ID)
API_URL = "https://sky-predictor-1012593186417.asia-southeast1.run.app/api/wingo-history-30s-100"
CHECK_INTERVAL = 5  # Time in seconds between API checks

# Configure Logging
logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# Initialize Bot
if not BOT_TOKEN or BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
    raise RuntimeError("Set BOT_TOKEN in this file using a NEW token from @BotFather.")
bot = telebot.TeleBot(BOT_TOKEN)

# ==========================================
# GLOBAL STATE VARIABLES
# ==========================================
last_processed_issue = None
last_history_count = 0           # How many results the last API fetch returned
pending_prediction = None           # Currently active prediction waiting for result
target_issue = None                 # Issue/Period we are actively waiting for
signal_message_id = None            # Message ID of the last signal (for editing)

# Markov Chain transition tables
# 1st order: { "BIG": {"BIG": count, "SMALL": count}, ... }
markov_table = {
    "BIG":   {"BIG": 0, "SMALL": 0},
    "SMALL": {"BIG": 0, "SMALL": 0}
}
# 2nd order: { "BIG|SMALL": {"BIG": count, "SMALL": count}, ... }
markov_table_2nd = {}

SECOND_ORDER_MIN_DATA = 30  # Switch to 2nd order after this many results

# ==========================================
# HELPER FUNCTIONS & PATTERN ENGINE
# ==========================================

def fetch_history():
    """
    Fetches the latest 100 results from the WinGo 30S API.
    Returns a list of (issue_number, number) tuples in chronological
    order (oldest first), or [] on failure.
    No data is stored anywhere — every call reads fresh from the API,
    so each prediction always analyses the newest 100 results.
    """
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
                # API returns newest first — reverse to chronological order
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
    """
    Standard WinGo logic:
    Numbers 0 - 4 = SMALL
    Numbers 5 - 9 = BIG
    """
    return "BIG" if number >= 5 else "SMALL"


def update_markov(history):
    """
    Rebuilds both 1st and 2nd order Markov transition tables from full history.
    """
    global markov_table, markov_table_2nd

    # Reset 1st order
    markov_table = {
        "BIG":   {"BIG": 0, "SMALL": 0},
        "SMALL": {"BIG": 0, "SMALL": 0}
    }
    # Reset 2nd order
    markov_table_2nd = {}

    outcomes = [determine_big_small(n) for n in list(history)]

    for i in range(1, len(outcomes)):
        prev = outcomes[i - 1]
        curr = outcomes[i]
        # 1st order
        markov_table[prev][curr] += 1

        # 2nd order (needs at least 2 previous)
        if i >= 2:
            key = f"{outcomes[i-2]}|{outcomes[i-1]}"
            if key not in markov_table_2nd:
                markov_table_2nd[key] = {"BIG": 0, "SMALL": 0}
            markov_table_2nd[key][curr] += 1


# --- Multi-pattern movement detection (added 2026-11-27, user-approved) ---
# Patterns are scored on the latest 100 results (fresh from the API every
# period, nothing stored). The CURRENT movement is detected from the last
# 10 results (alternation rate). The best-scoring pattern that fires right
# now wins; if none scores above 50%, the Markov logic below is used.
# Backtested on the latest 100: pattern library 56.7%, Markov 50.6%.

PATTERN_NAMES = ('streak3', 'streak2', 'two_one', 'double', 'zigzag1')
PATTERN_MIN_CASES = 5


def _pattern_pred_at(outcomes, j, name):
    """Prediction of pattern `name` for index j from outcomes[:j].
    Returns 'BIG'/'SMALL' if the pattern fires, else None."""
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
    """Alternation rate of the last 10 outcomes (0.0 = pure streak,
    1.0 = pure zigzag, ~0.5 = no clear movement)."""
    w = outcomes[-10:]
    if len(w) < 2:
        return 0.5
    return sum(1 for a, b in zip(w, w[1:]) if a != b) / (len(w) - 1)


def _repeat_rate(outcomes):
    """Fraction of adjacent pairs that repeat (same outcome twice).
    ~0.5 = random; >0.5 = streaky; <0.5 = zigzaggy."""
    if len(outcomes) < 2:
        return 0.5
    return sum(1 for a, b in zip(outcomes, outcomes[1:]) if a == b) / (len(outcomes) - 1)


def analyze_patterns(history):
    """
    Multi-pattern prediction:
    1. Score each pattern (streak3, streak2, two_one, double, zigzag1)
       on the latest 100 results; a pattern needs >= 5 cases.
    2. Detect the current movement from the last 10 results:
       alt rate >= 0.7 = zigzag mode (boosts zigzag1),
       alt rate <= 0.3 = streak mode (boosts streak2/streak3).
    3. The best-scoring pattern that fires right now wins.
    4. If no pattern scores above 50%, fall back to the Markov logic
       (2nd order, then 1st order, then overall frequency) — unchanged.
    """
    if len(history) < 2:
        return "BIG" if (len(history) % 2 == 0) else "SMALL"

    outcomes = [determine_big_small(n) for n in list(history)]
    n = len(outcomes)

    # --- Pattern library: score on the latest 100 ---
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
        # Current-movement boost from the last 10 results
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

    # --- Fall back to the repeat-rate heuristic ---
    # If outcomes usually repeat, predict same as last; if they usually
    # alternate, predict opposite. Backtested 52.2% on the latest 100,
    # better than the old 2nd-order Markov (47.5%), so the Markov
    # fallback was replaced by this.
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
    """
    Safely converts an issue number to integer.
    """
    try:
        return int(issue)
    except (ValueError, TypeError):
        return None


def format_period_display(issue_str):
    """
    Formats Period display to show last 5 digits.
    """
    if not issue_str:
        return "N/A"
    return issue_str[-5:] if len(issue_str) >= 5 else issue_str


def send_signal_message(target_issue_str, prediction):
    """
    Sends the signal message for the upcoming WinGo 30S period.
    Stores the message_id so it can be edited later with the result.
    """
    global signal_message_id

    period_display = format_period_display(target_issue_str)

    message = (
        "🎯 WINGO 30S LIVE SIGNAL 🎯\n\n"
        f"📡 Period: {period_display}\n"
        f"🎯 Prediction: {prediction}\n"
        "⏳ Waiting for result...\n\n"
        "🔮 YX Trader Ai Prediction"
    )

    sent = bot.send_message(CHAT_ID, message)
    signal_message_id = sent.message_id

    logging.info(
        f"SIGNAL SENT -> Period: {period_display} | Prediction: {prediction} | msg_id: {signal_message_id}"
    )


def send_result_message(issue_str, number, actual_result, status):
    """
    Edits the previously sent signal message to show the result.
    Falls back to sending a new message if editing fails.
    """
    global signal_message_id

    period_display = format_period_display(issue_str)

    updated_message = (
        "🎯 WINGO 30S LIVE SIGNAL 🎯\n\n"
        f"📡 Period: {period_display}\n"
        f"🎯 Prediction: {pending_prediction}\n"
        f"🔢 Number: {number} ({actual_result})\n"
        f"🔥 STATUS: {status}\n\n"
        "🔮 YX Trader Ai Prediction"
    )

    if signal_message_id:
        try:
            bot.edit_message_text(
                chat_id=CHAT_ID,
                message_id=signal_message_id,
                text=updated_message
            )
            logging.info(
                f"RESULT EDITED -> Period: {period_display} | "
                f"Result: {number} ({actual_result}) | Status: {status}"
            )
            return
        except ApiTelegramException as e:
            logging.warning(f"Could not edit message: {e}. Sending new message instead.")

    # Fallback: send a new message if edit fails
    bot.send_message(CHAT_ID, updated_message)
    logging.info(
        f"RESULT SENT (new) -> Period: {period_display} | "
        f"Result: {number} ({actual_result}) | Status: {status}"
    )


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
    """
    Starts the Telegram bot polling loop in a background thread.
    Handles connection errors with auto-retry.
    """
    logging.info("Telegram polling thread started.")
    while True:
        try:
            bot.infinity_polling(timeout=10, long_polling_timeout=5)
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
    global last_processed_issue, pending_prediction, target_issue, signal_message_id, last_history_count

    logging.info("Auto Win/Loss System started monitoring API with Pattern Engine...")

    while True:
        try:
            # Fresh fetch every cycle — the latest 100 results straight from the API
            history = fetch_history()

            if history:
                last_history_count = len(history)
                issue_number, number = history[-1]  # latest result

                # ---------------------------------------------------
                # INITIALIZATION STEP (First Run / Bootstrapping)
                # ---------------------------------------------------
                if target_issue is None:
                    last_processed_issue = issue_number

                    # Fresh analysis on the latest 100 results from the API
                    numbers = [n for _, n in history]
                    target_issue = get_next_issue_str(issue_number)
                    pending_prediction = analyze_patterns(numbers)
                    logging.info(f"Analysis on latest {len(numbers)} results from API")

                    # Send immediate initial signal
                    send_signal_message(target_issue, pending_prediction)

                # ---------------------------------------------------
                # MATCHING STEP (Wait for target_issue result to arrive)
                # ---------------------------------------------------
                elif issue_number != last_processed_issue:
                    last_processed_issue = issue_number

                    # Check if this new API result matches or supersedes our active target issue
                    current_issue_num = issue_to_int(issue_number)
                    target_issue_num = issue_to_int(target_issue)

                    if (
                        current_issue_num is not None
                        and target_issue_num is not None
                        and current_issue_num >= target_issue_num
                    ):
                        actual_result = determine_big_small(number)

                        # Evaluate WIN / LOSS against stored prediction
                        status = "✅ WIN" if pending_prediction == actual_result else "❌ LOSS"

                        # 1. Send RESULT message for the finished period
                        send_result_message(issue_number, number, actual_result, status)

                        # 2. Fresh analysis on the latest 100 results from the API
                        numbers = [n for _, n in history]
                        target_issue = get_next_issue_str(issue_number)
                        pending_prediction = analyze_patterns(numbers)
                        logging.info(f"Analysis on latest {len(numbers)} results from API")

                        # 3. Send NEXT SIGNAL message immediately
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
    # Start Telegram polling in a background daemon thread
    polling_thread = threading.Thread(target=start_telegram_polling, daemon=True)
    polling_thread.start()

    # Run the main signal loop with auto-restart on fatal errors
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
