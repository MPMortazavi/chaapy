# آموزش‌ها

در این بخش سه ربات واقعی را از صفر و قدم‌به‌قدم می‌سازیم. هر آموزش چند بخش کتابخانه را کنار هم به کار می‌برد و آخرش کد کامل (sync و async) و تست‌هایش را دارد. همهٔ کدها با `chaapar.testing` اجرا و آزموده شده‌اند.

<div class="grid cards" markdown>

-   :material-storefront-outline:{ .lg .middle } __ربات فروشگاه__

    ---

    فهرست کالا با صفحه‌بندی، صفحهٔ هر کالا با `CallbackData`، و فرایند خرید چندمرحله‌ای با FSM و اعتبارسنجی ورودی.

    `Pagination` · `CallbackData` · `FSM` · `setup_auto_commands`

    [:octicons-arrow-left-24: شروع آموزش](shop-bot.md)

-   :material-shield-account-outline:{ .lg .middle } __ربات مدیریت گروه__

    ---

    حذف لینک با اخطار و سکوت خودکار، دستورهای ادمین، ضداسپم و گزارش خطا به مدیرها.

    `IsGroup` · `HasLink` · `FromUser` · `ThrottlingMiddleware` · `ErrorReporter`

    [:octicons-arrow-left-24: شروع آموزش](moderation-bot.md)

-   :material-folder-download-outline:{ .lg .middle } __ربات فایل__

    ---

    دریافت و دانلود عکس و فایل، جلوگیری از ذخیرهٔ تکراری، کتابخانهٔ فایل کاربر با ارسال دوباره از `file_id` و ارسال با لینک.

    `bot.download` · `file_id` · `file_unique_id` · `ChatActionSender`

    [:octicons-arrow-left-24: شروع آموزش](file-bot.md)

</div>

## پیش‌نیاز

- [نصب](../getting-started/installation.md) و یک توکن ربات
- آشنایی با [شروع سریع](../getting-started/quickstart.md) و [مفاهیم پایه](../getting-started/concepts.md)

!!! tip "sync یا async؟"
    قدم‌ها با نسخهٔ async توضیح داده می‌شوند. نسخهٔ sync دقیقاً همان کد است با `def` به‌جای `async def`، بدون `await`، `Bot` به‌جای `AsyncBot` و `SyncFSMContext` به‌جای `FSMContext`. کد کامل هر دو در انتهای هر آموزش هست.
