# حالت اینلاین

در حالت اینلاین کاربر در **هر گفتگویی**، حتی جایی که ربات عضو نیست، می‌نویسد `@your_bot عبارت`. ربات یک آپدیت `inline_query` می‌گیرد و فهرستی از نتیجه‌ها برمی‌گرداند. کاربر با انتخاب یک نتیجه، متن آن را **به نام خودش** و با برچسب «از طریق @your_bot» در همان گفتگو می‌فرستد.

!!! info "اول حالت اینلاین را روشن کنید"
    حالت اینلاین پیش‌فرض خاموش است. در بات‌فادر `/setinline @your_bot` را بفرستید. با `/setinlineplaceholder @your_bot` هم متن راهنمای کادر پیام بعد از `@your_bot ` را تعیین کنید (حداکثر ۶۴ نویسه). `get_me()` با فیلد `supports_inline_queries` می‌گوید این حالت روشن است یا نه.

## یک ربات اینلاین کامل

=== "async"

    ```python
    import os
    from chaapar import AsyncBot, Dispatcher
    from chaapar.types import InlineQueryResultArticle

    dp = Dispatcher()

    @dp.inline_query()
    async def search(query):
        text = query.query.strip() or "سلام"
        results = [
            InlineQueryResultArticle(
                id="hello",
                title=f"«{text}» با سلام",
                description="یک پیام خوش‌آمد",
                input_message_content=f"سلام! {text} 👋",
            ),
            InlineQueryResultArticle(
                id="upper",
                title="نسخهٔ بزرگ",
                input_message_content=text.upper(),
            ),
        ]
        await query.answer(results, cache_time=60)

    dp.run_polling(AsyncBot(os.environ["CHAAPAR_TOKEN"]))
    ```

=== "sync"

    ```python
    import os
    from chaapar import Bot, Dispatcher
    from chaapar.types import InlineQueryResultArticle

    dp = Dispatcher()

    @dp.inline_query()
    def search(query):
        text = query.query.strip() or "سلام"
        results = [
            InlineQueryResultArticle(
                id="hello",
                title=f"«{text}» با سلام",
                description="یک پیام خوش‌آمد",
                input_message_content=f"سلام! {text} 👋",
            ),
            InlineQueryResultArticle(
                id="upper",
                title="نسخهٔ بزرگ",
                input_message_content=text.upper(),
            ),
        ]
        query.answer(results, cache_time=60)

    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]))
    ```

## شیء `InlineQuery`

| فیلد | توضیح |
|---|---|
| `id` | شناسهٔ پرس‌وجو (رشته)؛ همان را به `answer_inline_query` می‌دهید |
| `from_user` | کاربری که می‌نویسد |
| `query` | متن بعد از `@your_bot `؛ حداکثر ۲۵۶ نویسه و ممکن است `""` باشد |
| `offset` | برای صفحهٔ اول `""`؛ برای «نتایج بیشتر» همان `next_offset` پاسخ قبلی شما |
| `chat_type` | جایی که کاربر می‌نویسد: `"sender"` (گفتگوی خصوصی کاربر با خود ربات)، `"private"`، `"group"` یا `"channel"` |

!!! warning "گفتگو معرفی نمی‌شود"
    شناسه و نام گفتگو هیچ‌وقت به ربات داده نمی‌شود. برای همین در هندلر اینلاین `event_chat` برابر `None` است و حالت FSM با شناسهٔ کاربر نگه داشته می‌شود. کاربر لازم نیست ربات را استارت کرده باشد.

## پاسخ دادن

`query.answer(...)` میانبرِ `bot.answer_inline_query(query.id, ...)` است و `True` برمی‌گرداند:

| پارامتر | توضیح |
|---|---|
| `results` | فهرستی از حداکثر ۵۰ `InlineQueryResultArticle` (یا dict با همان شکل API)؛ فهرست خالی یعنی «نتیجه‌ای نیست» |
| `cache_time` | چند ثانیه سرور همین عبارت را از کش خودش جواب دهد؛ پیش‌فرض سرور ۳۰۰، حداکثر ۳۶۰۰ |
| `is_personal` | `True`: کش فقط برای همین کاربر |
| `next_offset` | برای صفحهٔ بعد (حداکثر ۶۴ بایت)؛ وقتی کاربر «نتایج بیشتر» بخواهد، به‌صورت `query.offset` برمی‌گردد |

فعلاً سرور فقط نوع `article` را می‌پذیرد:

```python
from chaapar.types import InlineQueryResultArticle, InputTextMessageContent
from chaapar.utils import InlineKeyboardBuilder

kb = InlineKeyboardBuilder()
kb.button(text="👍", callback_data="like")

InlineQueryResultArticle(
    id="1",                                     # یکتا در همین پاسخ، ۱ تا ۶۴ بایت
    title="سلام!",                              # حداکثر ۱۲۸ نویسه
    input_message_content=InputTextMessageContent("سلام 👋"),   # یا فقط رشته؛ حداکثر ۴۰۹۶ نویسه
    description="توضیح زیر عنوان",               # اختیاری، حداکثر ۲۵۶ نویسه
    reply_markup=kb.as_markup(),                # اختیاری: دکمه‌های شیشه‌ای زیر پیام فرستاده‌شده
)
```

