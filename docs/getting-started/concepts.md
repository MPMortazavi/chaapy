# مفاهیم پایه

پیش از رفتن سراغ جزئیات، خوب است تصویر کلی را ببینید: یک آپدیت از سرور چاپار چطور به تابع شما می‌رسد، sync و async چطور کنار هم زندگی می‌کنند و هندلر از کجا پارامترهایش را می‌گیرد.

## سه جزء اصلی

| جزء | کار | کجا |
|---|---|---|
| **کلاینت** (`Bot` / `AsyncBot`) | فراخوانی متدهای Bot API روی HTTP | [کلاینت Bot](../guide/bot.md) |
| **انواع** (`Message`، `CallbackQuery`، …) | تبدیل JSON سرور به شیء پایتون با میانبرهایی مثل `message.answer()` | [انواع و میانبرها](../guide/types.md) |
| **Dispatcher** و **Router** | گرفتن آپدیت‌ها، اجرای میدل‌ویرها و فیلترها و صدا زدن هندلر مناسب | [Dispatcher و Router](../guide/dispatcher.md) |

می‌توانید فقط از کلاینت استفاده کنید (مثلاً در یک اسکریپت اطلاع‌رسانی)، ولی برای ربات تعاملی Dispatcher کار را بسیار ساده‌تر می‌کند.

## یک API، دو دنیا

همهٔ متدهای Bot API فقط **یک بار** در `BaseBot` نوشته شده‌اند. هر متد درخواست را می‌سازد و به `_call` می‌دهد:

- در `Bot`، `_call` درخواست را **مسدودکننده** با `httpx.Client` می‌فرستد و نتیجه را برمی‌گرداند.
- در `AsyncBot`، `_call` یک **coroutine** است که با `httpx.AsyncClient` کار می‌کند؛ پس نتیجه را `await` می‌کنید.

به همین دلیل نام متدها، پارامترها و خروجی‌ها در هر دو دقیقاً یکی است و میانبرهای اشیا (`message.answer(...)`) هم با همان رباتی کار می‌کنند که آپدیت را گرفته است.

```mermaid
flowchart LR
    A["send_message(...)"] --> B["BaseBot: ساخت پارامترها"]
    B --> C{"کدام کلاینت؟"}
    C -- Bot --> D["httpx.Client (مسدودکننده)"]
    C -- AsyncBot --> E["httpx.AsyncClient (await)"]
    D --> F["Message"]
    E --> F
```

!!! warning "سبک هندلر را با نوع ربات یکی کنید"
    با `AsyncBot` هندلرها را `async def` بنویسید و متدها را `await` کنید؛ با `Bot` از `def` ساده استفاده کنید. اگر با `AsyncBot` یک هندلر `def` بنویسید، `message.answer(...)` فقط یک coroutine می‌سازد که هیچ‌وقت اجرا نمی‌شود، و هر کار طولانی در آن event loop را قفل می‌کند.

### کدام را انتخاب کنم؟ {#choose}

| | `Bot` (sync) | `AsyncBot` (async) |
|---|---|---|
| یادگیری | ساده‌تر، بدون `await` | نیاز به آشنایی با asyncio |
| هم‌زمانی | با thread: `run_polling(bot, workers=N)` | با task: هزاران آپدیت هم‌زمان با هزینهٔ کم |
| کتابخانه‌های دیگر | هر کتابخانهٔ معمولی (requests، ORMهای sync) | بهتر است کتابخانه‌های async (aiohttp، asyncpg، …) |
| وب‌هوک | WSGI بدون وابستگی (gunicorn، uWSGI) | aiohttp یا هر فریم‌ورک async |

برای ربات‌های کوچک و متوسط هر دو کاملاً کافی‌اند. اگر بقیهٔ برنامه‌تان async است، `AsyncBot` را بردارید.

## مسیر یک آپدیت

هر آپدیت چاپار دقیقاً یکی از `message`، `channel_post` (پست کانال)، `callback_query` یا `inline_query` (حالت اینلاین) را دارد و هر کدام observer هم‌نام خودش را در روتر دارد. Dispatcher آن را این‌طور جلو می‌برد:

```mermaid
flowchart TD
    U(["آپدیت از getUpdates یا وب‌هوک"]) --> P["تبدیل به Update و ساخت data (bot، state، event_chat، ...)"]
    P --> UO["dp.update.outer_middleware"]
    UO --> R["روتر: outer middleware رویداد (مثلاً dp.message.outer_middleware)"]
    R --> RF{"فیلترهای سطح روتر (router.message.filter)"}
    RF -- رد شد --> X(["این روتر و زیرروترهایش رد می‌شوند"])
    RF -- قبول --> HF{"فیلترهای هندلر، به ترتیب ثبت"}
    HF -- هیچ‌کدام --> S["زیرروترها به ترتیب include"]
    HF -- اولین هندلر منطبق --> M["inner middleware (روترهای والد، بعد همین روتر)"]
    M --> H["هندلر شما"]
    H -- SkipHandler --> HF
    S --> R
    H -. استثنا .-> E["هندلرهای خطا: @router.errors()"]
```

