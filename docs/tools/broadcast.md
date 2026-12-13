# ارسال همگانی (Broadcast)

فرستادن یک اطلاعیه به هزاران کاربر با یک حلقهٔ ساده دردسر دارد: سقف نرخ سرور، کاربرانی که ربات را بسته‌اند، قطع شدن وسط کار. `broadcast` همهٔ این‌ها را مدیریت می‌کند و نتیجهٔ هر چت را جدا نگه می‌دارد.

## ساده‌ترین شکل

=== "async"

    ```python
    from chaapar.utils import broadcast

    result = await broadcast(bot, user_ids, "اطلاعیهٔ جدید 📢", rate=10, concurrency=4)
    print(result)              # <BroadcastResult total=... ok=... forbidden=... failed=... not_sent=...>
    for user_id in result.forbidden:
        db.deactivate(user_id) # ربات را بسته‌اند
    ```

=== "sync"

    ```python
    from chaapar.utils import broadcast

    result = broadcast(bot, user_ids, "اطلاعیهٔ جدید 📢", rate=10, concurrency=4)
    print(result)              # <BroadcastResult total=... ok=... forbidden=... failed=... not_sent=...>
    for user_id in result.forbidden:
        db.deactivate(user_id) # ربات را بسته‌اند
    ```

با `Bot` در چند thread اجرا می‌شود و نتیجه را برمی‌گرداند؛ با `AsyncBot` همان فراخوانی را `await` کنید (task‌ها در همان event loop).

نمونهٔ قابل اجرا بدون شبکه:

```python
from chaapar.testing import MockBot
from chaapar.utils import broadcast

bot = MockBot()                                   # در برنامهٔ واقعی: Bot(TOKEN)
bot.queue_error("sendMessage", 403, "user has not started the bot")

result = broadcast(bot, [11, 12, 13], "اطلاعیهٔ جدید 📢", rate=10, concurrency=4)
print(result)                                     # <BroadcastResult total=3 ok=2 forbidden=1 failed=0 not_sent=0>
assert len(result.ok) == 2 and len(result.forbidden) == 1
```

## پارامترها

| پارامتر | پیش‌فرض | توضیح |
|---|---|---|
| `chat_ids` | — | شناسه‌های مقصد؛ تکراری‌ها یک بار فرستاده می‌شوند |
| `text` | — | متن پیام (با `reply_markup` اختیاری)؛ یا به‌جایش `send=` |
| `send` | `None` | `send(bot, chat_id)` برای هر فراخوانی دیگر (عکس، فوروارد، …)؛ sync یا async مطابق ربات |
| `by` | `"chat_id"` | `"user_id"` برای هدف‌گیری کاربر به‌جای گفتگو |
| `rate` | `10.0` | حداکثر شروع ارسال در ثانیه برای کل کار (`None` = بدون سقف) |
| `concurrency` | `4` | تعداد ارسال هم‌زمان |
| `max_retries` | `3` | تکرار همان چت پس از 429 |
| `max_wait` | `300.0` | بیشترین صبر قابل قبول برای یک 429؛ بیشتر از این یعنی توقف |
| `skip` | `()` | شناسه‌هایی که رد می‌شوند (برای ادامهٔ کار قطع‌شده) |
| `on_result` | `None` | بلافاصله بعد از هر چت با `ChatResult` صدا زده می‌شود |
| `on_progress` | `None` | گزارش پیشرفت با `BroadcastProgress` (`total`، `done`، `ok`، `forbidden`، `failed`، `remaining`) |
| `progress_interval` | `1.0` | حداکثر هر چند ثانیه یک بار `on_progress` |

## هر نوع پیامی، با پیشرفت و لغو

```python
from chaapar.testing import MockBot
from chaapar.utils import Broadcast

bot = MockBot()
job = Broadcast(
    bot, range(20),
    send=lambda b, chat_id: b.send_message(chat_id, "🎁 کد: SALE"),
    rate=None,
    on_progress=lambda p: print(f"{p.done}/{p.total}"),
    progress_interval=2,
)
result = job.run()             # job.cancel() از هر thread یا task دیگری متوقفش می‌کند
assert result.completed
```

## نتیجه

`BroadcastResult`:

