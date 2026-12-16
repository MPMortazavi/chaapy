# انواع و میانبرها

هر JSON که از سرور می‌رسد به یک شیء پایتون (dataclass) تبدیل می‌شود. این اشیا به رباتی که آن‌ها را گرفته **وصل‌اند**، پس می‌توانید مستقیم بنویسید `message.answer(...)`.

همه از `chaapar.types` در دسترس‌اند:

```python
from chaapar.types import Message, CallbackQuery, InlineQuery, Chat, User, Update, ChatType, ContentType, ChatAction
```

## `Update`

| فیلد / ویژگی | توضیح |
|---|---|
| `update_id` | شناسهٔ صعودی آپدیت |
| `message` | `Message` یا `None` |
| `channel_post` | پست کانال: `Message` با `chat.type == "channel"`، یا `None` |
| `callback_query` | `CallbackQuery` یا `None` |
| `inline_query` | `InlineQuery` ([حالت اینلاین](inline-mode.md)) یا `None` |
| `event_type` | `"message"`، `"channel_post"`، `"callback_query"`، `"inline_query"` یا `"unknown"` |
| `event` | خود پیام، پست، کلیک یا پرس‌وجو |
| `from_user` / `chat` | فرستنده و گفتگوی رویداد (برای کلیک، گفتگوی پیامِ دکمه)؛ برای پرس‌وجوی اینلاین و کلیک `via_inline`، `chat` برابر `None` است |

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
| `e2ee` | `True` یعنی پیام در گفتگوی رمزنگاری‌شدهٔ سرتاسری بوده و سرور آن را برای ربات رمزگشایی کرده؛ بقیهٔ فیلدها عادی‌اند |
| `text_encrypted` | فقط برای سازگاری؛ سرور از v4.44.0 همیشه `False` می‌فرستد |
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
| `edit_text(text, reply_markup=None)` | `edit_message` (فقط پیام خود ربات؛ بدون `reply_markup` دکمه‌ها می‌مانند) |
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
| `via_inline` | `True` اگر دکمه روی پیامی باشد که کاربر «از طریق» ربات فرستاده ([حالت اینلاین](inline-mode.md#via-inline))؛ آن‌وقت `message.chat.id` برابر `0` است و میانبرهای پیام `InlineMessageError` می‌دهند |

```python
await query.answer()                               # بدون متن
await query.answer("ذخیره شد", show_alert=True)   # پنجرهٔ هشدار
await query.message.edit_text("انتخاب شد ✅")      # ویرایش پیامِ دکمه
```

!!! warning "متن پیامِ دکمه در کلیک نیست"
    `query.message.text` همیشه `None` است چون سرور فقط شناسه‌ها را می‌فرستد. اگر لازمش دارید، اطلاعات را در `callback_data` یا FSM نگه دارید.

## `InlineQuery`

پرس‌وجوی `@your_bot عبارت`: `id`، `from_user`، `query`، `offset` و `chat_type` (`"sender"`، `"private"`، `"group"` یا `"channel"`). میانبر `answer(results, cache_time=None, is_personal=None, next_offset=None)` همان `answer_inline_query` است. نتیجه‌ها `InlineQueryResultArticle` با `InputTextMessageContent` هستند؛ جزئیات در [حالت اینلاین](inline-mode.md).

## `Chat` و `User`

```python
chat.id, chat.type, chat.title        # type: "private" / "group" / "channel"
chat.is_private
user.id, user.username, user.name
user.is_bot                           # فقط در خروجی get_chat_banned_members
user.mention                          # "@username" یا نام یا شناسه
```

خروجی `get_chat` برای گروه و کانال این‌ها را هم دارد: `is_channel`، `is_verified`، `is_public`، `bot_rights` (یک `BotRights` با ۹ کلید `can_*`)، `privacy_mode` و `e2ee` ([ربات در گروه و کانال](groups-channels.md)).

میانبرهای `Chat`: `send_message(text)`، `send_action(action)`، `get_info()` (همان `getChat`)، `ban(user_id)`، `unban(user_id)`، `get_banned(offset=None, limit=None)` (همان `getChatBannedMembers`)، `mute(user_id, until=None)` و `unmute(user_id)`.

!!! info "بدنهٔ وب‌هوک سبک‌تر است"
    در وب‌هوک، `chat` فقط `id` دارد (`type` و `title` نمی‌آید). برای جزئیات `await chat.get_info()` را صدا بزنید. فیلترهای نوع چت مثل `IsPrivate` روی چنین پیامی هیچ‌وقت منطبق نمی‌شوند؛ [Polling و وب‌هوک](polling-webhook.md#webhook-payload) را ببینید.

## خروجی متدها

| کلاس | از کجا | فیلدها |
|---|---|---|
| `BotInfo` | `get_me()` | `id`، `username`، `name`، `supports_inline_queries` |
| `ChatActionResult` | `send_chat_action()` | `chat_id`، `action`، `expires_at`، `ok` |
| `WebhookInfo` | `set_webhook()` / `get_webhook_info()` | `url`، `has_custom_certificate`، `pending_update_count` |
| `BanResult` | ban / unban | `chat_id`، `user_id`، `banned`، `was_banned` (فقط unban: پیش از فراخوانی مسدود بود؟) |
| `ChatBannedMembers` | `get_chat_banned_members()` | `chat_id`، `total`، `offset`، `limit`، `has_more`، `members` (فهرست `BannedMember`)، `next_offset` |
| `BannedMember` | آیتم‌های `members` | `user` (`User` با `is_bot`)، `banned_by` (`User` یا `None`)، `banned_at`، `banned_at_time` |
| `PromoteResult` | promote / demote | `chat_id`، `user_id`، `moderator`، `can_*` |
| `RestrictResult` | `restrict_chat_member()` | `chat_id`، `user_id`، `muted`، `until` |
| `BotCommand` | `get_my_commands()` | `command`، `description` |
| `ClearedUpdates` | `get_updates(offset=-1)` | `cleared`، `resume_from` |

## ثابت‌ها

```python
from chaapar.types import ChatType, ContentType, ChatAction

ChatType.PRIVATE, ChatType.GROUP, ChatType.CHANNEL
ChatType.SENDER                                  # فقط در inline_query.chat_type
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
