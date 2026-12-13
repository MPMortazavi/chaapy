# میدل‌ویرها و ضداسپم

میدل‌ویر تابعی است که **دور** پردازش یک رویداد پیچیده می‌شود: می‌تواند پیش و پس از هندلر کاری بکند، چیزی به data اضافه کند (مثلاً اتصال دیتابیس) یا رویداد را کلاً متوقف کند. لاگ‌گیری، احراز هویت، اندازه‌گیری زمان و ضداسپم کارهای معمول میدل‌ویرند.

## نوشتن میدل‌ویر

=== "کلاس"

    ```python
    import time
    from chaapar import BaseMiddleware

    class TimingMiddleware(BaseMiddleware):
        async def __call__(self, handler, event, data):
            start = time.perf_counter()
            try:
                return await handler(event, data)          # (1)!
            finally:
                print(f"{type(event).__name__}: {time.perf_counter() - start:.3f}s")

    class DbMiddleware(BaseMiddleware):
        def __init__(self, pool):
            self.pool = pool

        async def __call__(self, handler, event, data):
            async with self.pool.acquire() as conn:
                data["db"] = conn                          # (2)!
                return await handler(event, data)
    ```

    1. ادامهٔ زنجیره (میدل‌ویر بعدی یا خود هندلر). اگر صدایش نزنید، هندلر اجرا نمی‌شود.
    2. هر کلیدی که در `data` بگذارید با همان نام به هندلر تزریق می‌شود.

=== "تابع"

    ```python
    async def log_middleware(handler, event, data):
        print("رویداد از", data["event_from_user"].id if data["event_from_user"] else "?")
        return await handler(event, data)

    def sync_style(handler, event, data):      # تابع sync هم مجاز است
        data["started_at"] = time.time()
        return handler(event, data)            # خروجی (awaitable) را برگردانید
    ```

!!! info "میدل‌ویرها همیشه در دنیای async اجرا می‌شوند"
    `__call__` در `BaseMiddleware` یک `async def` است، حتی وقتی ربات شما `Bot` (sync) است: Dispatcher در هر دو حالت داخلی با asyncio کار می‌کند. پس در میدل‌ویر از `await handler(event, data)` استفاده کنید؛ ولی متدهای ربات sync را **بدون** `await` صدا بزنید. یک تابع ساده (`def`) هم به شرطی که خروجی `handler(...)` را برگرداند مجاز است.

## ثبت: inner یا outer؟

```python
dp.message.outer_middleware(DbMiddleware(pool))   # قبل از فیلترها، برای هر پیام
dp.message.middleware(TimingMiddleware())         # بعد از فیلترها، فقط دور هندلر انتخاب‌شده
dp.callback_query.middleware(TimingMiddleware())
dp.update.outer_middleware(log_middleware)        # دور کل آپدیت، پیش از تشخیص نوع رویداد
```

```mermaid
flowchart LR
    U(["آپدیت"]) --> A["dp.update.outer_middleware"]
    A --> B["outer middleware رویداد"]
    B --> C{"فیلترها"}
    C -- "هندلر پیدا شد" --> D["inner middleware"]
    D --> H["هندلر"]
    C -- "هیچ هندلری" --> Z(["UNHANDLED"])
```

| | outer (`.outer_middleware`) | inner (`.middleware`) |
|---|---|---|
| کی اجرا می‌شود | برای **هر** رویداد، حتی اگر هندلری منطبق نشود | فقط وقتی یک هندلر انتخاب شد |
| پیش یا پس از فیلترها | پیش | پس |
| `data["handler"]` | ندارد | دارد (با `flags`) |
| کاربرد | دیتابیس، کاربر بن‌شده، لاگ همهٔ رویدادها | ضداسپم، زمان‌سنجی هندلر، دسترسی بر اساس flags |
| اثر روی زیرروترها | دور کل شاخه (روتر و زیرروترها) | میدل‌ویرهای والد دور هندلرهای زیرروتر هم هستند |

### ترتیب چند میدل‌ویر

میدل‌ویرها مثل لایه‌های پیاز اجرا می‌شوند: اولین ثبت‌شده بیرونی‌ترین لایه است. برای inner middlewareها، میدل‌ویرهای روترهای والد (از ریشه) بیرون‌تر از میدل‌ویرهای خود روترند.

