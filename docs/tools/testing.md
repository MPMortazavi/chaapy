# تست ربات

ماژول `chaapar.testing` ربات را **بدون توکن و اینترنت** تست می‌کند. وابستگی تازه‌ای ندارد و pytest هم لازم نیست (ولی با آن عالی کار می‌کند).

| ابزار | کار |
|---|---|
| `MockBot` / `AsyncMockBot` | رباتی که هر فراخوانی API را ثبت می‌کند و پاسخی به همان شکل مستندات چاپار برمی‌گرداند |
| `UpdateFactory` | ساختن آپدیت‌های خام: متن، دستور، عکس، فایل، آلبوم، موقعیت، ویرایش، کلیک، پست کانال، پرس‌وجوی اینلاین |
| `BotTester` / `AsyncBotTester` | رد کردن آپدیت از Dispatcher (با میدل‌ویر، فیلتر، FSM و هندلر خطا) و نشان دادن اینکه ربات چه کرد |
| `chaapar.testing.pytest_plugin` | فیکسچرهای آمادهٔ pytest |

## اولین تست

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

`BotTester` برای هندلرهای `def` (با `MockBot`) است و `AsyncBotTester` برای هندلرهای `async def` (با `AsyncMockBot`)؛ متدهای تستر async را `await` کنید.

## async، دکمه‌ها و خطای ساختگی

```python
# conftest.py (اختیاری): فیکسچرهای mock_bot، async_mock_bot، update_factory، bot_tester، async_bot_tester
pytest_plugins = ["chaapar.testing.pytest_plugin"]
```

```python
# test_shop.py — نیاز به pytest و pytest-asyncio
from chaapar.testing import AsyncBotTester
from mybot import dp                            # Dispatcher ربات شما با هندلرهای async

async def test_buy_button():
    tester = AsyncBotTester(dp)
    await tester.send_text("/shop")
    result = await tester.press_button("🛒 خرید")    # کلیک روی دکمهٔ شیشه‌ای آخرین پیام ربات
    assert result.callback_answer.params["text"] == "به سبد اضافه شد ✅"

async def test_user_blocked_bot():
    tester = AsyncBotTester(dp)
    tester.bot.queue_error("sendMessage", 403, "Bot cannot send message: user has not started the bot")
    result = await tester.send_text("/shop")     # Forbidden به هندلر خطای شما می‌رسد
    assert result.handled
```

## تستر

```python
tester = BotTester(dp, user_id=5, chat_id=None, chat_type="private", username="user", name="User",
                   db=fake_db)                  # آرگومان‌های اضافه = workflow data
```

| متد | آپدیت |
|---|---|
| `send_text(text)` | پیام متنی |
| `send_command(command, args=None)` | دستور (`send_command("start", "ref_1")`) |
| `send_photo(caption=None, content=None)` | عکس با `photo_file`؛ `content` همان چیزی است که `bot.download` برمی‌گرداند |
| `send_document(document_name="file.pdf", caption=None, content=None, media_type="document")` | فایل؛ `media_type="video"`/`"voice"`/`"audio"` |
| `send_location(lat, lng)` | موقعیت |
| `send_edited(text, message_id)` | پیام ویرایش‌شده |
| `send_callback(data, message_id=None, via_inline=False)` | کلیک با `callback_data` دلخواه (پیش‌فرض روی آخرین پیام ربات)؛ `via_inline=True` یعنی کلیک روی پیام اینلاین |
| `press_button(text)` | کلیک روی دکمهٔ شیشه‌ای با این متن در جدیدترین پیام ربات که آن را نشان می‌دهد |
| `send_inline_query(query="", offset="", chat_type="private")` | پرس‌وجوی اینلاین (`@bot عبارت`) |
| `send_channel_post(text=None, chat_id=...)` | پست کانال (`channel_post`) |
| `feed(update)` | هر آپدیت (`Update` یا dict خام) |
| `startup()` / `shutdown()` | اجرای هوک‌ها مثل polling |

همهٔ `send_*`ها `user_id=`، `chat_id=` و `chat_type="group"` هم می‌گیرند تا کاربران و گروه‌های مختلف را شبیه‌سازی کنید.

FSM کاربر: `get_state()`، `get_data()`، `set_state(state, data=None)` و `fsm_context()` (هر کدام با `user_id=` و `chat_id=` اختیاری).

### نتیجهٔ هر ارسال: `FeedResult`

| ویژگی | توضیح |
|---|---|
| `handled` | هندلری اجرا شد؟ |
| `result` | خروجی هندلر |
| `update` | آپدیت ساخته‌شده (مثلاً برای خواندن `file_id`) |
| `calls` / `calls_of("sendPhoto")` | فراخوانی‌های API همین آپدیت |
| `text` / `texts` | متن آخرین پیام / همهٔ پیام‌های فرستاده‌شده |
| `message` / `messages` | پیام‌های فرستاده، فوروارد یا ویرایش‌شده |
| `callback_answer` | فراخوانی `answerCallbackQuery` (با `params["text"]`) |
| `inline_answer` / `inline_results` | فراخوانی `answerInlineQuery` / نتیجه‌های آن به‌صورت dict |

