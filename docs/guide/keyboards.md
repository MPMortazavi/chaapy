# کیبوردها و CallbackData

چاپار دو نوع کیبورد دارد:

- **دکمه‌های شیشه‌ای** (`inline_keyboard`) زیر حباب پیام؛ کلیک روی آن‌ها `callback_query` می‌سازد، لینک باز می‌کند یا متنی را رونوشت می‌کند.
- **کیبورد پاسخ** (`keyboard`) زیر نوار نوشتن؛ کلیک روی دکمه همان متن را به‌عنوان پیام کاربر می‌فرستد.

## دکمه‌های شیشه‌ای با `InlineKeyboardBuilder`

=== "async"

    ```python
    from chaapar import InlineKeyboardBuilder

    @dp.message(Command("menu"))
    async def menu(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="✅ تأیید", callback_data="ok")
        kb.button(text="❌ لغو", callback_data="cancel")
        kb.button(text="🌍 سایت", url="https://example.com")
        kb.button(text="🎁 کد تخفیف", copy="CHAAPAR-20")   # (1)!
        kb.adjust(2)                                         # (2)!
        await message.answer("یکی را انتخاب کنید:", reply_markup=kb.as_markup())
    ```

    1. دکمهٔ رونوشت مخصوص چاپار: متن را در کلیپ‌بورد کاربر می‌گذارد و رویدادی برای ربات نمی‌سازد.
    2. چیدمان: ردیف‌های دوتایی. `adjust(1, 2)` یعنی ردیف اول یکی و بقیه دوتا.

=== "sync"

    ```python
    from chaapar import InlineKeyboardBuilder

    @dp.message(Command("menu"))
    def menu(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="✅ تأیید", callback_data="ok")
        kb.button(text="❌ لغو", callback_data="cancel")
        kb.button(text="🌍 سایت", url="https://example.com")
        kb.button(text="🎁 کد تخفیف", copy="CHAAPAR-20")   # (1)!
        kb.adjust(2)                                         # (2)!
        message.answer("یکی را انتخاب کنید:", reply_markup=kb.as_markup())
    ```

    1. دکمهٔ رونوشت مخصوص چاپار: متن را در کلیپ‌بورد کاربر می‌گذارد و رویدادی برای ربات نمی‌سازد.
    2. چیدمان: ردیف‌های دوتایی. `adjust(1, 2)` یعنی ردیف اول یکی و بقیه دوتا.

هر دکمه دقیقاً **یکی** از `callback_data`، `url` یا `copy` دارد.

### چیدمان

| متد | کار |
|---|---|
| `button(text, callback_data=/url=/copy=)` | افزودن دکمه (ردیف آخر را تا عرض مجاز پر می‌کند) |
| `add(*buttons)` | افزودن `InlineKeyboardButton` آماده |
| `row(*buttons, width=None)` | افزودن دکمه‌ها به‌عنوان ردیف(های) تازه |
| `adjust(*sizes, repeat=False)` | چیدن دوبارهٔ **همهٔ** دکمه‌ها: `adjust(3)`، `adjust(1, 2)`؛ با `repeat=True` کل الگو تکرار می‌شود |
| `attach(other)` | چسباندن ردیف‌های یک builder دیگر |
| `copy()` / `export()` | کپی builder / فهرست ردیف‌ها |
| `as_markup()` | بررسی محدودیت‌ها و ساختن `InlineKeyboardMarkup` |

برای کیبوردهای کوچک یک میانبر هم هست:

```python
from chaapar.utils import inline_keyboard

markup = inline_keyboard([[("بله", "yes"), ("خیر", "no")], [("سایت", "https://example.com")]])
```

(رشته‌ای که با `http(s)://` شروع شود دکمهٔ لینک می‌شود و بقیه `callback_data`.)

### پاسخ به کلیک

=== "async"

    ```python
    @dp.callback_query(F.data == "ok")
    async def on_ok(query):
        await query.message.edit_text("تأیید شد ✅")   # پیامِ دکمه را عوض کن
        await query.answer()

    @dp.callback_query(F.data == "cancel")
    async def on_cancel(query):
        await query.answer("لغو شد", show_alert=True)
    ```

=== "sync"

    ```python
    @dp.callback_query(F.data == "ok")
    def on_ok(query):
        query.message.edit_text("تأیید شد ✅")   # پیامِ دکمه را عوض کن
        query.answer()

    @dp.callback_query(F.data == "cancel")
    def on_cancel(query):
        query.answer("لغو شد", show_alert=True)
    ```

!!! note "کلیک تکراری"
    تپ تکراری همان کاربر روی همان دکمه رویداد تازه نمی‌سازد (رفتار سرور چاپار). ولی دکمهٔ پیام‌های قدیمی همچنان کار می‌کند؛ برای دکمه‌هایی که دیگر معنی ندارند یک هندلر `@dp.callback_query()` در انتها بگذارید که بگوید «این دکمه دیگر فعال نیست».

