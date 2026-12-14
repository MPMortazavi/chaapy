# فیلترها

فیلتر تصمیم می‌گیرد یک هندلر روی یک رویداد اجرا شود یا نه. فیلتر می‌تواند `True`/`False` برگرداند یا یک `dict` که مقدارهایش به هندلر **تزریق** می‌شوند.

```python
from chaapar import F
from chaapar.filters import (
    Command, CommandStart, Text, Regexp, ChatTypeFilter, ContentTypeFilter,
    StateFilter, CallbackData, ExceptionTypeFilter, ExceptionMessageFilter,
    IsPrivate, IsGroup, IsChannel, IsText, IsPhoto, IsDocument, IsLocation,
    IsCommand, IsReply, IsForwarded, IsEdited, HasLink, HasMention, FromUser, InChat,
)
```

## فیلتر جادویی `F`

`F` ویژگی‌های رویداد را توصیف می‌کند. `F.text` یعنی `event.text`، `F.from_user.id` یعنی `event.from_user.id` و…

```python
F.text                                   # متن دارد (truthy)
F.text == "سلام"
F.text.startswith("/")                   # یا endswith / contains
F.text.lower().contains("hi")            # فراخوانی متد روی مقدار
F.text.len() > 10
F.text.func(str.isdigit)                 # هر تابعی
F.chat.type.in_({"group", "channel"})    # یا not_in
F.from_user.id == 42
F.photo_file                             # عکس دارد
F.data.regexp(r"^buy_(\d+)$").as_("match")  # نتیجه را با نام match تزریق کن
(F.text.len() > 10) & ~F.is_forwarded
F.reply_to.is_(None)                     # یا is_not
```

=== "async"

    ```python
    @dp.message(F.text.regexp(r"^order_(\d+)$").as_("match"))
    async def order(message, match):
        await message.answer(f"سفارش شمارهٔ {match.group(1)}")
    ```

=== "sync"

    ```python
    @dp.message(F.text.regexp(r"^order_(\d+)$").as_("match"))
    def order(message, match):
        message.answer(f"سفارش شمارهٔ {match.group(1)}")
    ```

!!! tip "`F` هیچ‌وقت خطا نمی‌دهد"
    اگر وسط زنجیره ویژگی‌ای نباشد یا `None` باشد (مثلاً `F.from_user.username.lower()` برای کاربری بی‌نام کاربری)، فیلتر فقط `False` می‌شود؛ استثنایی رخ نمی‌دهد.

`regexp(pattern, mode="search")` حالت‌های `"search"`، `"match"` و `"fullmatch"` دارد. `.as_("name")` فقط وقتی مقدار truthy باشد تزریق می‌کند.

## دستورها: `Command` و `CommandStart`

=== "async"

    ```python
    @dp.message(Command("help", "h"))                 # (1)!
    async def help_(message, command):
        await message.answer(f"args = {command.args}")

    @dp.message(CommandStart(deep_link_pattern=r"ref_(\d+)"))   # (2)!
    async def ref(message, command):
        ref_id = int(command.regexp_match.group(1))
        await message.answer(f"معرف شما: {ref_id}")

    @dp.message(Command(re.compile(r"item_(\d+)")))    # (3)!
    async def item(message, command):
        await message.answer(f"کالای {command.regexp_match.group(1)}")
    ```

    1. هر کدام از نام‌ها؛ `/help`، `/h`، `/HELP` و `/help@my_bot` همه منطبق‌اند.
    2. `/start ref_42` منطبق است ولی `/start` خالی نه. با `deep_link=True` هر پارامتری کافی است.
    3. یک الگوی regex روی نام دستور (`/item_12`).

=== "sync"

    ```python
    @dp.message(Command("help", "h"))                 # (1)!
    def help_(message, command):
        message.answer(f"args = {command.args}")

    @dp.message(CommandStart(deep_link_pattern=r"ref_(\d+)"))   # (2)!
    def ref(message, command):
        ref_id = int(command.regexp_match.group(1))
        message.answer(f"معرف شما: {ref_id}")

    @dp.message(Command(re.compile(r"item_(\d+)")))    # (3)!
    def item(message, command):
        message.answer(f"کالای {command.regexp_match.group(1)}")
    ```

    1. هر کدام از نام‌ها؛ `/help`، `/h`، `/HELP` و `/help@my_bot` همه منطبق‌اند.
    2. `/start ref_42` منطبق است ولی `/start` خالی نه. با `deep_link=True` هر پارامتری کافی است.
    3. یک الگوی regex روی نام دستور (`/item_12`).

