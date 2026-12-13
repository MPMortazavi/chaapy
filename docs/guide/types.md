# انواع و میانبرها

هر JSON که از سرور می‌رسد به یک شیء پایتون (dataclass) تبدیل می‌شود. این اشیا به رباتی که آن‌ها را گرفته **وصل‌اند**، پس می‌توانید مستقیم بنویسید `message.answer(...)`.

همه از `chaapar.types` در دسترس‌اند:

```python
from chaapar.types import Message, CallbackQuery, Chat, User, Update, ChatType, ContentType, ChatAction
```

## `Update`

| فیلد / ویژگی | توضیح |
|---|---|
| `update_id` | شناسهٔ صعودی آپدیت |
| `message` | `Message` یا `None` |
| `callback_query` | `CallbackQuery` یا `None` |
| `event_type` | `"message"`، `"callback_query"` یا `"unknown"` |
| `event` | خود پیام یا کلیک |
| `from_user` / `chat` | فرستنده و گفتگوی رویداد (برای کلیک، گفتگوی پیامِ دکمه) |

## `Message`

| فیلد | توضیح |
|---|---|
| `message_id`، `chat`، `from_user`، `date` | شناسه، گفتگو، فرستنده، زمان یونیکس |
| `text` | متن پیام؛ **خالی هیچ‌وقت `""` نیست**، `None` است |
| `caption` | کپشن عکس یا فایل (یا `None`) |
| `photo_file`، `document_file`، `video`، `voice`، `audio`، `media` | [اشیای فایل](files.md) |
| `location` | `Location` با `lat`/`lng` (و نام‌های `latitude`/`longitude`) |
| `reply_to` | شناسهٔ پیامی که به آن پاسخ داده شده؛ اگر پاسخ نباشد `None` |
| `forward_from` | `ForwardFrom(id, chat_id, message_id)` برای پیام فورواردی |
| `edited_at` | زمان ویرایش، برای پیام ویرایش‌شده |
| `text_encrypted` | `True` یعنی پیام رمزنگاری سرتاسری است و متن ندارد |
| `media_type` | `photo` / `document` / `video` / `voice` / `audio` / `album` |
| `reply_markup` | دکمه‌های پیام به‌صورت dict خام |

ویژگی‌های کمکی:

```python
message.chat_id          # همان message.chat.id
message.date_time        # datetime با منطقهٔ زمانی UTC یا None
message.content_type     # "text" / "photo" / "document" / "location" / "album" / "encrypted" / "unknown"
message.is_command       # متن با "/" شروع می‌شود
message.get_command()    # "/start@my_bot"   و   get_command(pure=True) -> "start"
message.get_args()       # متن بعد از دستور، یا ""
message.is_reply         # reply_to دارد
message.is_forwarded     # forward_from دارد
message.file             # فایل اصلی پیام (عکس، فایل، اولین آیتم آلبوم) یا None
```

### میانبرهای `Message`

| میانبر | معادل |
|---|---|
| `answer(text, reply_markup=None)` | `send_message` در همان گفتگو |
| `reply(text, reply_markup=None)` | `send_message` با `reply_to` همین پیام |
| `answer_photo(photo, caption=None)` / `reply_photo(...)` | `send_photo` |
| `answer_document(document, caption=None, document_name=...)` / `reply_document(...)` | `send_document` |
| `answer_chat_action(action="typing", ttl=None)` | `send_chat_action` |
| `edit_text(text, reply_markup=None)` | `edit_message` (فقط پیام خود ربات) |
| `delete()` | `delete_message` |
| `forward(chat_id)` | `forward_message` به گفتگوی دیگر |
| `download(destination=None)` | `bot.download(message.file, ...)` |

=== "async"

    ```python
    @dp.message(F.text == "منو")
    async def menu(message):
        sent = await message.answer("یک لحظه…")
        await sent.edit_text("منوی اصلی ✅")        # sent به ربات وصل است
        await message.answer_chat_action("typing")
        await message.reply("این پاسخ به پیام شماست")
    ```

=== "sync"

    ```python
    @dp.message(F.text == "منو")
    def menu(message):
        sent = message.answer("یک لحظه…")
        sent.edit_text("منوی اصلی ✅")        # sent به ربات وصل است
        message.answer_chat_action("typing")
        message.reply("این پاسخ به پیام شماست")
    ```