## کیبورد پاسخ با `ReplyKeyboardBuilder`

=== "async"

    ```python
    from chaapar import ReplyKeyboardBuilder
    from chaapar.utils import remove_keyboard

    @dp.message(Command("start"))
    async def start(message):
        kb = ReplyKeyboardBuilder()
        kb.button(text="🛍 فروشگاه")
        kb.button(text="📞 پشتیبانی")
        kb.button(text="📍 ارسال موقعیت", request_location=True)
        kb.adjust(2)
        await message.answer(
            "منوی اصلی",
            reply_markup=kb.as_markup(one_time_keyboard=False, input_field_placeholder="یک گزینه بزنید"),
        )

    @dp.message(F.text == "🛍 فروشگاه")          # کلیک = پیام متنی عادی
    async def shop(message):
        await message.answer("به فروشگاه خوش آمدید", reply_markup=remove_keyboard())
    ```

=== "sync"

    ```python
    from chaapar import ReplyKeyboardBuilder
    from chaapar.utils import remove_keyboard

    @dp.message(Command("start"))
    def start(message):
        kb = ReplyKeyboardBuilder()
        kb.button(text="🛍 فروشگاه")
        kb.button(text="📞 پشتیبانی")
        kb.button(text="📍 ارسال موقعیت", request_location=True)
        kb.adjust(2)
        message.answer(
            "منوی اصلی",
            reply_markup=kb.as_markup(one_time_keyboard=False, input_field_placeholder="یک گزینه بزنید"),
        )

    @dp.message(F.text == "🛍 فروشگاه")          # کلیک = پیام متنی عادی
    def shop(message):
        message.answer("به فروشگاه خوش آمدید", reply_markup=remove_keyboard())
    ```

`as_markup()` این گزینه‌ها را می‌گیرد: `resize_keyboard=True` (پیش‌فرض)، `one_time_keyboard`، `is_persistent`، `selective` و `input_field_placeholder` (حداکثر ۶۴ نویسه). هر دکمه می‌تواند `request_contact=True` یا `request_location=True` داشته باشد (نه هر دو). `remove_keyboard()` کیبورد پاسخ را پنهان می‌کند.

!!! tip "متن دکمه را یک جا تعریف کنید"
    چون کلیک روی کیبورد پاسخ فقط متن را می‌فرستد، متن دکمه و فیلتر هندلر باید دقیقاً یکی باشند. متن‌ها را در ثابت بگذارید (`SHOP = "🛍 فروشگاه"`) و هم در کیبورد و هم در `F.text == SHOP` از آن استفاده کنید. برای ربات چندزبانه `i18n.filter(...)` این مشکل را با مقایسهٔ نرمال‌شده حل می‌کند ([چندزبانه](../tools/i18n.md)).

## محدودیت‌ها {#limits}

builderها این محدودیت‌های چاپار را **پیش از ارسال** بررسی می‌کنند و برای تخلف `ValueError` روشن می‌دهند، به‌جای خطای 400 مبهم از سرور:

| مورد | دکمهٔ شیشه‌ای | کیبورد پاسخ |
|---|---|---|
| ردیف × دکمه | ۸ × ۸ | ۱۲ × ۱۲ |
| متن دکمه | ۱ تا ۶۴ نویسه | ۱ تا ۶۴ نویسه |
| `callback_data` | حداکثر ۶۴ **بایت** | — |
| `url` | `http(s)://`، حداکثر ۲۵۵ نویسه | — |
| `copy` | حداکثر ۵۱۲ نویسه | — |
| `input_field_placeholder` | — | حداکثر ۶۴ نویسه |

!!! warning "۶۴ بایت، نه ۶۴ حرف"
    حروف فارسی در UTF-8 دو بایت‌اند. `callback_data` فارسی خیلی زود به سقف می‌رسد؛ در آن فقط شناسه‌های کوتاه انگلیسی و عدد بگذارید.

## CallbackData {#callbackdata}

به‌جای ساختن و تجزیهٔ دستی رشته‌هایی مثل `"buy:12"`، یک کلاس تایپ‌شده تعریف کنید:

