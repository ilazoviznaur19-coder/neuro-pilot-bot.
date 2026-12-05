
import os
import logging
import httpx

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

MODEL = "openai/gpt-oss-120b"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! 👋 Я NeuroPilot — твой ИИ-помощник.\n\n"
        "Задавай любой вопрос, и я постараюсь помочь!"
    )

async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = update.message.text

    await update.message.reply_text("🤔 Думаю над ответом...")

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
                            "content": "Ты полезный ИИ-помощник. Отвечай понятно, дружелюбно и на русском языке."
                        },
                        {
                            "role": "user",
                            "content": question
                        }
                    ],
                    "temperature": 0.7,
                },
            )

            response.raise_for_status()
            data = response.json()
            answer = data["choices"][0]["message"]["content"]

        await update.message.reply_text(answer[:4000])

    except Exception:
        logging.exception("Ошибка при обращении к Groq")
        await update.message.reply_text(
            "Извини, сейчас не получилось получить ответ. Попробуй позже."
        )

def main():
    if not BOT_TOKEN or not GROQ_API_KEY:
        raise RuntimeError("BOT_TOKEN или GROQ_API_KEY не настроен")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, ask_ai)
    )

    print("NeuroPilot запущен!")
    app.run_polling()

if __name__ == "__main__":
    main()