!!! note "کپشن و متن"
    برای عکس و فایل، سرور کپشن را هم در `text` و هم در `caption` می‌فرستد. کپشن را از `message.caption` بخوانید؛ برای پیام بدون رسانه `caption` همیشه `None` است.

## `CallbackQuery`

کلیک روی دکمهٔ شیشه‌ای با `callback_data`:

| فیلد | توضیح |
|---|---|
| `id` | شناسهٔ کلیک (همیشه رشته) |
| `from_user` | کسی که کلیک کرد |
| `message` | پیامِ دکمه؛ **فقط `message_id` و `chat` دارد** |
| `data` | همان `callback_data` دکمه |

```python
await query.answer()                               # بدون متن
await query.answer("ذخیره شد", show_alert=True)   # پنجرهٔ هشدار
await query.message.edit_text("انتخاب شد ✅")      # ویرایش پیامِ دکمه
```

!!! warning "متن پیامِ دکمه در کلیک نیست"
    `query.message.text` همیشه `None` است چون سرور فقط شناسه‌ها را می‌فرستد. اگر لازمش دارید، اطلاعات را در `callback_data` یا FSM نگه دارید.

## `Chat` و `User`

```python
chat.id, chat.type, chat.title        # type: "private" / "group" / "channel"
chat.is_private
user.id, user.username, user.name
user.mention                          # "@username" یا نام یا شناسه
```

میانبرهای `Chat`: `send_message(text)`، `send_action(action)`، `get_info()` (همان `getChat`)، `ban(user_id)`، `unban(user_id)`، `mute(user_id, until=None)` و `unmute(user_id)`.

!!! info "بدنهٔ وب‌هوک سبک‌تر است"
    در وب‌هوک، `chat` فقط `id` دارد (`type` و `title` نمی‌آید). برای جزئیات `await chat.get_info()` را صدا بزنید. فیلترهای نوع چت مثل `IsPrivate` روی چنین پیامی هیچ‌وقت منطبق نمی‌شوند؛ [Polling و وب‌هوک](polling-webhook.md#webhook-payload) را ببینید.

## خروجی متدها

| کلاس | از کجا | فیلدها |
|---|---|---|
| `BotInfo` | `get_me()` | `id`، `username`، `name` |
| `ChatActionResult` | `send_chat_action()` | `chat_id`، `action`، `expires_at`، `ok` |
| `WebhookInfo` | `set_webhook()` / `get_webhook_info()` | `url`، `has_custom_certificate`، `pending_update_count` |
| `BanResult` | ban / unban | `chat_id`، `user_id`، `banned` |
| `PromoteResult` | promote / demote | `chat_id`، `user_id`، `moderator`، `can_*` |
| `RestrictResult` | `restrict_chat_member()` | `chat_id`، `user_id`، `muted`، `until` |
| `BotCommand` | `get_my_commands()` | `command`، `description` |
| `ClearedUpdates` | `get_updates(offset=-1)` | `cleared`، `resume_from` |

## ثابت‌ها

```python
from chaapar.types import ChatType, ContentType, ChatAction

ChatType.PRIVATE, ChatType.GROUP, ChatType.CHANNEL
ContentType.TEXT, ContentType.PHOTO, ContentType.DOCUMENT, ContentType.LOCATION,
ContentType.ALBUM, ContentType.ENCRYPTED, ContentType.UNKNOWN
ChatAction.TYPING, ChatAction.UPLOAD_PHOTO, ...  # و ChatAction.ALL
```

## پشت صحنه

- **فیلدهای ناشناخته از بین نمی‌روند.** اگر سرور فیلد تازه‌ای اضافه کند، در `obj.extra` (یک dict) نگه داشته می‌شود و نسخه‌های قدیمی کتابخانه نمی‌شکنند.
- **اتصال به ربات.** هر شیئی که از ربات آمده با `obj.bot` به آن دسترسی دارد. شیئی که خودتان ساخته‌اید وصل نیست و میانبرهایش `RuntimeError` می‌دهند؛ با `obj.as_(bot)` وصلش کنید.
- `to_dict()` شیء را به dict برمی‌گرداند (فیلدهای `None` حذف می‌شوند).
- `reply_to=0` سرور (یعنی «پاسخ نیست») به `None` تبدیل می‌شود، و متن یا کپشن خالی همیشه `None` است.

```python
from chaapar.types import Message

msg = Message.from_dict({"message_id": 1, "chat": {"id": 5, "type": "private"}, "text": "سلام", "new_field": 1})
print(msg.text, msg.extra)        # سلام {'new_field': 1}
```
