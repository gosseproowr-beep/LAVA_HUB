import time
import shortuuid
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    InputMediaPhoto, InputMediaVideo,
)
from telegram.ext import ContextTypes
from database import db

IMAGE_PATH = Path(__file__).with_name("welcome.png")
DEVELOPER_VIDEO_PATH = Path(__file__).with_name("developer.mp4")


def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔗 إنشاء رابط", callback_data="create")],
        [InlineKeyboardButton("👨‍💻 المطور", callback_data="developer")]
    ])


async def animated_text(target, context, text, reply_markup=None):
    file_id = context.bot_data.get("welcome_image_file_id")

    if file_id:
        await target.reply_photo(
            photo=file_id,
            caption=text,
            reply_markup=reply_markup
        )
    else:
        with open(IMAGE_PATH, "rb") as image:
            sent = await target.reply_photo(
                photo=image,
                caption=text,
                reply_markup=reply_markup
            )
        context.bot_data["welcome_image_file_id"] = sent.photo[-1].file_id


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()

    token = context.args[0] if context.args else None

    if token:
        await retrieve_archive(update, context, token)
        return

    await animated_text(
        update.message,
        context,
        "🔥 أهلاً بك في LAVA HUB\n\nاختر الخدمة المطلوبة:",
        main_keyboard()
    )


async def developer_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    cached_file_id = context.bot_data.get("developer_video_file_id")

    try:
        if cached_file_id:
            sent = await query.message.reply_video(video=cached_file_id)
        else:
            if not DEVELOPER_VIDEO_PATH.is_file():
                await query.message.reply_text(
                    "⚠️ فيديو المطور غير موجود. ضع الفيديو باسم developer.mp4 داخل مجلد البوت."
                )
                return

            with DEVELOPER_VIDEO_PATH.open("rb") as video:
                sent = await query.message.reply_video(video=video)

            if sent.video:
                context.bot_data["developer_video_file_id"] = sent.video.file_id

        context.job_queue.run_once(
            delete_media,
            when=60,
            data={"chat_id": sent.chat_id, "message_id": sent.message_id}
        )
    except Exception as exc:
        await query.message.reply_text(f"تعذر إرسال فيديو المطور: {exc}")


async def create_archive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    with db() as con:
        cur = con.execute(
            "INSERT INTO archives(owner_id) VALUES(?)",
            (query.from_user.id,)
        )
        archive_id = cur.lastrowid

    context.user_data["archive_id"] = archive_id
    context.user_data["media_count"] = 0

    prompt = await query.message.reply_text(
        "📥 أرسل الوسائط التي تريد حفظها.\n"
        "📦 عدد الوسائط: 0",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ إنهاء وإنشاء الرابط", callback_data="finish")]
        ])
    )

    context.user_data["prompt_message_id"] = prompt.message_id
    context.user_data["prompt_chat_id"] = prompt.chat_id


async def receive_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    archive_id = context.user_data.get("archive_id")

    if not archive_id:
        return

    message = update.effective_message
    media = []

    if message.photo:
        media.append((message.photo[-1].file_id, "photo"))
    elif message.video:
        media.append((message.video.file_id, "video"))
    elif message.document:
        media.append((message.document.file_id, "document"))
    elif message.animation:
        media.append((message.animation.file_id, "animation"))
    elif message.audio:
        media.append((message.audio.file_id, "audio"))
    elif message.voice:
        media.append((message.voice.file_id, "voice"))
    elif message.video_note:
        media.append((message.video_note.file_id, "video_note"))
    elif message.sticker:
        media.append((message.sticker.file_id, "sticker"))

    if not media:
        return

    with db() as con:
        con.executemany(
            "INSERT INTO media(archive_id,file_id,media_type) VALUES(?,?,?)",
            [(archive_id, file_id, kind) for file_id, kind in media]
        )

    context.user_data["media_count"] += len(media)

    await context.bot.edit_message_text(
        chat_id=context.user_data["prompt_chat_id"],
        message_id=context.user_data["prompt_message_id"],
        text=(
            "📥 أرسل الوسائط التي تريد حفظها.\n"
            f"📦 عدد الوسائط: {context.user_data['media_count']}"
        ),
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ إنهاء وإنشاء الرابط", callback_data="finish")]
        ])
    )


async def finish_archive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    archive_id = context.user_data.get("archive_id")

    if not archive_id:
        await query.message.reply_text("لا يوجد أرشيف مفتوح.")
        return

    with db() as con:
        count = con.execute(
            "SELECT COUNT(*) FROM media WHERE archive_id=?",
            (archive_id,)
        ).fetchone()[0]

        if count == 0:
            await query.message.reply_text("لم ترسل أي وسائط بعد.")
            return

        token = shortuuid.uuid()
        con.execute(
            "INSERT INTO links(archive_id,token) VALUES(?,?)",
            (archive_id, token)
        )

    context.user_data.clear()

    bot_username = (await context.bot.get_me()).username
    link = f"https://t.me/{bot_username}?start={token}"

    await query.message.reply_text(
        f"✅ تم حفظ {count} من الوسائط بنجاح.\n\n"
        f"🔗 رابط المشاركة:\n{link}",
        reply_markup=main_keyboard()
    )


