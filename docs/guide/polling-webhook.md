# Polling و وب‌هوک

ربات دو راه برای گرفتن آپدیت دارد:

| | Long polling | وب‌هوک |
|---|---|---|
| چطور | ربات مدام `getUpdates` را صدا می‌زند | سرور چاپار هر آپدیت را به آدرس شما POST می‌کند |
| نیازمندی | هیچ؛ حتی پشت NAT روی لپ‌تاپ | آدرس HTTPS عمومی |
| تأخیر | بسیار کم (long poll تا ۲۵ ثانیه منتظر می‌ماند) | فوری |
| از دست رفتن آپدیت | ندارد؛ صف سرور می‌ماند | تحویل **یک‌باره** با مهلت ۴ ثانیه؛ اگر سرورتان در دسترس نباشد، از `getUpdates` قابل گرفتن است |
| مناسب | توسعه، بیشتر ربات‌ها | سرورهای وب موجود، serverless، مقیاس زیاد |

!!! danger "هر دو با هم فعال‌اند"
    در چاپار ثبت وب‌هوک `getUpdates` را **غیرفعال نمی‌کند**. اگر هر دو را اجرا کنید، هر آپدیت را دو بار پردازش می‌کنید. هنگام رفتن به polling، `delete_webhook()` را صدا بزنید.

## Long polling

=== "async"

    ```python
    dp.run_polling(
        AsyncBot(TOKEN),
        polling_timeout=25,       # حداکثر انتظار هر getUpdates (سقف سرور: ۲۵)
        limit=100,                # حداکثر آپدیت در هر درخواست (۱ تا ۱۰۰)
        skip_updates=False,       # True: صف قبلی را دور بریز
        handle_as_tasks=True,     # پردازش هم‌زمان (به ترتیب در هر گفتگو)
        close_bot_session=True,   # بستن اتصال در پایان
    )
    ```

=== "sync"

    ```python
    dp.run_polling(
        Bot(TOKEN),
        polling_timeout=25,       # حداکثر انتظار هر getUpdates (سقف سرور: ۲۵)
        limit=100,                # حداکثر آپدیت در هر درخواست (۱ تا ۱۰۰)
        skip_updates=False,       # True: صف قبلی را دور بریز
        workers=4,                # تعداد thread پردازش (به ترتیب در هر گفتگو)
        close_bot_session=True,   # بستن اتصال در پایان
    )
    ```

- `run_polling` تا Ctrl+C (یا SIGTERM در حالت async) اجرا می‌شود و بعد هوک‌های shutdown را اجرا و اتصال و storage را می‌بندد.
- آرگومان‌های کلیدواژه‌ای اضافه به‌عنوان workflow data به هندلرها می‌رسند.
- `skip_updates=True` صف را با `getUpdates(offset=-1)` خالی می‌کند؛ پیام‌هایی که وقتی ربات خاموش بود رسیده‌اند پردازش نمی‌شوند.

### داخل یک برنامهٔ async موجود

اگر event loop خودتان را دارید، `start_polling` را `await` کنید و برای توقف `stop_polling()`:

```python
async def main():
    bot = AsyncBot(TOKEN)
    polling = asyncio.create_task(dp.start_polling(bot))
    ...                              # کارهای دیگر برنامه
    await dp.stop_polling()
    await polling
```

`dp.stop()` از هر thread دیگری هم polling (sync یا async) را متوقف می‌کند.

### پشت صحنه

```mermaid
flowchart TD
    S(["شروع"]) --> M["getMe و اجرای هوک‌های startup"]
    M --> K{"skip_updates؟"}
    K -- بله --> C["getUpdates(offset=-1) → offset = resume_from"]
    K -- خیر --> L
    C --> L["getUpdates(offset, limit, timeout)"]
    L --> U["برای هر آپدیت: offset = update_id و ارسال به صف گفتگو"]
    U --> L
    L -- "429" --> W["صبر retry_after"] --> L
    L -- "خطای شبکه/API" --> B["صبر ۱، ۲، ۴ … تا ۳۰ ثانیه"] --> L
    L -- "401" --> X(["توقف با Unauthorized"])
```

