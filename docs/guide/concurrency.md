# ترتیب و هم‌زمانی

ربات خوب هم سریع است و هم درست. chaapy آپدیت‌ها را هم‌زمان پردازش می‌کند تا کاربری منتظر کاربر دیگر نماند، ولی آپدیت‌های **یک گفتگو** را همیشه به ترتیب و یکی‌یکی اجرا می‌کند تا وضعیت FSM خراب نشود.

## قاعده در یک جمله

> گفتگوهای مختلف هم‌زمان؛ آپدیت‌های یک گفتگو به ترتیب رسیدن، یکی پس از دیگری.

```mermaid
sequenceDiagram
    participant A as گفتگوی A
    participant D as Dispatcher
    participant B as گفتگوی B
    A->>D: آپدیت ۱ (A)
    B->>D: آپدیت ۲ (B)
    A->>D: آپدیت ۳ (A)
    Note over D: ۱ و ۲ هم‌زمان اجرا می‌شوند
    Note over D: ۳ منتظر تمام شدن ۱ می‌ماند (همان گفتگو)
```

## چرا مهم است؟

فرض کنید کاربر وسط یک فرم دو پیام سریع پشت سر هم بفرستد. اگر هر دو هم‌زمان اجرا شوند، هر دو وضعیت قدیمی (`Form:name`) را می‌خوانند و پیام دوم هم به‌عنوان «اسم» پردازش می‌شود. با ترتیب‌دهی هر گفتگو، پیام دوم وضعیت را **بعد از** تمام شدن هندلر پیام اول می‌بیند (`Form:age`).

## کجا اعمال می‌شود؟

| روش اجرا | هم‌زمانی | ترتیب هر گفتگو |
|---|---|---|
| `start_polling` / `run_polling` با `AsyncBot` و `handle_as_tasks=True` (پیش‌فرض) | task برای هر گفتگو | ✅ |
| `start_polling(..., handle_as_tasks=False)` | بدون هم‌زمانی: یکی‌یکی | ✅ (طبیعتاً) |
| `run_polling(Bot(...), workers=N)` | N thread | ✅ |
| `run_polling(Bot(...))` (`workers=1`) | یکی‌یکی | ✅ |
| وب‌هوک aiohttp (`handle_in_background=True`، پیش‌فرض) | task در پس‌زمینه | ✅ |
| وب‌هوک WSGI (`make_wsgi_app(..., workers=4)`) | thread pool | ✅ |
| `feed_update` / `feed_webhook_update` که خودتان صدا می‌زنید | به عهدهٔ شما | ❌ (خودتان مدیریت کنید) |

## کلید ترتیب

آپدیت‌ها بر اساس **(ربات، گفتگو)** صف می‌شوند. اگر آپدیتی گفتگو نداشته باشد، کاربر کلید است؛ و اگر هیچ‌کدام نباشد، بدون ترتیب اجرا می‌شود. کلیک روی دکمه گفتگوی پیامِ دکمه را دارد، پس با پیام‌های همان گفتگو هم‌صف است.

!!! info "در گروه‌ها"
    کلید، گفتگوست نه کاربر؛ پس در یک گروه شلوغ پیام‌های همهٔ اعضا پشت سر هم پردازش می‌شوند. هندلرهای سریع بنویسید و کار سنگین را به پس‌زمینه بسپارید (پایین را ببینید).

## پشت صحنه

برای هر کلید یک صف FIFO ساخته می‌شود و فقط **یک** کارگر آن را خالی می‌کند:

- در حالت async، اولین آپدیت یک گفتگو یک task می‌سازد؛ آپدیت‌های بعدیِ همان گفتگو تا وقتی آن task مشغول است به صفش اضافه می‌شوند و task آن‌ها را به ترتیب اجرا می‌کند. وقتی صف خالی شد، task تمام می‌شود.
- در حالت sync همین کار با `ThreadPoolExecutor` انجام می‌شود.
- خطای یک آپدیت صف آن گفتگو را متوقف نمی‌کند؛ لاگ می‌شود و آپدیت بعدی اجرا می‌شود.
- هنگام توقف polling، آپدیت‌های در صف تمام می‌شوند و بعد هوک‌های shutdown اجرا می‌شوند.

## کار طولانی در هندلر

چون آپدیت‌های یک گفتگو منتظر هم می‌مانند، هندلری که ۳۰ ثانیه طول بکشد آن گفتگو را ۳۰ ثانیه معطل می‌کند. چند راه:

=== "async"

    ```python
    import asyncio
    from chaapar import ChatActionSender

    @dp.message(Command("report"))
    async def report(message, bot):
        await message.answer("گزارش در حال ساخت است؛ آماده شد خبرتان می‌کنم.")
        asyncio.create_task(build_and_send(bot, message.chat.id))   # (1)!

    async def build_and_send(bot, chat_id):
        async with ChatActionSender.upload_document(bot, chat_id):
            data = await asyncio.to_thread(build_report)             # (2)!
        await bot.send_document(chat_id, data, document_name="report.pdf")
    ```

    1. هندلر فوراً تمام می‌شود و گفتگو آزاد است. مراقب باشید task را جایی نگه دارید یا خطاهایش را لاگ کنید.
    2. کار CPU-سنگین یا کتابخانهٔ sync را به thread بفرستید تا event loop قفل نشود.

=== "sync"

    ```python
    import threading
    from chaapar import ChatActionSender

    @dp.message(Command("report"))
    def report(message, bot):
        message.answer("گزارش در حال ساخت است؛ آماده شد خبرتان می‌کنم.")
        threading.Thread(target=build_and_send, args=(bot, message.chat.id), daemon=True).start()

    def build_and_send(bot, chat_id):
        with ChatActionSender.upload_document(bot, chat_id):
            data = build_report()
        bot.send_document(chat_id, data, document_name="report.pdf")
    ```

!!! warning "با AsyncBot هیچ‌وقت کار مسدودکننده نکنید"
    `time.sleep`، `requests.get` یا کوئری دیتابیس sync در هندلر async کل ربات را (همهٔ گفتگوها) متوقف می‌کند. از `await asyncio.sleep`، کتابخانه‌های async یا `asyncio.to_thread` استفاده کنید.

## چند ربات

با `run_polling(bot1, bot2)` هر ربات حلقهٔ خودش را دارد (task در async، thread در sync). ترتیب برای هر ربات جداست چون شناسهٔ ربات بخشی از کلید است. خطای مرگبار یک ربات (مثلاً توکن نامعتبر) بقیه را هم متوقف می‌کند و از `run_polling` بالا می‌آید.

## نکته‌ها

- `workers` را با توجه به کارتان انتخاب کنید: برای هندلرهایی که بیشتر منتظر شبکه‌اند، ۴ تا ۱۶ thread معمولاً کافی است.
- ترتیب فقط **درون یک پروسه** تضمین می‌شود. اگر چند نمونه از ربات را پشت یک load balancer اجرا کنید، آپدیت‌های یک گفتگو ممکن است به پروسه‌های مختلف برسند.
- `MemoryStorage` و `JSONFileStorage` thread-safe هستند و با `workers` مشکلی ندارند.