نکته‌های کلیدی این مسیر:

1. **اولین هندلر منطبق برنده است.** بعد از اجرای یک هندلر، بقیه امتحان نمی‌شوند؛ مگر هندلر `SkipHandler` را raise کند.
2. **outer middleware قبل از فیلترها** اجرا می‌شود و برای هر رویداد صدا زده می‌شود؛ **inner middleware بعد از فیلترها** و فقط وقتی یک هندلر انتخاب شد.
3. **فیلتر سطح روتر** اگر رد کند، کل آن شاخه (همراه زیرروترها) رد می‌شود؛ برای بخش‌های «فقط ادمین» عالی است.
4. اگر هیچ هندلری پیدا نشود، نتیجه `UNHANDLED` است و اتفاقی نمی‌افتد.
5. هر استثنا به هندلرهای خطا می‌رسد؛ اگر هیچ‌کدام آن را نگیرد، دوباره بالا می‌رود و لاگ می‌شود (polling متوقف نمی‌شود).

## تزریق وابستگی با نام پارامتر

هندلرها، فیلترها و هوک‌ها هر پارامتری را که **با نامش** در «data» موجود باشد می‌گیرند. اولین پارامتر همیشه خود رویداد است (`message` یا `query`) و بقیه اختیاری‌اند:

=== "async"

    ```python
    @dp.message(Command("whoami"))
    async def whoami(message, bot, state, event_chat, command):
        await message.answer(f"ربات {bot.id} · چت {event_chat.id} · دستور {command.command}")
    ```

=== "sync"

    ```python
    @dp.message(Command("whoami"))
    def whoami(message, bot, state, event_chat, command):
        message.answer(f"ربات {bot.id} · چت {event_chat.id} · دستور {command.command}")
    ```

نام‌هایی که همیشه در دسترس‌اند:

| نام | چیست |
|---|---|
| `bot` | رباتی که آپدیت را گرفت (`Bot` یا `AsyncBot`) |
| `dispatcher` | خود Dispatcher |
| `event_update` | کل `Update` |
| `event_from_user` | فرستنده (`User`) یا `None` |
| `event_chat` | گفتگو (`Chat`) یا `None` |
| `bot_username` | نام کاربری ربات (از `getMe` هنگام شروع) |
| `state` | کانتکست FSM: `FSMContext` (async) یا `SyncFSMContext` (sync) |
| `raw_state` | نام وضعیت فعلی FSM به‌صورت رشته یا `None` |
| `event_router` | روتری که هندلر در آن است |
| `handler` | شیء `HandlerObject` (با `flags`) |

به این‌ها اضافه کنید:

- **مقدارهای فیلترها**: `Command` مقدار `command` را می‌دهد، `CallbackData.filter()` مقدار `callback_data`، `HasLink` مقدار `links`، `F....as_("name")` همان `name` و…
- **workflow data**: هر چیزی که با `Dispatcher(config=...)` یا `dp["db"] = db` بگذارید.
- **میدل‌ویرها**: هر کلیدی که میدل‌ویر در `data` بنویسد.

!!! tip "پارامتری که نمی‌خواهید را ننویسید"
    chaapy امضای تابع را می‌خواند و فقط پارامترهایی را می‌فرستد که تعریف کرده‌اید. اگر تابع `**kwargs` بگیرد، همهٔ data را می‌گیرد. نام اشتباه (مثلاً `stat` به‌جای `state`) خطا نمی‌دهد ولی مقدار هم نمی‌گیرد؛ پس برای پارامترهایی که ممکن است نباشند مقدار پیش‌فرض بگذارید.

## نگاهی به آنچه سرور می‌فرستد

آپدیت خام چاپار این شکلی است و chaapy آن را به اشیای پایتون تبدیل می‌کند (`from` به `from_user` تغییر نام می‌دهد چون `from` کلمهٔ رزرو پایتون است):

```json
{
  "update_id": 3658000000000001,
  "message": {
    "message_id": 3658000000000001,
    "from": {"id": 5, "username": "aydin", "name": "Aydin"},
    "chat": {"id": 3658000000000000, "type": "private", "title": "@aydin"},
    "date": 1771000000,
    "text": "سلام"
  }
}
```

```python
message.from_user.id      # 5
message.chat.type         # "private"
message.text              # "سلام"
message.content_type      # "text"
```

## قدم بعدی

- [کلاینت Bot و متدها](../guide/bot.md)
- [Dispatcher و Router](../guide/dispatcher.md)
