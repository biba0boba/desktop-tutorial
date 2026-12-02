import sqlite3
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# ---------- НАСТРОЙКИ ----------
TOKEN = "9056944210:AAFt20Lsl2YK-Y1s9bnnXBPDLyJuu8fdffM"
TZ = ZoneInfo("Europe/Moscow")
DB_FILE = "reminders.db"
CHECK_EVERY = 15  # как часто (в секундах) бот проверяет, не пора ли напомнить


# ---------- БАЗА ДАННЫХ ----------
# Все напоминания лежат в файле reminders.db, поэтому
# если бот перезапустится, ничего не потеряется.
def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS reminders (
               id      INTEGER PRIMARY KEY AUTOINCREMENT,
               chat_id INTEGER NOT NULL,
               due_ts  INTEGER NOT NULL,   -- время напоминания (unix-время, секунды)
               text    TEXT    NOT NULL
           )"""
    )
    return conn


# ---------- КОМАНДЫ ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Я напомню тебе о важных вещах.\n\n"
        "Как пользоваться:\n"
        "/remind 25.12.2026 18:30 Купить подарок\n"
        "/list — показать все напоминания\n"
        "/delete 3 — удалить напоминание с номером 3"
    )


async def remind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args  # слова после команды: ["25.12.2026", "18:30", "Купить", "подарок"]
    if len(args) < 3:
        await update.message.reply_text(
            "Формат: /remind ДД.ММ.ГГГГ ЧЧ:ММ текст\n"
            "Пример: /remind 25.12.2026 18:30 Купить подарок"
        )
        return

    try:
        dt = datetime.strptime(f"{args[0]} {args[1]}", "%d.%m.%Y %H:%M")
    except ValueError:
        await update.message.reply_text("Не понял дату. Нужно так: 25.12.2026 18:30")
        return

    dt = dt.replace(tzinfo=TZ)       # говорим, что это время в нашем часовом поясе
    due_ts = int(dt.timestamp())     # превращаем в число секунд
    text = " ".join(args[2:])

    if due_ts <= time.time():
        await update.message.reply_text("Это время уже прошло 🙂")
        return

    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (chat_id, due_ts, text) VALUES (?, ?, ?)",
            (update.effective_chat.id, due_ts, text),
        )
        reminder_id = cur.lastrowid

    await update.message.reply_text(
        f"✅ Запомнил (№{reminder_id}): {dt.strftime('%d.%m.%Y %H:%M')} — {text}"
    )


async def list_reminders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, due_ts, text FROM reminders WHERE chat_id = ? ORDER BY due_ts",
            (update.effective_chat.id,),
        ).fetchall()

    if not rows:
        await update.message.reply_text("Напоминаний нет.")
        return

    lines = []
    for rid, due_ts, text in rows:
        when = datetime.fromtimestamp(due_ts, TZ).strftime("%d.%m.%Y %H:%M")
        lines.append(f"№{rid} | {when} | {text}")
    await update.message.reply_text("\n".join(lines))


async def delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /delete НОМЕР")
        return

    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM reminders WHERE id = ? AND chat_id = ?",
            (int(context.args[0]), update.effective_chat.id),
        )

    if cur.rowcount:
        await update.message.reply_text("🗑 Удалено.")
    else:
        await update.message.reply_text("Такого номера нет.")


# ---------- ФОНОВАЯ ПРОВЕРКА ----------
# Эта функция запускается сама каждые CHECK_EVERY секунд.
async def check_reminders(context: ContextTypes.DEFAULT_TYPE):
    now = int(time.time())
    with get_conn() as conn:
        due = conn.execute(
            "SELECT id, chat_id, text FROM reminders WHERE due_ts <= ?", (now,)
        ).fetchall()

        for rid, chat_id, text in due:
            await context.bot.send_message(chat_id, f"⏰ Напоминание: {text}")
            conn.execute("DELETE FROM reminders WHERE id = ?", (rid,))


# ---------- ЗАПУСК ----------
def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("remind", remind))
    app.add_handler(CommandHandler("list", list_reminders))
    app.add_handler(CommandHandler("delete", delete))

    app.job_queue.run_repeating(check_reminders, interval=CHECK_EVERY, first=1)

    print("Бот запущен")
    app.run_polling()


if __name__ == "__main__":
    main()