=== "async"

    ```python
    from chaapar.filters import CallbackData

    class Product(CallbackData, prefix="prod"):   # (1)!
        id: int
        action: str

    kb = InlineKeyboardBuilder()
    kb.button(text="🛒 خرید", callback_data=Product(id=12, action="buy"))   # (2)!
    kb.button(text="ℹ️ جزئیات", callback_data=Product(id=12, action="info"))

    @dp.callback_query(Product.filter(action="buy"))   # (3)!
    async def buy(query, callback_data: Product):
        await query.answer(f"کالای {callback_data.id} به سبد اضافه شد")

    @dp.callback_query(Product.filter(action={"info", "details"}, id=lambda i: i < 100))  # (4)!
    async def info(query, callback_data: Product):
        await query.answer(f"جزئیات کالای {callback_data.id}")
    ```

    1. `prefix` الزامی است و دادهٔ این کلاس را از بقیه جدا می‌کند. کلاس خودکار dataclass می‌شود.
    2. builder خودش `pack()` را صدا می‌زند: `"prod:12:buy"`.
    3. فقط کلیک‌هایی با همین prefix و `action == "buy"`؛ شیء تجزیه‌شده با نام `callback_data` تزریق می‌شود.
    4. شرط می‌تواند مقدار، مجموعه/فهرست (یکی از…) یا تابع باشد.

=== "sync"

    ```python
    from chaapar.filters import CallbackData

    class Product(CallbackData, prefix="prod"):   # (1)!
        id: int
        action: str

    kb = InlineKeyboardBuilder()
    kb.button(text="🛒 خرید", callback_data=Product(id=12, action="buy"))   # (2)!
    kb.button(text="ℹ️ جزئیات", callback_data=Product(id=12, action="info"))

    @dp.callback_query(Product.filter(action="buy"))   # (3)!
    def buy(query, callback_data: Product):
        query.answer(f"کالای {callback_data.id} به سبد اضافه شد")

    @dp.callback_query(Product.filter(action={"info", "details"}, id=lambda i: i < 100))  # (4)!
    def info(query, callback_data: Product):
        query.answer(f"جزئیات کالای {callback_data.id}")
    ```

    1. `prefix` الزامی است و دادهٔ این کلاس را از بقیه جدا می‌کند. کلاس خودکار dataclass می‌شود.
    2. builder خودش `pack()` را صدا می‌زند: `"prod:12:buy"`.
    3. فقط کلیک‌هایی با همین prefix و `action == "buy"`؛ شیء تجزیه‌شده با نام `callback_data` تزریق می‌شود.
    4. شرط می‌تواند مقدار، مجموعه/فهرست (یکی از…) یا تابع باشد.

### نوع فیلدها

| نوع | در رشته | برگشت |
|---|---|---|
| `int` / `float` / `str` | `str(value)` | تبدیل به همان نوع |
| `bool` | `1` / `0` | `True` / `False` |
| `Enum` | مقدار enum | عضو enum |
| `Optional[...]` | `None` ← رشتهٔ خالی | خالی ← `None` |

```python
from chaapar.filters import CallbackData

class Page(CallbackData, prefix="pg", sep="|"):   # جداکنندهٔ دلخواه
    name: str
    number: int

data = Page(name="news", number=3).pack()         # "pg|news|3"
assert Page.unpack(data) == Page(name="news", number=3)
```

### پشت صحنه و نکته‌ها

- **ترتیب فیلدها مهم است.** رشته فقط مقدارها را به ترتیب تعریف نگه می‌دارد؛ اگر ترتیب یا تعداد فیلدها را عوض کنید، دکمه‌های پیام‌های قدیمی دیگر با کلاس جدید تجزیه نمی‌شوند (و فیلتر فقط رد می‌کند، خطا نمی‌دهد). برای تغییرات ناسازگار prefix را عوض کنید.
- مقدار فیلد نباید جداکننده (پیش‌فرض `:`) داشته باشد؛ `pack()` خطا می‌دهد.
- اگر رشتهٔ نهایی بیشتر از ۶۴ بایت شود، `pack()` همان موقع `ValueError` می‌دهد.
- **به `callback_data` اعتماد نکنید.** کاربر نمی‌تواند دکمه‌ای را که نفرستاده‌اید بزند، ولی شناسه‌ها ممکن است کهنه باشند (کالایی که حذف شده). همیشه وجود و دسترسی را دوباره بررسی کنید.

## اشیای خام کیبورد

برای کنترل کامل می‌توانید مستقیم از اشیا استفاده کنید:

```python
from chaapar.types import (
    InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)

markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="بله", callback_data="yes")]])
reply = ReplyKeyboardMarkup(keyboard=[["بله", "خیر"]], resize_keyboard=True)   # رشته‌ها خودکار دکمه می‌شوند
```

`reply_markup` یک dict یا رشتهٔ JSON هم می‌پذیرد. این اشیا محدودیت‌ها را بررسی نمی‌کنند؛ builderها می‌کنند.

## ابزارهای بعدی

- [صفحه‌بندی و منوی چندسطحی](../tools/pagination-menu.md)
- [ربات فروشگاه](../tutorials/shop-bot.md): CallbackData و صفحه‌بندی در عمل
