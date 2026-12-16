# کلاینت Bot و متدها

`Bot` (همگام) و `AsyncBot` (ناهمگام) پل شما به Bot API چاپارند. هر دو یک API دارند؛ فرقشان فقط در این است که با `AsyncBot` نتیجه را `await` می‌کنید.

## ساختن کلاینت

=== "async"

    ```python
    import os
    from chaapar import AsyncBot

    bot = AsyncBot(
        os.environ["CHAAPAR_TOKEN"],
        timeout=30.0,              # مهلت HTTP هر درخواست (ثانیه)
        retry_on_rate_limit=True,  # با 429 خودکار صبر و تکرار کن
        max_retries=3,
        max_retry_after=120.0,     # بیشتر از این برای یک 429 صبر نکن
        use_bearer=True,           # توکن در هدر، نه در آدرس
    )
    ```

=== "sync"

    ```python
    import os
    from chaapar import Bot

    bot = Bot(
        os.environ["CHAAPAR_TOKEN"],
        timeout=30.0,              # مهلت HTTP هر درخواست (ثانیه)
        retry_on_rate_limit=True,  # با 429 خودکار صبر و تکرار کن
        max_retries=3,
        max_retry_after=120.0,     # بیشتر از این برای یک 429 صبر نکن
        use_bearer=True,           # توکن در هدر، نه در آدرس
    )
    ```

| پارامتر | پیش‌فرض | توضیح |
|---|---|---|
| `token` | — | توکن بات‌فادر؛ قالبش (`<bot_id>:<32 hex>`) همان‌جا بررسی می‌شود |
| `api_url` | `https://web.chaapar.ir` | آدرس سرور |
| `timeout` | `30.0` | مهلت HTTP؛ برای `getUpdates` مقدار `timeout` همان فراخوانی هم اضافه می‌شود |
| `retry_on_rate_limit` | `True` | با خطای 429 به اندازهٔ `retry_after` صبر و دوباره امتحان کن |
| `max_retries` | `3` | حداکثر تکرار برای 429 و خطای اتصال |
| `max_retry_after` | `120.0` | اگر سرور بیشتر از این صبر بخواهد (مثلاً سقف روزانه) خطا را بالا بده |
| `use_bearer` | `False` | توکن را در هدر `Authorization: Bearer` بفرست تا در لاگ‌های مسیر دیده نشود |
| `validate_token` | `True` | بررسی محلی قالب توکن |
| `client` | `None` | یک `httpx.Client` / `httpx.AsyncClient` آماده (مثلاً با proxy) |

`bot.id` شناسهٔ ربات را از روی توکن، بدون درخواست شبکه، می‌دهد.

### بستن اتصال

کلاینت یک اتصال HTTP نگه می‌دارد. `run_polling` / `start_polling` آن را در پایان می‌بندند؛ در اسکریپت‌ها از `with` استفاده کنید:

=== "async"

    ```python
    async with AsyncBot(TOKEN) as bot:
        await bot.send_message(chat_id=123, text="سلام")
    # یا: await bot.close()
    ```

=== "sync"

    ```python
    with Bot(TOKEN) as bot:
        bot.send_message(chat_id=123, text="سلام")
    # یا: bot.close()
    ```

اگر `client=` خودتان را داده باشید، `close()` آن را نمی‌بندد؛ مسئولیتش با خودتان است.

## همهٔ متدها در یک نگاه

