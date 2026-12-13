# شروع سریع

در این صفحه یک ربات کوچک ولی واقعی می‌سازیم: به `/start` سلام می‌دهد، یک دکمهٔ شیشه‌ای نشان می‌دهد و هر متنی را برمی‌گرداند. هر نمونه دو نسخه دارد؛ زبانهٔ **async** یا **sync** را یک بار انتخاب کنید تا در همهٔ صفحه‌ها همان بماند.

## ۱. ربات echo

=== "async"

    ```python title="bot.py"
    import os
    from chaapar import AsyncBot, Dispatcher, F
    from chaapar.filters import CommandStart

    dp = Dispatcher()  # (1)!

    @dp.message(CommandStart())  # (2)!
    async def start(message):
        await message.answer(f"سلام {message.from_user.name}! هر چه بنویسی تکرار می‌کنم.")

    @dp.message(F.text)  # (3)!
    async def echo(message):
        await message.reply(message.text)

    if __name__ == "__main__":
        dp.run_polling(AsyncBot(os.environ["CHAAPAR_TOKEN"]))  # (4)!
    ```

    1. `Dispatcher` ریشهٔ همهٔ هندلرهاست: آپدیت‌ها را می‌گیرد و به هندلر مناسب می‌رساند.
    2. فیلتر `CommandStart()` فقط پیام‌های `/start` را می‌پذیرد (با یا بدون پارامتر deep-link).
    3. `F.text` یعنی «پیامی که متن دارد». عکس بدون کپشن یا موقعیت مکانی به این هندلر نمی‌رسد.
    4. `run_polling` حلقهٔ `getUpdates` را تا Ctrl+C اجرا می‌کند. با `AsyncBot` خودش event loop را می‌سازد.

=== "sync"

    ```python title="bot.py"
    import os
    from chaapar import Bot, Dispatcher, F
    from chaapar.filters import CommandStart

    dp = Dispatcher()  # (1)!

    @dp.message(CommandStart())  # (2)!
    def start(message):
        message.answer(f"سلام {message.from_user.name}! هر چه بنویسی تکرار می‌کنم.")

    @dp.message(F.text)  # (3)!
    def echo(message):
        message.reply(message.text)

    if __name__ == "__main__":
        dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]), workers=4)  # (4)!
    ```

    1. `Dispatcher` ریشهٔ همهٔ هندلرهاست: آپدیت‌ها را می‌گیرد و به هندلر مناسب می‌رساند.
    2. فیلتر `CommandStart()` فقط پیام‌های `/start` را می‌پذیرد (با یا بدون پارامتر deep-link).
    3. `F.text` یعنی «پیامی که متن دارد». عکس بدون کپشن یا موقعیت مکانی به این هندلر نمی‌رسد.
    4. `workers=4` آپدیت‌ها را با چهار thread هم‌زمان پردازش می‌کند (پیام‌های یک گفتگو همیشه به ترتیب می‌مانند). بدون آن، آپدیت‌ها یکی‌یکی اجرا می‌شوند.

اجرا:

```bash
export CHAAPAR_TOKEN="..."
python bot.py
```

!!! info "ترتیب هندلرها مهم است"
    هندلرها به ترتیب ثبت امتحان می‌شوند و **اولین** هندلری که فیلترهایش بپذیرند اجرا می‌شود. `/start` هم متن است و از `F.text` رد می‌شود؛ چون `start` زودتر ثبت شده، echo هیچ‌وقت `/start` را تکرار نمی‌کند. اگر ترتیب را برعکس کنید، `/start` هم تکرار می‌شود.

## ۲. دکمهٔ شیشه‌ای و پاسخ به کلیک

=== "async"

    ```python
    from chaapar import InlineKeyboardBuilder

    @dp.message(CommandStart())
    async def start(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="👋 سلام کن", callback_data="hi")
        kb.button(text="سایت", url="https://example.com")
        await message.answer("یک دکمه بزن:", reply_markup=kb.as_markup())

    @dp.callback_query(F.data == "hi")
    async def on_hi(query):
        await query.answer("سلام! 😊")              # پیام کوتاه بالای صفحه
        await query.message.answer("روی دکمه زدی.")  # پیام تازه در همان گفتگو
    ```