## MockBot

```python
from chaapar.testing import MockBot

bot = MockBot()                                    # بدون توکن؛ همهٔ پارامترهای Bot را هم می‌گیرد
sent = bot.send_message(42, "سلام")
assert bot.last_call().method == "sendMessage"
assert bot.last_call().params["text"] == "سلام"
assert sent.message_id and sent.text is None       # مثل سرور واقعی
```

| | توضیح |
|---|---|
| `MockBot(bot_id=..., username=..., name=..., validate=True, minimal_results=True, supports_inline_queries=False)` | سازنده |
| `bot.calls` / `calls_of(...)` / `last_call(method=None)` | فهرست `CallRecord`ها: `method`، `params` (کیبورد به‌صورت dict)، `files`، `result`، `error`، `text`، `chat_id`، `message`، `reply_markup` (کیبورد فرستاده‌شده)، `shown_markup` (کیبوردی که پیام بعد از این تماس نشان می‌دهد)، `inline_buttons()` |
| `bot.sent_messages` / `bot.last_message` | پیام‌هایی که ربات فرستاد، فوروارد یا ویرایش کرد |
| `bot.queue_response(method, *items)` | پاسخ تماس‌های بعدی به ترتیب: نتیجهٔ خام، نمونهٔ خطا یا تابع `(params) -> result` |
| `bot.queue_error(method, 429, "…", {"retry_after": 14})` | تماس بعدی مثل سرور خطا می‌دهد (`TooManyRequests`، `Forbidden`، …) |
| `bot.set_response(method, item)` | پاسخ ثابت برای همهٔ تماس‌ها (`None` حذفش می‌کند) |
| `bot.add_file(content, kind="photo")` | فایلی که `getFile` و `download` می‌شناسند |
| `bot.add_chat(chat_id, "group", bot_rights={...}, e2ee=False)` | گفتگویی که `getChat` با `bot_rights`، `privacy_mode` و `e2ee` جوابش را می‌دهد |
| `bot.add_user(user_id, username, name)` / `bot.add_banned(chat_id, user_id, banned_by=..., banned_at=...)` | کاربری که `getChatBannedMembers` نامش را نشان می‌دهد / مسدودی از پیش (`banned_by=None` مثل دادهٔ قدیمی) |
| `bot.is_banned(chat_id, user_id)` | وضعیت مسدودی که `banChatMember` و `unbanChatMember` نگه می‌دارند |
| `bot.commands` | فهرست دستورهایی که با `setMyCommands` ثبت شد |
| `bot.reset_calls()` | پاک کردن فهرست تماس‌ها |

### مثل سرور واقعی

- **اعتبارسنجی:** محدودیت‌های مستند (متن خالی یا بیش از ۴۰۰۰ نویسه، متن answerCallbackQuery بیش از ۲۰۰، action و ttl نامعتبر، فهرست دستور نامعتبر، پاسخ اینلاین خارج از سقف‌ها، `limit` فهرست مسدودها بیرون از ۱ تا ۲۰۰) مثل سرور با `BadRequest` رد می‌شوند. `validate=False` خاموشش می‌کند.
- **دکمه‌ها بعد از ویرایش:** مثل سرور، `editMessage` بدون `reply_markup` دکمه‌های پیام را نگه می‌دارد و `reply_markup` تازه جایشان را می‌گیرد؛ `last_message.reply_markup` و `press_button` همین را می‌بینند.
- **پاسخ حداقلی:** سرور در پاسخ ارسال و ویرایش فقط `message_id` و `chat_id` (و برای ویرایش `edited_at`) را برمی‌گرداند و MockBot هم به‌طور پیش‌فرض همین را برمی‌گرداند؛ پس `sent.text` در تست هم `None` است. متن ارسال‌شده را از `tester.last_message.text` یا `result.text` بخوانید. با `minimal_results=False` فیلدهای `date` و `text` هم اضافه می‌شوند. برای عکس و فایل، مثل سرور، `photo_file` / `document_file` و `caption` هم برمی‌گردد.
- **429:** خطای 429 صف‌شده به‌طور پیش‌فرض بالا می‌آید؛ با `MockBot(retry_on_rate_limit=True)` تلاش دوباره **بدون صبر واقعی** شبیه‌سازی می‌شود.

## فایل‌ها در تست {#files}

`getFile`، `bot.download(...)` و ارسال با `file_id` یا لینک بدون شبکه کار می‌کنند و در `calls` ثبت می‌شوند (`downloadFile` هم). فایلی که ربات فرستاده یا در آپدیت تستی آمده خودکار شناخته می‌شود؛ `file_id` ناشناخته هم پذیرفته می‌شود و دانلودش `b""` است.

