# فهرست خودکار دستورها (setMyCommands)

فهرست دستورهای ربات (همان منویی که کاربر با زدن `/` می‌بیند) معمولاً با هندلرها هماهنگ نمی‌ماند: دستوری اضافه می‌کنید و یادتان می‌رود فهرست را به‌روز کنید. با chaapy توضیح هر دستور را **همان‌جا که هندلرش را می‌نویسید** می‌دهید و فهرست در هر شروع ربات خودکار منتشر می‌شود.

## استفاده

=== "async"

    ```python
    from chaapar import Dispatcher
    from chaapar.filters import Command, CommandStart
    from chaapar.utils import setup_auto_commands

    dp = Dispatcher()

    @dp.message(CommandStart(description="شروع ربات"))
    async def start(message): ...

    @dp.message(Command("help", "h", description="راهنما"))      # (1)!
    async def help_(message): ...

    @dp.message(Command("stats"), flags={"description": "آمار"})   # (2)!
    async def stats(message): ...

    @dp.message(Command("debug"))                                 # (3)!
    async def debug(message): ...

    setup_auto_commands(dp)                                       # (4)!
    ```

    1. فقط نام اول (`help`) منتشر می‌شود؛ `h` نام مستعار است.
    2. توضیح با flag هندلر هم ممکن است.
    3. بدون توضیح: کار می‌کند ولی در فهرست نمی‌آید (مناسب دستورهای مخفی و ادمین).
    4. اختیاری است؛ تا صدایش نزنید هیچ کاری نمی‌کند. یک هوک startup ثبت می‌کند.

=== "sync"

    ```python
    from chaapar import Dispatcher
    from chaapar.filters import Command, CommandStart
    from chaapar.utils import setup_auto_commands

    dp = Dispatcher()

    @dp.message(CommandStart(description="شروع ربات"))
    def start(message): ...

    @dp.message(Command("help", "h", description="راهنما"))      # (1)!
    def help_(message): ...

    @dp.message(Command("stats"), flags={"description": "آمار"})   # (2)!
    def stats(message): ...

    @dp.message(Command("debug"))                                 # (3)!
    def debug(message): ...

    setup_auto_commands(dp)                                       # (4)!
    ```

    1. فقط نام اول (`help`) منتشر می‌شود؛ `h` نام مستعار است.
    2. توضیح با flag هندلر هم ممکن است.
    3. بدون توضیح: کار می‌کند ولی در فهرست نمی‌آید (مناسب دستورهای مخفی و ادمین).
    4. اختیاری است؛ تا صدایش نزنید هیچ کاری نمی‌کند. یک هوک startup ثبت می‌کند.

نتیجه: `start`، `help` و `stats` به همین ترتیب (ترتیب ثبت هندلرها، شامل زیرروترها).

## بدون انتشار: `collect_commands`

```python
from chaapar.utils import collect_commands

print([c.command for c in collect_commands(dp)])            # ['start', 'help', 'stats']
print(collect_commands(dp, extra=[("about", "درباره ما")]))  # BotCommandها
```

## گزینه‌ها

| پارامتر | توضیح |
|---|---|
| `extra=[("about", "درباره ما")]` | دستورهای اضافه (تاپل یا `BotCommand`) که آخر فهرست می‌آیند |
| `delete_if_empty=True` | اگر هیچ دستوری نبود، فهرست قبلی را با `deleteMyCommands` پاک کن |

## پشت صحنه

```mermaid
flowchart LR
    A["startup"] --> B["collect_commands(dp)"]
    B --> C{"قواعد سرور رعایت شده؟"}
    C -- خیر --> E(["ValueError روشن"])
    C -- بله --> D["getMyCommands"]
    D --> F{"همان فهرست؟"}
    F -- بله --> G(["هیچ نوشتنی"])
    F -- خیر --> H["setMyCommands"]
```

- چون `setMyCommands` کل فهرست را **جایگزین** می‌کند، اول `getMyCommands` خوانده می‌شود و فقط اگر فهرست (دستور، توضیح یا ترتیب) فرق کرده باشد نوشته می‌شود. ری‌استارت‌های پشت سر هم فراخوانی اضافه نمی‌سازند.
- قواعد سرور پیش از ارسال بررسی می‌شوند: نام ۱ تا ۳۲ نویسهٔ `a-z0-9_` که با حرف شروع شود، توضیح ۳ تا ۶۴ نویسه، حداکثر ۲۰ دستور. تخلف همان موقع `ValueError` می‌دهد، نه خطای 400 در اجرا.
- دستورهای regex یا با پیشوند غیر `/` نادیده گرفته می‌شوند و دستور تکراری (در چند هندلر) یک بار می‌آید؛ اولین توضیح برنده است.
- با polling (همهٔ ربات‌ها)، `setup_application` وب‌هوک aiohttp، `BotTester.startup()` و هر چیزی که هوک‌های startup را اجرا کند کار می‌کند. صدا زدن دوبارهٔ `setup_auto_commands` دو بار منتشر نمی‌کند.
- خطای API (مثلاً شبکه) فقط لاگ می‌شود و ربات را متوقف نمی‌کند.

## تست

```python
from chaapar import Dispatcher
from chaapar.filters import Command, CommandStart
from chaapar.utils import setup_auto_commands
from chaapar.testing import BotTester

dp = Dispatcher()

@dp.message(CommandStart(description="شروع ربات"))
def start(message): message.answer("سلام!")

@dp.message(Command("help", "h", description="راهنما"))
def help_(message): message.answer("…")

setup_auto_commands(dp)

tester = BotTester(dp)
tester.startup()
assert [c["command"] for c in tester.bot.commands] == ["start", "help"]
```

!!! tip "دستورهای ادمین"
    دستورهای مدیریتی را بدون `description` بنویسید تا در منوی عمومی دیده نشوند. فهرست دستورها برای همهٔ کاربران یکی است.
