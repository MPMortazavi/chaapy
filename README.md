# chaapy

کتابخانهٔ پایتون برای ساخت ربات روی پیام‌رسان **چاپار**، با پشتیبانی کامل از **sync** و **async**.

A modern Python framework for the [Chaapar Bot API](https://docs.chaapar.ir) — sync **and** async.

📖 **مستندات کامل (فارسی):** [mpmortazavi.github.io/chaapy](https://mpmortazavi.github.io/chaapy/) · Documentation

- ✅ همهٔ متدهای Bot API چاپار با تایپ کامل، از جمله `getFile`، دانلود فایل و `answerInlineQuery`
- 🔍 حالت اینلاین (`@dp.inline_query`)، پست‌های کانال (`@dp.channel_post`)، کلیک‌های `via_inline` و دسترسی‌های ربات در گروه و کانال (`bot_rights`، `privacy_mode`، `e2ee`)
- 📎 فایل‌ها: آپلود، ارسال دوباره با `file_id`، ارسال با لینک، و دانلود با `bot.download(...)`
- ⚡ دو کلاینت با API یکسان: `Bot` (همگام) و `AsyncBot` (ناهمگام)
- 🧭 `Dispatcher` و `Router` تودرتو، دکوراتورهای هندلر، تزریق وابستگی بر اساس نام پارامتر
- 🔎 فیلترها: `F` (magic filter)، `Command`، `CommandStart` با deep-link، `Text`، `Regexp`، `ChatTypeFilter`، `StateFilter` و ترکیب با `& | ~`
- 🧠 FSM با `StatesGroup`، ذخیره‌سازی در حافظه یا فایل JSON، سه استراتژی (کاربر در گفتگو / گفتگو / کاربر)
- 🔘 سازندهٔ کیبورد شیشه‌ای و کیبورد پاسخ با اعتبارسنجی محدودیت‌های چاپار، و `CallbackData` تایپ‌شده
- 🧱 میدل‌ویر داخلی و بیرونی، هندلر خطا، هوک startup/shutdown
- 🔁 مدیریت خودکار 429 بر اساس `retry_after`، تلاش مجدد امن (هیچ‌وقت پیام تکراری نمی‌فرستد)
- 🧪 ابزار تست آفلاین: `MockBot` و `BotTester` برای تست ربات بدون توکن و اینترنت
- 📣 ارسال همگانی با کنترل نرخ، گزارش خطا به ادمین، فهرست خودکار دستورها، صفحه‌بندی، منوی چندسطحی و چندزبانه (i18n)؛ همه بدون وابستگی اضافه
- 🚦 آپدیت‌های یک گفتگو به ترتیب پردازش می‌شوند و گفتگوهای مختلف هم‌زمان
- 🌐 Long polling (چند ربات هم‌زمان) و وب‌هوک (aiohttp برای async، WSGI بدون وابستگی برای sync) با بررسی `X-Chaapar-Secret`
- 🧪 ۳۸۷ تست، پایتون ۳.۱۰ تا ۳.۱۴

## نصب

```bash
pip install chaapy
# وب‌هوک با aiohttp:
pip install "chaapy[aiohttp]"
```

تنها وابستگی: `httpx`.

## شروع سریع (async)

```python
import os
from chaapar import AsyncBot, Dispatcher, F
from chaapar.filters import CommandStart

dp = Dispatcher()

@dp.message(CommandStart())
async def start(message):
    await message.answer(f"سلام {message.from_user.name}!")

@dp.message(F.text)
async def echo(message):
    await message.reply(message.text)

dp.run_polling(AsyncBot(os.environ["CHAAPAR_TOKEN"]))
```

## شروع سریع (sync)

همان کد، با `def` و `Bot`. نتیجهٔ متدها مستقیم برمی‌گردد، بدون `await`:

```python
from chaapar import Bot, Dispatcher, F

dp = Dispatcher()

@dp.message(F.text)
def echo(message):
    sent = message.reply(message.text)
    print(sent.message_id)

dp.run_polling(Bot(TOKEN), workers=4)   # workers: پردازش هم‌زمان آپدیت‌ها با thread
```

بدون Dispatcher هم می‌شود فقط از کلاینت استفاده کرد:

```python
from chaapar import Bot

with Bot(TOKEN) as bot:
    bot.send_message(chat_id=123, text="سفارش شما ثبت شد ✅")
    bot.send_photo(chat_id=123, photo="product.jpg", caption="تصویر محصول")
```

## متدها

| Bot API | متد پایتون | خروجی |
|---|---|---|
| getMe | `get_me()` | `BotInfo` |
| sendMessage | `send_message(chat_id \| user_id, text, reply_to, reply_markup)` | `Message` |
| sendPhoto | `send_photo(chat_id \| user_id, photo, caption, ...)` | `Message` |
| sendDocument | `send_document(chat_id \| user_id, document, document_name, caption, ...)` | `Message` |
| getFile | `get_file(file_id)` | `File` (با `file_path`) |
| downloadFile | `download(file, destination=None)` | `bytes` / `Path` / stream |
| forwardMessage | `forward_message(chat_id, from_chat_id, message_id)` | `Message` |
| sendChatAction | `send_chat_action(chat_id \| user_id, action, ttl)` | `ChatActionResult` |
| editMessage | `edit_message(chat_id, message_id, text, reply_markup)` (نام دیگر: `edit_message_text`) | `Message` |
| deleteMessage | `delete_message(chat_id, message_id)` | `bool` |
| getUpdates | `get_updates(offset, limit, timeout)` | `list[Update]` یا `ClearedUpdates` |
| setWebhook | `set_webhook(url, secret_token)` | `WebhookInfo` |
| deleteWebhook | `delete_webhook()` | `bool` |
| getWebhookInfo | `get_webhook_info()` | `WebhookInfo` |
| answerCallbackQuery | `answer_callback_query(callback_query_id, text, show_alert)` | `bool` |
| answerInlineQuery | `answer_inline_query(inline_query_id, results, cache_time, is_personal, next_offset)` | `bool` |
| getChat | `get_chat(chat_id)` | `Chat` (گروه و کانال: `bot_rights`، `privacy_mode`، `e2ee`) |
| banChatMember | `ban_chat_member(chat_id, user_id)` | `BanResult` |
| unbanChatMember | `unban_chat_member(chat_id, user_id)` | `BanResult` (با `was_banned`) |
| getChatBannedMembers | `get_chat_banned_members(chat_id, offset, limit)` | `ChatBannedMembers` |
| promoteChatMember | `promote_chat_member(chat_id, user_id, can_*=...)` / `demote_chat_member(...)` | `PromoteResult` |
| restrictChatMember | `restrict_chat_member(chat_id, user_id, mute, until)` | `RestrictResult` |
| setMyCommands | `set_my_commands([("start", "شروع"), ...])` | `bool` |
| getMyCommands | `get_my_commands()` | `list[BotCommand]` |
| deleteMyCommands | `delete_my_commands()` | `bool` |

متدی که بعداً به سرور اضافه شود را با `bot.call("methodName", **params)` صدا بزنید.

`photo` و `document` می‌توانند مسیر فایل، `bytes`، یک stream باینری یا `FSInputFile` / `BufferedInputFile` باشند (آپلود)، یا `file_id` / شیء فایل / لینک `http(s)://` (بدون آپلود). `until` در `restrict_chat_member` عدد یونیکس، `datetime` یا `timedelta` می‌گیرد.

### میانبرهای اشیا

```python
await message.answer("...")          # ارسال در همان گفتگو
await message.reply("...")           # پاسخ به همین پیام
await message.answer_photo("a.jpg")
await message.answer_document(b"...", document_name="report.pdf")
await message.answer_chat_action("typing")
await message.edit_text("...")       # فقط پیام‌های خود ربات؛ بدون reply_markup دکمه‌ها می‌مانند
await message.delete()
await message.forward(chat_id=456)
await query.answer("ثبت شد", show_alert=True)
await inline_query.answer([InlineQueryResultArticle(id="1", title="سلام", input_message_content="سلام 👋")])
await chat.mute(user_id, until=timedelta(hours=1))
```

## حالت اینلاین و پست‌های کانال

حالت اینلاین را در بات‌فادر با `/setinline` روشن کنید؛ کاربر در هر گفتگو `@your_bot عبارت` می‌نویسد:

```python
from chaapar import F
from chaapar.filters import Command
from chaapar.types import InlineQueryResultArticle

@dp.inline_query()
async def search(query):                       # query.query، query.offset، query.chat_type
    await query.answer(
        [InlineQueryResultArticle(id="1", title=f"«{query.query}»", input_message_content=query.query or "سلام")],
        cache_time=60,
    )

@dp.callback_query(F.via_inline)               # کلیک روی دکمهٔ پیامی که «از طریق» ربات فرستاده شده
async def inline_press(query):
    await query.answer("ثبت شد")               # chat.id برابر 0 است؛ edit/delete خطای InlineMessageError می‌دهند

@dp.channel_post(Command("sale"))              # پست کانال (نیاز به «خواندن همه پیام‌ها»)
async def sale(post, command):
    await post.answer(f"حراج: {command.args}")
```

`(await bot.get_chat(chat_id)).bot_rights` دسترسی‌های ربات در گروه یا کانال را می‌دهد (`can_read_all_messages`، `can_post_messages`، …)؛ `privacy_mode` یعنی ربات فقط دستورها، منشن خودش و پاسخ به پیام‌هایش را می‌گیرد.

## فایل‌ها: دریافت، دانلود و ارسال دوباره

هر عکس یا فایلی که به ربات می‌رسد یک «شیء فایل» دارد: `message.photo_file` برای عکس، `message.document_file` برای هر فایل دیگر، و اگر نوعش مشخص باشد `message.video` / `message.voice` / `message.audio` (آلبوم: `message.media`). `message.file` همان فایل اصلی پیام است. هر شیء `file_id`، `file_unique_id`، `file_size` و `mime_type` دارد؛ عکس `width` و `height` هم دارد و فایل‌های دیگر `file_name`. کپشن هم در `message.caption` است (اگر نباشد `None`؛ متن یا کپشن خالی هیچ‌وقت `""` نیست).

```python
from chaapar import F

@dp.message(F.photo_file)
async def got_photo(message):
    data = await message.download()                          # bytes
    await bot.download(message.photo_file, "downloads/")     # ذخیره در پوشه با نام خود فایل
    await message.answer_photo(message.photo_file, caption="همین عکس، بدون آپلود دوباره")

@dp.message(F.document_file)
async def got_file(message):
    f = message.document_file
    await message.answer(f"{f.file_name}: {f.file_size} بایت")
    with open("copy.bin", "wb") as out:
        await bot.download(f, out)                           # یا در هر stream باینری
```

- `bot.download(file, destination=None)`: `file` می‌تواند `file_id`، شیء فایل یا خود پیام باشد. بدون `destination` بایت‌ها را برمی‌گرداند، با مسیر فایل را ذخیره می‌کند و `Path` برمی‌گرداند (اگر مسیر پوشه باشد با نام خود فایل)، و با یک stream در آن می‌نویسد. پشت صحنه `getFile` و بعد `GET /bot-api/file/<file_path>` با توکن در هدر `Authorization: Bearer` صدا زده می‌شود؛ توکن در آدرس نمی‌آید. اگر دانلود خطا بدهد، فایل نیمه‌کاره‌ای روی دیسک نمی‌ماند.
- `bot.get_file(file_id)` فقط اطلاعات فایل و `file_path` را می‌دهد. نسخهٔ sync همین‌ها را بدون `await` دارد.
- ارسال دوباره: به `send_photo` / `send_document` (و `answer_photo` و بقیه) `file_id` یا خود شیء فایل را بدهید تا بدون آپلود فرستاده شود؛ پیام تازه `file_id` تازه می‌گیرد ولی `file_unique_id` همان می‌ماند. عکس را با `send_photo` و بقیه را با `send_document` بفرستید (اشتباهش خطای واضح می‌دهد).
- ارسال با لینک: `send_photo(chat_id, "https://example.com/a.jpg")`؛ سرور خودش فایل را دانلود می‌کند. فقط لینک عمومی `http(s)` روی پورت ۸۰/۴۴۳، با همان سقف حجم آپلود.
- ربات فقط به فایل‌های گفتگوهایی دسترسی دارد که الان عضوشان است؛ `file_id` تا وقتی پیام حذف نشده معتبر می‌ماند.
- فیلدهای رشته‌ای قدیمی `photo` / `document` فقط مسیر روی سرور چاپارند و برای سازگاری مانده‌اند: نه دانلودشان کنید و نه دوباره بفرستید (خطایش می‌گوید از `file_id` استفاده کنید).

## فیلترها

```python
from chaapar import F
from chaapar.filters import Command, CommandStart, Text, Regexp, ChatTypeFilter, StateFilter

@dp.message(Command("help", "h"))
async def help_(message, command):          # command: CommandObject
    await message.answer(f"args = {command.args}")

@dp.message(CommandStart(deep_link_pattern=r"ref_(\d+)"))
async def ref(message, command):
    ref_id = command.regexp_match.group(1)

@dp.message(F.text.startswith("سلام") & (F.chat.type == "private"))
async def hi(message): ...

@dp.message(F.photo | F.document)
async def media(message): ...

@dp.message(F.text.regexp(r"^order_(\d+)$").as_("match"))
async def order(message, match): ...

@dp.message(ChatTypeFilter("group", "channel"), Text(contains="لینک"))
async def no_links(message): await message.delete()
```

هر تابعی (sync یا async) که `(event, **data)` بگیرد و `bool` یا `dict` برگرداند هم فیلتر است؛ `dict` برگشتی به هندلر تزریق می‌شود.

### فیلترهای آماده

```python
from chaapar.filters import IsPrivate, IsGroup, IsPhoto, IsReply, HasLink, FromUser, InChat

ADMINS = [111, "@parsa"]

@dp.message(IsGroup(), HasLink(), ~FromUser(ADMINS))
async def anti_link(message, links):        # links: list[str]
    await message.delete()

@dp.message(IsPrivate(), IsPhoto())
async def photo_in_pv(message): ...
```

| فیلتر | شرط |
|---|---|
| `IsPrivate` / `IsGroup` / `IsChannel` | نوع چت |
| `IsText` / `IsPhoto` / `IsDocument` / `IsLocation` | نوع محتوا |
| `IsCommand` | هر پیامی که با `/` شروع شود |
| `IsReply` / `IsForwarded` / `IsEdited` | ریپلای، فوروارد، ویرایش‌شده |
| `HasLink` | لینک در متن (تزریق `links`) |
| `HasMention` | منشن `@username` (تزریق `mentions`) |
| `FromUser(*ids_or_usernames)` | فرستنده مشخص، مثلاً ادمین‌ها |
| `InChat(*chat_ids)` | چت مشخص |

همه روی callback هم کار می‌کنند (پیام یا فرستنده‌ی آن بررسی می‌شود).

## کیبوردها و CallbackData

```python
from chaapar import InlineKeyboardBuilder, ReplyKeyboardBuilder
from chaapar.filters import CallbackData

class Product(CallbackData, prefix="prod"):
    id: int
    action: str

kb = InlineKeyboardBuilder()
kb.button(text="🛒 خرید", callback_data=Product(id=12, action="buy"))
kb.button(text="سایت", url="https://example.com")
kb.button(text="کد تخفیف", copy="CHAAPAR-20")   # دکمهٔ رونوشت چاپار
kb.adjust(2)
await message.answer("محصول", reply_markup=kb.as_markup())

@dp.callback_query(Product.filter(action="buy"))
async def buy(query, callback_data: Product):
    await query.answer(f"محصول {callback_data.id} خریداری شد")

rk = ReplyKeyboardBuilder()
rk.button(text="📍 ارسال موقعیت", request_location=True)
await message.answer("...", reply_markup=rk.as_markup(one_time_keyboard=True))
```

محدودیت‌های چاپار (۸×۸ دکمهٔ شیشه‌ای، ۱۲×۱۲ کیبورد پاسخ، callback_data تا ۶۴ بایت و...) پیش از ارسال بررسی می‌شوند.

## FSM

```python
from chaapar import F
from chaapar.filters import Command
from chaapar.fsm import State, StatesGroup, FSMContext

class Form(StatesGroup):
    name = State()
    age = State()

@dp.message(Command("form"))
async def start(message, state: FSMContext):
    await state.set_state(Form.name)
    await message.answer("اسمت؟")

@dp.message(Form.name)
async def name(message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.next()                      # Form.age
    await message.answer("سنت؟")

@dp.message(Form.age, F.text.func(str.isdigit))
async def age(message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
```

در حالت sync همین متدها بدون `await` کار می‌کنند (`SyncFSMContext`). ذخیره‌سازی: `MemoryStorage` (پیش‌فرض) یا `JSONFileStorage("fsm.json")`؛ برای ذخیره‌سازی دلخواه از `BaseStorage` ارث‌بری کنید. `Dispatcher(fsm_strategy="chat")` وضعیت را بین همهٔ اعضای گروه مشترک می‌کند.

### ذخیره FSM روی Redis

```bash
pip install "chaapy[redis]"
```

```python
from chaapar import Dispatcher
from chaapar.fsm import RedisStorage

dp = Dispatcher(storage=RedisStorage.from_url("redis://localhost:6379/0", state_ttl=86400))
```

هم برای `Bot` و هم `AsyncBot` کار می‌کند. `prefix`، `state_ttl` و `data_ttl` قابل تنظیم‌اند و `redis` فقط وقتی لازم است که از این storage استفاده کنید.

## روترها، میدل‌ویر، خطا، تزریق وابستگی

```python
from chaapar import F, Router, BaseMiddleware
from chaapar.filters import ExceptionTypeFilter
from chaapar.exceptions import Forbidden

ADMINS = [111, 222]
admin = Router(name="admin")
admin.message.filter(F.from_user.id.in_(ADMINS))   # فیلتر روی کل روتر (و زیرروترهایش)
dp.include_router(admin)

class DbMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        data["db"] = my_db                          # به هندلرها تزریق می‌شود
        return await handler(event, data)

class LogMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        print("handling", type(event).__name__)
        return await handler(event, data)

dp.message.outer_middleware(DbMiddleware())   # قبل از فیلترها (برای همهٔ روترهای زیرمجموعه)
dp.message.middleware(LogMiddleware())        # بعد از فیلترها، دور هندلر (زیرروترها هم)
dp.update.outer_middleware(LogMiddleware())   # دور هر آپدیت

@dp.errors(ExceptionTypeFilter(Forbidden))
async def on_forbidden(event, exception):
    print(event.update, exception.description)

dp["config"] = config                     # در دسترس همهٔ هندلرها با پارامتر config

@dp.message()
async def handler(message, bot, state, config, event_from_user, event_chat): ...
```

`SkipHandler` را raise کنید تا هندلر بعدی اجرا شود و `CancelHandler` برای توقف کامل.

## نمایش «در حال نوشتن…» حین کار طولانی

```python
from chaapar import ChatActionSender
from chaapar.filters import Command

@dp.message(Command("ask"))
async def ask(message):
    async with ChatActionSender.typing(message.bot, message.chat.id):
        answer = await slow_ai_call(message.text)
    await message.answer(answer)
```

تا وقتی بلوک تمام نشده، اکشن هر چند ثانیه تکرار می‌شود. نسخه sync با `with` کار می‌کند؛ `upload_photo`، `upload_document` و `thinking` هم میانبر دارند.

## ضداسپم (Throttling)

بدون هیچ وابستگی اضافه:

```python
from chaapar import ThrottlingMiddleware
from chaapar.filters import Command

dp.message.middleware(ThrottlingMiddleware(limit=3, period=2, notify="یواش‌تر 🙂"))
dp.callback_query.middleware(ThrottlingMiddleware(period=1))

@dp.message(Command("start"), flags={"throttling": False})      # هیچ‌وقت محدود نمی‌شود
async def start(message): ...

@dp.message(Command("search"), flags={"throttling": (1, 10)})   # ۱ بار در ۱۰ ثانیه
async def search(message): ...
```

- `key`: `"user"` (پیش‌فرض)، `"chat"`، `"user_chat"` یا تابع دلخواه
- `notify`: پیامی که در هر موج اسپم فقط یک بار فرستاده می‌شود (`{retry_after}` هم قبول می‌کند)
- `on_throttled(event, data, retry_after)`: واکنش دلخواه
- `exempt`: آیدی‌هایی که محدود نمی‌شوند، مثل ادمین‌ها
- به callbackهای محدودشده همیشه جواب داده می‌شود تا دکمه گیر نکند

## وب‌هوک

```python
# async + aiohttp
from aiohttp import web
from chaapar.webhook.aiohttp_server import SimpleRequestHandler, setup_application

app = web.Application()
SimpleRequestHandler(dp, bot, secret_token=SECRET).register(app, path="/chaapar")
setup_application(app, dp, bot=bot, webhook_url="https://bot.example.com/chaapar", secret_token=SECRET)
web.run_app(app, port=8080)
```

```python
# sync + WSGI (gunicorn، uWSGI یا wsgiref)
from chaapar.webhook import make_wsgi_app
app = make_wsgi_app(dp, bot, secret_token=SECRET, path="/chaapar")
```

با هر فریم‌ورک دیگری (FastAPI، Django، Flask): `await dp.feed_webhook_update(bot, body, headers, secret_token=SECRET)`.

### ترتیب پردازش آپدیت‌ها

آپدیت‌ها هم‌زمان پردازش می‌شوند (`start_polling` با `handle_as_tasks=True` که پیش‌فرض است، وب‌هوک aiohttp در پس‌زمینه، و `run_polling(..., workers=N)` و WSGI با چند worker)، ولی آپدیت‌های **یک گفتگو** همیشه به همان ترتیبی که رسیده‌اند و یکی‌یکی اجرا می‌شوند. پس اگر کاربر دو پیام پشت سر هم بفرستد، پیام دوم وضعیت FSM را بعد از تمام شدن هندلر پیام اول می‌بیند؛ و گفتگوهای مختلف منتظر هم نمی‌مانند.

## ساخت پروژهٔ جدید

```bash
chaapy new mybot          # یا --async
cd mybot && python bot.py
```

## تست کردن ربات

ماژول `chaapar.testing` ربات را **بدون توکن و اینترنت** تست می‌کند: `MockBot` (sync) و `AsyncMockBot` (async) هر فراخوانی API را ثبت می‌کنند و پاسخی به همان شکل مستندات چاپار برمی‌گردانند؛ `BotTester` و `AsyncBotTester` آپدیت ساختگی را از Dispatcher (با میدل‌ویر، فیلتر، FSM و هندلر خطا) رد می‌کنند و نشان می‌دهند ربات چه فرستاد. وابستگی تازه‌ای ندارد و pytest هم لازم نیست.

```python
from chaapar import Dispatcher, F
from chaapar.filters import CommandStart
from chaapar.fsm import State, StatesGroup
from chaapar.testing import BotTester

class Signup(StatesGroup):
    name = State()

dp = Dispatcher()

@dp.message(CommandStart())
def start(message, state):
    state.set_state(Signup.name)
    message.answer("اسمت چیه؟")

@dp.message(Signup.name, F.text)
def got_name(message, state):
    state.clear()
    message.answer(f"خوشبختم {message.text}!")

tester = BotTester(dp)                          # بدون توکن و شبکه
assert tester.send_text("/start").text == "اسمت چیه؟"
assert tester.get_state() == "Signup:name"      # وضعیت FSM کاربر تست
assert tester.send_text("پارسا").text == "خوشبختم پارسا!"
assert tester.get_state() is None
assert len(tester.calls_of("sendMessage")) == 2
print(tester.last_message.text)                 # خوشبختم پارسا!
```

نسخهٔ async، دکمه‌ها و خطای ساختگی (با pytest و pytest-asyncio):

```python
# conftest.py (اختیاری): فیکسچرهای mock_bot، async_mock_bot، update_factory، bot_tester، async_bot_tester
pytest_plugins = ["chaapar.testing.pytest_plugin"]

# test_shop.py
from chaapar.testing import AsyncBotTester

async def test_buy_button():
    tester = AsyncBotTester(dp)                 # dp: Dispatcher ربات شما با هندلرهای async
    await tester.send_text("/shop")
    result = await tester.press_button("🛒 خرید")   # کلیک روی دکمهٔ شیشه‌ای آخرین پیام ربات
    assert result.callback_answer.params["text"] == "به سبد اضافه شد ✅"

async def test_user_blocked_bot():
    tester = AsyncBotTester(dp)
    tester.bot.queue_error("sendMessage", 403, "Bot cannot send message: user has not started the bot")
    result = await tester.send_text("/shop")    # Forbidden به هندلر خطای شما می‌رسد
    assert result.handled
```

| نام | کار |
|---|---|
| `MockBot(bot_id=..., username=..., name=..., validate=True, minimal_results=True, supports_inline_queries=False)` / `AsyncMockBot(...)` | ربات بدون شبکه؛ همهٔ پارامترهای `Bot` را هم می‌پذیرد |
| `bot.calls` / `bot.calls_of("sendMessage")` / `bot.last_call()` | فهرست `CallRecord`ها: `method`، `params` (کیبورد به‌صورت dict)، `files`، `result`، `error`، `text`، `message` |
| `bot.last_message` / `bot.sent_messages` | پیام‌هایی که ربات فرستاد، فوروارد یا ویرایش کرد |
| `bot.queue_response(method, *items)` | پاسخ تماس‌های بعدی (به ترتیب): نتیجهٔ خام، نمونهٔ خطا یا تابع `(params) -> result` |
| `bot.queue_error(method, 429, "…", {"retry_after": 14})` | تماس بعدی مثل سرور خطا می‌دهد (`TooManyRequests`، `Forbidden`، …) |
| `bot.set_response(method, item)` | پاسخ ثابت برای همهٔ تماس‌ها (`None` حذفش می‌کند) |
| `UpdateFactory(user_id=5, chat_type="private")` | ساخت آپدیت خام: `text`، `command`، `photo`، `document`، `video`، `voice`، `audio`، `album`، `location`، `edited`، `callback` (با `via_inline=True`)، `channel_post`، `inline_query`، `message` (عکس و فایل با شیء فایل و `file_id`) |
| `BotTester(dp)` / `AsyncBotTester(dp)` | `send_text`، `send_command`، `send_photo`، `send_document`، `send_location`، `send_edited`، `send_callback`، `press_button`، `send_inline_query`، `send_channel_post`، `feed`، `startup` |
| `bot.add_chat(chat_id, "group", bot_rights={...}, e2ee=False)` | `getChat` با `bot_rights`، `privacy_mode` و `e2ee` |
| `bot.add_file(content, kind="photo")` / `tester.send_photo(content=b"...")` | محتوای فایلی که `bot.download(...)` در تست برمی‌گرداند |
| `FeedResult` | خروجی هر `send_*`: `handled`، `result`، `calls`، `text`، `texts`، `message`، `messages`، `callback_answer`، `inline_answer`، `inline_results` |
| `tester.get_state()` / `get_data()` / `set_state(state, data)` / `fsm_context()` | خواندن و تنظیم FSM کاربر (`user_id=` و `chat_id=` اختیاری) |

- `user_id`، `chat_id` و `chat_type="group"` را هم به سازندهٔ تستر و هم به هر `send_*` می‌شود داد؛ آرگومان‌های اضافهٔ سازنده مثل workflow data به هندلرها تزریق می‌شوند.
- خطایی که هندلر خطا آن را نگیرد به خود تست می‌رسد. خطای 429 صف‌شده به‌طور پیش‌فرض بالا می‌آید؛ با `retry_on_rate_limit=True` تلاش دوباره بدون صبر شبیه‌سازی می‌شود.
- `MockBot` محدودیت‌های مستند (متن خالی یا بیش از ۴۰۰۰ نویسه، متن answerCallbackQuery بیش از ۲۰۰، action و ttl نامعتبر، فهرست دستور نامعتبر، پاسخ اینلاین خارج از سقف‌ها) را مثل سرور با `BadRequest` رد می‌کند؛ `validate=False` خاموشش می‌کند.
- مثل سرور، `editMessage` بدون `reply_markup` دکمه‌های پیام را نگه می‌دارد؛ `last_message.reply_markup` و `press_button` همین را می‌بینند.
- سرور در پاسخ ارسال و ویرایش فقط `message_id` و `chat_id` (و برای ویرایش `edited_at`) را برمی‌گرداند و MockBot هم به‌طور پیش‌فرض دقیقاً همین را برمی‌گرداند؛ پس `sent.text` در تست هم مثل سرور واقعی `None` است. متن ارسال‌شده را از `tester.last_message.text` یا `result.text` بخوانید. با `minimal_results=False` فیلدهای `date` و `text` هم به نتیجه اضافه می‌شوند. برای عکس و فایل، مثل سرور، `photo_file` / `document_file` و `caption` هم برمی‌گردد.
- فایل‌ها در تست: `getFile`، `bot.download(...)` و ارسال با `file_id` یا لینک بدون شبکه کار می‌کنند و در `calls` ثبت می‌شوند (`downloadFile` هم). فایلی که ربات فرستاده یا در آپدیت تستی آمده خودکار شناخته می‌شود؛ `file_id` ناشناخته هم پذیرفته می‌شود و دانلودش `b""` است. با `queue_error("downloadFile", 403, "…")` خطای دسترسی را شبیه‌سازی کنید.

```python
from chaapar import Dispatcher, F
from chaapar.testing import BotTester

dp = Dispatcher()

@dp.message(F.photo_file)
def got_photo(message, bot):
    size = len(bot.download(message.photo_file))
    message.answer(f"{size} بایت گرفتم")
    bot.send_photo(message.chat.id, message.photo_file)        # بدون آپلود دوباره

tester = BotTester(dp)
result = tester.send_photo(content=b"\xff\xd8\xff" + b"0" * 7)   # bot.download همین بایت‌ها را برمی‌گرداند
assert result.texts == ["10 بایت گرفتم"]
assert result.calls_of("sendPhoto")[0].params["photo"] == result.update.message.photo_file.file_id
```

## فهرست خودکار دستورها (setMyCommands)

توضیح دستور را همان‌جا که هندلر را می‌نویسید بدهید؛ `setup_auto_commands` در هر startup فهرست را با `setMyCommands` می‌فرستد (اختیاری است و تا صدایش نزنید کاری نمی‌کند):

```python
from chaapar import Dispatcher
from chaapar.filters import Command, CommandStart
from chaapar.utils import collect_commands, setup_auto_commands
from chaapar.testing import BotTester

dp = Dispatcher()

@dp.message(CommandStart(description="شروع ربات"))
def start(message): message.answer("سلام!")

@dp.message(Command("help", "h", description="راهنما"))     # h فقط نام مستعار است
def help_(message): message.answer("…")

@dp.message(Command("stats"), flags={"description": "آمار"})  # توضیح با flag
def stats(message): ...

@dp.message(Command("debug"))                                # بدون توضیح: منتشر نمی‌شود
def debug(message): ...

setup_auto_commands(dp)                                      # با polling، وب‌هوک aiohttp و BotTester
print([c.command for c in collect_commands(dp)])             # ['start', 'help', 'stats']

tester = BotTester(dp)
tester.startup()
assert [c["command"] for c in tester.bot.commands] == ["start", "help", "stats"]
```

- فقط نام اول هر `Command` منتشر می‌شود؛ دستورهای regex یا با پیشوند غیر `/` نادیده گرفته می‌شوند و دستور تکراری یک بار می‌آید.
- چون `setMyCommands` کل فهرست را جایگزین می‌کند، اول `getMyCommands` خوانده می‌شود و فقط اگر فهرست فرق کرده باشد نوشته می‌شود.
- قوانین سرور (نام ۱ تا ۳۲ نویسهٔ `a-z0-9_` که با حرف شروع شود، توضیح ۳ تا ۶۴ نویسه، حداکثر ۲۰ دستور) پیش از ارسال بررسی می‌شود و خطای `ValueError` روشن می‌دهد.
- `extra=[("about", "درباره ما")]` دستور اضافه می‌کند و `delete_if_empty=True` وقتی دستوری نیست فهرست قبلی را پاک می‌کند. خطای API فقط لاگ می‌شود و ربات را متوقف نمی‌کند.

## گزارش خطا به ادمین

`ErrorReporter` (اختیاری) خلاصهٔ خطا و انتهای traceback را برای ادمین‌ها می‌فرستد. هندلرهای خطای خودتان اول اجرا می‌شوند و به‌طور پیش‌فرض فقط خطاهایی گزارش می‌شوند که هیچ هندلری آن‌ها را نگرفته:

```python
from chaapar import Dispatcher
from chaapar.exceptions import Forbidden
from chaapar.utils import ErrorReporter
from chaapar.testing import BotTester

dp = Dispatcher()
ErrorReporter(admin_ids=[111, 222], ignore=[Forbidden], dedup_period=60).setup(dp)

@dp.message()
def buggy(message):
    return 1 / 0

tester = BotTester(dp)
try:
    tester.send_text("سلام")
except ZeroDivisionError:
    pass                                         # خطا همچنان بالا می‌آید و لاگ می‌شود
report = tester.last_call("sendMessage")
assert report.chat_id == 222 and "ZeroDivisionError" in report.text
print(report.text.splitlines()[:3])              # ['⚠️ خطا در ربات', 'ZeroDivisionError: division by zero', 'رویداد: message · کاربر: 5 @user · چت: 5']
```

- خطای محدودیت نرخ (`TooManyRequests`) هیچ‌وقت گزارش نمی‌شود تا فشار روی ربات بیشتر نشود.
- خطای تکراری (همان نوع در همان خط) در هر `dedup_period` ثانیه یک بار فرستاده می‌شود و گزارش بعدی تعداد تکرارها را می‌گوید؛ `max_per_minute` سقف کل گزارش‌هاست.
- متن گزارش هیچ‌وقت از ۴۰۰۰ نویسه (یا `max_length`) بیشتر نمی‌شود و انتهای traceback، که مهم‌تر است، نگه داشته می‌شود.
- `report_handled=True` خطاهای گرفته‌شده را هم گزارش می‌کند؛ `bot=` ربات جداگانه‌ای برای ارسال گزارش است؛ `reporter.report(bot, exc)` بیرون از هندلرها (مثلاً در کار پس‌زمینه) هم کار می‌کند. شکست در ارسال گزارش فقط لاگ می‌شود.

## ارسال همگانی (Broadcast)

`broadcast` یک پیام را با کنترل سرعت و هم‌زمانی به چت‌های زیادی می‌فرستد، به 429 احترام می‌گذارد و نتیجهٔ هر چت را جدا نگه می‌دارد. با `Bot` در چند thread اجرا می‌شود و نتیجه را برمی‌گرداند؛ با `AsyncBot` همان فراخوانی را `await` کنید:

```python
from chaapar.exceptions import Forbidden
from chaapar.testing import MockBot
from chaapar.utils import Broadcast, broadcast

bot = MockBot()                                   # در برنامهٔ واقعی: Bot(TOKEN)
bot.queue_error("sendMessage", 403, "user has not started the bot")

result = broadcast(bot, [11, 12, 13], "اطلاعیهٔ جدید 📢", rate=10, concurrency=4)
print(result)                                     # <BroadcastResult total=3 ok=2 forbidden=1 failed=0 not_sent=0>
blocked = result.forbidden                        # کاربرانی که ربات را بسته‌اند، برای غیرفعال‌کردن
assert len(result.ok) == 2 and len(blocked) == 1

# هر چیز دیگری با send=، و پیشرفت/لغو:
job = Broadcast(bot, range(20), send=lambda b, chat_id: b.send_message(chat_id, "🎁 کد: SALE"),
                rate=None, on_progress=lambda p: print(f"{p.done}/{p.total}"), progress_interval=2)
result = job.run()                                # job.cancel() از هر thread یا تسک دیگری متوقفش می‌کند
assert result.completed
```

- `rate`: حداکثر ارسال در ثانیه برای کل کار (`None` = بدون سقف)، `concurrency`: تعداد ارسال هم‌زمان، `by="user_id"` برای هدف‌گیری با `user_id`.
- با 429 همهٔ کارگرها به اندازهٔ `retry_after` صبر می‌کنند و همان چت دوباره امتحان می‌شود (`max_retries`). سقف روزانه یا انتظار بیشتر از `max_wait` ارسال را متوقف می‌کند: بقیه `not_sent` می‌مانند و `result.stop_error` پر می‌شود.
- نتیجهٔ هر چت در `result.results[chat_id]` است (`status`، `result`، `error`، `attempts`) و فهرست‌ها: `ok`، `forbidden` (403)، `failed`، `not_sent`. آیدی تکراری یک بار فرستاده می‌شود.
- 403 (کاربر ربات را بسته یا استارت نکرده) نهایی است و دوباره امتحان نمی‌شود؛ در `result.forbidden` می‌آید.
- قابل ادامه: `on_result(chat_result)` بلافاصله بعد از هر چت صدا زده می‌شود تا پیشرفت را ذخیره کنید، و اجرای بعدی با `skip=ids_done` همان‌ها را رد می‌کند (وضعیت `skipped`):

```python
from chaapar.testing import MockBot
from chaapar.utils import broadcast

bot = MockBot()
done = {11, 12}                                   # مثلاً از فایل یا دیتابیس، از اجرای قطع‌شدهٔ قبلی
result = broadcast(bot, [11, 12, 13, 14], "اطلاعیه", rate=None, skip=done,
                   on_result=lambda r: done.add(r.chat_id))
assert result.skipped == [11, 12] and result.ok == [13, 14] and done == {11, 12, 13, 14}
```

- `on_progress(progress)` حداکثر هر `progress_interval` ثانیه یک بار و یک بار در پایان صدا زده می‌شود (با `AsyncBot` می‌تواند async باشد)؛ خطایش فقط لاگ می‌شود.

## صفحه‌بندی و منوی چندسطحی

### صفحه‌بندی (Pagination)

`Pagination` فهرست را صفحه‌به‌صفحه با دکمه‌های قبلی/بعدی می‌سازد. چیزی ذخیره نمی‌شود: با هر کلیک صفحه از روی کد دوباره ساخته می‌شود و شمارهٔ صفحهٔ کهنه (مثلاً وقتی فهرست کوتاه‌تر شده) خودکار به بازهٔ درست محدود می‌شود:

```python
from chaapar import Dispatcher
from chaapar.filters import CallbackData, Command
from chaapar.utils import Pagination
from chaapar.testing import BotTester

class Product(CallbackData, prefix="prod"):
    id: int

PRODUCTS = [f"کالای {i}" for i in range(1, 13)]
pages = Pagination("prod", per_page=5, columns=1)    # ۵ مورد در هر صفحه

def products_kb(page):
    return pages.keyboard(PRODUCTS, page, button=lambda t: (t, Product(id=PRODUCTS.index(t)))).as_markup()

dp = Dispatcher()

@dp.message(Command("shop"))
def shop(message):
    message.answer("محصولات:", reply_markup=products_kb(0))

@dp.callback_query(pages.filter())                     # page تزریق می‌شود (از صفر)
def turn(query, page):
    query.message.edit_text(f"محصولات (صفحهٔ {pages.clamp(page, len(PRODUCTS)) + 1}):",
                            reply_markup=products_kb(page))
    query.answer()

tester = BotTester(dp)
tester.send_text("/shop")
assert tester.press_button("»").text == "محصولات (صفحهٔ 2):"
```

- `button(item)` یک `InlineKeyboardButton` یا `(متن، CallbackData/رشته/لینک)` برمی‌گرداند. `keyboard()` یک `InlineKeyboardBuilder` برمی‌گرداند تا ردیف‌های دیگری با `row()` اضافه کنید (یا `builder=` بدهید).
- `total=`: وقتی موارد از قبل برش خورده‌اند (مثلاً `LIMIT/OFFSET` دیتابیس) و فقط تعداد کل را می‌دانید.
- `prev_text`، `next_text`، `first_text`، `last_text`، `counter="{page}/{pages}"` (یا `None`) و `wrap=True` قابل تنظیم‌اند. محدودیت ۸ ردیف و callback_data تا ۶۴ بایت همان هنگام ساخت بررسی می‌شود.

### منوی چندسطحی با دکمهٔ بازگشت

`Menu` درخت منو را در کد تعریف می‌کند و خودش یک `Router` است که رفتن به زیرمنو و «بازگشت» را انجام می‌دهد. مسیر فعلی در callback_data است (`mn:<منو>:<اثرانگشت>:<مسیر>`)، پس «بازگشت» به همان جایی برمی‌گردد که کاربر از آن آمده، حتی بعد از ری‌استارت و بدون FSM:

```python
from chaapar import Dispatcher
from chaapar.filters import Command
from chaapar.utils import Menu
from chaapar.testing import BotTester

menu = Menu("main", "منوی اصلی", home_text="🏠 خانه")
settings = menu.submenu("set", "⚙️ تنظیمات", title="تنظیمات")
lang = settings.submenu("lang", "🌐 زبان", title="انتخاب زبان", columns=2)
lang.button("fa", "فارسی")
lang.button("en", "English")
menu.button("about", "ℹ️ درباره ما")
menu.url("🌍 سایت", "https://example.com")

dp = Dispatcher()
dp.include_router(menu)

@dp.message(Command("menu"))
def open_menu(message):
    menu.answer(message)

@menu.on_action("fa", "en")                    # دکمه‌های نهایی؛ پاسخ callback خودکار است
def pick_language(query, menu_action):
    query.message.answer(f"زبان انتخاب شد: {menu_action.id}")

tester = BotTester(dp)
tester.send_text("/menu")
tester.press_button("⚙️ تنظیمات")
tester.press_button("🌐 زبان")
assert tester.press_button("English").text == "زبان انتخاب شد: en"
assert tester.press_button("« بازگشت").text == "تنظیمات"
```

- کلیک روی زیرمنو و بازگشت خودکار پاسخ داده می‌شود؛ هندلرهای `@menu.on_action(...)` هم اگر خودشان `query.answer()` نکنند خودکار پاسخ داده می‌شوند. `menu.action("about")` فیلتری است که هر جای دیگری هم کار می‌کند (آنجا پاسخ دادن با خودتان است).
- اثرانگشت کوتاه ساختار منو در callback_data است: اگر منو عوض شده باشد (مثلاً بعد از دیپلوی) کلیک روی دکمهٔ قدیمی با `stale_text` پاسخ می‌گیرد و منوی اصلی تازه به‌جای پیام نشان داده می‌شود. مسیرهای جعلی یا حذف‌شده هم همین‌طور.
- `node.link(submenu)` یک زیرمنو را از چند جا در دسترس می‌گذارد. `menu.keyboard(path)` و `menu.text(path)` برای ساخت دستی (مثلاً افزودن ردیف) هستند. عنوان و متن دکمه‌ها می‌توانند تابع یا متن ترجمه‌شدنی باشند و هنگام کلیک ساخته می‌شوند.
- شناسه‌ها را کوتاه نگه دارید (`A-Z a-z 0-9 _ -`): کل مسیر باید در ۶۴ بایت callback_data جا شود؛ در غیر این صورت `ValueError` روشن می‌گیرید.

## چندزبانه (i18n)

بدون وابستگی اضافه: ترجمه‌ها از فایل‌های JSON (یا dict، یا فایل‌های `.mo` استاندارد gettext) خوانده می‌شوند، `_()` با زبان کاربرِ همان آپدیت ترجمه می‌کند و متن‌های تنبل (`__()`) هنگام استفاده ترجمه می‌شوند. چاپار زبان کاربر را نمی‌فرستد، پس زبان پیش‌فرض `fa` است و انتخاب خود کاربر ذخیره و استفاده می‌شود:

```python
from chaapar import Dispatcher, ReplyKeyboardBuilder
from chaapar.filters import Command
from chaapar.i18n import I18n, gettext as _, lazy_gettext as __
from chaapar.testing import BotTester

i18n = I18n({                                   # یا I18n("locales") برای locales/fa.json، locales/en.json
    "fa": {"hello": "سلام {name}!", "menu": {"settings": "⚙️ تنظیمات"}},
    "en": {"hello": "Hello {name}!", "menu": {"settings": "⚙️ Settings"},
           "files": {"one": "{n} file", "other": "{n} files"}},
}, default_locale="fa")

dp = Dispatcher()
i18n.setup(dp)                                  # میدل‌ویر: زبان را پیدا و i18n، locale و _ را تزریق می‌کند
SETTINGS = __("menu.settings")                  # تنبل: هنگام ارسال ترجمه می‌شود

@dp.message(Command("start"))
def start(message):
    kb = ReplyKeyboardBuilder()
    kb.button(text=SETTINGS)
    message.answer(_("hello", name=message.from_user.name), reply_markup=kb.as_markup())

@dp.message(Command("lang"))
def change_language(message, state, command):
    i18n.set_locale(state, command.args)        # با AsyncBot: await i18n.set_locale(...)
    message.answer(_("hello", name="👋"))        # همین حالا به زبان تازه

@dp.message(i18n.filter("menu.settings"))       # متن دکمه به هر زبانی، با مقایسهٔ نرمال‌شده
def settings(message, _):
    message.answer(_.plural("files", "files", 3))

tester = BotTester(dp)
assert tester.send_text("/start").text == "سلام User!"
assert tester.send_text("/lang en").text == "Hello 👋!"
assert tester.send_text("⚙️ تنظيمات").text == "3 files"   # دکمهٔ کیبورد فارسی قدیمی، حتی با «ي» عربی
```

- زبان کاربر در storage همان Dispatcher و در رکوردی جدا برای هر کاربر ذخیره می‌شود، پس با همهٔ storageها (حافظه، JSON، Redis) کار می‌کند و `state.clear()` آن را پاک نمی‌کند. `i18n.get_locale(state)` آن را می‌خواند. برای روش دیگر: `i18n.setup(dp, resolver=lambda event, data: ...)` (sync یا async؛ `None` یعنی همان رفتار پیش‌فرض).
- متن پیدانشده اول از زبان پیش‌فرض و بعد خود کلید برمی‌گردد؛ پس می‌توانید متن فارسی را مستقیم کلید کنید. `{placeholder}` ناشناخته خطا نمی‌دهد.
- جمع: در JSON با `{"one": ..., "other": ...}` (و `zero`، `two`، `few`، `many`)، قواعد فارسی، انگلیسی، عربی، روسی، فرانسوی و... داخلی است و `plural_rules=` اضافه یا جایگزین می‌کند. `ngettext(singular, plural, n)` و `_.plural(...)` همیشه `{n}` را دارند.
- `i18n.filter(*keys)` متن را با `normalize_text` مقایسه می‌کند: «ي/ك» عربی، نیم‌فاصله، کشیده، ارقام فارسی و عربی، فاصلهٔ اضافه و بزرگی و کوچکی حروف فرقی ایجاد نمی‌کنند؛ کلید پیداشده با `i18n_key` تزریق می‌شود. `F.text == __("...")` هم کار می‌کند.
- `_` تزریق‌شده در هندلرهای خطا هم با زبان همان آپدیت کار می‌کند؛ `gettext` / `_` سراسری بیرون از هندلر خود کلید را برمی‌گرداند.

## نکته‌های مخصوص چاپار

- `offset` در `getUpdates` برابر `update_id` **آخرین** آپدیت پردازش‌شده است (نه `update_id + 1`). Dispatcher خودش این را مدیریت می‌کند.
- `run_polling(..., skip_updates=True)` صف را با `offset=-1` خالی می‌کند.
- وب‌هوک و getUpdates هم‌زمان فعال‌اند؛ فقط یکی را استفاده کنید تا آپدیت تکراری نگیرید.
- بدنهٔ وب‌هوک سبک‌تر است (`chat` فقط `id` دارد)؛ برای جزئیات از `get_chat` استفاده کنید.
- فایل را می‌شود آپلود کرد، با `file_id` دوباره فرستاد یا با لینک عمومی `http(s)://` فرستاد (سرور خودش دانلود می‌کند). فیلدهای رشته‌ای `photo` / `document` فقط مسیر روی سرورند و ارسال‌شدنی نیستند؛ از `photo_file` / `document_file` استفاده کنید.
- ربات عضو گروه و کانال رمزنگاری‌شدهٔ سرتاسری هم می‌شود؛ سرور پیام‌ها را رمزگشایی‌شده با `message.e2ee == True` تحویل می‌دهد.
- در گروه، ربات به‌طور پیش‌فرض (حالت حریم خصوصی) فقط دستورها، منشن خودش و پاسخ به پیام‌هایش را می‌گیرد؛ پست کانال فقط با دسترسی «خواندن همه پیام‌ها» می‌رسد. ربات‌ها مدیر نمی‌شوند.
- `edit_message` بدون `reply_markup` دکمه‌های قبلی را نگه می‌دارد.
- ربات فقط به کاربری که آن را استارت کرده پیام خصوصی می‌دهد (`Forbidden`).
- توکن را در متغیر محیطی نگه دارید. `Bot(TOKEN, use_bearer=True)` توکن را در هدر می‌فرستد تا در لاگ‌های مسیر دیده نشود.

## خطاها

همهٔ خطاها از `chaapar.exceptions.ChaaparError` ارث می‌برند:
`BadRequest` (400)، `Unauthorized` (401)، `Forbidden` (403، با `bot_banned` / `bot_disabled`)، `NotFound` (404)، `EncryptedChatError` (409)، `EncryptedMessageError` (422)، `TooManyRequests` (429، با `retry_after` و `limit`)، `ServerError` (500)، `ServiceUnavailable` (503) و `ChaaparNetworkError`. `InlineMessageError` محلی است: میانبرهای پیامِ یک کلیک `via_inline` (ویرایش، حذف، ارسال در آن گفتگو) پیش از هر درخواست آن را می‌دهند.

429 به‌طور پیش‌فرض خودکار با صبر به اندازهٔ `retry_after` دوباره امتحان می‌شود (`retry_on_rate_limit`, `max_retries`, `max_retry_after`).

## مثال‌ها

پوشهٔ [`examples/`](examples): ربات echo (sync و async)، فرم ثبت‌نام با FSM، فروشگاه با دکمه و CallbackData، وب‌هوک aiohttp و WSGI.

## توسعه

```bash
pip install -e ".[dev]"
pytest
```

## لایسنس

MIT — فایل [LICENSE](LICENSE) را ببینید.
