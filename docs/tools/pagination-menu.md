# صفحه‌بندی و منوی چندسطحی

دو ابزار برای رابط‌های دکمه‌ای بزرگ، هر دو **بدون ذخیرهٔ وضعیت**: همهٔ اطلاعات لازم در `callback_data` دکمه است، پس با ری‌استارت ربات یا چند پروسه هم درست کار می‌کنند.

## صفحه‌بندی (Pagination)

`Pagination` یک فهرست را صفحه‌به‌صفحه با دکمه‌های قبلی/بعدی نشان می‌دهد. با هر کلیک صفحه از روی کد دوباره ساخته می‌شود.

=== "async"

    ```python
    from chaapar import Dispatcher
    from chaapar.filters import CallbackData, Command
    from chaapar.utils import Pagination

    class Product(CallbackData, prefix="prod"):
        id: int

    PRODUCTS = [f"کالای {i}" for i in range(1, 13)]
    pages = Pagination("prod", per_page=5, columns=1)      # (1)!

    def products_kb(page):
        return pages.keyboard(
            PRODUCTS, page,
            button=lambda t: (t, Product(id=PRODUCTS.index(t))),   # (2)!
        ).as_markup()

    dp = Dispatcher()

    @dp.message(Command("shop"))
    async def shop(message):
        await message.answer("محصولات:", reply_markup=products_kb(0))

    @dp.callback_query(pages.filter())                     # (3)!
    async def turn(query, page):
        await query.message.edit_text(
            f"محصولات (صفحهٔ {pages.clamp(page, len(PRODUCTS)) + 1}):",
            reply_markup=products_kb(page),
        )
        await query.answer()
    ```

    1. نام `"prod"` این صفحه‌بندی را در callback_data از بقیه جدا می‌کند (`pg:prod:<صفحه>`).
    2. `button(item)` یک `(متن، عمل)` برمی‌گرداند؛ عمل می‌تواند `CallbackData`، رشته یا لینک باشد. یا مستقیم یک `InlineKeyboardButton`.
    3. فقط کلیک‌های دکمه‌های همین صفحه‌بندی؛ `page` (از صفر) تزریق می‌شود.

=== "sync"

    ```python
    from chaapar import Dispatcher
    from chaapar.filters import CallbackData, Command
    from chaapar.utils import Pagination

    class Product(CallbackData, prefix="prod"):
        id: int

    PRODUCTS = [f"کالای {i}" for i in range(1, 13)]
    pages = Pagination("prod", per_page=5, columns=1)      # (1)!

    def products_kb(page):
        return pages.keyboard(
            PRODUCTS, page,
            button=lambda t: (t, Product(id=PRODUCTS.index(t))),   # (2)!
        ).as_markup()

    dp = Dispatcher()

    @dp.message(Command("shop"))
    def shop(message):
        message.answer("محصولات:", reply_markup=products_kb(0))

    @dp.callback_query(pages.filter())                     # (3)!
    def turn(query, page):
        query.message.edit_text(
            f"محصولات (صفحهٔ {pages.clamp(page, len(PRODUCTS)) + 1}):",
            reply_markup=products_kb(page),
        )
        query.answer()
    ```

    1. نام `"prod"` این صفحه‌بندی را در callback_data از بقیه جدا می‌کند (`pg:prod:<صفحه>`).
    2. `button(item)` یک `(متن، عمل)` برمی‌گرداند؛ عمل می‌تواند `CallbackData`، رشته یا لینک باشد. یا مستقیم یک `InlineKeyboardButton`.
    3. فقط کلیک‌های دکمه‌های همین صفحه‌بندی؛ `page` (از صفر) تزریق می‌شود.

نتیجه: ۵ دکمهٔ کالا و یک ردیف ناوبری مثل `«  1/3  »`.

### گزینه‌ها

| پارامتر | پیش‌فرض | توضیح |
|---|---|---|
| `name` | — | شناسهٔ کوتاه (بدون `:`) |
| `per_page` | `5` | تعداد مورد در هر صفحه |
| `columns` | `1` | دکمهٔ مورد در هر ردیف (۱ تا ۸) |
| `prev_text` / `next_text` | `«` / `»` | متن دکمه‌های قبلی/بعدی |
| `first_text` / `last_text` | `None` | دکمه‌های اختیاری پرش به اول/آخر |
| `counter` | `"{page}/{pages}"` | شمارندهٔ صفحه (از ۱)؛ `None` پنهانش می‌کند. کلیک روی آن همان صفحه را دوباره باز می‌کند |
| `wrap` | `False` | «قبلی» در صفحهٔ اول به آخر می‌رود و برعکس |

