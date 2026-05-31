import json
import logging
import os
from datetime import datetime
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes

# ==============================
# الإعدادات — عدّلها حسب حاجتك
# ==============================
BOT_TOKEN = "8773529695:AAHT7XxjEvWyS17TcW0HXXH533gMhmsj-CI"
ADMIN_ID   = 527988551   # Chat ID الخاص بك

KNOWLEDGE_FILE = "knowledge.json"
LOGS_FILE      = "logs.json"

# ==============================
logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# ---------- تحميل قاعدة المعرفة ----------
def load_knowledge():
    with open(KNOWLEDGE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_knowledge(data):
    with open(KNOWLEDGE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ---------- البحث في قاعدة المعرفة ----------
def search_faq(text: str):
    knowledge = load_knowledge()
    text_lower = text.lower()
    for item in knowledge["faqs"]:
        for kw in item["keywords"]:
            if kw in text_lower:
                return item["answer"]
    return None

# ---------- سجل المحادثات ----------
def load_logs():
    if not os.path.exists(LOGS_FILE):
        return []
    with open(LOGS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_log(chat_id, first_name, message, status="pending", log_id=None):
    logs = load_logs()
    if log_id is None:
        log_id = f"{chat_id}_{int(datetime.now().timestamp())}"
    entry = {
        "id": log_id,
        "chatId": str(chat_id),
        "firstName": first_name,
        "message": message,
        "status": status,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "adminReply": ""
    }
    logs.append(entry)
    with open(LOGS_FILE, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)
    return log_id

def update_log_status(log_id, reply_text):
    logs = load_logs()
    for log in logs:
        if log["id"] == log_id:
            log["status"] = "answered"
            log["adminReply"] = reply_text
    with open(LOGS_FILE, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)

# ---------- حفظ جواب جديد في قاعدة المعرفة ----------
def learn_new_answer(question: str, answer: str):
    knowledge = load_knowledge()
    # استخراج كلمات مفتاحية من السؤال (أول 3 كلمات)
    words = question.strip().split()
    keywords = [w for w in words[:4] if len(w) > 2]
    if keywords:
        knowledge["faqs"].append({
            "keywords": keywords,
            "answer": answer
        })
        save_knowledge(knowledge)
        logging.info(f"تم حفظ جواب جديد: {question}")

# ==============================
# معالج الرسائل العادية
# ==============================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg      = update.message
    chat_id  = msg.chat_id
    text     = msg.text or ""
    name     = msg.from_user.first_name or "مستخدم"

    # تحقق هل هو المدير يرد على رسالة معلقة؟
    if chat_id == ADMIN_ID and msg.reply_to_message:
        await handle_admin_reply(update, context)
        return

    # تحيات
    greetings = ["مرحبا", "السلام", "أهلا", "هلا", "مساء", "صباح"]
    if any(g in text.lower() for g in greetings):
        await msg.reply_text(
            f"أهلاً {name}! 👋\nأنا بوت مدرسة الأمل. كيف أقدر أساعدك؟\n\n"
            "يمكنك السؤال عن:\n• أوقات الدوام\n• التسجيل\n• الرسوم\n• حجز موعد"
        )
        return

    # بحث في قاعدة المعرفة
    answer = search_faq(text)
    if answer:
        await msg.reply_text(answer)
        save_log(chat_id, name, text, status="answered")
        return

    # ما وُجد جواب — تحويل للمدير
    log_id = save_log(chat_id, name, text, status="pending")

    # رد للمستخدم
    await msg.reply_text(
        "شكراً على تواصلك 🙏\n"
        "سؤالك وصل للإدارة وسيتم الرد عليك قريباً إن شاء الله."
    )

    # تنبيه المدير
    admin_msg = (
        f"🔔 سؤال جديد يحتاج إجابة\n\n"
        f"👤 الاسم: {name}\n"
        f"💬 السؤال: {text}\n"
        f"🆔 Log ID: {log_id}\n"
        f"📍 Chat ID: {chat_id}\n\n"
        f"↩️ ارد على هذه الرسالة مباشرة لإرسال الجواب للطالب"
    )
    await context.bot.send_message(chat_id=ADMIN_ID, text=admin_msg)

# ==============================
# معالج رد المدير
# ==============================
async def handle_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg          = update.message
    reply_text   = msg.text or ""
    original_msg = msg.reply_to_message.text or ""

    # استخراج Log ID و Chat ID من الرسالة الأصلية
    log_id   = None
    user_chat_id = None
    question = ""

    for line in original_msg.split("\n"):
        if "Log ID:" in line:
            log_id = line.split("Log ID:")[-1].strip()
        if "Chat ID:" in line:
            user_chat_id = line.split("Chat ID:")[-1].strip()
        if "السؤال:" in line:
            question = line.split("السؤال:")[-1].strip()

    if not user_chat_id:
        await msg.reply_text("⚠️ تعذّر استخراج Chat ID — تأكد أنك تردّ على رسالة التنبيه الصحيحة.")
        return

    # أرسل الجواب للطالب
    await context.bot.send_message(
        chat_id=int(user_chat_id),
        text=f"📬 رد من إدارة المدرسة:\n\n{reply_text}"
    )

    # حدّث السجل
    if log_id:
        update_log_status(log_id, reply_text)

    # احفظ في قاعدة المعرفة تلقائياً
    if question:
        learn_new_answer(question, reply_text)
        await msg.reply_text(
            "✅ تم إرسال الجواب للطالب\n"
            "🧠 تم حفظ الجواب في قاعدة المعرفة تلقائياً"
        )
    else:
        await msg.reply_text("✅ تم إرسال الجواب للطالب")

# ==============================
# تشغيل البوت
# ==============================
def main():
    print("🤖 بوت المدرسة يعمل...")
    print("اضغط Ctrl+C لإيقافه")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()

if __name__ == "__main__":
    main()