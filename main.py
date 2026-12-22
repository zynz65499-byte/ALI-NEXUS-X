
# -*- coding: utf-8 -*-

import os
import sqlite3
import logging
import asyncio
from datetime import datetime, timezone

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from google import genai
from google.genai import types


# =====================================
# SETTINGS
# =====================================

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

ADMIN_IDS = {9028652069}

DB_NAME = "ali_nexus.db"

DAILY_REWARD = 5
REFERRAL_REWARD = 10

GEMINI_MODEL = "gemini-3.5-flash-lite"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

ai_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


# =====================================
# DATABASE
# =====================================

def connect_db():
    return sqlite3.connect(DB_NAME)


def init_db():
    with connect_db() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT '',
                points INTEGER DEFAULT 0,
                last_daily TEXT DEFAULT '',
                referred_by INTEGER DEFAULT 0
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_id INTEGER NOT NULL,
                referred_id INTEGER NOT NULL UNIQUE,
                created_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT,
                content TEXT
            )
        """)

        columns = [
            row[1] for row in
            conn.execute("PRAGMA table_info(users)").fetchall()
        ]

        if "referred_by" not in columns:
            conn.execute(
                "ALTER TABLE users ADD COLUMN referred_by INTEGER DEFAULT 0"
            )


def register_user(user, referrer_id=0):

    with connect_db() as conn:

        existing = conn.execute(
            "SELECT user_id FROM users WHERE user_id=?",
            (user.id,)
        ).fetchone()

        if existing:

            conn.execute("""
                UPDATE users SET username=?, first_name=?
                WHERE user_id=?
            """, (
                user.username or "",
                user.first_name or "",
                user.id
            ))

            return False

        if referrer_id == user.id or referrer_id in ADMIN_IDS:
            referrer_id = 0

        if referrer_id:

            exists = conn.execute(
                "SELECT user_id FROM users WHERE user_id=?",
                (referrer_id,)
            ).fetchone()

            if not exists:
                referrer_id = 0

        conn.execute("""
            INSERT INTO users
            (user_id, username, first_name, points, referred_by)
            VALUES (?, ?, ?, 0, ?)
        """, (
            user.id,
            user.username or "",
            user.first_name or "",
            referrer_id
        ))

        if referrer_id:

            conn.execute("""
                INSERT INTO referrals
                (referrer_id, referred_id, created_at)
                VALUES (?, ?, ?)
            """, (
                referrer_id,
                user.id,
                datetime.now(timezone.utc).isoformat()
            ))

            conn.execute("""
                UPDATE users SET points = points + ?
                WHERE user_id=?
            """, (REFERRAL_REWARD, referrer_id))

        return True


def get_points(user_id):

    if user_id in ADMIN_IDS:
        return "∞"

    with connect_db() as conn:

        row = conn.execute(
            "SELECT points FROM users WHERE user_id=?",
            (user_id,)
        ).fetchone()

    return row[0] if row else 0


def change_points(user_id, amount):

    if user_id in ADMIN_IDS:
        return False

    with connect_db() as conn:

        row = conn.execute(
            "SELECT points FROM users WHERE user_id=?",
            (user_id,)
        ).fetchone()

        if not row or row[0] + amount < 0:
            return False

        conn.execute(
            "UPDATE users SET points=points+? WHERE user_id=?",
            (amount, user_id)
        )

    return True


def get_users():

    with connect_db() as conn:

        return conn.execute("""
            SELECT user_id, first_name, username, points
            FROM users ORDER BY user_id DESC
        """).fetchall()


def get_stats():

    with connect_db() as conn:

        users = conn.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        points = conn.execute(
            "SELECT COALESCE(SUM(points),0) FROM users"
        ).fetchone()[0]

        referrals = conn.execute(
            "SELECT COUNT(*) FROM referrals"
        ).fetchone()[0]

    return users, points, referrals


def daily_reward(user_id):

    today = datetime.now(timezone.utc).date().isoformat()

    with connect_db() as conn:

        row = conn.execute(
            "SELECT last_daily FROM users WHERE user_id=?",
            (user_id,)
        ).fetchone()

        if not row or row[0] == today:
            return False

        conn.execute("""
            UPDATE users
            SET points=points+?, last_daily=?
            WHERE user_id=?
        """, (DAILY_REWARD, today, user_id))

    return True


def get_referral_count(user_id):

    with connect_db() as conn:

        return conn.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id=?",
            (user_id,)
        ).fetchone()[0]


# =====================================
# AI MEMORY
# =====================================

def get_history(user_id):

    with connect_db() as conn:

        rows = conn.execute("""
            SELECT role, content FROM conversations
            WHERE user_id=?
            ORDER BY id DESC LIMIT 12
        """, (user_id,)).fetchall()

    rows.reverse()

    return rows


def save_message(user_id, role, content):

    with connect_db() as conn:

        conn.execute("""
            INSERT INTO conversations(user_id, role, content)
            VALUES (?, ?, ?)
        """, (user_id, role, content))

        conn.execute("""
            DELETE FROM conversations
            WHERE user_id=? AND id NOT IN (
                SELECT id FROM conversations
                WHERE user_id=?
                ORDER BY id DESC LIMIT 12
            )
        """, (user_id, user_id))


# =====================================
# GEMINI AI
# =====================================

async def ask_gemini(user_id, message):

    if not ai_client:
        raise RuntimeError("مفتاح Gemini غير موجود")

    history = get_history(user_id)

    contents = []

    for role, content in history:

        contents.append(
            types.Content(
                role=role,
                parts=[types.Part(text=content)]
            )
        )

    contents.append(
        types.Content(
            role="user",
            parts=[types.Part(text=message)]
        )
    )

    system_instruction = """
