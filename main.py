
import os
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [
            InlineKeyboardButton("🤖 الذكاء الاصطناعي", callback_data="ai"),
            InlineKeyboardButton("🎮 الألعاب", callback_data="games"),
        ],
        [
            InlineKeyboardButton("💎 النقاط", callback_data="points"),
            InlineKeyboardButton("👾 مخلوقي", callback_data="pet"),
        ],
        [
            InlineKeyboardButton("🛒 المتجر", callback_data="shop"),
            InlineKeyboardButton("🎯 المهام", callback_data="tasks"),
        ],
        [
            InlineKeyboardButton("👤 حسابي", callback_data="profile"),
            InlineKeyboardButton("ℹ️ المساعدة", callback_data="help"),
        ],
    ]

    await update.message.reply_text(
        "🔥 أهلاً بك في ALI NEXUS X\n\n"
        "عالمك الذكي والترفيهي في بوت واحد!\n\n"
        "اختر الخدمة من القائمة:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    sections = {
        "ai": "🤖 قسم الذكاء الاصطناعي قيد التجهيز.",
        "games": "🎮 قسم الألعاب قيد التجهيز.",
        "points": "💎 قسم النقاط قيد التجهيز.",
        "pet": "👾 قسم المخلوق الرقمي قيد التجهيز.",
        "shop": "🛒 المتجر قيد التجهيز.",
        "tasks": "🎯 المهام اليومية قيد التجهيز.",
        "profile": "👤 حسابك قيد التجهيز.",
        "help": "ℹ️ أهلاً بك في ALI NEXUS X.",
    }

    await query.edit_message_text(
        sections.get(query.data, "قسم غير معروف.")
    )

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing!")

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(buttons))

    print("ALI NEXUS X is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
