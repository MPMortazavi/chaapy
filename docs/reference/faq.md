# پرسش‌های پرتکرار

??? question "چرا با `pip install chaapy` نصب می‌کنم ولی `import chaapar` می‌نویسم؟"
    `chaapy` نام بسته در PyPI است و `chaapar` نام پکیج پایتون. هر دو دستور خط فرمان `chaapy` و `chaapar` هم کار می‌کنند.

??? question "sync را انتخاب کنم یا async؟"
    اگر با asyncio آشنا نیستید یا کتابخانه‌های sync (مثل ORMهای معمولی) به کار می‌برید، `Bot` با `run_polling(..., workers=4)` کاملاً کافی است. اگر بقیهٔ برنامه async است یا ترافیک خیلی زیادی دارید، `AsyncBot`. API هر دو یکی است؛ [مفاهیم پایه](../getting-started/concepts.md#choose) را ببینید.

??? question "ربات جواب نمی‌دهد. از کجا شروع کنم؟"
    1. لاگ‌ها را روشن کنید: `logging.basicConfig(level=logging.INFO)`؛ پیام `Start polling for bot @...` باید دیده شود.
    2. با `bot.get_webhook_info()` مطمئن شوید وب‌هوکی ثبت نیست (یا اگر هست، polling را خاموش کنید).
    3. ترتیب هندلرها را بررسی کنید: یک هندلر عمومی ممکن است زودتر پیام را بگیرد.
    4. هندلر را با [BotTester](../tools/testing.md) آفلاین امتحان کنید.

??? question "ربات در گروه پیام‌ها را نمی‌بیند یا نمی‌تواند حذف کند"
    ربات باید عضو گروه باشد. برای حذف پیام دیگران، سکوت و اخراج، آن را با دسترسی‌های لازم مدیر کنید. بدون دسترسی `Forbidden` می‌گیرید.

??? question "چطور به کاربری که ربات را استارت نکرده پیام بدهم؟"
    نمی‌شود؛ قانون چاپار است. کاربر باید یک بار به ربات پیام بدهد. در ارسال همگانی این کاربران در `result.forbidden` می‌آیند.

??? question "دکمهٔ شیشه‌ای بعد از کلیک در حالت انتظار می‌ماند"
    به کلیک جواب نداده‌اید. در هر هندلر `callback_query` یک بار `query.answer()` را صدا بزنید (حتی بدون متن).

??? question "چطور فرستندهٔ پیامی را که روی آن ریپلای شده بفهمم؟"
    چاپار در پیام فقط `reply_to` (شناسهٔ پیام) را می‌فرستد. اگر لازم است، پیام‌ها را خودتان (شناسه ← فرستنده) ذخیره کنید یا هدف را با آیدی در دستور بگیرید ([ربات مدیریت گروه](../tutorials/moderation-bot.md)).

??? question "چطور دکمه‌های یک پیام را بعد از کلیک بردارم؟"
    `edit_message` بدون `reply_markup` دکمه‌ها را دست‌نخورده می‌گذارد. یک هندلر انتهایی برای دکمه‌های کهنه بگذارید (`@dp.callback_query()` که فقط `query.answer("این دکمه دیگر فعال نیست")` کند)، یا پیام را حذف و پیام تازه بفرستید.

??? question "وضعیت FSM بعد از ری‌استارت از بین می‌رود"
    `MemoryStorage` پیش‌فرض در حافظه است. از `JSONFileStorage("fsm.json")` یا `RedisStorage` استفاده کنید ([FSM](../guide/fsm.md#redis)).

??? question "چطور یک کار زمان‌بندی‌شده (مثلاً هر روز ساعت ۹) اجرا کنم؟"
    chaapy زمان‌بند ندارد. در حالت async یک task در هوک startup بسازید که با `asyncio.sleep` منتظر بماند؛ در حالت sync یک thread. برای کارهای پیچیده‌تر از کتابخانه‌ای مثل APScheduler استفاده کنید و در آن با همان نمونهٔ `bot` پیام بفرستید.

??? question "می‌توانم چند ربات را با یک کد اجرا کنم؟"
    بله: `dp.run_polling(AsyncBot(T1), AsyncBot(T2))`. وضعیت FSM هر ربات جداست و در هندلر `bot` همان رباتی است که آپدیت را گرفت.

??? question "متدی که در chaapy نیست را چطور صدا بزنم؟"
    `bot.call("methodName", **params)` خروجی خام `result` را برمی‌گرداند.

??? question "چطور از proxy استفاده کنم؟"
    یک کلاینت httpx بسازید و بدهید: `Bot(TOKEN, client=httpx.Client(proxy="http://127.0.0.1:8080", timeout=30))` (برای async `httpx.AsyncClient`).

??? question "خطای `ValueError: callback_data is longer than 64 bytes`"
    حروف فارسی دو بایت‌اند. در `callback_data` فقط شناسه‌های کوتاه انگلیسی و عدد بگذارید؛ [CallbackData](../guide/keyboards.md#callbackdata) با prefix کوتاه کمک می‌کند.

??? question "چطور به این پروژه کمک کنم؟"
    مخزن [MPMortazavi/chaapy](https://github.com/MPMortazavi/chaapy) را ببینید: گزارش باگ، پیشنهاد و Pull Request خوش‌آمد است. برای اجرای تست‌ها: `pip install -e ".[dev]"` و `pytest`.
