# --8<-- [start:imports]
import asyncio
import os
from pathlib import Path

from chaapar import AsyncBot, ChatActionSender, Dispatcher, F, InlineKeyboardBuilder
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
async def got_photo(message, bot):
    photo = message.photo_file
    data = await bot.download(photo)                     # بدون مقصد: bytes
    await message.reply(
        f"🖼 {photo.width}×{photo.height} — {len(data):,} بایت"
        + (f"\nکپشن: {message.caption}" if message.caption else "")
    )
    # همان عکس را بدون آپلود دوباره برمی‌گردانیم
    await bot.send_photo(message.chat.id, photo, caption="همین عکس، با file_id")
# --8<-- [end:photo]


# --8<-- [start:document]
@dp.message(F.document_file)
async def got_document(message, bot):
    f = message.document_file
    if f.file_size and f.file_size > MAX_SIZE:
        await message.reply("این فایل برای ذخیره خیلی بزرگ است (حداکثر ۲۰ مگابایت).")
        return
    files = LIBRARY.setdefault(message.from_user.id, {})
    if f.file_unique_id in files:
        await message.reply("این فایل را قبلاً فرستاده بودید ✅")
        return
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = await bot.download(f, DOWNLOAD_DIR)           # پوشه: با نام خود فایل ذخیره می‌شود
    files[f.file_unique_id] = (f.file_id, f.file_name or path.name)
    await message.reply(f"💾 «{path.name}» ذخیره شد. فهرست فایل‌ها: /files")
# --8<-- [end:document]


# --8<-- [start:library]
@dp.message(Command("files"))
async def list_files(message):
    files = LIBRARY.get(message.from_user.id, {})
    if not files:
        await message.answer("هنوز فایلی نفرستاده‌اید.")
        return
    kb = InlineKeyboardBuilder()
    for uid, (_, name) in list(files.items())[:8]:
        kb.button(text=name, callback_data=FileCb(uid=uid))
    kb.adjust(1)
    names = "\n".join(f"• {name}" for _, name in files.values())
    await message.answer(f"📂 فایل‌های شما:\n{names}", reply_markup=kb.as_markup())


@dp.callback_query(FileCb.filter())
async def send_back(query, callback_data: FileCb, bot):
    entry = LIBRARY.get(query.from_user.id, {}).get(callback_data.uid)
    if entry is None:
        await query.answer("این فایل پیدا نشد.", show_alert=True)
        return
    await query.answer()
    file_id, name = entry
    async with ChatActionSender.upload_document(bot, query.message.chat.id):
        await bot.send_document(query.message.chat.id, file_id, caption=name)
# --8<-- [end:library]


# --8<-- [start:url]
@dp.message(Command("url"))
async def from_url(message, command, bot):
    link = (command.args or "").strip()
    if not link.lower().startswith(("http://", "https://")):
        await message.reply("یک لینک عمومی http یا https بدهید: /url https://example.com/a.jpg")
        return
    try:
        await bot.send_photo(message.chat.id, link, caption="از لینک")   # سرور خودش دانلود می‌کند
    except BadRequest as e:
        await message.reply(f"دریافت از لینک ممکن نشد: {e.description}")
# --8<-- [end:url]


# --8<-- [start:main]
async def main() -> None:
    bot = AsyncBot(os.environ["CHAAPAR_TOKEN"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
# --8<-- [end:main]
