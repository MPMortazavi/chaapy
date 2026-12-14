# ربات در گروه و کانال

ربات را می‌توان به گروه و کانال، حتی گروه و کانال **رمزنگاری‌شدهٔ سرتاسری**، اضافه کرد. برای ربات چیزی در API تغییر نمی‌کند: همان متدها و فیلدها، به‌علاوهٔ `e2ee` روی پیام‌ها و `bot_rights`، `privacy_mode` و `e2ee` در `get_chat`. این صفحه می‌گوید ربات در گروه و کانال چه می‌گیرد و چه کارهایی می‌تواند بکند.

## چه کسی ربات را اضافه می‌کند

- ربات را **نمی‌توان با نام کاربری** به گروه یا کانال اضافه کرد. کاربر اول با ربات گفتگوی خصوصی باز می‌کند و آن را **Start** می‌کند؛ بعد ربات در «گفتگوهای شما» در صفحهٔ دعوت دیده می‌شود.
- سازنده با `/setjoingroups` در بات‌فادر می‌تواند افزودن ربات به گروه را خاموش کند. ربات در گروه‌هایی که از قبل عضو است می‌ماند و فقط دعوت تازه رد می‌شود.

## حالت حریم خصوصی (پیش‌فرض)

رباتِ تازه‌افزوده در گروه فقط این پیام‌ها را می‌گیرد:

- دستور: پیامی که با `/command` یا `/command@username` ربات شروع شود؛
- منشن ربات: `@username` ربات در متن یا کپشن؛
- پاسخ به پیامی که خود ربات فرستاده.

با دسترسی **«خواندن همه پیام‌ها»** (`can_read_all_messages`) ربات همهٔ پیام‌های گروه را می‌گیرد. در کانال هم پست‌ها (`channel_post`) **فقط** با همین دسترسی می‌رسند.

!!! tip "دستورهای گروه"
    فیلتر `Command` دستورهای `/help@your_bot` را می‌شناسد و دستوری را که برای ربات دیگری است (`/help@other_bot`) رد می‌کند. Dispatcher نام کاربری ربات را هنگام شروع polling از `getMe` می‌گیرد.

## دسترسی‌های ربات (`bot_rights`)

ربات‌ها مدیر نمی‌شوند. مالک یا مدیری که «افزودن مدیر جدید» دارد، دسترسی‌های ربات را در برنامه (فهرست اعضا ← «دسترسی‌های ربات») تعیین می‌کند. `promote_chat_member` روی یک ربات خطا می‌دهد (`Bots cannot be promoted to admin; ...`).

ربات دسترسی‌های خودش را با `get_chat` می‌خواند:

=== "async"

    ```python
    chat = await bot.get_chat(chat_id)
    rights = chat.bot_rights                    # BotRights یا None (گفتگوی خصوصی)
    if chat.privacy_mode:
        print("فقط دستورها، منشن و پاسخ‌ها به ربات می‌رسد")
    if rights and rights.can_delete_messages:
        await bot.delete_message(chat_id, message_id)
    print(chat.e2ee)                            # رمزنگاری سرتاسری دارد؟ (کانال همیشه False)
    ```

=== "sync"

    ```python
    chat = bot.get_chat(chat_id)
    rights = chat.bot_rights                    # BotRights یا None (گفتگوی خصوصی)
    if chat.privacy_mode:
        print("فقط دستورها، منشن و پاسخ‌ها به ربات می‌رسد")
    if rights and rights.can_delete_messages:
        bot.delete_message(chat_id, message_id)
    print(chat.e2ee)                            # رمزنگاری سرتاسری دارد؟ (کانال همیشه False)
    ```

| کلید `BotRights` | برچسب در برنامه | توضیح |
|---|---|---|
| `can_read_all_messages` | خواندن همه پیام‌ها | خاموش یعنی حالت حریم خصوصی (`privacy_mode=True`) |
| `can_post_messages` | ارسال پست | فقط کانال؛ لازم برای ارسال و فوروارد در کانال |
| `can_edit_messages` | ویرایش پست‌ها | فقط کانال؛ ویرایش پست‌های خود ربات |
| `can_delete_messages` | حذف پیام‌ها | مثل دسترسی مدیر |
| `can_pin_messages` | سنجاق کردن پیام | مثل دسترسی مدیر |
| `can_restrict_members` | محدود کردن و مسدودسازی اعضا | مثل دسترسی مدیر |
| `can_invite_users` | دعوت کاربران و درخواست‌های عضویت | مثل دسترسی مدیر |
| `can_change_info` | تغییر اطلاعات گروه/کانال | مثل دسترسی مدیر |
| `can_promote_members` | افزودن مدیر جدید | مثل دسترسی مدیر |