| Bot API | متد پایتون | خروجی |
|---|---|---|
| getMe | `get_me()` | `BotInfo` |
| sendMessage | `send_message(chat_id \| user_id, text, reply_to, reply_markup)` | `Message` |
| sendPhoto | `send_photo(chat_id \| user_id, photo, caption, reply_to, reply_markup)` | `Message` |
| sendDocument | `send_document(chat_id \| user_id, document, document_name, caption, ...)` | `Message` |
| getFile | `get_file(file_id)` | `File` (با `file_path`) |
| downloadFile | `download(file, destination=None)` | `bytes` / `Path` / stream |
| forwardMessage | `forward_message(chat_id, from_chat_id, message_id)` | `Message` |
| sendChatAction | `send_chat_action(chat_id \| user_id, action, ttl)` | `ChatActionResult` |
| editMessage | `edit_message(chat_id, message_id, text, reply_markup)` (نام دیگر: `edit_message_text`) | `Message` |
| deleteMessage | `delete_message(chat_id, message_id)` | `bool` |
| getUpdates | `get_updates(offset, limit, timeout)` | `list[Update]` یا `ClearedUpdates` |
| setWebhook | `set_webhook(url, secret_token)` | `WebhookInfo` |
| deleteWebhook | `delete_webhook()` | `bool` |
| getWebhookInfo | `get_webhook_info()` | `WebhookInfo` |
| answerCallbackQuery | `answer_callback_query(callback_query_id, text, show_alert)` | `bool` |
| answerInlineQuery | `answer_inline_query(inline_query_id, results, cache_time, is_personal, next_offset)` | `bool` |
| getChat | `get_chat(chat_id)` | `Chat` (برای گروه و کانال با `bot_rights`، `privacy_mode`، `e2ee`) |
| banChatMember | `ban_chat_member(chat_id, user_id)` | `BanResult` |
| unbanChatMember | `unban_chat_member(chat_id, user_id)` | `BanResult` (با `was_banned`) |
| getChatBannedMembers | `get_chat_banned_members(chat_id, offset, limit)` | `ChatBannedMembers` |
| promoteChatMember | `promote_chat_member(chat_id, user_id, can_*=...)` / `demote_chat_member(...)` | `PromoteResult` |
| restrictChatMember | `restrict_chat_member(chat_id, user_id, mute, until)` | `RestrictResult` |
| setMyCommands | `set_my_commands([("start", "شروع"), ...])` | `bool` |
| getMyCommands | `get_my_commands()` | `list[BotCommand]` |
| deleteMyCommands | `delete_my_commands()` | `bool` |

متدی که بعداً به سرور اضافه شود و هنوز در chaapy نیست را با `call` صدا بزنید؛ خروجی خام `result` را می‌گیرید:

```python
raw = bot.call("someNewMethod", chat_id=123, flag=True)   # با AsyncBot: await bot.call(...)
```

!!! note "بیشتر وقت‌ها از میانبرها استفاده می‌کنید"
    داخل هندلرها معمولاً `message.answer(...)`، `message.reply(...)` یا `query.answer(...)` می‌نویسید که همین متدها را با `chat_id` درست صدا می‌زنند. [انواع و میانبرها](types.md) را ببینید.

## ارسال پیام

### `send_message`

مقصد را با `chat_id` (هر گفتگو) **یا** `user_id` (گفتگوی خصوصی با یک کاربر) بدهید. متن ۱ تا ۴۰۰۰ نویسه است.

=== "async"

    ```python
    sent = await bot.send_message(chat_id=123, text="سلام 👋")
    await bot.send_message(user_id=5, text="پیام خصوصی")
    await bot.send_message(123, "پاسخ", reply_to=sent.message_id)
    ```

=== "sync"

    ```python
    sent = bot.send_message(chat_id=123, text="سلام 👋")
    bot.send_message(user_id=5, text="پیام خصوصی")
    bot.send_message(123, "پاسخ", reply_to=sent.message_id)
    ```

!!! info "پاسخ ارسال کامل نیست"
    سرور در پاسخ `sendMessage` فقط `message_id` و `chat_id` را برمی‌گرداند. پس `sent.message_id` و `sent.chat.id` پر است ولی `sent.text` برابر `None` است. اگر متن را بعداً لازم دارید، خودتان نگهش دارید.

بدون `chat_id` و `user_id` خطای `ValueError` می‌گیرید، پیش از هر درخواستی.

### `send_photo` و `send_document`

```python
await bot.send_photo(123, "product.jpg", caption="تصویر محصول")
await bot.send_document(123, b"%PDF-1.4 ...", document_name="report.pdf")
await bot.send_photo(123, message.photo_file)                 # ارسال دوباره بدون آپلود
await bot.send_photo(123, "https://example.com/cat.jpg")      # سرور خودش دانلود می‌کند
```