| ویژگی | توضیح |
|---|---|
| `ok` | چت‌هایی که پیام گرفتند |
| `forbidden` | 403: ربات را بسته‌اند، استارت نکرده‌اند یا ربات عضو نیست؛ **دوباره امتحان نمی‌شود** |
| `failed` | هر خطای دیگر |
| `not_sent` | هیچ‌وقت امتحان نشد (لغو یا توقف) |
| `skipped` | در `skip` بود |
| `results[chat_id]` | `ChatResult` با `status`، `result`، `error` و `attempts` |
| `total`، `completed`، `cancelled`، `stop_error`، `elapsed` | جمع، همه امتحان شدند؟، لغو شد؟، 429 متوقف‌کننده، مدت (ثانیه) |

## ادامهٔ کار قطع‌شده

`on_result` بعد از **هر** چت صدا زده می‌شود تا پیشرفت را ذخیره کنید. اگر برنامه وسط کار بسته شد، اجرای بعدی با `skip=` همان‌ها را رد می‌کند:

```python
from chaapar.testing import MockBot
from chaapar.utils import broadcast

bot = MockBot()
done = {11, 12}                                   # مثلاً از فایل یا دیتابیس، از اجرای قطع‌شدهٔ قبلی
result = broadcast(bot, [11, 12, 13, 14], "اطلاعیه", rate=None, skip=done,
                   on_result=lambda r: done.add(r.chat_id))
assert result.skipped == [11, 12] and result.ok == [13, 14] and done == {11, 12, 13, 14}
```

## پشت صحنه: 429 و سقف روزانه

```mermaid
flowchart TD
    A["ارسال به یک چت"] --> B{"نتیجه"}
    B -- ok --> OK(["ok"])
    B -- 403 --> F(["forbidden (نهایی)"])
    B -- "429 با retry_after ≤ max_wait" --> P["همهٔ کارگرها retry_after صبر می‌کنند"] --> A
    B -- "429 روزانه یا بیشتر از max_wait" --> S(["توقف کل کار: بقیه not_sent و stop_error پر می‌شود"])
    B -- "خطای دیگر" --> E(["failed"])
```

- `rate` یک سقف **سراسری** است، نه برای هر کارگر؛ پس `concurrency` بالا از سقف رد نمی‌شود.
- با 429 همهٔ کارگرها با هم مکث می‌کنند (نه فقط یکی)، چون سقف برای کل ربات است.
- کلاینت خودش هم 429 را تکرار می‌کند؛ Broadcast این تکرارها را هماهنگ می‌کند.

!!! tip "سقف سرور را بشناسید"
    چاپار می‌تواند برای هر ربات سقف دقیقه‌ای و روزانه بگذارد و هر فراخوانی (حتی `getUpdates`) یک واحد حساب می‌شود. اگر سقف ربات شما مثلاً ۳۰ در دقیقه است، `rate=0.5` بگذارید تا اصلاً به 429 نخورید.

## ارسال از داخل ربات

اطلاعیه را از یک دستور ادمین بفرستید و هندلر را معطل نکنید:

=== "async"

    ```python
    import asyncio
    from chaapar.utils import broadcast

    @dp.message(Command("announce"), FromUser(ADMINS))
    async def announce(message, command, bot, db):
        users = await db.active_user_ids()
        await message.answer(f"ارسال به {len(users)} کاربر شروع شد…")

        async def run():
            result = await broadcast(bot, users, command.args, rate=5)
            await message.answer(f"تمام شد ✅ {len(result.ok)} موفق، {len(result.forbidden)} بسته")

        asyncio.create_task(run())
    ```

=== "sync"

    ```python
    import threading
    from chaapar.utils import broadcast

    @dp.message(Command("announce"), FromUser(ADMINS))
    def announce(message, command, bot, db):
        users = db.active_user_ids()
        message.answer(f"ارسال به {len(users)} کاربر شروع شد…")

        def run():
            result = broadcast(bot, users, command.args, rate=5)
            message.answer(f"تمام شد ✅ {len(result.ok)} موفق، {len(result.forbidden)} بسته")

        threading.Thread(target=run, daemon=True).start()
    ```

!!! warning "callbackها را سبک نگه دارید"
    خطای داخل `on_progress` و `on_result` فقط لاگ می‌شود و ارسال را متوقف نمی‌کند. `on_result` بعد از هر ارسال صدا زده می‌شود، پس کار سنگین در آن کل broadcast را کند می‌کند. با `AsyncBot` هر دو می‌توانند async باشند؛ با `Bot` باید sync باشند.