`offset` در چاپار `update_id` **آخرین** آپدیت پردازش‌شده است (نه `+1`)؛ chaapy این را خودش مدیریت می‌کند. آپدیت بدشکلی که `update_id` دارد هم offset را جلو می‌برد تا صف گیر نکند.

## وب‌هوک

### ثبت و حذف

```python
await bot.set_webhook("https://bot.example.com/chaapar", secret_token="یک-راز-طولانی")
print(await bot.get_webhook_info())        # url، pending_update_count
await bot.delete_webhook()
```

آدرس حداکثر ۵۰۰ و راز حداکثر ۱۲۸ نویسه است. **همیشه** `secret_token` بگذارید: سرور آن را در هدر `X-Chaapar-Secret` می‌فرستد و chaapy درخواست‌های بدون راز درست را رد می‌کند (مقایسه در زمان ثابت).

### aiohttp (برای AsyncBot) {#aiohttp}

```bash
pip install "chaapy[aiohttp]"
```

```python title="webhook_app.py"
import os
from aiohttp import web
from chaapar import AsyncBot, Dispatcher
from chaapar.webhook.aiohttp_server import SimpleRequestHandler, setup_application

TOKEN = os.environ["CHAAPAR_TOKEN"]
SECRET = os.environ["CHAAPAR_SECRET"]

dp = Dispatcher()
bot = AsyncBot(TOKEN)
# ... هندلرها

app = web.Application()
SimpleRequestHandler(dp, bot, secret_token=SECRET).register(app, path="/chaapar")   # (1)!
setup_application(app, dp, bot=bot,
                  webhook_url="https://bot.example.com/chaapar", secret_token=SECRET)  # (2)!
web.run_app(app, port=8080)
```

1. مسیر POST را ثبت می‌کند، راز را بررسی می‌کند (401 برای راز اشتباه، 400 برای JSON خراب)، فوراً `{"ok": true}` جواب می‌دهد و آپدیت را در پس‌زمینه پردازش می‌کند.
2. هنگام شروع: `getMe`، `setWebhook` (اگر `webhook_url` بدهید) و هوک‌های startup. هنگام خاموشی: هوک‌های shutdown، بستن اتصال و storage. اگر `webhook_url` ندهید، وب‌هوک را جای دیگری ثبت کنید.

`SimpleRequestHandler(..., handle_in_background=False)` آپدیت را پیش از پاسخ دادن پردازش می‌کند؛ فقط وقتی هندلرها خیلی سریع‌اند (کمتر از ۴ ثانیه). آرگومان‌های اضافه به هندلرها تزریق می‌شوند.

### WSGI (برای Bot، بدون وابستگی) {#wsgi}

```python title="wsgi_app.py"
import os
from chaapar import Bot, Dispatcher
from chaapar.webhook import make_wsgi_app

dp = Dispatcher()
bot = Bot(os.environ["CHAAPAR_TOKEN"])
# ... هندلرها

app = make_wsgi_app(dp, bot, secret_token=os.environ["CHAAPAR_SECRET"], path="/chaapar", workers=4)

if __name__ == "__main__":                     # فقط برای آزمایش محلی
    from wsgiref.simple_server import make_server
    make_server("0.0.0.0", 8080, app).serve_forever()
```

```bash
gunicorn wsgi_app:app --bind 0.0.0.0:8080
```

- پاسخ فوری `200 {"ok":true}` است و آپدیت در یک thread pool با `workers` thread پردازش می‌شود (به ترتیب در هر گفتگو).
- مسیر دیگر 404، متد غیر POST 405، راز اشتباه 401 و JSON خراب 400 می‌گیرد.
- اولین آپدیت `getMe` را صدا می‌زند (برای بررسی `@mention` دستورها).
- این اپ **وب‌هوک را ثبت نمی‌کند و هوک‌های startup را اجرا نمی‌کند**؛ `bot.set_webhook(...)` را یک بار از یک اسکریپت جدا صدا بزنید.

!!! tip "چند پروسه در gunicorn"
    هر پروسهٔ worker gunicorn Dispatcher و storage خودش را دارد. با `MemoryStorage`، وضعیت FSM بین پروسه‌ها مشترک نیست و ترتیب هر گفتگو هم فقط درون یک پروسه تضمین می‌شود. یک پروسه با چند thread (`--workers 1`) یا storage مشترک مثل Redis انتخاب کنید.

