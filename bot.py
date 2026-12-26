import os
from dotenv import load_dotenv
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters
)
from database import init_db
from handlers import (
    start,
    create_archive,
    receive_media,
    finish_archive,
    developer_video
)

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")


def main():
    init_db()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(create_archive, pattern="^create$"))
    app.add_handler(CallbackQueryHandler(finish_archive, pattern="^finish$"))
    app.add_handler(CallbackQueryHandler(developer_video, pattern="^developer$"))

    app.add_handler(MessageHandler(
        filters.ALL & ~filters.COMMAND,
        receive_media
    ))

    print("LAVA HUB started successfully.")
    app.run_polling()


if __name__ == "__main__":
    main()