متدهای کمکی: `page_count(total)`، `clamp(page, total)`، `slice(items, page)`، `callback(page)` (callback_data برای باز کردن یک صفحه؛ مثلاً دکمهٔ «بازگشت به فهرست») و `nav_buttons(page, total)`.

### صفحه‌بندی دیتابیس

وقتی موارد را از دیتابیس با `LIMIT/OFFSET` می‌خوانید، فقط موارد همین صفحه را بدهید و تعداد کل را با `total=`:

```python
def orders_kb(page, db):
    total = db.count_orders()
    page = pages.clamp(page, total)
    rows = db.orders(limit=pages.per_page, offset=page * pages.per_page)
    return pages.keyboard(rows, page, total=total, button=lambda o: (f"سفارش {o.id}", f"order:{o.id}")).as_markup()
```

### نکته‌ها

- `keyboard()` یک `InlineKeyboardBuilder` برمی‌گرداند تا ردیف‌های دیگری با `row()` اضافه کنید (یا `builder=` بدهید). بعد از آن `adjust()` نکنید چون ردیف ناوبری را هم به هم می‌ریزد.
- شمارهٔ صفحهٔ کهنه (مثلاً وقتی فهرست کوتاه‌تر شده) خودکار به بازهٔ درست محدود می‌شود؛ برای عنوان هم از `clamp` استفاده کنید.
- محدودیت ۸ ردیف و ۶۴ بایت همان هنگام ساختن `Pagination` بررسی می‌شود: `per_page=20, columns=1` به ۲۱ ردیف نیاز دارد و `ValueError` می‌دهد.

## منوی چندسطحی با دکمهٔ بازگشت

`Menu` درخت منو را در کد تعریف می‌کند و خودش یک `Router` است که رفتن به زیرمنو و «بازگشت» را انجام می‌دهد.

=== "async"

    ```python
    from chaapar import Dispatcher
    from chaapar.filters import Command
    from chaapar.utils import Menu

    menu = Menu("main", "منوی اصلی", home_text="🏠 خانه")
    settings = menu.submenu("set", "⚙️ تنظیمات", title="تنظیمات")
    lang = settings.submenu("lang", "🌐 زبان", title="انتخاب زبان", columns=2)
    lang.button("fa", "فارسی")
    lang.button("en", "English")
    menu.button("about", "ℹ️ درباره ما")
    menu.url("🌍 سایت", "https://example.com")

    dp = Dispatcher()
    dp.include_router(menu)                       # (1)!

    @dp.message(Command("menu"))
    async def open_menu(message):
        await menu.answer(message)                # (2)!

    @menu.on_action("fa", "en")                   # (3)!
    async def pick_language(query, menu_action):
        await query.message.answer(f"زبان انتخاب شد: {menu_action.id}")

    @menu.on_action("about")
    async def about(query):
        await query.answer("chaapy برای چاپار", show_alert=True)
    ```

    1. منو یک Router است؛ include کردنش ناوبری را فعال می‌کند.
    2. ریشهٔ منو را در همان گفتگو می‌فرستد. `menu.answer(message, "set/lang")` یک زیرمنو را مستقیم باز می‌کند.
    3. دکمه‌های نهایی؛ اگر خودتان `query.answer()` نکنید، پاسخ خودکار داده می‌شود.

=== "sync"

    ```python
    from chaapar import Dispatcher
    from chaapar.filters import Command
    from chaapar.utils import Menu

    menu = Menu("main", "منوی اصلی", home_text="🏠 خانه")
    settings = menu.submenu("set", "⚙️ تنظیمات", title="تنظیمات")
    lang = settings.submenu("lang", "🌐 زبان", title="انتخاب زبان", columns=2)
    lang.button("fa", "فارسی")
    lang.button("en", "English")
    menu.button("about", "ℹ️ درباره ما")
    menu.url("🌍 سایت", "https://example.com")

    dp = Dispatcher()
    dp.include_router(menu)                       # (1)!

    @dp.message(Command("menu"))
    def open_menu(message):
        menu.answer(message)                      # (2)!

    @menu.on_action("fa", "en")                   # (3)!
    def pick_language(query, menu_action):
        query.message.answer(f"زبان انتخاب شد: {menu_action.id}")

    @menu.on_action("about")
    def about(query):
        query.answer("chaapy برای چاپار", show_alert=True)
    ```

    1. منو یک Router است؛ include کردنش ناوبری را فعال می‌کند.
    2. ریشهٔ منو را در همان گفتگو می‌فرستد. `menu.answer(message, "set/lang")` یک زیرمنو را مستقیم باز می‌کند.
    3. دکمه‌های نهایی؛ اگر خودتان `query.answer()` نکنید، پاسخ خودکار داده می‌شود.