أنت ALI NEXUS X، مساعد ذكي شامل.

تحدث باللغة التي يستخدمها المستخدم.

ساعد في:
- البرمجة وكتابة الأكواد.
- إصلاح الأخطاء.
- إنشاء المواقع.
- إنشاء بوتات تلجرام.
- شرح المواضيع.
- الإجابة عن الأسئلة.

كن واضحاً ومنظماً.

إذا سُئلت من صنعك أو من مطورك فأجب:
تم تطويري وصناعتي بواسطة ALI STORE.

لا تدّعِ تنفيذ عمليات لم تنفذها فعلاً.
"""

    response = await asyncio.to_thread(
        ai_client.models.generate_content,
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.7,
        )
    )

    answer = response.text

    if not answer:
        raise RuntimeError("Gemini أعاد إجابة فارغة")

    save_message(user_id, "user", message)
    save_message(user_id, "model", answer)

    return answer


# =====================================
# MENUS
# =====================================

def main_menu(user_id):

    keyboard = [
        [
            InlineKeyboardButton(
                "🤖 الذكاء الاصطناعي",
                callback_data="ai"
            ),
            InlineKeyboardButton(
                "🎮 الألعاب",
                callback_data="games"
            ),
        ],
        [
            InlineKeyboardButton(
                "💎 نقاطي",
                callback_data="points"
            ),
            InlineKeyboardButton(
                "👤 حسابي",
                callback_data="profile"
            ),
        ],
        [
            InlineKeyboardButton(
                "🎁 المكافأة اليومية",
                callback_data="daily"
            ),
            InlineKeyboardButton(
                "🔗 رابط الإحالة",
                callback_data="referral"
            ),
        ],
        [
            InlineKeyboardButton(
                "🛒 المتجر",
                callback_data="shop"
            ),
            InlineKeyboardButton(
                "ℹ️ المساعدة",
                callback_data="help"
            ),
        ],
    ]

    if user_id in ADMIN_IDS:

        keyboard.append([
            InlineKeyboardButton(
                "👑 لوحة الأدمن",
                callback_data="admin"
            )
        ])

    return InlineKeyboardMarkup(keyboard)


def admin_menu():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "👥 المستخدمون",
                callback_data="admin_users"
            )
        ],
        [
            InlineKeyboardButton(
                "📊 الإحصائيات",
                callback_data="admin_stats"
            )
        ],
        [
            InlineKeyboardButton(
                "🔙 الرئيسية",
                callback_data="home"
            )
        ],
    ])


def selected_user_menu(target_id):

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ إضافة نقاط",
                callback_data=f"add:{target_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "➖ خصم نقاط",
                callback_data=f"subtract:{target_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "🔙 المستخدمون",
                callback_data="admin_users"
            )
        ],
    ])


# =====================================
# START
# =====================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    context.user_data.pop("ai_mode", None)

    referrer_id = 0

    if context.args:

        try:

            payload = context.args[0]

            if payload.startswith("ref_"):
                referrer_id = int(payload[4:])

        except (ValueError, IndexError):

            referrer_id = 0

    is_new = register_user(user, referrer_id)

    if is_new and referrer_id:

        try:

            await context.bot.send_message(
                chat_id=referrer_id,
                text=f"🎉 إحالة جديدة! حصلت على {REFERRAL_REWARD} نقاط."
            )

        except Exception:

            logging.exception("Referral notification failed")

    await update.message.reply_text(
        "🔥 أهلاً بك في ALI NEXUS X\n\n"
        "🤖 مساعدك الذكي الشامل.\n"
        "💎 اجمع النقاط والمكافآت.\n"
        "🔗 ادعُ أصدقاءك واكسب النقاط.\n\n"
        "اختر القسم:",
        reply_markup=main_menu(user.id)
    )


# =====================================
# ADMIN USERS
# =====================================

async def show_users(query):

    users = get_users()

    if not users:

        await query.edit_message_text(
            "لا يوجد مستخدمون.",
            reply_markup=admin_menu()
        )

        return

    keyboard = []

    for target_id, name, username, points in users[:30]:

        display_name = name or username or str(target_id)

        keyboard.append([
            InlineKeyboardButton(
                f"👤 {display_name[:18]} | 💎 {points}",
                callback_data=f"select:{target_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 لوحة الأدمن",
            callback_data="admin"
        )
    ])

    await query.edit_message_text(
        f"👥 عدد المستخدمين: {len(users)}\nاختر مستخدماً:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =====================================
# BUTTONS
# =====================================

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "home":

        context.user_data.clear()

        await query.edit_message_text(
            "🔥 القائمة الرئيسية",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "admin":

        if user_id not in ADMIN_IDS:
            return

        context.user_data.clear()

        await query.edit_message_text(
            "👑 لوحة تحكم ALI NEXUS X",
            reply_markup=admin_menu()
        )

        return

    if data == "admin_users":

        if user_id not in ADMIN_IDS:
            return

        await show_users(query)

        return

    if data == "admin_stats":

        if user_id not in ADMIN_IDS:
            return

        total, points, referrals = get_stats()

        await query.edit_message_text(
            "📊 إحصائيات البوت\n\n"
            f"👥 المستخدمون: {total}\n"
            f"💎 مجموع النقاط: {points}\n"
            f"🔗 الإحالات: {referrals}",
            reply_markup=admin_menu()
        )

        return

    if data.startswith("select:"):

        if user_id not in ADMIN_IDS:
            return

        target_id = int(data.split(":")[1])

        with connect_db() as conn:

            row = conn.execute(
                "SELECT first_name, username, points FROM users WHERE user_id=?",
                (target_id,)
            ).fetchone()

        if not row:

            await query.edit_message_text(
                "المستخدم غير موجود.",
                reply_markup=admin_menu()
            )

            return

        name, username, points = row

        await query.edit_message_text(
            "👤 معلومات المستخدم\n\n"
            f"الاسم: {name}\n"
            f"المعرف: @{username or 'لا يوجد'}\n"
            f"ID: {target_id}\n"
            f"💎 النقاط: {points}",
            reply_markup=selected_user_menu(target_id)
        )

        return

    if data.startswith("add:") or data.startswith("subtract:"):

        if user_id not in ADMIN_IDS:
            return

        action, target_id = data.split(":")

        context.user_data["admin_target"] = int(target_id)
        context.user_data["admin_action"] = action

        await query.edit_message_text(
            "✏️ أرسل عدد النقاط الآن (رقم موجب)."
        )

        return

    if data == "points":

        await query.edit_message_text(
            f"💎 رصيدك: {get_points(user_id)} نقطة",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "daily":

        if user_id in ADMIN_IDS:

            await query.edit_message_text(
                "👑 نقاط الأدمن غير محدودة.",
                reply_markup=main_menu(user_id)
            )

            return

        if daily_reward(user_id):

            await query.edit_message_text(
                f"🎉 حصلت على {DAILY_REWARD} نقاط!\n"
                f"💎 رصيدك: {get_points(user_id)}",
                reply_markup=main_menu(user_id)
            )

        else:

            await query.edit_message_text(
                "⏳ حصلت على مكافأتك اليوم. ارجع غداً!",
                reply_markup=main_menu(user_id)
            )

        return

    if data == "referral":

        bot = await context.bot.get_me()

        link = f"https://t.me/{bot.username}?start=ref_{user_id}"

        await query.edit_message_text(
            "🔗 رابط الإحالة الخاص بك:\n\n"
            f"{link}\n\n"
            f"💎 تحصل على {REFERRAL_REWARD} نقاط عن كل مستخدم جديد.\n"
            f"👥 إحالاتك: {get_referral_count(user_id)}",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "profile":

        await query.edit_message_text(
            "👤 حسابك\n\n"
            f"🆔 ID: {user_id}\n"
            f"💎 النقاط: {get_points(user_id)}\n"
            f"🔗 الإحالات: {get_referral_count(user_id)}",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "ai":

        context.user_data["ai_mode"] = True

        await query.edit_message_text(
            "🤖 تم تفعيل وضع الذكاء الاصطناعي!\n\n"
            "أرسل سؤالك الآن وسأجيبك عبر Gemini.\n"
            "للعودة للقائمة أرسل /start"
        )

        return

    if data == "games":

        await query.edit_message_text(
            "🎮 قسم الألعاب قيد التطوير.",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "shop":

        await query.edit_message_text(
            "🛒 المتجر قيد التطوير.",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "help":

        await query.edit_message_text(
            "ℹ️ المساعدة\n\n"
            "🎁 اليومية: 5 نقاط.\n"
            "🔗 الإحالة: 10 نقاط.\n"
            "🤖 استخدم قسم الذكاء الاصطناعي للمحادثة.",
            reply_markup=main_menu(user_id)
        )

        return


# =====================================
# TEXT MESSAGES
# =====================================

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user_id = update.effective_user.id
    message = update.message.text.strip()

    creator_words = [
        "مين صنعك",
        "من صنعك",
        "مين مبرمجك",
        "من مبرمجك",
        "مين مطورك",
        "من مطورك",
        "مين عملك",
        "من عملك",
        "who made you",
        "who created you",
        "who is your developer"
    ]

    if any(word in message.lower() for word in creator_words):

        await update.message.reply_text(
            "🤖 أنا ALI NEXUS X!\n\n"
            "👑 تم تطويري وصناعتي بواسطة ALI STORE."
        )

        return

    if user_id in ADMIN_IDS and "admin_target" in context.user_data:

        try:

            amount = int(message)

            if amount <= 0:
                raise ValueError

            target_id = context.user_data["admin_target"]
            action = context.user_data["admin_action"]

            if action == "add":
                success = change_points(target_id, amount)
            else:
                success = change_points(target_id, -amount)

            context.user_data.clear()

            if success:

                balance = get_points(target_id)

                await update.message.reply_text(
                    f"✅ تم تعديل النقاط.\n"
                    f"🆔 المستخدم: {target_id}\n"
                    f"💎 الرصيد الجديد: {balance}",
                    reply_markup=admin_menu()
                )

                try:

                    await context.bot.send_message(
                        chat_id=target_id,
                        text=f"💎 تم تحديث رصيدك إلى {balance} نقطة."
                    )

                except Exception:

                    logging.exception("User notification failed")

            else:

                await update.message.reply_text(
                    "❌ تعذرت العملية أو أن الرصيد غير كافٍ.",
                    reply_markup=admin_menu()
                )

        except ValueError:

            await update.message.reply_text(
                "⚠️ أرسل رقماً صحيحاً موجباً."
            )

        return

    if context.user_data.get("ai_mode"):

        await context.bot.send_chat_action(
            chat_id=update.effective_chat.id,
            action="typing"
        )

        try:

            answer = await ask_gemini(user_id, message)

            for i in range(0, len(answer), 4000):

                await update.message.reply_text(
                    answer[i:i + 4000]
                )

        except Exception as e:

            logging.exception("Gemini request failed")

            error_text = f"{type(e).__name__}: {str(e)}"

            if GEMINI_API_KEY:
                error_text = error_text.replace(
                    GEMINI_API_KEY,
                    "[HIDDEN]"
                )

            await update.message.reply_text(
                "⚠️ فشل طلب Gemini.\n\n"
                f"تفاصيل الخطأ:\n{error_text[:1000]}"
            )

        return

    await update.message.reply_text(
        "👋 اختر قسماً من القائمة أو اضغط الذكاء الاصطناعي.",
        reply_markup=main_menu(user_id)
    )


# =====================================
# MAIN
# =====================================

def main():

    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN غير موجود")

    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY غير موجود")

    init_db()

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CallbackQueryHandler(buttons)
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_text
        )
    )

    print("ALI NEXUS X is running...")

    app.run_polling()


if __name__ == "__main__":
    main()