!!! tip "مهلت پاسخ"
    مهلت پاسخ ۶۰ ثانیه است، اما برنامهٔ کاربر فقط چند ثانیهٔ اول منتظر می‌ماند؛ پس سریع جواب دهید. پرس‌وجویی که پاسخ کش‌شده دارد دوباره به ربات نمی‌رسد، پرس‌وجوی بی‌پاسخ بعد از ۳۰ ثانیه از صف `getUpdates` حذف می‌شود و هر کاربر حداکثر ۴۰ پرس‌وجو در دقیقه دارد.

## صفحه‌بندی با `offset`

=== "async"

    ```python
    PAGE = 20

    @dp.inline_query()
    async def products(query):
        start = int(query.offset or 0)
        items = search_products(query.query, start, PAGE)      # تابع خودتان
        results = [
            InlineQueryResultArticle(id=str(p.id), title=p.name, input_message_content=p.card_text)
            for p in items
        ]
        more = len(items) == PAGE
        await query.answer(results, next_offset=str(start + PAGE) if more else None, is_personal=False)
    ```

=== "sync"

    ```python
    PAGE = 20

    @dp.inline_query()
    def products(query):
        start = int(query.offset or 0)
        items = search_products(query.query, start, PAGE)      # تابع خودتان
        results = [
            InlineQueryResultArticle(id=str(p.id), title=p.name, input_message_content=p.card_text)
            for p in items
        ]
        more = len(items) == PAGE
        query.answer(results, next_offset=str(start + PAGE) if more else None, is_personal=False)
    ```

## فیلترها روی پرس‌وجوی اینلاین

همان فیلترهای همیشگی کار می‌کنند. `Text` و `Regexp` متن `query` را بررسی می‌کنند و `ChatTypeFilter` (و `IsPrivate`، `IsGroup`، `IsChannel`) مقدار `chat_type` را:

```python
from chaapar import F
from chaapar.filters import ChatTypeFilter, IsGroup, Regexp, Text

@dp.inline_query(F.query == "")                 # کادر خالی: پیشنهادهای پیش‌فرض
async def suggestions(query): ...

@dp.inline_query(Regexp(r"^#(\d+)$"))           # match تزریق می‌شود
async def by_id(query, match): ...

@dp.inline_query(IsGroup(), Text(startswith="نظرسنجی"))
async def poll_in_group(query): ...

@dp.inline_query(ChatTypeFilter("sender"))      # در گفتگوی خصوصی کاربر با خود ربات
async def in_own_chat(query): ...
```

## کلیک روی دکمه‌های پیام اینلاین {#via-inline}

اگر نتیجه `reply_markup` داشته باشد، کلیک روی دکمه‌های پیامی که کاربر «از طریق» ربات فرستاده به همین ربات می‌رسد: یک `callback_query` عادی با `via_inline=True`. در این حالت:

- `query.message.chat.id` برابر `0` است و گفتگو به ربات معرفی نمی‌شود (`event_chat` هم `None` است)؛
- ربات **نمی‌تواند** آن پیام را ویرایش یا حذف کند یا در آن گفتگو پیام بفرستد؛
- پاسخ با `query.answer(...)` مثل همیشه کار می‌کند.

chaapy جلوی اشتباه را می‌گیرد: روی چنین پیامی `edit_text`، `delete`، `answer`، `reply`، `forward` و بقیهٔ میانبرهای گفتگو بدون هیچ درخواستی به سرور خطای `InlineMessageError` می‌دهند.

=== "async"

    ```python
    @dp.callback_query(F.via_inline, F.data == "like")
    async def like_inline(query):
        await query.answer("❤️ ثبت شد")          # تنها کاری که می‌شود کرد

    @dp.callback_query(F.data == "like")
    async def like(query):                     # کلیک روی پیام‌های خود ربات
        await query.answer("❤️")
        await query.message.edit_text("پسندیدید ❤️")
    ```

=== "sync"

    ```python
    @dp.callback_query(F.via_inline, F.data == "like")
    def like_inline(query):
        query.answer("❤️ ثبت شد")          # تنها کاری که می‌شود کرد

    @dp.callback_query(F.data == "like")
    def like(query):                     # کلیک روی پیام‌های خود ربات
        query.answer("❤️")
        query.message.edit_text("پسندیدید ❤️")
    ```

`query.message.is_inline` هم همین را می‌گوید. ابزارهایی مثل [منو و صفحه‌بندی](../tools/pagination-menu.md) پیامِ دکمه را ویرایش می‌کنند، پس برای پیام‌های اینلاین مناسب نیستند.

## تست

```python
from chaapar.testing import BotTester

tester = BotTester(dp)
result = tester.send_inline_query("کتاب", chat_type="group")
assert [r["title"] for r in result.inline_results] == ["«کتاب» با سلام", "نسخهٔ بزرگ"]
assert result.inline_answer.params["cache_time"] == 60

tester.send_callback("like", via_inline=True)          # کلیک روی پیام اینلاین
assert tester.last_callback_answer.params["text"] == "❤️ ثبت شد"
```

جزئیات بیشتر در [تست ربات](../tools/testing.md#inline).
