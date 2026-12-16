---
title: chaapy
description: کتابخانهٔ پایتون برای ساخت ربات روی پیام‌رسان چاپار، با پشتیبانی کامل از sync و async
hide:
  - navigation
  - toc
---

<div class="chaapy-hero" markdown>
<div class="chaapy-hero__logo"><img src="assets/chaapar-logo-white.svg" alt="لوگوی چاپار"></div>

# chaapy

<p class="chaapy-hero__tagline">ساخت ربات برای پیام‌رسان <strong>چاپار</strong> با پایتون؛ ساده برای شروع، کامل برای ربات‌های جدی. یک API برای هر دو دنیای <strong>sync</strong> و <strong>async</strong>.</p>

<div class="chaapy-hero__install"><span class="prompt">$</span> pip install chaapy</div>

<div class="chaapy-hero__actions" markdown>
[:material-rocket-launch-outline: شروع سریع](getting-started/quickstart.md){ .md-button .md-button--primary }
[:material-school-outline: آموزش‌ها](tutorials/index.md){ .md-button }
[:fontawesome-brands-github: گیت‌هاب](https://github.com/MPMortazavi/chaapy){ .md-button }
</div>

<div class="chaapy-hero__badges"><span>نسخهٔ 0.4.1</span><span>پایتون ۳.۱۰ تا ۳.۱۴</span><span>تنها وابستگی: httpx</span><span>MIT</span></div>
</div>

## اولین ربات در چند خط

=== "async"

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

=== "sync"

    ```python
    import os
    from chaapar import Bot, Dispatcher, F
    from chaapar.filters import CommandStart

    dp = Dispatcher()

    @dp.message(CommandStart())
    def start(message):
        message.answer(f"سلام {message.from_user.name}!")

    @dp.message(F.text)
    def echo(message):
        message.reply(message.text)

    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]))
    ```

همین. توکن را از `@botfather` در چاپار بگیرید، در متغیر محیطی `CHAAPAR_TOKEN` بگذارید و فایل را اجرا کنید.

## چه چیزهایی آماده است؟

<div class="grid cards" markdown>

-   :material-api:{ .lg .middle } __همهٔ Bot API چاپار__

    ---

    همهٔ متدها با تایپ کامل، از ارسال پیام و عکس تا مدیریت اعضا، `getFile` و حالت اینلاین. مدیریت خودکار خطای 429 و تلاش دوبارهٔ امن.

    [:octicons-arrow-left-24: کلاینت Bot](guide/bot.md)

-   :material-swap-horizontal:{ .lg .middle } __sync و async با یک API__

    ---

    `Bot` و `AsyncBot` دقیقاً همان متدها را دارند. هندلرها می‌توانند `def` یا `async def` باشند.

    [:octicons-arrow-left-24: مفاهیم پایه](getting-started/concepts.md)

-   :material-sitemap-outline:{ .lg .middle } __Dispatcher و Router__

    ---

    روترهای تودرتو، دکوراتورهای خوانا و تزریق وابستگی بر اساس نام پارامتر.

    [:octicons-arrow-left-24: Dispatcher و Router](guide/dispatcher.md)

-   :material-filter-variant:{ .lg .middle } __فیلترهای قدرتمند__

    ---

    `F`، `Command` با deep-link، فیلترهای آماده مثل `IsGroup` و `HasLink`، و `CallbackData` تایپ‌شده.

    [:octicons-arrow-left-24: فیلترها](guide/filters.md)

-   :material-state-machine:{ .lg .middle } __FSM__

    ---

    فرم‌های چندمرحله‌ای با `StatesGroup` و ذخیره در حافظه، فایل JSON یا Redis.

    [:octicons-arrow-left-24: FSM](guide/fsm.md)

-   :material-at:{ .lg .middle } __حالت اینلاین، گروه و کانال__

    ---

    پاسخ به `@ربات عبارت` در هر گفتگو، پست‌های کانال با `@dp.channel_post`، و خواندن دسترسی‌های ربات و حالت حریم خصوصی.

    [:octicons-arrow-left-24: حالت اینلاین](guide/inline-mode.md)

-   :material-paperclip:{ .lg .middle } __فایل‌ها__

    ---

    آپلود، ارسال دوباره با `file_id`، ارسال با لینک و دانلود با `bot.download(...)`.

    [:octicons-arrow-left-24: فایل‌ها](guide/files.md)

-   :material-toolbox-outline:{ .lg .middle } __ابزارهای آماده__

    ---

    ارسال همگانی، صفحه‌بندی، منوی چندسطحی، چندزبانه، ضداسپم و گزارش خطا به ادمین؛ همه بدون وابستگی اضافه.

    [:octicons-arrow-left-24: ابزارها](tools/broadcast.md)

-   :material-test-tube:{ .lg .middle } __تست بدون اینترنت__

    ---

    `MockBot` و `BotTester` ربات شما را بدون توکن و شبکه اجرا می‌کنند تا با pytest تستش کنید.

    [:octicons-arrow-left-24: تست ربات](tools/testing.md)

-   :material-webhook:{ .lg .middle } __Polling و وب‌هوک__

    ---

    Long polling برای چند ربات، وب‌هوک با aiohttp یا WSGI بدون وابستگی، و اتصال به هر فریم‌ورکی.

    [:octicons-arrow-left-24: Polling و وب‌هوک](guide/polling-webhook.md)

</div>

## از کجا شروع کنم؟

<div class="grid cards" markdown>

-   :material-numeric-1-circle-outline:{ .lg .middle } __تازه‌کارم__

    ---

    [نصب](getting-started/installation.md) ← [شروع سریع](getting-started/quickstart.md) ← [مفاهیم پایه](getting-started/concepts.md)

-   :material-numeric-2-circle-outline:{ .lg .middle } __می‌خواهم یک ربات واقعی بسازم__

    ---

    یکی از [آموزش‌ها](tutorials/index.md) را قدم‌به‌قدم دنبال کنید: فروشگاه، مدیریت گروه یا ربات فایل.

-   :material-numeric-3-circle-outline:{ .lg .middle } __دنبال جزئیات یک بخش‌ام__

    ---

    از زبانهٔ «راهنما» و «ابزارها» شروع کنید یا از جست‌وجوی بالای صفحه کمک بگیرید.

</div>

!!! note "دربارهٔ نام‌ها"
    نام بستهٔ PyPI و دستور خط فرمان **`chaapy`** است، ولی در کد آن را با نام **`chaapar`** ایمپورت می‌کنید: `pip install chaapy` و بعد `from chaapar import Bot`.