ورودی فایل می‌تواند مسیر، `bytes`، stream باینری، `FSInputFile` / `BufferedInputFile`، `file_id`، شیء فایل یا لینک `http(s)://` باشد. همهٔ جزئیات و سقف‌ها در صفحهٔ [فایل‌ها](files.md).

### `forward_message`

```python
await bot.forward_message(chat_id=456, from_chat_id=123, message_id=789)
```

ربات باید در هر دو گفتگو عضو باشد. پیام رمزنگاری‌شدهٔ سرتاسری فوروارد نمی‌شود (`EncryptedMessageError`).

### `send_chat_action`

وضعیتی مثل «در حال نوشتن…» را برای `ttl` ثانیه (۱ تا ۳۰۰، پیش‌فرض سرور ۵) نشان می‌دهد:

```python
await bot.send_chat_action(123, "typing", ttl=10)
```

مقدارهای مجاز در `chaapar.types.ChatAction`: `typing`، `thinking`، `upload_photo`، `upload_document`، `upload_video`، `record_voice`، `upload_voice`، `record_video`، `find_location`. برای کارهای طولانی [ChatActionSender](../tools/chat-action.md) خودش اکشن را تکرار می‌کند.

## ویرایش و حذف

```python
await bot.edit_message(chat_id=123, message_id=sent.message_id, text="متن تازه")
await bot.delete_message(chat_id=123, message_id=sent.message_id)   # True
```

- ربات فقط پیام‌های **خودش** را ویرایش می‌کند.
- اگر `reply_markup` بدهید دکمه‌ها هم جایگزین می‌شوند؛ بدون آن، دکمه‌های قبلی پیام دست‌نخورده می‌مانند.
- `edit_message_text` نام دیگر همین متد است.

## دریافت آپدیت‌ها و وب‌هوک

این متدها را معمولاً Dispatcher برایتان صدا می‌زند، ولی گاهی مستقیم لازم‌اند:

```python
updates = await bot.get_updates(offset=last_id, limit=100, timeout=25)
info = await bot.get_webhook_info()        # WebhookInfo(url, pending_update_count, ...)
await bot.set_webhook("https://bot.example.com/hook", secret_token="s3cr3t")
await bot.delete_webhook()
```

