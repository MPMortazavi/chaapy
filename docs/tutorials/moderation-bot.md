# آموزش: ربات مدیریت گروه

یک ربات نگهبان برای گروه می‌سازیم که:

- لینک‌های اعضای عادی را **حذف** می‌کند و اخطار می‌دهد؛ با اخطار سوم کاربر را یک ساعت **ساکت** می‌کند؛
- به مدیرها دستور `/ban` و `/mute` می‌دهد؛
- جلوی اسپم را با **ضداسپم** می‌گیرد (مدیرها معاف‌اند)؛
- اگر دسترسی مدیریتی نداشته باشد، در گروه می‌گوید؛
- خطاهای پیش‌بینی‌نشده را برای مدیرها **گزارش** می‌کند.

!!! info "پیش از شروع"
    ربات را به گروه اضافه و **مدیر** کنید، با دسترسی حذف پیام (`can_delete_messages`) و محدود کردن اعضا (`can_restrict_members`). آیدی عددی مدیرها را هم لازم دارید.

```mermaid
flowchart TD
    M(["پیام در گروه"]) --> T["ThrottlingMiddleware (inner)"]
    T --> L{"لینک دارد و فرستنده مدیر نیست؟"}
    L -- بله --> D["حذف پیام و اخطار++"]
    D --> W{"اخطار ≥ ۳؟"}
    W -- بله --> MU["سکوت یک‌ساعته و صفر کردن اخطار"]
    W -- خیر --> WARN["پیام اخطار"]
    L -- خیر --> C{"دستور مدیر؟ /ban /mute"}
    C -- بله --> A["اجرا"]
    A -. "Forbidden" .-> E["هندلر خطا: «ربات دسترسی ندارد»"]
    A -. "خطای دیگر" .-> R["ErrorReporter ← پیام به مدیرها"]
```

## <span class="chaapy-step">۱</span> ایمپورت‌ها

```python
--8<-- "docs/snippets/moderation_bot_async.py:imports"
```

## <span class="chaapy-step">۲</span> تنظیمات، ضداسپم و گزارش خطا

```python
--8<-- "docs/snippets/moderation_bot_async.py:setup"
```

- **`ThrottlingMiddleware` به‌صورت inner** ثبت شده (`dp.message.middleware`)، پس فقط پیام‌هایی شمرده می‌شوند که هندلری دارند و `flags` هر هندلر هم خوانده می‌شود. `exempt=ADMINS` مدیرها را معاف می‌کند.
- **`ErrorReporter`** فقط خطاهایی را گزارش می‌کند که هیچ هندلر خطایی نگرفته. `Forbidden` را خودمان در قدم ۴ مدیریت می‌کنیم، پس در `ignore` است تا دو بار به آن واکنش نشان ندهیم.
- **FSM برای شمارش اخطار:** استراتژی پیش‌فرض `user_in_chat` یعنی هر کاربر در هر گروه دادهٔ جدا دارد؛ اخطارهای یک کاربر در دو گروه مختلف قاطی نمی‌شوند. برای این کار دیتابیس جدا لازم نیست.

## <span class="chaapy-step">۳</span> ضدلینک با اخطار

```python
--8<-- "docs/snippets/moderation_bot_async.py:antilink"
```

- سه فیلتر با هم: `IsGroup()` (فقط گروه)، `HasLink()` (لینک دارد؛ فهرست لینک‌ها را با نام `links` تزریق می‌کند) و `~FromUser(ADMINS)` (فرستنده مدیر نیست).
- `flags={"throttling": False}`: پیام لینک‌دار هر چقدر هم سریع باشد باید حذف شود، پس ضداسپم برای این هندلر خاموش است.
- `state.get_value("warnings", 0)` مقدار را بدون گرفتن کل dict می‌خواند.
- `message.chat.mute(user.id, until=timedelta(hours=1))` میانبر `restrict_chat_member` است؛ `timedelta` از همین الان حساب می‌شود.
- `user.mention` اگر کاربر نام کاربری داشته باشد `@username` و وگرنه نامش را می‌دهد.