```mermaid
flowchart TD
    R["منوی اصلی"] --> S["⚙️ تنظیمات"]
    R --> A["ℹ️ درباره ما (action)"]
    R --> W["🌍 سایت (لینک)"]
    S --> L["🌐 زبان"]
    L --> FA["فارسی (action)"]
    L --> EN["English (action)"]
```

### API

| | توضیح |
|---|---|
| `Menu(name, title, *, columns=1, back_text="« بازگشت", home_text=None, stale_text=...)` | ریشه؛ `back_text=None` دکمهٔ بازگشت را پنهان می‌کند، `home_text` از عمق ۲ به بعد دکمهٔ «خانه» می‌گذارد |
| `node.submenu(id, text, *, title=None, columns=None)` | زیرمنو |
| `node.button(id, text)` | دکمهٔ نهایی (action) |
| `node.url(text, url)` | دکمهٔ لینک |
| `node.link(submenu, text=None)` | نشان دادن یک زیرمنوی موجود در جای دیگر؛ «بازگشت» به همین‌جا برمی‌گردد |
| `menu.on_action(*ids)` | دکوراتور هندلر دکمه‌های نهایی روی خود منو؛ `menu_action` (`id`، `path`، `node`) تزریق می‌شود |
| `menu.action(*ids)` | فیلتری برای استفاده در روترهای دیگر (آنجا پاسخ دادن با خودتان است) |
| `menu.answer(message, path=())` | ارسال منو |
| `menu.keyboard(path)` / `menu.markup(path)` / `menu.text(path)` | ساخت دستی؛ `keyboard` یک builder برمی‌گرداند تا ردیف اضافه کنید |

### پشت صحنه

- مسیر فعلی در callback_data است: `mn:<منو>:<اثرانگشت>:<مسیر>`. پس «بازگشت» دقیقاً به همان جایی برمی‌گردد که کاربر از آن آمده، حتی بعد از ری‌استارت و **بدون FSM**.
- **اثرانگشت** چهار کاراکتری از ساختار منو (شناسه‌ها و تودرتویی) ساخته می‌شود. اگر بعد از دیپلوی ساختار منو عوض شود، کلیک روی دکمهٔ پیام قدیمی با `stale_text` پاسخ می‌گیرد و منوی اصلی تازه به‌جای آن نشان داده می‌شود. مسیرهای جعلی یا حذف‌شده هم همین‌طور.
- کلیک روی زیرمنو و بازگشت، پیام فعلی را **ویرایش** می‌کند (نه پیام تازه) و خودکار پاسخ داده می‌شود.
- عنوان و متن دکمه‌ها می‌توانند تابع یا [متن ترجمه‌شدنی](i18n.md) باشند و هنگام کلیک ساخته می‌شوند.

!!! warning "شناسه‌ها را کوتاه نگه دارید"
    شناسه‌ها فقط `A-Z a-z 0-9 _ -` باشند. کل مسیر باید در ۶۴ بایت callback_data جا شود؛ منوی خیلی عمیق با شناسه‌های بلند `ValueError` روشن می‌دهد.

### تست منو

```python
from chaapar import Dispatcher
from chaapar.filters import Command
from chaapar.utils import Menu
from chaapar.testing import BotTester

menu = Menu("main", "منوی اصلی")
settings = menu.submenu("set", "⚙️ تنظیمات", title="تنظیمات")
lang = settings.submenu("lang", "🌐 زبان", title="انتخاب زبان", columns=2)
lang.button("fa", "فارسی")
lang.button("en", "English")

dp = Dispatcher()
dp.include_router(menu)

@dp.message(Command("menu"))
def open_menu(message):
    menu.answer(message)

@menu.on_action("fa", "en")
def pick_language(query, menu_action):
    query.message.answer(f"زبان انتخاب شد: {menu_action.id}")

tester = BotTester(dp)
tester.send_text("/menu")
tester.press_button("⚙️ تنظیمات")
tester.press_button("🌐 زبان")
assert tester.press_button("English").text == "زبان انتخاب شد: en"
assert tester.press_button("« بازگشت").text == "تنظیمات"
```