`command` یک `CommandObject` است:

| ویژگی | مثال برای `/help@my_bot a b` |
|---|---|
| `prefix` | `"/"` |
| `command` | `"help"` |
| `mention` | `"my_bot"` |
| `args` | `"a b"` (بدون پارامتر: `None`) |
| `args_list` | `["a", "b"]` |
| `regexp_match` | نتیجهٔ regex برای الگوها و deep-link |
| `text` | کل دستور بازسازی‌شده |

پارامترهای `Command`: `prefix="/"` (مثلاً `"/!"` برای پذیرفتن `!help`)، `ignore_case=True`، `ignore_mention=False` و `description` (برای [فهرست خودکار دستورها](../tools/commands.md)).

!!! info "منشن ربات در گروه"
    در گروه ممکن است کاربر `/help@other_bot` بفرستد. Command آن را با نام کاربری ربات شما (که هنگام شروع با `getMe` گرفته می‌شود) مقایسه می‌کند و دستورِ ربات دیگر را نمی‌پذیرد. با `ignore_mention=True` این بررسی خاموش می‌شود.

## متن و regex

```python
Text("سلام")                          # برابر
Text(["hi", "hello"], ignore_case=True)
Text(startswith="buy_")               # یا contains= / endswith=؛ هر کدام فهرست هم می‌گیرد
Regexp(r"(\d{4})-(\d{2})")            # تزریق match
```

`Text` و `Regexp` روی callback هم کار می‌کنند و آنجا `data` را بررسی می‌کنند؛ روی پرس‌وجوی اینلاین هم متن `query` را.

## نوع چت و نوع محتوا

```python
ChatTypeFilter("private")
ChatTypeFilter("group", "channel")
ContentTypeFilter("photo", "document")    # بر اساس message.content_type
```

روی پرس‌وجوی اینلاین، `ChatTypeFilter` (و `IsPrivate`، `IsGroup`، `IsChannel`) مقدار `query.chat_type` را بررسی می‌کند (`"sender"` هم ممکن است). کلیکی که `via_inline=True` دارد گفتگوی معلومی ندارد و با هیچ فیلتر نوع چتی منطبق نمی‌شود.

## فیلترهای آماده

=== "async"

    ```python
    from chaapar.filters import IsPrivate, IsGroup, IsPhoto, HasLink, FromUser

    ADMINS = [111, "@parsa"]

    @dp.message(IsGroup(), HasLink(), ~FromUser(ADMINS))
    async def anti_link(message, links):        # links: list[str]
        await message.delete()

    @dp.message(IsPrivate(), IsPhoto())
    async def photo_in_pv(message):
        await message.answer("عکس قشنگیه!")
    ```

=== "sync"

    ```python
    from chaapar.filters import IsPrivate, IsGroup, IsPhoto, HasLink, FromUser

    ADMINS = [111, "@parsa"]

    @dp.message(IsGroup(), HasLink(), ~FromUser(ADMINS))
    def anti_link(message, links):        # links: list[str]
        message.delete()

    @dp.message(IsPrivate(), IsPhoto())
    def photo_in_pv(message):
        message.answer("عکس قشنگیه!")
    ```

| فیلتر | شرط | تزریق |
|---|---|---|
| `IsPrivate()` / `IsGroup()` / `IsChannel()` | نوع چت | — |
| `IsText()` / `IsPhoto()` / `IsDocument()` / `IsLocation()` | نوع محتوا | — |
| `IsCommand()` | هر متنی که با `/` شروع شود | — |
| `IsReply()` / `IsForwarded()` / `IsEdited()` | ریپلای، فوروارد، ویرایش‌شده | — |
| `HasLink()` | لینک در متن (`https://…`، `www.…` یا دامنه‌هایی مثل `.ir` و `.com`) | `links` |
| `HasMention()` | منشن `@username` | `mentions` (بدون @) |
| `FromUser(*ids_or_usernames)` | فرستندهٔ مشخص؛ آیدی عددی یا `"@name"` | — |
| `InChat(*chat_ids)` | گفتگوی مشخص | — |

همه روی callback هم کار می‌کنند: برای کلیک، پیامِ دکمه یا فرستندهٔ کلیک بررسی می‌شود.