```python
from chaapar import Dispatcher, F
from chaapar.testing import BotTester

dp = Dispatcher()

@dp.message(F.document_file)
def got_file(message, bot):
    data = bot.download(message.document_file)
    message.answer(f"{message.document_file.file_name}: {len(data)} بایت")

tester = BotTester(dp)
result = tester.send_document("report.pdf", content=b"%PDF-1.4 hello")
assert result.text == "report.pdf: 14 بایت"
assert result.calls_of("downloadFile")

tester.bot.queue_error("downloadFile", 403, "Bot has no access to this file")   # شبیه‌سازی خطای دسترسی
```

یک فایل که دوباره با `file_id` فرستاده شود، مثل سرور، `file_id` تازه با همان `file_unique_id` می‌گیرد.

## حالت اینلاین در تست {#inline}

```python
from chaapar.testing import BotTester

tester = BotTester(dp)
result = tester.send_inline_query("کتاب", chat_type="group", offset="")
assert result.inline_answer.params["cache_time"] == 60
assert result.inline_results[0]["title"] == "«کتاب» با سلام"

# کلیک روی دکمهٔ پیامی که کاربر «از طریق» ربات فرستاده: chat.id برابر 0
tester.send_callback("like", via_inline=True)
```

`MockBot` سقف‌های `answerInlineQuery` را هم بررسی می‌کند: حداکثر ۵۰ نتیجه، `id` یکتا و ۱ تا ۶۴ بایت، عنوان ۱۲۸، توضیح ۲۵۶، متن ۴۰۹۶ نویسه، `cache_time` تا ۳۶۰۰ و `next_offset` تا ۶۴ بایت. `MockBot(supports_inline_queries=True)` فیلد `supports_inline_queries` را در `get_me()` روشن می‌کند.

## گروه و کانال در تست {#groups-channels}

```python
tester = BotTester(dp)
tester.send_channel_post("/sale امروز", chat_id=-100)           # آپدیت channel_post
tester.send_text("/help@test_bot", chat_type="group")             # پیام گروه

tester.bot.add_chat(-200, "group", bot_rights={"can_read_all_messages": True}, e2ee=True)
chat = tester.bot.get_chat(-200)        # bot_rights، privacy_mode=False، e2ee=True
```

تستر هر گروه و کانالی را که در آپدیت‌ها ببیند به `MockBot` معرفی می‌کند، پس `get_chat` برایش نوع درست و `bot_rights` (همه `False`، مگر با `add_chat` تعیین کنید) برمی‌گرداند.

## UpdateFactory

برای ساختن آپدیت خام (مثلاً برای `dp.feed_update` یا `tester.feed`):

```python
from chaapar.testing import UpdateFactory

f = UpdateFactory(user_id=5, chat_type="private")
f.text("سلام")
f.command("start", "ref_1")
f.photo("کپشن")
f.document("a.pdf")
f.video()
f.voice(duration=3)
f.audio()
f.album()                                  # دو عکس پیش‌فرض
f.location(35.6892, 51.389)
f.edited("متن تازه", message_id=10)
f.callback("prod:1:buy", message_id=10)
f.callback("like", via_inline=True)        # کلیک روی پیام اینلاین (chat.id = 0)
f.text("سلام گروه", chat_type="group")     # چت گروه (شناسهٔ پیش‌فرض 1000)
f.channel_post("پست تازه", chat_id=-100)   # پست کانال
f.inline_query("کتاب", chat_type="group")  # پرس‌وجوی اینلاین
f.text("سلام", e2ee=True)                  # پیام رمزگشایی‌شدهٔ گفتگوی E2EE

from chaapar.testing import as_channel_post
as_channel_post(f.photo("کپشن", chat_type="channel"))   # هر پیامی را پست کانال کن
```

## نمونه: تست با pytest

```python title="tests/test_bot.py"
import pytest
from chaapar.testing import BotTester
from bot import dp

@pytest.fixture
def tester():
    return BotTester(dp)

def test_start(tester):
    assert "سلام" in tester.send_text("/start").text

def test_group_link_is_deleted(tester):
    result = tester.send_text("example.com", chat_type="group")
    assert result.calls_of("deleteMessage")

def test_admin_can_ban(tester):
    result = tester.send_text("/ban 77", chat_type="group", user_id=111)
    assert result.calls_of("banChatMember")[0].params["user_id"] == 77
```

!!! tip "خطاهای نگرفته‌شده به تست می‌رسند"
    اگر هندلر خطایی بدهد که هیچ هندلر خطایی آن را نگیرد، همان استثنا از `send_*` بالا می‌آید؛ پس باگ‌ها در تست پنهان نمی‌مانند. برای تست مسیر خطا از `pytest.raises` استفاده کنید.

!!! note "یک Dispatcher، چند تستر"
    وضعیت FSM در storage همان Dispatcher است. اگر چند تست از یک `dp` ماژولی استفاده می‌کنند و وضعیت می‌گذارند، با `user_id` متفاوت یا `tester.set_state(None)` آن‌ها را از هم جدا کنید.
