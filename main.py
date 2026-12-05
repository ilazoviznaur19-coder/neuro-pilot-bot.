
import os
from datetime import datetime, timezone
import logging
import httpx
import psycopg

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")
PORT = int(os.getenv("PORT", "10000"))

MODEL = "openai/gpt-oss-120b"
DAILY_LIMIT = 5
async def init_db(application):
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL не настроен")

    conn = await psycopg.AsyncConnection.connect(
        DATABASE_URL,
        sslmode="require"
    )

    try:
        async with conn.cursor() as cur:
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS user_usage (
                    user_id BIGINT PRIMARY KEY,
                    usage_date DATE NOT NULL,
                    question_count INTEGER NOT NULL DEFAULT 0
                )
            """)
        await conn.commit()
    finally:
        await conn.close()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! 👋 Я NeuroPilot — твой ИИ-помощник.\n\n"
        "Задавай вопросы, и я постараюсь помочь!"
    )


async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
        question = update.message.text
    user_id = update.effective_user.id

    try:
        conn = await psycopg.AsyncConnection.connect(
            DATABASE_URL,
            sslmode="require"
        )

        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO user_usage
                        (user_id, usage_date, question_count)
                    VALUES (%s, CURRENT_DATE, 1)
                    ON CONFLICT (user_id) DO UPDATE
                    SET usage_date = CURRENT_DATE,
                        question_count = CASE
                            WHEN user_usage.usage_date = CURRENT_DATE
                            THEN user_usage.question_count + 1
                            ELSE 1
                        END
                    WHERE user_usage.usage_date <> CURRENT_DATE
                       OR user_usage.question_count < %s
                    RETURNING question_count
                    """,
                    (user_id, DAILY_LIMIT)
                )
                usage_row = await cur.fetchone()

            await conn.commit()
        finally:
            await conn.close()

        if usage_row is None:
            await update.message.reply_text(
                "Ты использовал 5 бесплатных вопросов на сегодня. Попробуй завтра! 😊"
            )
            return

    except Exception:
        logger.exception("Ошибка базы данных")
        await update.message.reply_text(
            "Не удалось проверить лимит. Попробуй позже."
        )
        return

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": MODEL,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Ты дружелюбный ИИ-помощник. "
                                "Отвечай понятно и на русском языке."
                            ),
                        },
                        {"role": "user", "content": question},
                    ],
                    "temperature": 0.7,
                },
            )

            response.raise_for_status()
            data = response.json()
            answer = data["choices"][0]["message"]["content"]

        await update.message.reply_text(answer[:4000])

    except Exception:
        logger.exception("Ошибка Groq API")
        await update.message.reply_text(
            "Извини, произошла ошибка. Попробуй ещё раз позже."
        )


def main():
    if not all([BOT_TOKEN, GROQ_API_KEY, WEBHOOK_SECRET, RENDER_URL]):
        raise RuntimeError("Не настроены переменные окружения")

    app = Application.builder().token(BOT_TOKEN).post_init(init_db).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, ask_ai)
    )

    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path=WEBHOOK_SECRET,
        webhook_url=f"{RENDER_URL.rstrip('/')}/{WEBHOOK_SECRET}",
        secret_token=WEBHOOK_SECRET,
        allowed_updates=Update.ALL_TYPES,
    )


if __name__ == "__main__":
    main()
