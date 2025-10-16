# nihadbot_full_final.py
# Ready-to-deploy Telegram bot (Polling) — saves photos, forwards to channel and optional admin chat,
# and can call OpenAI (if OPENAI_API_KEY provided). Designed for deployment on Railway / Render.
import os
import logging
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

try:
    import openai
except Exception:
    openai = None

# Load configuration from environment variables
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@nihadzaman")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")  # optional: your personal Telegram user id to receive forwards
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")  # optional: if you want automatic AI replies

IMAGE_STORE = Path("images")
IMAGE_STORE.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if OPENAI_API_KEY and openai:
    openai.api_key = OPENAI_API_KEY

def ask_openai_for_text_reply(prompt: str) -> str:
    """Send prompt to OpenAI (if configured) and return the text reply.
       NOTE: This simple wrapper uses ChatCompletion text models. It does NOT send the image bytes.
       For true vision-based image analysis you must supply a public image URL or use OpenAI's vision endpoints.
    """
    if not (OPENAI_API_KEY and openai):
        return ("(OpenAI غیرفعال) برای تحلیل خودکار تصویر یا متن، متغیر OPENAI_API_KEY را تنظیم کنید.")
    try:
        resp = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=700,
            temperature=0.2,
        )
        return resp["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.exception("OpenAI error")
        return f"(خطا در تماس با OpenAI) {e}"

# --- Bot handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("سلام — NihadBot آماده است. عکس برد یا متن مشکل را ارسال کن.")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("عکس بفرست یا مشکل رو بنویس. من عکس رو ذخیره می‌کنم و (در صورت تنظیم) به کانال و ادمین فوروارد می‌کنم.")

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text or ""
    logger.info("Text from %s: %s", user.username or user.id, text[:200])

    # Build reply via OpenAI if available
    prompt = ("کاربر پیام داده و درخواست عیب‌یابی برد دارد. متن پیام را بررسی کن و مراحل عیب‌یابی گام‌به‌گام و ساده بنویس:\n\n"
              f"پیام کاربر:\n{text}\n\n"
              "پاسخ را مرحله‌به‌مرحله و کاربردی بده.")
    reply = ask_openai_for_text_reply(prompt)

    # Send reply to channel and confirm to user
    try:
        if CHANNEL_ID:
            await context.bot.send_message(chat_id=CHANNEL_ID, text=reply)
        # Optionally forward copy to ADMIN_CHAT_ID
        if ADMIN_CHAT_ID:
            await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=f"[Forwarded text]\nFrom @{user.username or user.id}:\n\n{reply}")
        await update.message.reply_text("پاسخ ارسال شد ✅")
    except Exception as e:
        logger.exception("send failed")
        await update.message.reply_text(f"خطا در ارسال: {e}\n\nپاسخ محلی:\n{reply}")

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    photos = update.message.photo
    if not photos:
        await update.message.reply_text("عکسی دریافت نشد.")
        return

    # choose best quality (last)
    file_obj = await photos[-1].get_file()
    local_path = IMAGE_STORE / f"{update.message.message_id}_{file_obj.file_id}.jpg"
    await file_obj.download_to_drive(custom_path=str(local_path))
    logger.info("Saved image to %s", local_path)

    caption = update.message.caption or ""

    # If OpenAI key is present, create a text prompt describing the image location and caption.
    # NOTE: Chat models cannot analyze local image bytes; to analyze visually you must provide a public URL
    # or integrate with a vision-capable API. This wrapper only provides text-based guidance.
    prompt = (f"یک عکس برد ذخیره شده در مسیر: {local_path}\n"
              f"توضیحات کاربر: {caption}\n\n"
              "کاربر می‌خواهد راهنمایی برای تست و عیب‌یابی برد. لیست تست‌ها و احتمالات را مرحله‌ای بنویس.")

    reply = ask_openai_for_text_reply(prompt)

    # Send photo + reply to CHANNEL and optionally forward to ADMIN_CHAT_ID
    try:
        if CHANNEL_ID:
            with open(local_path, "rb") as fp:
                await context.bot.send_photo(chat_id=CHANNEL_ID, photo=fp, caption=(reply[:1000] or "عکس دریافت شد."))
        if ADMIN_CHAT_ID:
            # forward the photo to admin (keeps original file)
            await context.bot.send_photo(chat_id=ADMIN_CHAT_ID, photo=open(local_path, "rb"), caption=f"[Forwarded] from @{user.username or user.id}\n\n{reply[:1000]}")
        await update.message.reply_text("عکس دریافت شد و ارسال شد ✅")
    except Exception as e:
        logger.exception("photo send failed")
        await update.message.reply_text(f"خطا در ارسال عکس: {e}\n\nپاسخ محلی:\n{reply}")

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("متوجه نشدم. لطفاً عکس یا متن مشکل رو ارسال کن.")

def main():
    if not TELEGRAM_TOKEN:
        print("Error: TELEGRAM_TOKEN تنظیم نشده. متغیر محیطی TELEGRAM_TOKEN را در Railway/Render تنظیم کن.")
        return
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.add_handler(MessageHandler(filters.ALL, unknown))
    print("Bot started. Polling...")
    app.run_polling()

if __name__ == "__main__":
    main()