ارسال پست در کانال بدون `can_post_messages` خطای `Forbidden` (`Bot needs the can_post_messages right in this channel`) می‌دهد.

## پست‌های کانال (`channel_post`) {#channel-post}

پستی که در کانال منتشر می‌شود یک آپدیت `channel_post` است: همان شکل `Message`، با `chat.type == "channel"`. این پست‌ها به هندلرهای `message` **نمی‌رسند**؛ برایشان observer جدا هست و همهٔ فیلترهای پیام (`Command`، `Text`، `F`، `IsChannel`، …) روی آن‌ها کار می‌کنند:

=== "async"

    ```python
    from chaapar import F
    from chaapar.filters import Command

    @dp.channel_post(Command("sale"))
    async def sale(post, command):
        await post.answer(f"🔥 حراج: {command.args or 'به‌زودی'}")   # در همان کانال (نیاز به can_post_messages)

    @dp.channel_post(F.photo_file)
    async def new_photo(post):
        await archive(post.photo_file.file_id)                       # تابع خودتان

    @dp.channel_post()
    async def any_post(post):
        print(post.chat.title, post.text)
    ```

=== "sync"

    ```python
    from chaapar import F
    from chaapar.filters import Command

    @dp.channel_post(Command("sale"))
    def sale(post, command):
        post.answer(f"🔥 حراج: {command.args or 'به‌زودی'}")   # در همان کانال (نیاز به can_post_messages)

    @dp.channel_post(F.photo_file)
    def new_photo(post):
        archive(post.photo_file.file_id)                       # تابع خودتان

    @dp.channel_post()
    def any_post(post):
        print(post.chat.title, post.text)
    ```

chaapy آپدیت `channel_post` را چه از polling و چه از بدنهٔ وب‌هوک پردازش می‌کند، و میدل‌ویرها مثل بقیهٔ رویدادها روی `dp.channel_post.middleware(...)` ثبت می‌شوند. در [بدنهٔ وب‌هوک](polling-webhook.md#webhook-payload) `chat` فقط `id` دارد، پس آنجا `IsChannel()` رد می‌کند؛ خود observer `channel_post` برای جدا کردن پست‌ها کافی است.

## رمزنگاری سرتاسری (E2EE)

- هر ربات یک «دستگاه رمزنگاری» دارد که کلیدهایش روی سرور نگه‌داری می‌شود. سرور پیام‌هایی را که ربات اجازهٔ خواندنشان را دارد **رمزگشایی‌شده** تحویل می‌دهد و پیام‌های ربات را رمزنگاری می‌کند.
- چنین پیامی `message.e2ee == True` دارد و بقیهٔ فیلدهایش (متن، فایل‌ها، …) عادی است. `text_encrypted` همیشه `False` است و فقط برای سازگاری مانده.
- گفتگوی خصوصی کاربر با ربات مثل قبل خارج از رمزنگاری سرتاسری است.
- هر تغییر «خواندن همه پیام‌ها»، اخراج، مسدودسازی یا حذف ربات کلید گفتگو را عوض می‌کند.

| خطا | کد | کی |
|---|---|---|
| `EncryptedChatError` | 409 | رمزنگاری گفتگو هنوز آماده نیست (هیچ عضوی راه‌اندازی‌اش نکرده)، یا پیام قدیمی‌تر از فعال شدن رمزنگاری است و ویرایش نمی‌شود |
| `EncryptedMessageError` | 422 | این نوع پیام رمزنگاری‌شده ویرایش یا فوروارد نمی‌شود (مثلاً آلبوم، چک‌لیست، یا پیام غیرمتنی برای ویرایش) |

```python
from chaapar.exceptions import EncryptedChatError, EncryptedMessageError

try:
    await bot.forward_message(chat_id=archive_id, from_chat_id=post.chat.id, message_id=post.message_id)
except EncryptedMessageError:
    await bot.send_message(archive_id, post.text or "پیام قابل فوروارد نبود")
```

## تست

```python
from chaapar.testing import BotTester

tester = BotTester(dp)
result = tester.send_channel_post("/sale امروز", chat_id=-100)
assert result.text == "🔥 حراج: امروز"

tester.bot.add_chat(-200, "group", bot_rights={"can_read_all_messages": True}, e2ee=True)
chat = tester.bot.get_chat(-200)
assert chat.privacy_mode is False and chat.bot_rights.can_read_all_messages
```

جزئیات در [تست ربات](../tools/testing.md#groups-channels).
