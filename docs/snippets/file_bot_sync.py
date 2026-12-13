# --8<-- [start:imports]
import os
from pathlib import Path

from chaapar import Bot, ChatActionSender, Dispatcher, F, InlineKeyboardBuilder
from chaapar.filters import CallbackData, Command
from chaapar.exceptions import BadRequest
# --8<-- [end:imports]

# --8<-- [start:setup]
DOWNLOAD_DIR = Path(os.environ.get("DOWNLOAD_DIR", "downloads"))
MAX_SIZE = 20 * 1024 * 1024          # فایل‌های بزرگ‌تر از ۲۰ مگابایت را ذخیره نمی‌کنیم

# فایل‌های هر کاربر: {user_id: {file_unique_id: (file_id, file_name)}}
# در ربات واقعی این را در دیتابیس نگه دارید.
LIBRARY: dict = {}

dp = Dispatcher()


class FileCb(CallbackData, prefix="f"):
    uid: str                          # file_unique_id: کوتاه و پایدار
# --8<-- [end:setup]


# --8<-- [start:photo]
@dp.message(F.photo_file)
def got_photo(message, bot):
    photo = message.photo_file
    data = bot.download(photo)                     # بدون مقصد: bytes
    message.reply(
        f"🖼 {photo.width}×{photo.height} — {len(data):,} بایت"
        + (f"\nکپشن: {message.caption}" if message.caption else "")
    )
    # همان عکس را بدون آپلود دوباره برمی‌گردانیم
    bot.send_photo(message.chat.id, photo, caption="همین عکس، با file_id")
# --8<-- [end:photo]


# --8<-- [start:document]
@dp.message(F.document_file)
def got_document(message, bot):
    f = message.document_file
    if f.file_size and f.file_size > MAX_SIZE:
        message.reply("این فایل برای ذخیره خیلی بزرگ است (حداکثر ۲۰ مگابایت).")
        return
    files = LIBRARY.setdefault(message.from_user.id, {})
    if f.file_unique_id in files:
        message.reply("این فایل را قبلاً فرستاده بودید ✅")
        return
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = bot.download(f, DOWNLOAD_DIR)           # پوشه: با نام خود فایل ذخیره می‌شود
    files[f.file_unique_id] = (f.file_id, f.file_name or path.name)
    message.reply(f"💾 «{path.name}» ذخیره شد. فهرست فایل‌ها: /files")
# --8<-- [end:document]


# --8<-- [start:library]
@dp.message(Command("files"))
def list_files(message):
    files = LIBRARY.get(message.from_user.id, {})
    if not files:
        message.answer("هنوز فایلی نفرستاده‌اید.")
        return
    kb = InlineKeyboardBuilder()
    for uid, (_, name) in list(files.items())[:8]:
        kb.button(text=name, callback_data=FileCb(uid=uid))
    kb.adjust(1)
    names = "\n".join(f"• {name}" for _, name in files.values())
    message.answer(f"📂 فایل‌های شما:\n{names}", reply_markup=kb.as_markup())


@dp.callback_query(FileCb.filter())
def send_back(query, callback_data: FileCb, bot):
    entry = LIBRARY.get(query.from_user.id, {}).get(callback_data.uid)
    if entry is None:
        query.answer("این فایل پیدا نشد.", show_alert=True)
        return
    query.answer()
    file_id, name = entry
    with ChatActionSender.upload_document(bot, query.message.chat.id):
        bot.send_document(query.message.chat.id, file_id, caption=name)
# --8<-- [end:library]


# --8<-- [start:url]
@dp.message(Command("url"))
def from_url(message, command, bot):
    link = (command.args or "").strip()
    if not link.lower().startswith(("http://", "https://")):
        message.reply("یک لینک عمومی http یا https بدهید: /url https://example.com/a.jpg")
        return
    try:
        bot.send_photo(message.chat.id, link, caption="از لینک")   # سرور خودش دانلود می‌کند
    except BadRequest as e:
        message.reply(f"دریافت از لینک ممکن نشد: {e.description}")
# --8<-- [end:url]


# --8<-- [start:main]
if __name__ == "__main__":
    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]), workers=4)
# --8<-- [end:main]