!!! danger "offset در چاپار"
    `offset` برابر `update_id` **آخرین** آپدیت پردازش‌شده است، نه `update_id + 1`. با `offset=-1` صف خالی می‌شود و به‌جای فهرست یک `ClearedUpdates(cleared, resume_from)` برمی‌گردد. جزئیات در [نکته‌های مخصوص چاپار](../reference/chaapar-notes.md#offset).

## پاسخ به کلیک

```python
await bot.answer_callback_query(query.id, text="ثبت شد ✅", show_alert=False)
```

متن حداکثر ۲۰۰ نویسه است. در هندلر معمولاً `await query.answer("...")` می‌نویسید.

## پاسخ به پرس‌وجوی اینلاین

```python
from chaapar.types import InlineQueryResultArticle

await bot.answer_inline_query(
    query.id,
    [InlineQueryResultArticle(id="1", title="سلام!", input_message_content="سلام 👋")],
    cache_time=60,          # پیش‌فرض سرور ۳۰۰، حداکثر ۳۶۰۰
    is_personal=False,
    next_offset="20",       # برای «نتایج بیشتر»؛ حداکثر ۶۴ بایت
)
```

حداکثر ۵۰ نتیجه و فعلاً فقط نوع `article`. در هندلر معمولاً `await query.answer([...])` می‌نویسید؛ همه‌چیز در [حالت اینلاین](inline-mode.md).

## ویرایش و دکمه‌ها

`edit_message` بدون `reply_markup` دکمه‌های قبلی پیام را **دست‌نخورده** نگه می‌دارد؛ اگر `reply_markup` بفرستید، جای دکمه‌های قبلی را می‌گیرد.

## گفتگو و اعضا

=== "async"

    ```python
    from datetime import timedelta

    chat = await bot.get_chat(-100)                 # Chat با title، member_count، ...
    await bot.ban_chat_member(-100, user_id=42)
    result = await bot.unban_chat_member(-100, user_id=42)
    result.was_banned                               # پیش از این مسدود بود؟
    await bot.restrict_chat_member(-100, 42, mute=True, until=timedelta(hours=1))
    await bot.restrict_chat_member(-100, 42, mute=False)          # رفع سکوت
    await bot.promote_chat_member(-100, 42, can_delete_messages=True, can_pin_messages=True)
    await bot.demote_chat_member(-100, 42)
    ```

=== "sync"

    ```python
    from datetime import timedelta

    chat = bot.get_chat(-100)                 # Chat با title، member_count، ...
    bot.ban_chat_member(-100, user_id=42)
    result = bot.unban_chat_member(-100, user_id=42)
    result.was_banned                               # پیش از این مسدود بود؟
    bot.restrict_chat_member(-100, 42, mute=True, until=timedelta(hours=1))
    bot.restrict_chat_member(-100, 42, mute=False)          # رفع سکوت
    bot.promote_chat_member(-100, 42, can_delete_messages=True, can_pin_messages=True)
    bot.demote_chat_member(-100, 42)
    ```

- `until` عدد یونیکس، `datetime` (بدون منطقهٔ زمانی یعنی وقت محلی) یا `timedelta` (از الان) می‌گیرد.
- ban و restrict به دسترسی `can_restrict_members` نیاز دارند؛ وگرنه `Forbidden`.
- `unban_chat_member` برای کاربری که مسدود نیست هم موفق است؛ `was_banned` می‌گوید پیش از این فراخوانی مسدود بوده یا نه. کاربر خودکار به گفتگو برنمی‌گردد، فقط دوباره می‌تواند با لینک، دعوت یا درخواست عضو شود.
- `demote_chat_member` میانبر `promote_chat_member(..., moderator=False)` است.
- میانبرهای `chat.ban(user_id)`، `chat.unban(user_id)`، `chat.get_banned(offset, limit)`، `chat.mute(user_id, until=...)` و `chat.unmute(user_id)` هم هستند.
- ربات‌ها مدیر نمی‌شوند: `promote_chat_member` روی یک ربات خطای API می‌دهد. دسترسی‌های ربات را مدیران در برنامه تعیین می‌کنند و ربات با `get_chat(...).bot_rights` می‌خواندشان ([ربات در گروه و کانال](groups-channels.md)).

### فهرست مسدودها {#banned-members}

`get_chat_banned_members` (متد `getChatBannedMembers`) کاربران مسدود گروه یا کانال را برمی‌گرداند، **جدیدترین مسدودی اول**. ربات باید عضو گفتگو باشد و دسترسی `can_restrict_members` داشته باشد. `limit` از ۱ تا ۲۰۰ است (پیش‌فرض سرور ۱۰۰) و `offset` تعداد ردیف‌هایی است که رد می‌شوند (پیش‌فرض ۰).

=== "async"

    ```python
    page = await bot.get_chat_banned_members(-100, limit=50)
    print(page.total)                               # تعداد کل مسدودشدگان
    for member in page.members:
        print(member.user.id, member.user.username, member.banned_at_time)
        if member.banned_by is not None:            # برای مسدودی‌های قدیمی None است
            print("مسدودکننده:", member.banned_by.mention)

    # همهٔ صفحه‌ها
    offset = 0
    while True:
        page = await bot.get_chat_banned_members(-100, offset=offset, limit=200)
        ...
        if page.next_offset is None:
            break
        offset = page.next_offset
    ```

=== "sync"

    ```python
    page = bot.get_chat_banned_members(-100, limit=50)
    print(page.total)                               # تعداد کل مسدودشدگان
    for member in page.members:
        print(member.user.id, member.user.username, member.banned_at_time)
        if member.banned_by is not None:            # برای مسدودی‌های قدیمی None است
            print("مسدودکننده:", member.banned_by.mention)

    # همهٔ صفحه‌ها
    offset = 0
    while True:
        page = bot.get_chat_banned_members(-100, offset=offset, limit=200)
        ...
        if page.next_offset is None:
            break
        offset = page.next_offset
    ```

- خروجی `ChatBannedMembers` است با `chat_id`، `total`، `offset`، `limit`، `has_more` و `members`؛ `next_offset` وقتی `has_more` درست است `offset + len(members)` و در غیر این صورت `None` است.
- هر عضو یک `BannedMember` است: `user` (`id`، `username`، `name`، `is_bot`)، `banned_by` (همان شکل بدون `is_bot`؛ برای دادهٔ قدیمی `None`) و `banned_at` (زمان یونیکس، ثانیه؛ `banned_at_time` همان به صورت `datetime` در UTC).
- `limit` بیرون از ۱ تا ۲۰۰ را سرور با `BadRequest` رد می‌کند؛ ربات بدون عضویت یا بدون `can_restrict_members` خطای `Forbidden` می‌گیرد.

## دستورهای ربات

```python
await bot.set_my_commands([("start", "شروع ربات"), ("help", "راهنما")])
commands = await bot.get_my_commands()      # [BotCommand(command='start', ...), ...]
await bot.delete_my_commands()
```

`set_my_commands` کل فهرست را **جایگزین** می‌کند (حداکثر ۲۰ دستور، نام ۱ تا ۳۲ نویسه، توضیح ۳ تا ۶۴). ورودی می‌تواند تاپل، dict یا `BotCommand` باشد. برای ساختن خودکار فهرست از روی هندلرها [فهرست خودکار دستورها](../tools/commands.md) را ببینید.

## پشت صحنه: تلاش دوباره و 429 {#retries}

```mermaid
flowchart TD
    A["فراخوانی متد"] --> B["POST به سرور"]
    B --> C{"نتیجه"}
    C -- "ok: true" --> D(["خروجی تبدیل‌شده"])
    C -- "429 + retry_after" --> E{"retry_on_rate_limit و تکرار باقی‌مانده و retry_after ≤ max_retry_after؟"}
    E -- بله --> F["صبر به اندازهٔ retry_after"] --> B
    E -- خیر --> G(["TooManyRequests"])
    C -- "خطای اتصال پیش از رسیدن به سرور" --> H{"تکرار باقی‌مانده؟"}
    H -- بله --> I["صبر کوتاه (۲، ۴، ... تا ۱۰ ثانیه)"] --> B
    H -- خیر --> J(["ChaaparNetworkError"])
    C -- "خطای شبکه بعد از ارسال (مثلاً timeout خواندن)" --> J
    C -- "خطای دیگر" --> K(["BadRequest / Forbidden / ..."])
```

- **فقط وقتی تکرار می‌شود که امن باشد.** اگر اتصال اصلاً برقرار نشده باشد (`ConnectError`، `ConnectTimeout`) درخواست دوباره فرستاده می‌شود. ولی اگر درخواست ممکن است به سرور رسیده باشد (مثلاً timeout هنگام خواندن پاسخ)، chaapy **تکرار نمی‌کند** تا پیام تکراری نرود؛ `ChaaparNetworkError` می‌گیرید.
- اگر پاسخ 429 فیلد `retry_after` نداشته باشد (مثلاً از یک proxy)، هدر `Retry-After` خوانده می‌شود.
- سقف روزانه ممکن است چند ساعت صبر بخواهد؛ چون از `max_retry_after` بیشتر است، `TooManyRequests` با `e.limit == "daily"` بالا می‌آید.

## نکته‌ها و اشتباه‌های رایج

!!! tip "یک کلاینت، چند استفاده"
    یک نمونهٔ `Bot` / `AsyncBot` بسازید و همه‌جا از همان استفاده کنید؛ ساختن کلاینت تازه برای هر پیام اتصال HTTP را هدر می‌دهد.

??? question "چرا `sent.text` خالی است؟"
    چون سرور در پاسخ ارسال و ویرایش فقط شناسه‌ها را می‌فرستد (برای ویرایش `edited_at` هم). این رفتار سرور است، نه باگ.

??? question "چطور از proxy استفاده کنم؟"
    یک کلاینت httpx با تنظیمات دلخواه بسازید و بدهید: `AsyncBot(TOKEN, client=httpx.AsyncClient(proxy="http://...", timeout=30))`.

??? question "`ValueError: Either "chat_id" or "user_id" is required`"
    یکی از این دو را بدهید. برای گروه و کانال `chat_id` لازم است؛ `user_id` فقط گفتگوی خصوصی را هدف می‌گیرد.