### هر فریم‌ورک دیگر

هستهٔ همهٔ این‌ها یک فراخوانی است:

```python
await dp.feed_webhook_update(bot, body, headers, secret_token=SECRET)   # PermissionError برای راز اشتباه
```

=== "FastAPI (async)"

    ```python
    from contextlib import asynccontextmanager
    from fastapi import FastAPI, Request, Response
    from chaapar import AsyncBot, Dispatcher
    from chaapar.dispatcher.ordering import AsyncChatSequencer, raw_order_key

    dp = Dispatcher()
    bot = AsyncBot(TOKEN)
    sequencer = AsyncChatSequencer()          # (1)!

    @asynccontextmanager
    async def lifespan(app):
        await dp.prepare(bot)                 # getMe
        await bot.set_webhook(WEBHOOK_URL, secret_token=SECRET)
        await dp.emit_startup({**dp.workflow_data, "bot": bot, "bots": (bot,), "dispatcher": dp})
        yield
        await sequencer.wait()
        await dp.emit_shutdown({**dp.workflow_data, "bot": bot, "bots": (bot,), "dispatcher": dp})
        await bot.close()

    app = FastAPI(lifespan=lifespan)

    @app.post("/chaapar")
    async def chaapar_webhook(request: Request):
        if not dp.check_webhook_secret(request.headers, SECRET):
            return Response(status_code=401)
        payload = await request.json()
        sequencer.submit(raw_order_key(bot, payload), lambda: dp.feed_update(bot, payload))   # (2)!
        return {"ok": True}
    ```

    1. همان صف‌بندی‌ای که وب‌هوک aiohttp به کار می‌برد: گفتگوهای مختلف هم‌زمان، یک گفتگو به ترتیب.
    2. پردازش در پس‌زمینه تا پاسخ در مهلت ۴ ثانیه برگردد. خطاهای پردازش لاگ می‌شوند.

=== "Flask (sync)"

    ```python
    from flask import Flask
    from chaapar import Bot, Dispatcher
    from chaapar.webhook import make_wsgi_app

    dp = Dispatcher()
    bot = Bot(TOKEN)
    chaapar_app = make_wsgi_app(dp, bot, secret_token=SECRET, path="/chaapar")

    flask_app = Flask(__name__)
    flask_wsgi = flask_app.wsgi_app

    def combined(environ, start_response):          # (1)!
        if environ.get("PATH_INFO") == "/chaapar":
            return chaapar_app(environ, start_response)
        return flask_wsgi(environ, start_response)

    flask_app.wsgi_app = combined
    ```

    1. درخواست‌های `/chaapar` به اپ آمادهٔ chaapy می‌رسند (بررسی راز، پاسخ فوری و پردازش پس‌زمینه) و بقیه به Flask. در Django هم می‌شود همین کار را در فایل `wsgi.py` کرد.

## بدنهٔ وب‌هوک سبک‌تر است {#webhook-payload}

بدنهٔ وب‌هوک چاپار از `getUpdates` کمتر فیلد دارد:

- `chat` فقط `id` دارد (`type` و `title` نمی‌آید)؛
- فیلدهای `photo`، `document`، `location`، `reply_to` و `forward_from` در آن نیست.

پیامدها:

- فیلترهای نوع چت (`IsPrivate`، `IsGroup`، `ChatTypeFilter`) با وب‌هوک **همیشه رد می‌کنند**.
- `IsReply`، `IsForwarded` و `IsLocation` هم منطبق نمی‌شوند.
- برای جزئیات گفتگو `await message.chat.get_info()` (همان `getChat`) را صدا بزنید.

اگر این فیلدها برایتان حیاتی‌اند، polling را انتخاب کنید.

## انتخاب در عمل

- **شروع کار و بیشتر ربات‌ها:** polling. ساده، بی‌نیاز به دامنه و گواهی، و چیزی از دست نمی‌رود.
- **وقتی سرور وب دارید** (مثلاً سایت فروشگاه با FastAPI یا Django): وب‌هوک روی همان سرور.
- **چند ربات روی یک سرور:** `run_polling(bot1, bot2, ...)` یا یک مسیر وب‌هوک برای هر ربات.