!!! warning "فیلتر نوع چت و وب‌هوک"
    بدنهٔ وب‌هوک چاپار `chat.type` ندارد. `IsPrivate`، `IsGroup`، `IsChannel` و `ChatTypeFilter` روی چنین آپدیتی **همیشه رد می‌کنند**. با وب‌هوک از `InChat` یا شناسه‌ها استفاده کنید، یا با `get_chat` نوع را بگیرید.

## ترکیب فیلترها

```python
F.text.startswith("سلام") & (F.chat.type == "private")   # و
F.photo_file | F.document_file                           # یا
~FromUser(ADMINS)                                         # نقیض
IsGroup() & (HasLink() | HasMention())
```

برای ترکیب در یک خط، `and_f(...)`، `or_f(...)` و `invert_f(...)` هم هستند. چند فیلتر جدا در دکوراتور هم یعنی «و»، و مقدارهای تزریقی همه با هم جمع می‌شوند.

!!! tip "پرانتز را فراموش نکنید"
    در پایتون `&` از `==` اولویت بالاتری دارد. `F.text == "a" & F.chat.type == "private"` غلط است؛ بنویسید `(F.text == "a") & (F.chat.type == "private")`.

## وضعیت FSM

هر کدام از این‌ها را در `@dp.message(...)` یا `@dp.callback_query(...)` بگذارید:

```python
Form.name                           # یک State خودش فیلتر است
Form                                # هر وضعیتی از این گروه
StateFilter(None)                   # فقط وقتی هیچ وضعیتی نیست
StateFilter("*")                    # هر وضعیتی (یا هیچ)
```

!!! danger "هندلر بدون فیلتر وضعیت، در همهٔ وضعیت‌ها اجرا می‌شود"
    اگر کاربر وسط فرم باشد و هندلر عمومی `@dp.message(F.text)` زودتر ثبت شده باشد، آن هندلر پیام را می‌گیرد. هندلرهای عمومی را با `StateFilter(None)` محدود کنید یا بعد از هندلرهای FSM ثبت کنید. جزئیات در [FSM](fsm.md).

## CallbackData

```python
class Product(CallbackData, prefix="prod"):
    id: int
    action: str

@dp.callback_query(Product.filter(action="buy"))
async def buy(query, callback_data: Product): ...
```

توضیح کامل در [کیبوردها و CallbackData](keyboards.md#callbackdata).

## فیلتر دلخواه

هر تابعی (sync یا async) که رویداد را بگیرد و `bool` یا `dict` برگرداند، فیلتر است. می‌تواند هر چیزی از data را هم با نام بگیرد:

=== "async"

    ```python
    async def is_vip(message, db) -> bool:          # db از workflow data
        return await db.is_vip(message.from_user.id)

    def has_order_number(message):
        if message.text and message.text.isdigit():
            return {"order_id": int(message.text)}  # به هندلر تزریق می‌شود
        return False

    @dp.message(is_vip, has_order_number)
    async def vip_order(message, order_id):
        await message.answer(f"پیگیری سفارش {order_id} برای کاربر ویژه")
    ```

=== "sync"

    ```python
    def is_vip(message, db) -> bool:                # db از workflow data
        return db.is_vip(message.from_user.id)

    def has_order_number(message):
        if message.text and message.text.isdigit():
            return {"order_id": int(message.text)}  # به هندلر تزریق می‌شود
        return False

    @dp.message(is_vip, has_order_number)
    def vip_order(message, order_id):
        message.answer(f"پیگیری سفارش {order_id} برای کاربر ویژه")
    ```

یا یک کلاس قابل استفادهٔ دوباره بسازید که `&`، `|` و `~` هم دارد:

```python
from chaapar.filters import Filter

class MinLength(Filter):
    def __init__(self, n: int) -> None:
        self.n = n

    def __call__(self, event, **data):
        return bool(event.text) and len(event.text) >= self.n

@dp.message(MinLength(20) & ~HasLink())
async def long_text(message): ...
```

## پشت صحنه

- فیلترها **به ترتیب** و با اتصال کوتاه اجرا می‌شوند؛ اولین `False` بقیه را متوقف می‌کند. فیلترهای ارزان (مثل `F.text`) را جلوتر بگذارید و فیلترهای گران (دیتابیس) را آخر.
- خروجی `dict` هر فیلتر با بقیه ادغام می‌شود و فیلترهای بعدی هم آن را در data می‌بینند.
- فیلترهای خطا (`ExceptionTypeFilter`، `ExceptionMessageFilter`) مخصوص `@router.errors(...)` هستند؛ [خطاها](errors.md) را ببینید.