```python
dp.message.middleware(A())
dp.message.middleware(B())
# A-before → B-before → handler → B-after → A-after
```

## متوقف کردن رویداد

=== "async"

    ```python
    from chaapar import BaseMiddleware
    from chaapar.dispatcher import CancelHandler

    BANNED = {666}

    class BanMiddleware(BaseMiddleware):
        async def __call__(self, handler, event, data):
            user = data.get("event_from_user")
            if user and user.id in BANNED:
                return None                 # (1)!
            return await handler(event, data)

    dp.message.outer_middleware(BanMiddleware())
    ```

    1. صدا نزدن `handler` یعنی ادامه نده. `raise CancelHandler()` هم همین کار را می‌کند، از هر جای زنجیره.

=== "sync"

    ```python
    from chaapar import BaseMiddleware

    BANNED = {666}

    class BanMiddleware(BaseMiddleware):
        async def __call__(self, handler, event, data):   # میدل‌ویر حتی با Bot هم async است
            user = data.get("event_from_user")
            if user and user.id in BANNED:
                return None
            return await handler(event, data)

    dp.message.outer_middleware(BanMiddleware())
    ```

## خواندن flags هندلر

```python
class AdminOnly(BaseMiddleware):
    async def __call__(self, handler, event, data):
        if data["handler"].flags.get("admin") and event.from_user.id not in ADMINS:
            return await event.answer("این دستور مخصوص ادمین است.")   # با Bot (sync): بدون await
        return await handler(event, data)

dp.message.middleware(AdminOnly())          # inner: handler در data هست

@dp.message(Command("stats"), flags={"admin": True})
async def stats(message): ...
```

## ضداسپم (Throttling) {#throttling}

`ThrottlingMiddleware` بدون هیچ وابستگی اضافه تعداد رویدادهای هر کاربر را در یک بازهٔ زمانی محدود می‌کند:

=== "async"

    ```python
    from chaapar import ThrottlingMiddleware
    from chaapar.filters import Command

    dp.message.middleware(ThrottlingMiddleware(limit=3, period=2, notify="یواش‌تر 🙂"))   # (1)!
    dp.callback_query.middleware(ThrottlingMiddleware(period=1))                          # (2)!

    @dp.message(Command("start"), flags={"throttling": False})      # (3)!
    async def start(message):
        await message.answer("سلام!")

    @dp.message(Command("search"), flags={"throttling": (1, 10)})   # (4)!
    async def search(message):
        await message.answer("در حال جست‌وجو…")
    ```

    1. هر کاربر حداکثر ۳ پیام در ۲ ثانیه. `notify` در هر موج اسپم فقط **یک بار** فرستاده می‌شود.
    2. پیش‌فرض: ۱ رویداد در هر `period` ثانیه.
    3. این هندلر هیچ‌وقت محدود نمی‌شود.
    4. قانون جداگانه برای این هندلر: ۱ بار در ۱۰ ثانیه. عدد تنها (مثلاً `5`) یعنی ۱ بار در ۵ ثانیه.

=== "sync"

    ```python
    from chaapar import ThrottlingMiddleware
    from chaapar.filters import Command

    dp.message.middleware(ThrottlingMiddleware(limit=3, period=2, notify="یواش‌تر 🙂"))   # (1)!
    dp.callback_query.middleware(ThrottlingMiddleware(period=1))                          # (2)!

    @dp.message(Command("start"), flags={"throttling": False})      # (3)!
    def start(message):
        message.answer("سلام!")

    @dp.message(Command("search"), flags={"throttling": (1, 10)})   # (4)!
    def search(message):
        message.answer("در حال جست‌وجو…")
    ```

    1. هر کاربر حداکثر ۳ پیام در ۲ ثانیه. `notify` در هر موج اسپم فقط **یک بار** فرستاده می‌شود.
    2. پیش‌فرض: ۱ رویداد در هر `period` ثانیه.
    3. این هندلر هیچ‌وقت محدود نمی‌شود.
    4. قانون جداگانه برای این هندلر: ۱ بار در ۱۰ ثانیه. عدد تنها (مثلاً `5`) یعنی ۱ بار در ۵ ثانیه.