async def retrieve_archive(update: Update, context: ContextTypes.DEFAULT_TYPE, token):
    user_id = update.effective_user.id
    now = int(time.time())

    with db() as con:
        link = con.execute(
            "SELECT archive_id, active FROM links WHERE token=?",
            (token,)
        ).fetchone()

        if not link or not link["active"]:
            await update.message.reply_text("❌ الرابط غير صالح أو متوقف.")
            return

        owner = con.execute(
            "SELECT owner_id FROM archives WHERE id=?",
            (link["archive_id"],)
        ).fetchone()

        if owner and owner["owner_id"] == user_id:
            await update.message.reply_text("هذا رابط أرشيفك، لا تحتاج إلى استرداده.")
            return

        restriction = con.execute(
            "SELECT until_time FROM restrictions WHERE user_id=?",
            (user_id,)
        ).fetchone()

        if restriction and restriction["until_time"] > now:
            remaining = restriction["until_time"] - now
            await update.message.reply_text(
                f"⛔ أنت مقيّد. حاول بعد {remaining // 60} دقيقة."
            )
            return

        con.execute(
            "DELETE FROM restrictions WHERE user_id=? AND until_time<=?",
            (user_id, now)
        )

        attempt = con.execute(
            "SELECT count, updated_at FROM link_attempts WHERE user_id=? AND token=?",
            (user_id, token)
        ).fetchone()

        count = attempt["count"] if attempt else 0

        if attempt and now - attempt["updated_at"] > 1800:
            count = 0

        count += 1

        con.execute(
            """
            INSERT INTO link_attempts(user_id, token, count, updated_at)
            VALUES(?,?,?,?)
            ON CONFLICT(user_id, token)
            DO UPDATE SET count=excluded.count, updated_at=excluded.updated_at
            """,
            (user_id, token, count, now)
        )

        if count >= 10:
            con.execute(
                "INSERT OR REPLACE INTO restrictions(user_id,until_time) VALUES(?,?)",
                (user_id, now + 1800)
            )
            await update.message.reply_text(
                "⛔ تم تقييدك لمدة 30 دقيقة بسبب تكرار فتح الرابط."
            )
            return

        media_rows = con.execute(
            "SELECT file_id,media_type FROM media WHERE archive_id=? ORDER BY id ASC",
            (link["archive_id"],)
        ).fetchall()

    if not media_rows:
        await update.message.reply_text("الأرشيف فارغ.")
        return

    # Send photos/videos as Telegram albums (up to 10 items per album).
    # Other media types are sent using their matching Telegram method.
    index = 0
    while index < len(media_rows):
        item = media_rows[index]
        kind = item["media_type"]
        try:
            if kind in ("photo", "video"):
                album = []
                while index < len(media_rows) and len(album) < 10:
                    current = media_rows[index]
                    current_kind = current["media_type"]
                    if current_kind not in ("photo", "video"):
                        break
                    if current_kind == "photo":
                        album.append(InputMediaPhoto(media=current["file_id"]))
                    else:
                        album.append(InputMediaVideo(media=current["file_id"]))
                    index += 1

                if len(album) >= 2:
                    sent_messages = await context.bot.send_media_group(
                        chat_id=update.effective_chat.id,
                        media=album,
                        reply_to_message_id=update.effective_message.message_id,
                    )
                else:
                    only = album[0]
                    if isinstance(only, InputMediaPhoto):
                        sent_messages = [await update.message.reply_photo(only.media)]
                    else:
                        sent_messages = [await update.message.reply_video(only.media)]

                for sent in sent_messages:
                    context.job_queue.run_once(
                        delete_media,
                        when=10,
                        data={"chat_id": sent.chat_id, "message_id": sent.message_id}
                    )
                continue

            file_id = item["file_id"]
            if kind == "document":
                sent = await update.message.reply_document(file_id)
            elif kind == "animation":
                sent = await update.message.reply_animation(file_id)
            elif kind == "audio":
                sent = await update.message.reply_audio(file_id)
            elif kind == "voice":
                sent = await update.message.reply_voice(file_id)
            elif kind == "video_note":
                sent = await update.message.reply_video_note(file_id)
            elif kind == "sticker":
                sent = await update.message.reply_sticker(file_id)
            else:
                sent = None

            index += 1
            if sent:
                context.job_queue.run_once(
                    delete_media,
                    when=10,
                    data={"chat_id": sent.chat_id, "message_id": sent.message_id}
                )
        except Exception as exc:
            print(f"Media send failed at item {index}: {exc}")
            index += 1


async def delete_media(context: ContextTypes.DEFAULT_TYPE):
    data = context.job.data
    try:
        await context.bot.delete_message(
            chat_id=data["chat_id"],
            message_id=data["message_id"]
        )
    except Exception:
        pass
