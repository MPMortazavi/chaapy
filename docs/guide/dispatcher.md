# Dispatcher و Router

`Router` گروهی از هندلرهاست و `Dispatcher` روتر ریشه‌ای است که آپدیت‌ها را می‌گیرد. با روترها ربات بزرگ را به بخش‌های مستقل (ادمین، فروشگاه، پشتیبانی، …) تقسیم می‌کنید.

## ثبت هندلر

هر روتر این «observer»ها را دارد: `message`، `channel_post` ([پست کانال](groups-channels.md#channel-post))، `callback_query`، `inline_query` ([حالت اینلاین](inline-mode.md)) و `errors`. هر کدام هم دکوراتور است و هم متد `register`:

=== "async"

    ```python
    from chaapar import Dispatcher, F
    from chaapar.filters import Command

    dp = Dispatcher()

    @dp.message(Command("help"))
    async def help_(message):
        await message.answer("راهنما…")

    @dp.callback_query(F.data == "like")
    async def like(query):
        await query.answer("❤️")

    async def ping(message):
        await message.answer("pong")

    dp.message.register(ping, Command("ping"))      # بدون دکوراتور
    ```

=== "sync"

    ```python
    from chaapar import Dispatcher, F
    from chaapar.filters import Command

    dp = Dispatcher()

    @dp.message(Command("help"))
    def help_(message):
        message.answer("راهنما…")

    @dp.callback_query(F.data == "like")
    def like(query):
        query.answer("❤️")

    def ping(message):
        message.answer("pong")

    dp.message.register(ping, Command("ping"))      # بدون دکوراتور
    ```

- چند فیلتر یعنی **و**: همه باید بپذیرند. برای **یا** از `|` استفاده کنید ([فیلترها](filters.md)).
- `@dp.message()` بدون فیلتر همهٔ پیام‌ها را می‌گیرد؛ پس آن را **آخر** ثبت کنید.
- دو میانبر کلیدواژه‌ای هم هست: `@dp.message(text="سلام")` (همان `Text("سلام")`) و `@dp.message(commands=["start", "help"])` (همان `Command(...)`).
- `flags={...}` اطلاعات دلخواهی به هندلر می‌چسباند که میدل‌ویرها می‌خوانند؛ مثلاً `flags={"throttling": False}` یا `flags={"description": "آمار"}`.

## Dispatcher

```python
from chaapar import Dispatcher
from chaapar.fsm import JSONFileStorage

dp = Dispatcher(
    storage=JSONFileStorage("fsm.json"),   # پیش‌فرض: MemoryStorage
    fsm_strategy="user_in_chat",           # یا "chat" یا "user"
    config=my_config,                      # هر کلید اضافه: workflow data
)
```

### workflow data: چیزهایی که همه‌جا لازم است

هر مقداری که به سازنده بدهید یا با `dp[...]` بگذارید، با نامش به همهٔ هندلرها و فیلترها و هوک‌ها تزریق می‌شود:

=== "async"

    ```python
    dp["db"] = Database("shop.sqlite")

    @dp.message(Command("count"))
    async def count(message, db):            # db از workflow data
        await message.answer(f"{db.count_users()} کاربر")
    ```

=== "sync"

    ```python
    dp["db"] = Database("shop.sqlite")

    @dp.message(Command("count"))
    def count(message, db):            # db از workflow data
        message.answer(f"{db.count_users()} کاربر")
    ```

`dp.get("db")`، `del dp["db"]` و `dp.workflow_data` هم هستند. مقدارهایی که به `run_polling(..., key=value)` / `start_polling` بدهید هم به هندلرها می‌رسند.

## روترهای تودرتو

```python title="handlers/admin.py"
from chaapar import F, Router
from chaapar.filters import Command

ADMINS = [111, 222]

router = Router(name="admin")
router.message.filter(F.from_user.id.in_(ADMINS))   # (1)!

@router.message(Command("stats"))
async def stats(message):
    await message.answer("آمار…")
```

1. فیلتر سطح روتر: پیام‌های غیرادمین اصلاً وارد این روتر و زیرروترهایش نمی‌شوند.

```python title="bot.py"
from chaapar import Dispatcher
from handlers import admin, shop, common

dp = Dispatcher()
dp.include_routers(admin.router, shop.router)
dp.include_router(common.router)      # هندلرهای عمومی و catch-all آخر
```

ترتیب جست‌وجو **عمق‌اول** است: هندلرهای خود روتر، بعد زیرروترها به ترتیب `include`:

```mermaid
flowchart TD
    DP["Dispatcher: هندلرهای خودش"] --> A["admin (فیلتر: فقط ادمین)"]
    A --> A1["admin.broadcast"]
    DP --> S["shop"]
    DP --> C["common (catch-all)"]
```

برای یک پیام عادی کاربر: هندلرهای `dp` ← `admin` رد می‌شود (و `admin.broadcast` هم) ← `shop` ← `common`.

!!! warning "هر روتر فقط یک والد دارد"
    یک روتر را دو بار `include` نکنید؛ `RuntimeError` می‌گیرید. Dispatcher هم داخل روتر دیگری قرار نمی‌گیرد و حلقه (روتری که جد خودش را include کند) هم ممنوع است.

## startup و shutdown

=== "async"

    ```python
    @dp.startup()
    async def on_startup(bot, dispatcher):
        print("ربات روشن شد:", bot.id)

    @dp.shutdown()
    async def on_shutdown(bot):
        await db.close()
    ```

=== "sync"

    ```python
    @dp.startup()
    def on_startup(bot, dispatcher):
        print("ربات روشن شد:", bot.id)

    @dp.shutdown()
    def on_shutdown(bot):
        db.close()
    ```

هوک‌ها هم مثل هندلرها پارامترهایشان را با نام می‌گیرند: `bot` (اولین ربات)، `bots` (همه)، `dispatcher` و workflow data. هوک‌های زیرروترها هم اجرا می‌شوند. shutdown فقط وقتی اجرا می‌شود که startup اجرا شده باشد.

## کنترل جریان: SkipHandler و CancelHandler

```python
from chaapar.dispatcher import SkipHandler, CancelHandler

@dp.message(F.text)
async def maybe(message):
    if not message.text.startswith("!"):
        raise SkipHandler        # (1)!
    await message.answer("دستور ویژه")

@dp.message(F.text)
async def fallback(message):
    await message.answer("پیام عادی")
```

1. این هندلر کنار می‌رود و هندلر منطبق بعدی (`fallback`) اجرا می‌شود.

`CancelHandler` (در هندلر یا میدل‌ویر) پردازش این آپدیت را کاملاً متوقف می‌کند، بدون اینکه خطا حساب شود.

## FSM کاربر دیگر

گاهی ادمین باید وضعیت کاربر دیگری را ببیند یا عوض کند:

```python
ctx = dp.fsm_context(bot, chat_id=user_id, user_id=user_id)
await ctx.clear()            # با Bot (sync): ctx.clear()
```

## پردازش دستی آپدیت

`run_polling` و وب‌هوک‌ها در نهایت `feed_update` را صدا می‌زنند. می‌توانید خودتان هم صدایش بزنید (مثلاً در یک فریم‌ورک دیگر):

```python
result = await dp.feed_update(bot, raw_update_dict)      # خروجی هندلر یا UNHANDLED
result = dp.feed_update_sync(bot, raw_update_dict)       # از کد sync
await dp.feed_webhook_update(bot, body, headers, secret_token="s3cr3t")
```

## چند ربات با یک Dispatcher

```python
dp.run_polling(AsyncBot(TOKEN_1), AsyncBot(TOKEN_2))
```

هر ربات حلقهٔ polling خودش را دارد، هوک‌های startup یک بار با همهٔ ربات‌ها (`bots`) اجرا می‌شوند و در هندلر، `bot` همان رباتی است که آپدیت را گرفت. وضعیت FSM هم برای هر ربات جداست (شناسهٔ ربات بخشی از کلید است). `Bot` و `AsyncBot` را در یک فراخوانی قاطی نکنید.

## ساختار پیشنهادی پروژه

```text
mybot/
├── bot.py              # ساخت dp، include روترها، run_polling
├── config.py
├── handlers/
│   ├── __init__.py
│   ├── admin.py        # router = Router(name="admin")
│   ├── shop.py
│   └── common.py       # /start، /help و catch-all
├── keyboards.py
├── states.py           # StatesGroupها
└── tests/
    └── test_shop.py    # با BotTester
```

## اشتباه‌های رایج

??? failure "هندلر هیچ‌وقت اجرا نمی‌شود"
    احتمالاً هندلر دیگری زودتر همان پیام را می‌گیرد؛ مثلاً `@dp.message(F.text)` پیش از `@dp.message(Command("help"))`. هندلرهای عمومی را آخر ثبت کنید یا در روتری بگذارید که آخر include می‌شود.

??? failure "`RuntimeError: Polling is already running`"
    `run_polling` را دو بار روی یک Dispatcher صدا زده‌اید؛ برای چند ربات همه را در یک فراخوانی بدهید.

??? failure "مقداری که در میدل‌ویر گذاشتم به روتر کناری هم رسید"
    نمی‌رسد: هر زیرروتر کپی جداگانه‌ای از `data` می‌گیرد، پس مقداری که میدل‌ویر یک روتر می‌نویسد فقط در همان شاخه دیده می‌شود. اگر مقدار برای همه لازم است، میدل‌ویر را روی `dp` بگذارید.
