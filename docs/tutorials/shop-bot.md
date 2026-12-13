# آموزش: ربات فروشگاه

در این آموزش یک ربات فروشگاه می‌سازیم که:

- با `/start` فهرست کالاها را **صفحه‌به‌صفحه** نشان می‌دهد؛
- با کلیک روی هر کالا جزئیاتش را در همان پیام نشان می‌دهد؛
- با «🛒 خرید» یک فرایند سه‌مرحله‌ای را شروع می‌کند: تعداد، شمارهٔ موبایل و تأیید نهایی؛
- ورودی اشتباه را با پیام روشن رد می‌کند و `/cancel` همیشه کار می‌کند؛
- فهرست دستورهایش را خودش در چاپار ثبت می‌کند.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> catalog: /start
    catalog --> catalog: « »  صفحه‌بندی
    catalog --> product: کلیک روی کالا
    product --> catalog: بازگشت
    product --> quantity: 🛒 خرید
    quantity --> quantity: ورودی نامعتبر
    quantity --> phone: عدد ۱ تا ۱۰
    phone --> phone: شمارهٔ نامعتبر
    phone --> confirm: شمارهٔ درست
    confirm --> [*]: ✅ تأیید / ❌ انصراف
    quantity --> [*]: /cancel
    phone --> [*]: /cancel
```

## <span class="chaapy-step">۱</span> ایمپورت‌ها

```python
--8<-- "docs/snippets/shop_bot_async.py:imports"
```

## <span class="chaapy-step">۲</span> داده‌ها، CallbackData و وضعیت‌ها

```python
--8<-- "docs/snippets/shop_bot_async.py:data"
```

چرا این طراحی؟

- **`ProductCb`** هم شناسهٔ کالا را دارد و هم عمل (`show` یا `buy`). callback_data نهایی چیزی مثل `p:6:show` است: کوتاه و زیر سقف ۶۴ بایت. prefix کوتاه `"p"` عمداً انتخاب شده.
- **`ConfirmCb`** با یک فیلد `bool` نشان می‌دهد نوع‌های غیررشته‌ای چطور بسته‌بندی می‌شوند (`ok:1` / `ok:0`).
- **`Checkout`** سه وضعیت پشت سر هم دارد، پس `state.next()` ما را از یکی به بعدی می‌برد.

!!! note "در ربات واقعی"
    `PRODUCTS` را از دیتابیس بخوانید. چون callback_data فقط شناسه را دارد، کالایی که بعد از ارسال پیام حذف شده باید بررسی شود (در قدم ۴ همین کار را می‌کنیم).

## <span class="chaapy-step">۳</span> فهرست کالا با صفحه‌بندی

```python
--8<-- "docs/snippets/shop_bot_async.py:catalog"
```

نکته‌ها:

- `pages.keyboard(...)` برای هر کالای صفحه یک دکمه و در انتها ردیف ناوبری `« 1/3 »` می‌سازد. `button` برای هر شناسه `(متن، CallbackData)` برمی‌گرداند.
- `turn_page` پیام **فعلی** را ویرایش می‌کند (`edit_text`) به‌جای فرستادن پیام تازه؛ گفتگو تمیز می‌ماند.
- `pages.clamp` شمارهٔ صفحهٔ کهنه را به بازهٔ درست می‌آورد؛ مثلاً اگر تعداد کالاها کم شده باشد.
- `/cancel` **قبل از** همهٔ هندلرهای FSM ثبت شده و فیلتر وضعیت ندارد، پس در هر مرحله‌ای کار می‌کند. `/start` هم `state.clear()` می‌کند تا کاربر از فرم نیمه‌کاره بیرون بیاید.

!!! tip "description برای فهرست دستورها"
    `CommandStart(description=...)` و `Command("cancel", description=...)` در قدم ۶ با `setup_auto_commands` در منوی `/` چاپار منتشر می‌شوند.

## <span class="chaapy-step">۴</span> صفحهٔ هر کالا

```python
--8<-- "docs/snippets/shop_bot_async.py:product"
```

- `ProductCb.filter(action="show")` فقط کلیک‌های «نمایش» را می‌گیرد و شیء تجزیه‌شده را به‌صورت `callback_data` تزریق می‌کند؛ `callback_data.id` از قبل `int` است.
- اگر کالا دیگر نباشد، با `show_alert=True` یک پنجرهٔ هشدار نشان می‌دهیم و پیام را دست نمی‌زنیم.
- دکمهٔ «بازگشت» از `pages.callback(0)` استفاده می‌کند؛ یعنی همان callback_data دکمه‌های صفحه‌بندی، پس هندلر `turn_page` آن را می‌گیرد. کد تکراری لازم نیست.

## <span class="chaapy-step">۵</span> فرایند خرید با FSM

```python
--8<-- "docs/snippets/shop_bot_async.py:checkout"
```

این بخش چند الگوی مهم FSM را نشان می‌دهد:

1. **ورود به فرم از یک کلیک:** `buy` وضعیت را `Checkout.quantity` می‌کند و شناسهٔ کالا را در داده‌ها می‌گذارد. چون پیامِ دکمه را لازم داریم دست نخورد، سؤال را با `query.message.answer` در پیام تازه می‌پرسیم.
2. **هندلر معتبر + هندلر نامعتبر برای هر وضعیت:** `got_quantity` فقط عدد را می‌پذیرد (`F.text.func(str.isdigit)`) و `bad_quantity` که **بعد از آن** ثبت شده، هر چیز دیگری در همان وضعیت را می‌گیرد. ترتیب مهم است: اگر جایشان عوض شود، `bad_quantity` همه چیز را می‌بلعد.
3. **ارقام فارسی:** `"۲".isdigit()` در پایتون `True` است و `int("۲") == 2`، پس کاربری که با کیبورد فارسی عدد می‌نویسد هم پذیرفته می‌شود.
4. **`update_data` خروجی دارد:** در `got_phone` همهٔ داده‌ها را یک‌جا برمی‌گرداند؛ لازم نیست دوباره `get_data` کنیم.
5. **فیلتر وضعیت روی کلیک:** `confirm` هم `Checkout.confirm` و هم `ConfirmCb.filter()` می‌خواهد. اگر کاربر بعداً روی دکمهٔ تأیید قدیمی بزند (وقتی دیگر در این وضعیت نیست)، این هندلر اجرا نمی‌شود و `stale_button` در انتها فقط می‌گوید «این دکمه دیگر فعال نیست».

!!! warning "کلید FSM در کلیک"
    با استراتژی پیش‌فرض (`user_in_chat`) کلید وضعیت (ربات، گفتگو، کاربر) است. کلیک روی دکمه همان گفتگو و کاربر را دارد، پس وضعیتی که در هندلر پیام گذاشته‌اید در هندلر کلیک هم دیده می‌شود.

## <span class="chaapy-step">۶</span> اجرا

```python
--8<-- "docs/snippets/shop_bot_async.py:main"
```

```bash
export CHAAPAR_TOKEN="..."
python shop_bot.py
```

## تست

این تست کل مسیر خرید را بدون شبکه طی می‌کند (با فایل کامل sync پایین که با نام `shop_bot.py` ذخیره شده):

```python title="test_shop_bot.py"
from chaapar.testing import BotTester
from shop_bot import dp