=== "sync"

    ```python
    from chaapar import InlineKeyboardBuilder

    @dp.message(CommandStart())
    def start(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="👋 سلام کن", callback_data="hi")
        kb.button(text="سایت", url="https://example.com")
        message.answer("یک دکمه بزن:", reply_markup=kb.as_markup())

    @dp.callback_query(F.data == "hi")
    def on_hi(query):
        query.answer("سلام! 😊")              # پیام کوتاه بالای صفحه
        query.message.answer("روی دکمه زدی.")  # پیام تازه در همان گفتگو
    ```

!!! warning "همیشه به کلیک جواب بدهید"
    کلاینت چاپار بعد از کلیک چند ثانیه منتظر `answerCallbackQuery` می‌ماند. حتی اگر چیزی برای گفتن ندارید `query.answer()` را بدون متن صدا بزنید تا دکمه در حالت انتظار نماند.

## ۳. بدون توکن امتحان کنید

ماژول `chaapar.testing` ربات را بدون اینترنت اجرا می‌کند. این برنامه را همان‌طور که هست اجرا کنید:

```python title="try_offline.py"
from chaapar import Dispatcher, F, InlineKeyboardBuilder
from chaapar.filters import CommandStart
from chaapar.testing import BotTester

dp = Dispatcher()

@dp.message(CommandStart())
def start(message):
    kb = InlineKeyboardBuilder()
    kb.button(text="👋 سلام کن", callback_data="hi")
    message.answer("یک دکمه بزن:", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "hi")
def on_hi(query):
    query.answer("سلام! 😊")

@dp.message(F.text)
def echo(message):
    message.reply(message.text)

tester = BotTester(dp)
print(tester.send_text("/start").text)          # یک دکمه بزن:
result = tester.press_button("👋 سلام کن")
print(result.callback_answer.params["text"])    # سلام! 😊
print(tester.send_text("چطوری؟").text)          # چطوری؟
```

برای تست‌های جدی‌تر صفحهٔ [تست ربات](../tools/testing.md) را ببینید.

## ۴. فقط کلاینت، بدون Dispatcher

برای کارهای یک‌باره (مثلاً اطلاع‌رسانی از یک اسکریپت) Dispatcher لازم نیست:

=== "async"

    ```python
    import asyncio, os
    from chaapar import AsyncBot

    async def main():
        async with AsyncBot(os.environ["CHAAPAR_TOKEN"]) as bot:
            me = await bot.get_me()
            print("من", me.username, "هستم")
            await bot.send_message(chat_id=123, text="سفارش شما ثبت شد ✅")

    asyncio.run(main())
    ```

=== "sync"

    ```python
    import os
    from chaapar import Bot

    with Bot(os.environ["CHAAPAR_TOKEN"]) as bot:
        me = bot.get_me()
        print("من", me.username, "هستم")
        bot.send_message(chat_id=123, text="سفارش شما ثبت شد ✅")
    ```

`with` اتصال HTTP را در پایان می‌بندد. در `run_polling` این کار خودکار انجام می‌شود.

## اشتباه‌های رایج

??? failure "`ValueError: Invalid Chaapar bot token format`"
    توکن باید دقیقاً `<عدد>:<۳۲ کاراکتر hex>` باشد. فاصله یا کوتیشن اضافه در متغیر محیطی را بررسی کنید.

??? failure "`Forbidden: Bot cannot send message: user has not started the bot`"
    ربات فقط به کاربری پیام خصوصی می‌دهد که قبلاً به آن پیام داده باشد. اول از حساب خودتان `/start` بفرستید.

??? failure "هندلر async با `Bot` (یا برعکس)"
    هندلرهای `async def` را با `AsyncBot` و `await` بنویسید و هندلرهای `def` را با `Bot`. با `Bot`، متدها نتیجه را مستقیم برمی‌گردانند؛ `await` کردنشان خطا می‌دهد. با `AsyncBot` بدون `await` فقط یک coroutine ساخته می‌شود و پیامی نمی‌رود.

??? failure "ربات دو بار جواب می‌دهد"
    احتمالاً هم وب‌هوک ثبت است و هم polling اجرا می‌شود. در چاپار این دو هم‌زمان فعال‌اند؛ فقط یکی را به کار ببرید (`bot.delete_webhook()` برای polling).

## قدم بعدی

- [مفاهیم پایه](concepts.md): مسیر یک آپدیت از سرور تا هندلر
- [آموزش ربات فروشگاه](../tutorials/shop-bot.md): یک ربات کامل با دکمه، صفحه‌بندی و FSM
