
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

ADMIN_IDS = {9028652069}


def is_admin(user_id):
    return user_id in ADMIN_IDS


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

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

    if is_admin(user_id):
        keyboard.append([
            InlineKeyboardButton("👑 لوحة تحكم الأدمن", callback_data="admin")
        ])

    await update.message.reply_text(
        "🔥 أهلاً بك في ALI NEXUS X\n\n"
        "عالم الذكاء الاصطناعي والألعاب والترفيه!\n\n"
        "اختر القسم الذي تريده:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "admin":
        if not is_admin(user_id):
            await query.answer("ليس لديك صلاحية!", show_alert=True)
            return

        keyboard = [
            [InlineKeyboardButton("💎 إدارة النقاط", callback_data="admin_points")],
            [InlineKeyboardButton("👥 المستخدمون", callback_data="admin_users")],
            [InlineKeyboardButton("📢 الإذاعة", callback_data="admin_broadcast")],
            [InlineKeyboardButton("⚙️ إعدادات البوت", callback_data="admin_settings")],
            [InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="home")],
        ]

        await query.edit_message_text(
            "👑 لوحة تحكم ALI NEXUS X\n\n"
            "مرحباً بك أيها المدير!\n"
            "جميع صلاحيات الأدمن مجانية ومفتوحة.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if data.startswith("admin_"):
        if not is_admin(user_id):
            await query.answer("غير مسموح!", show_alert=True)
            return

        messages = {
            "admin_points": "💎 إدارة النقاط\n\nسيتم تجهيز إضافة وخصم النقاط.",
            "admin_users": "👥 إدارة المستخدمين\n\nسيتم تجهيز إحصائيات المستخدمين.",
            "admin_broadcast": "📢 نظام الرسائل الجماعية قيد التجهيز.",
            "admin_settings": "⚙️ إعدادات البوت قيد التجهيز.",
        }

        await query.edit_message_text(
            messages.get(data, "قسم الأدمن"),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 لوحة الأدمن", callback_data="admin")]
            ]),
        )
        return

    if data == "home":
        keyboard = [
            [InlineKeyboardButton("🤖 الذكاء الاصطناعي", callback_data="ai")],
            [InlineKeyboardButton("🎮 الألعاب", callback_data="games")],
            [InlineKeyboardButton("💎 النقاط", callback_data="points")],
            [InlineKeyboardButton("👑 لوحة الأدمن", callback_data="admin")]
        ] if is_admin(user_id) else [
            [InlineKeyboardButton("🤖 الذكاء الاصطناعي", callback_data="ai")],
            [InlineKeyboardButton("🎮 الألعاب", callback_data="games")],
            [InlineKeyboardButton("💎 النقاط", callback_data="points")],
        ]

        await query.edit_message_text(
            "🔥 ALI NEXUS X\n\nاختر القسم:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    sections = {
        "ai": "🤖 الذكاء الاصطناعي قيد التجهيز.",
        "games": "🎮 الألعاب قيد التجهيز.",
        "points": "💎 النقاط قيد التجهيز.",
        "pet": "👾 المخلوق الرقمي قيد التجهيز.",
        "shop": "🛒 المتجر قيد التجهيز.",
        "tasks": "🎯 المهام اليومية قيد التجهيز.",
        "profile": "👤 حسابك قيد التجهيز.",
        "help": "ℹ️ أهلاً بك في ALI NEXUS X.",
    }

    await query.edit_message_text(
        sections.get(data, "قسم غير معروف.")
    )


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN غير موجود!")

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CallbackQueryHandler(buttons))

    print("ALI NEXUS X is running...")
    app.run_polling()


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ ليس لديك صلاحية.")
        return

    await update.message.reply_text(
        "👑 أنت المدير الرئيسي في ALI NEXUS X.\n"
        "استخدم /start لفتح لوحة التحكم."
    )


if __name__ == "__main__":
    main()