def test_full_purchase():
    t = BotTester(dp)
    t.startup()                                              # setMyCommands
    assert [c["command"] for c in t.bot.commands] == ["cancel", "start"]

    assert t.send_text("/start").text == "🛍 فروشگاه — صفحهٔ 1"
    assert t.press_button("»").text == "🛍 فروشگاه — صفحهٔ 2"
    assert t.press_button("کالای 6").text.startswith("کالای 6\nقیمت: 150,000")
    t.press_button("🛒 خرید")
    assert t.get_state() == "Checkout:quantity"

    assert t.send_text("سه").text.startswith("لطفاً فقط")
    assert t.send_text("40").text.startswith("فقط بین")
    assert t.send_text("۲").text.startswith("شمارهٔ موبایل")
    assert "جمع: 300,000 تومان" in t.send_text("09121234567").text
    assert t.press_button("✅ تأیید").text.startswith("✅ سفارش کالای 6")
    assert t.get_state() is None

def test_cancel_anytime():
    t = BotTester(dp, user_id=77)
    t.send_text("/start")
    t.press_button("کالای 1")
    t.press_button("🛒 خرید")
    assert t.send_text("/cancel").text.startswith("سفارش لغو شد")
    assert t.get_state() is None
```

## کد کامل

=== "async"

    ```python title="shop_bot.py"
    --8<-- "docs/snippets/shop_bot_async.py"
    ```

=== "sync"

    ```python title="shop_bot.py"
    --8<-- "docs/snippets/shop_bot_sync.py"
    ```

## ایده‌های بعدی

- `PRODUCTS` و سفارش‌ها را در دیتابیس بگذارید و با `dp["db"] = ...` به هندلرها برسانید.
- `MemoryStorage` را با `RedisStorage` عوض کنید تا فرم‌های نیمه‌کاره با ری‌استارت از بین نروند.
- سفارش ثبت‌شده را با `bot.send_message(ADMIN_ID, ...)` برای مدیر بفرستید.
- متن‌ها را با [i18n](../tools/i18n.md) دوزبانه کنید.