!!! warning "وب‌هوک و فیلتر نوع چت"
    بدنهٔ وب‌هوک چاپار `chat.type` ندارد، پس `IsGroup()` با وب‌هوک هیچ‌وقت منطبق نمی‌شود. این ربات را با polling اجرا کنید یا به‌جای `IsGroup()` از `InChat(GROUP_ID)` استفاده کنید.

## <span class="chaapy-step">۴</span> دستورهای مدیر و مدیریت خطا

```python
--8<-- "docs/snippets/moderation_bot_async.py:admin"
```

- `FromUser(ADMINS)` بدون `~` یعنی **فقط** مدیرها. پیام `/ban` از عضو عادی به هیچ هندلری نمی‌رسد و بی‌صدا نادیده گرفته می‌شود.
- `command.args` متن بعد از دستور است و `command.args_list` همان، جدا شده با فاصله.
- چاپار در پیام ریپلای فقط شناسهٔ پیام را می‌فرستد (`reply_to`)، نه فرستندهٔ آن را؛ پس هدف را با آیدی عددی در خود دستور می‌گیریم.
- اگر ربات دسترسی نداشته باشد، `ban` یا `mute` استثنای `Forbidden` می‌دهد. هندلر `no_rights` آن را می‌گیرد و در همان گروه توضیح می‌دهد. `event.update.chat` گفتگوی آپدیتی است که خطا داد.

!!! tip "`/rules` و ضداسپم"
    `/rules` تنها هندلری است که flag ضداسپم ندارد، پس قانون سراسری (۳ پیام در ۱۰ ثانیه) رویش اعمال می‌شود. در تست پایین می‌بینید که از پنج درخواست سریع فقط سه تا جواب می‌گیرند.

## <span class="chaapy-step">۵</span> اجرا

```python
--8<-- "docs/snippets/moderation_bot_async.py:main"
```

## تست

```python title="test_moderation_bot.py"
from chaapar.testing import BotTester
from moderation_bot import ADMINS, dp

ADMIN = ADMINS[0]

def test_links_are_deleted_then_muted():
    t = BotTester(dp, chat_type="group", user_id=5)
    first = t.send_text("سایت من example.com را ببینید")
    assert first.calls_of("deleteMessage")
    assert "اخطار ۱ از ۳" in first.text
    t.send_text("www.spam.ir")
    third = t.send_text("http://x.io")
    assert third.calls_of("restrictChatMember")
    assert "یک ساعت" in third.text

def test_admins_may_post_links():
    t = BotTester(dp, chat_type="group")
    assert not t.send_text("example.com", user_id=ADMIN).calls_of("deleteMessage")

def test_admin_commands():
    t = BotTester(dp, chat_type="group", user_id=ADMIN)
    muted = t.send_text("/mute 77 30")
    assert muted.calls_of("restrictChatMember")[0].params["user_id"] == 77
    assert t.send_text("/ban 77").calls_of("banChatMember")
    assert "استفاده" in t.send_text("/ban abc").text

def test_members_cannot_ban():
    t = BotTester(dp, chat_type="group", user_id=9)
    assert not t.send_text("/ban 77").calls_of("banChatMember")

def test_missing_rights_are_explained():
    t = BotTester(dp, chat_type="group", user_id=ADMIN)
    t.bot.queue_error("banChatMember", 403, "Bot is not an admin")
    assert "دسترسی" in t.send_text("/ban 78").text

def test_flood_is_throttled():
    t = BotTester(dp, chat_type="group", user_id=4242)
    handled = [t.send_text("/rules").handled for _ in range(5)]
    assert handled.count(True) == 3
```

## کد کامل

=== "async"

    ```python title="moderation_bot.py"
    --8<-- "docs/snippets/moderation_bot_async.py"
    ```

=== "sync"

    ```python title="moderation_bot.py"
    --8<-- "docs/snippets/moderation_bot_sync.py"
    ```

## ایده‌های بعدی

- فهرست مدیرها را به‌جای ثابت در کد، از تنظیمات یا دیتابیس بخوانید و با `dp["admins"]` تزریق کنید.
- فیلتر کلمات ممنوع با `Text(contains=[...])` یا یک فیلتر دلخواه.
- `IsForwarded()` برای محدود کردن فوروارد از کانال‌ها.
- اخطارها را بعد از مدتی صفر کنید: `RedisStorage(..., data_ttl=86400)`.