| پارامتر | پیش‌فرض | توضیح |
|---|---|---|
| `limit` | `1` | تعداد مجاز در هر بازه |
| `period` | `0.5` | طول بازه به ثانیه |
| `key` | `"user"` | `"user"`، `"chat"`، `"user_chat"` یا تابع `(event, data) -> کلید` |
| `notify` | `None` | متن هشدار (`{retry_after}` هم قبول می‌کند)؛ برای کلیک به‌صورت toast |
| `on_throttled` | `None` | واکنش دلخواه `(event, data, retry_after)` به‌جای `notify` (sync یا async) |
| `exempt` | `()` | آیدی کاربرانی که هیچ‌وقت محدود نمی‌شوند (مثلاً ادمین‌ها) |

### چطور کار می‌کند

- الگوریتم **پنجرهٔ لغزان** است: زمان هر رویداد کاربر نگه داشته می‌شود و رویدادهای قدیمی‌تر از `period` کنار می‌روند. اگر تعداد در پنجره به `limit` برسد، رویداد **دور ریخته می‌شود** و هندلر اجرا نمی‌شود.
- `retry_after` (ثانیه تا آزاد شدن بعدی) به `notify` و `on_throttled` داده می‌شود.
- به کلیک‌های محدودشده **همیشه** پاسخ داده می‌شود (با `notify` یا بدون متن) تا دکمه در حالت انتظار نماند.
- اگر هندلری `SkipHandler` بدهد و هندلر بعدی همان میدل‌ویر را دوباره اجرا کند، رویداد دو بار شمرده نمی‌شود.
- داده‌ها در حافظهٔ همان پروسه‌اند و کلیدهای بی‌استفاده هر چند وقت پاک می‌شوند؛ با چند پروسه، هر کدام شمارش خودش را دارد.

!!! tip "inner ثبتش کنید"
    `flags={"throttling": ...}` فقط وقتی خوانده می‌شود که میدل‌ویر **inner** باشد (`dp.message.middleware(...)`)، چون فقط آنجا هندلر انتخاب‌شده معلوم است. به‌علاوه، پیام‌هایی که هیچ هندلری ندارند شمرده نمی‌شوند.

```python
async def on_flood(event, data, retry_after):
    await event.answer(f"⏳ {retry_after:.0f} ثانیهٔ دیگر دوباره امتحان کنید")

dp.message.middleware(ThrottlingMiddleware(limit=5, period=10, key="chat", on_throttled=on_flood,
                                           exempt=ADMINS))
```

### تست ضداسپم

```python
from chaapar import Dispatcher, ThrottlingMiddleware
from chaapar.testing import BotTester

dp = Dispatcher()
dp.message.middleware(ThrottlingMiddleware(limit=2, period=60, notify="یواش‌تر 🙂"))

@dp.message()
def echo(message):
    message.answer(message.text)

tester = BotTester(dp)
assert tester.send_text("۱").text == "۱"
assert tester.send_text("۲").text == "۲"
third = tester.send_text("۳")
assert not third.handled and third.text == "یواش‌تر 🙂"     # هشدار، یک بار
assert tester.send_text("۴").texts == []                   # همان موج: بی‌صدا
```

## گزارش خطا به ادمین

`ErrorReporter` هم یک میدل‌ویر (روی `dp.errors`) است؛ در [خطاها و گزارش خطا](errors.md#reporter) توضیح داده شده.

## اشتباه‌های رایج

??? failure "هندلر اجرا نمی‌شود و خطایی هم نیست"
    احتمالاً میدل‌ویر `await handler(event, data)` را صدا نمی‌زند یا خروجی‌اش را برنمی‌گرداند.

??? failure "`KeyError: 'handler'` در میدل‌ویر"
    `data["handler"]` فقط در inner middleware وجود دارد. در outer از `data.get("handler")` استفاده کنید یا میدل‌ویر را inner ثبت کنید.

??? failure "مقداری که در outer گذاشتم در روتر دیگر نیست"
    هر زیرروتر کپی جدای `data` را می‌گیرد. برای مقدار سراسری، میدل‌ویر را روی `dp` (ریشه) ثبت کنید.
