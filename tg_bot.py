import telebot
from telebot import types
import json
import os
import time
import hashlib

# === CONFIG ===
TOKEN = os.getenv("TG_TOKEN")
ADMIN_ID = 995256156  # пример: 995256156
USERS_FILE = "users.json"
VOTES_FILE = "votes.json"

# Участницы с классами
PARTICIPANTS = [
    {"name": "Девочка 1", "class": "9А"},
    {"name": "Девочка 2", "class": "9Б"},
    {"name": "Девочка 3", "class": "10А"},
    {"name": "Девочка 4", "class": "10Б"},
    {"name": "Девочка 5", "class": "11А"}
]

SALT = "super_secret_salt_1234567890"

bot = telebot.TeleBot(TOKEN)

# === Storage helpers ===
if os.path.exists(USERS_FILE):
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            known_users = set(json.load(f))
    except Exception:
        known_users = set()
else:
    known_users = set()

if os.path.exists(VOTES_FILE):
    try:
        with open(VOTES_FILE, "r", encoding="utf-8") as f:
            votes_db = json.load(f)
    except Exception:
        votes_db = None
else:
    votes_db = None

if not votes_db:
    votes_db = {
        "counts": {p["name"]: 0 for p in PARTICIPANTS},
        "voters": {},
        "poll_active": True
    }

def save_state():
    with open(VOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(votes_db, f, ensure_ascii=False, indent=2)
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(known_users), f, ensure_ascii=False)

def uid_hash(user_id: int) -> str:
    return hashlib.sha256(f"{user_id}:{SALT}".encode()).hexdigest()

# === Menu keyboard ===
def main_menu(is_admin=False):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(types.KeyboardButton("Проголосовать"))
    if is_admin:
        kb.add(types.KeyboardButton("Проверить результаты"))
        kb.add(types.KeyboardButton("Закончить голосование"))
    return kb

# === Command handlers ===
@bot.message_handler(commands=["start"])
def cmd_start(msg):
    known_users.add(msg.chat.id)
    save_state()
    txt = "Привет! Добро пожаловать в голосование за самую красивую девочку на осеннем балле, голосовать может любой учащийся школы №246. Голусующие могут отдать только 1 голос за 1 участницу!\n\n"
    txt += "Вот участницы:\n"
    for p in PARTICIPANTS:
        txt += f"{p['name']} из класса {p['class']}\n"
    txt += "\nИспользуй кнопки ниже для действий."
    is_admin = msg.from_user.id == ADMIN_ID
    bot.send_message(msg.chat.id, txt, reply_markup=main_menu(is_admin))

@bot.message_handler(func=lambda m: True, content_types=["text"])
def menu(msg):
    is_admin = msg.from_user.id == ADMIN_ID
    text = msg.text.strip().lower()

    if text == "проголосовать":
        if not votes_db.get("poll_active", True):
            bot.send_message(msg.chat.id, "Голосование закрыто. Больше голосовать нельзя.")
            return
        kb = types.InlineKeyboardMarkup()
        for i, p in enumerate(PARTICIPANTS):
            kb.add(types.InlineKeyboardButton(f"{p['name']} ({p['class']})", callback_data=f"vote:{i}"))
        kb.add(types.InlineKeyboardButton("Отменить голос", callback_data="vote:cancel"))
        bot.send_message(msg.chat.id, "Выбери одну из участниц:", reply_markup=kb)

    elif is_admin and text == "проверить результаты":
        counts = votes_db["counts"]
        total = sum(counts.values())
        lines = [f"{p['name']}: {counts[p['name']]}" for p in PARTICIPANTS]
        txt = "Результаты (анонимно):\n" + "\n".join(lines) + f"\n\nВсего голосов: {total}"
        bot.send_message(msg.chat.id, txt)

    elif is_admin and text == "закончить голосование":
        votes_db["poll_active"] = False
        save_state()
        counts = votes_db["counts"]
        total = sum(counts.values())
        lines = [f"{p['name']}: {counts[p['name']]}" for p in PARTICIPANTS]
        txt = "Окончательные результаты:\n" + "\n".join(lines) + f"\n\nВсего голосов: {total}"
        bot.send_message(msg.chat.id, txt)
        bot.send_message(msg.chat.id, "Голосование закрыто. Никто больше не сможет голосовать.")

    else:
        bot.send_message(msg.chat.id, "Используй кнопки ниже для действий.", reply_markup=main_menu(is_admin))

@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith("vote:"))
def callback_vote(call):
    if not votes_db.get("poll_active", True):
        bot.answer_callback_query(call.id, "Голосование закрыто — больше нельзя голосовать.")
        return

    data = call.data.split(":", 1)[1]
    user = call.from_user
    h = uid_hash(user.id)
    known_users.add(user.id)

    if data == "cancel":
        if h in votes_db["voters"]:
            prev = votes_db["voters"].pop(h)
            votes_db["counts"][prev] -= 1
            save_state()
            bot.answer_callback_query(call.id, "Твой голос отменён.")
            bot.send_message(user.id, "Твой голос отменён — ты больше не участвуешь в голосовании.")
        else:
            bot.answer_callback_query(call.id, "У тебя ещё нет голоса.")
        return

    try:
        idx = int(data)
        choice = PARTICIPANTS[idx]["name"]
    except Exception:
        bot.answer_callback_query(call.id, "Ошибка выбора.")
        return

    if h in votes_db["voters"]:
        prev = votes_db["voters"][h]
        if prev == choice:
            bot.answer_callback_query(call.id, "Ты уже проголосовал за эту участницу.")
            return
        votes_db["counts"][prev] -= 1

    votes_db["voters"][h] = choice
    votes_db["counts"][choice] += 1
    save_state()

    bot.answer_callback_query(call.id, f"Голос учтён за '{choice}' (анонимно).")
    bot.send_message(user.id, f"Спасибо — твой голос за '{choice}' учтён (анонимно).")

# === Run bot with auto-restart and long timeout ===
if __name__ == '__main__':
    print("Bot started. Press Ctrl+C to stop.")
    while True:
        try:
            bot.polling(none_stop=True, timeout=60)
        except Exception as e:
            print(f"Ошибка polling: {e}. Перезапуск через 5 секунд...")
            time.sleep(5)
