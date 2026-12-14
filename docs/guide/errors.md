# خطاها و گزارش خطا

هر خطایی که Bot API برگرداند (`{"ok": false, ...}`) به یک استثنای پایتون با نوع مشخص تبدیل می‌شود. این صفحه می‌گوید چه استثناهایی هست، کجا بگیریدشان و چطور خطاهای پیش‌بینی‌نشده را به ادمین گزارش دهید.

## سلسله‌مراتب استثناها

```mermaid
flowchart TD
    E["ChaaparError"] --> N["ChaaparNetworkError"]
    E --> I["InlineMessageError (محلی)"]
    E --> A["ChaaparAPIError (method، error_code، description، parameters)"]
    A --> B400["BadRequest · 400"]
    A --> B401["Unauthorized · 401"]
    A --> B403["Forbidden · 403"]
    A --> B404["NotFound · 404"]
    A --> B409["EncryptedChatError · 409"]
    A --> B422["EncryptedMessageError · 422"]
    A --> B429["TooManyRequests · 429"]
    A --> B500["ServerError · 500"]
    A --> B503["ServiceUnavailable · 503"]
```

| استثنا | کد | معمولاً یعنی |
|---|---|---|
| `BadRequest` | 400 | پارامتر ناقص یا خارج از محدوده؛ `description` علت را می‌گوید |
| `Unauthorized` | 401 | توکن نامعتبر یا باطل‌شده |
| `Forbidden` | 403 | ربات عضو گفتگو نیست، کاربر ربات را استارت نکرده، دسترسی مدیریتی ندارد، یا خود ربات مسدود/غیرفعال است (`e.bot_banned` / `e.bot_disabled`) |
| `NotFound` | 404 | متد، کاربر، گفتگو یا پیام پیدا نشد |
| `EncryptedChatError` | 409 | رمزنگاری سرتاسری گفتگو هنوز آماده نیست، یا پیام قدیمی‌تر از فعال شدن رمزنگاری است و ویرایش نمی‌شود |
| `EncryptedMessageError` | 422 | این نوع پیام رمزنگاری‌شده ویرایش یا فوروارد نمی‌شود (آلبوم، چک‌لیست، یا پیام غیرمتنی برای ویرایش) |
| `TooManyRequests` | 429 | محدودیت نرخ؛ `e.retry_after` (ثانیه) و `e.limit` (`"per_minute"` یا `"daily"`) |
| `ServerError` | 500 | خطای داخلی سرور |
| `ServiceUnavailable` | 503 | Bot API خاموش است |
| `ChaaparNetworkError` | — | درخواست به سرور نرسید یا پاسخ نیامد (timeout، DNS، …) |
| `InlineMessageError` | — | میانبری مثل `edit_text` یا `delete` روی پیامِ کلیکی با `via_inline=True` صدا زده شد؛ گفتگوی چنین پیامی معلوم نیست ([حالت اینلاین](inline-mode.md#via-inline)). بدون درخواست به سرور |

همهٔ استثناهای API این‌ها را دارند: `e.method`، `e.error_code`، `e.description` و `e.parameters` (dict).

```python
from chaapar.exceptions import ChaaparAPIError, Forbidden, TooManyRequests

try:
    await bot.send_message(user_id, "اطلاعیه")
except Forbidden:
    deactivate(user_id)                 # کاربر ربات را بسته
except TooManyRequests as e:
    print("صبر کن", e.retry_after, "ثانیه", e.limit)
except ChaaparAPIError as e:
    print(e.error_code, e.method, e.description)
```

!!! note "429 معمولاً به شما نمی‌رسد"
    کلاینت به‌طور پیش‌فرض با 429 خودش صبر و تکرار می‌کند ([کلاینت Bot](bot.md#retries)). فقط وقتی `TooManyRequests` می‌گیرید که تکرارها تمام شود یا سرور بیشتر از `max_retry_after` صبر بخواهد (مثلاً سقف روزانه).

## هندلرهای خطا

خطایی که در هندلر یا میدل‌ویر رخ بدهد به هندلرهای `errors` می‌رسد. هندلر خطا یک `ErrorEvent` (با `update` و `exception`) می‌گیرد و `exception` هم مستقیم تزریق می‌شود:

=== "async"

    ```python
    from chaapar.exceptions import Forbidden, BadRequest
    from chaapar.filters import ExceptionTypeFilter, ExceptionMessageFilter

    @dp.errors(ExceptionTypeFilter(Forbidden))
    async def on_forbidden(event, exception):
        user = event.update.from_user
        print("دسترسی نداشتیم:", user and user.id, exception.description)

    @dp.errors(ExceptionMessageFilter(r"message is too long"))
    async def too_long(event, exception, bot):
        if event.update.chat:
            await bot.send_message(event.update.chat.id, "پاسخ طولانی بود؛ خلاصه‌اش می‌کنم…")

    @dp.errors()
    async def everything_else(event, exception):
        logging.exception("خطای پیش‌بینی‌نشده", exc_info=exception)
    ```

=== "sync"

    ```python
    from chaapar.exceptions import Forbidden, BadRequest
    from chaapar.filters import ExceptionTypeFilter, ExceptionMessageFilter

    @dp.errors(ExceptionTypeFilter(Forbidden))
    def on_forbidden(event, exception):
        user = event.update.from_user
        print("دسترسی نداشتیم:", user and user.id, exception.description)

    @dp.errors(ExceptionMessageFilter(r"message is too long"))
    def too_long(event, exception, bot):
        if event.update.chat:
            bot.send_message(event.update.chat.id, "پاسخ طولانی بود؛ خلاصه‌اش می‌کنم…")

    @dp.errors()
    def everything_else(event, exception):
        logging.exception("خطای پیش‌بینی‌نشده", exc_info=exception)
    ```

### پشت صحنه

```mermaid
flowchart TD
    H["هندلر / میدل‌ویر"] -- "استثنا" --> E["ErrorEvent(update، exception)"]
    E --> R["هندلرهای errors (همهٔ روترها، عمق‌اول، به ترتیب ثبت)"]
    R -- "یکی گرفت" --> OK(["خروجی آن هندلر؛ خطا تمام شد"])
    R -- "هیچ‌کدام" --> RAISE["استثنا دوباره بالا می‌رود"]
    RAISE --> LOG(["polling / وب‌هوک: لاگ و ادامه با آپدیت بعدی"])
```

- هندلرهای خطا همهٔ data رویداد را هم دارند: `bot`، `state`، `event_chat`، workflow data، و `_` در ربات‌های چندزبانه.
- هندلرهای `errors` در **همهٔ** روترها برای خطای هر جای ربات امتحان می‌شوند (از ریشه، عمق‌اول)؛ به روتری که خطا در آن رخ داده محدود نیستند. پس فیلتر بگذارید.
- اگر هیچ هندلری خطا را نگیرد، استثنا از `feed_update` بالا می‌آید. حلقهٔ polling و وب‌هوک آن را **لاگ می‌کنند و ادامه می‌دهند**؛ یک آپدیت خراب ربات را از کار نمی‌اندازد.
- `CancelHandler` خطا حساب نمی‌شود.

## گزارش خطا به ادمین {#reporter}

`ErrorReporter` خلاصهٔ خطا و انتهای traceback را برای ادمین‌ها می‌فرستد. هندلرهای خطای خودتان اول اجرا می‌شوند و به‌طور پیش‌فرض فقط خطاهایی گزارش می‌شوند که **هیچ هندلری آن‌ها را نگرفته**:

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
print(report.text.splitlines()[:3])
# ['⚠️ خطا در ربات', 'ZeroDivisionError: division by zero', 'رویداد: message · کاربر: 5 @user · چت: 5']
```

| پارامتر | پیش‌فرض | توضیح |
|---|---|---|
| `admin_ids` | — | یک آیدی یا فهرست آیدی (کاربر یا گروه ادمین) |
| `bot` | ربات همان آپدیت | ربات جداگانه برای ارسال گزارش |
| `report_handled` | `False` | خطاهای گرفته‌شده را هم گزارش کن |
| `ignore` | `()` | کلاس‌های استثنایی که هیچ‌وقت گزارش نمی‌شوند |
| `dedup_period` | `60` | ثانیه‌هایی که خطای تکراری (همان نوع در همان خط) فقط یک بار گزارش می‌شود |
| `max_per_minute` | `20` | سقف کل گزارش‌ها در دقیقه |
| `max_length` | `4000` | سقف طول متن گزارش |
| `include_update` | `True` | اطلاعات رویداد (نوع، کاربر، چت) در گزارش |

نکته‌ها:

- خطای محدودیت نرخ (`TooManyRequests`) **هیچ‌وقت** گزارش نمی‌شود؛ گزارش دادنش فقط فشار بیشتری روی رباتی می‌گذارد که از سقفش رد شده.
- گزارش بعدی همان خطا تعداد تکرارهای ناگفته را هم می‌گوید.
- متن گزارش هیچ‌وقت از سقف بیشتر نمی‌شود و **انتهای** traceback (که مهم‌تر است) نگه داشته می‌شود.
- شکست در ارسال گزارش فقط لاگ می‌شود و ربات را متوقف نمی‌کند.
- بیرون از هندلرها (مثلاً یک کار پس‌زمینه) هم کار می‌کند: `reporter.report(bot, exc)` (با `AsyncBot`، `await` کنید).
- برای متن دلخواه، از `ErrorReporter` ارث ببرید و `format(exception, update, repeats)` را override کنید.

## خطاهای رایج سرور و راه‌حل

| پیام خطا | علت | راه‌حل |
|---|---|---|
| `Bot cannot send message: user has not started the bot` | کاربر هیچ‌وقت به ربات پیام نداده | منتظر بمانید کاربر `/start` کند؛ در ارسال همگانی این کاربران را کنار بگذارید |
| `Bot is not a member of this chat` | ربات در گروه نیست | ربات را به گروه اضافه کنید |
| دسترسی مدیریتی (ban، mute، حذف پیام دیگران) | ربات مدیر نیست یا دسترسی لازم را ندارد | ربات را با دسترسی مناسب مدیر کنید |
| `Unauthorized: invalid bot token` | توکن اشتباه یا باطل‌شده | توکن تازه از بات‌فادر؛ polling با این خطا **متوقف** می‌شود |
| `Too Many Requests: ...` | سقف دقیقه‌ای یا روزانه | سرعت را کم کنید؛ برای ارسال انبوه [Broadcast](../tools/broadcast.md) |

!!! tip "polling با کدام خطا متوقف می‌شود؟"
    فقط `Unauthorized` (توکن نامعتبر). خطاهای شبکه و بقیهٔ خطاهای API در `getUpdates` با فاصلهٔ فزاینده (۱، ۲، ۴، … تا ۳۰ ثانیه) دوباره امتحان می‌شوند و 429 به اندازهٔ `retry_after` صبر می‌کند.
