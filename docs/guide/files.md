# فایل‌ها

ربات می‌تواند فایل بگیرد، دانلودش کند، دوباره بدون آپلود بفرستد یا فایلی را از یک لینک عمومی بفرستد. این صفحه همهٔ این راه‌ها را با جزئیاتشان توضیح می‌دهد.

## شیء فایل

هر عکس یا فایلی که به ربات می‌رسد یک **شیء فایل** دارد:

| ویژگی پیام | کلاس | کی پر است |
|---|---|---|
| `message.photo_file` | `PhotoFile` | پیام عکس |
| `message.document_file` | `DocumentFile` | هر فایل غیرعکس (سند، ویدئو، صدا) |
| `message.video` / `voice` / `audio` | `Video` / `Voice` / `Audio` | فقط وقتی نوع فایل همین است |
| `message.media` | `list[MediaItem]` | آلبوم؛ هر آیتم یک `type` دارد |
| `message.file` | یکی از بالا | «فایل اصلی» پیام (اولین آیتم آلبوم) |

فیلدهای هر شیء فایل:

| فیلد | توضیح |
|---|---|
| `file_id` | شناسهٔ مات و پایدار برای دانلود و ارسال دوباره |
| `file_unique_id` | برای همان فایل همه‌جا یکسان؛ **فقط برای مقایسه** (دانلود یا ارسال نمی‌شود) |
| `file_size`، `mime_type` | حجم به بایت و نوع محتوا |
| `width`، `height` | فقط عکس |
| `file_name` | فقط فایل‌های غیرعکس |
| `duration` | فقط پیام صوتی (ثانیه) |
| `file_path` | فقط در خروجی `get_file` |

## دریافت و دانلود

=== "async"

    ```python
    from chaapar import F

    @dp.message(F.photo_file)
    async def got_photo(message, bot):
        data = await message.download()                        # (1)!
        await bot.download(message.photo_file, "downloads/")   # (2)!
        await message.answer(f"{len(data)} بایت گرفتم")

    @dp.message(F.document_file)
    async def got_file(message, bot):
        f = message.document_file
        with open("copy.bin", "wb") as out:
            await bot.download(f, out)                         # (3)!
        await message.answer(f"{f.file_name}: {f.file_size} بایت")
    ```

    1. بدون مقصد: محتوای فایل به‌صورت `bytes` برمی‌گردد.
    2. مسیر پوشه: فایل با نام خودش در آن پوشه ذخیره می‌شود و یک `Path` برمی‌گردد. پوشه باید از قبل وجود داشته باشد.
    3. یک stream باینری: بایت‌ها در آن نوشته می‌شوند و همان stream برمی‌گردد.

=== "sync"

    ```python
    from chaapar import F

    @dp.message(F.photo_file)
    def got_photo(message, bot):
        data = message.download()                        # (1)!
        bot.download(message.photo_file, "downloads/")   # (2)!
        message.answer(f"{len(data)} بایت گرفتم")

    @dp.message(F.document_file)
    def got_file(message, bot):
        f = message.document_file
        with open("copy.bin", "wb") as out:
            bot.download(f, out)                         # (3)!
        message.answer(f"{f.file_name}: {f.file_size} بایت")
    ```

    1. بدون مقصد: محتوای فایل به‌صورت `bytes` برمی‌گردد.
    2. مسیر پوشه: فایل با نام خودش در آن پوشه ذخیره می‌شود و یک `Path` برمی‌گردد. پوشه باید از قبل وجود داشته باشد.
    3. یک stream باینری: بایت‌ها در آن نوشته می‌شوند و همان stream برمی‌گردد.

`bot.download(file, destination=None, *, timeout=None)`:

| `file` | توضیح |
|---|---|
| `file_id` (رشته) | اول `getFile` صدا زده می‌شود |
| شیء فایل (`message.photo_file`، خروجی `get_file`، …) | اگر `file_path` داشته باشد `getFile` لازم نیست |
| `Message` | فایل اصلی پیام؛ اگر پیام فایل نداشته باشد `ValueError` |

| `destination` | خروجی |
|---|---|
| `None` | `bytes` |
| مسیر فایل | فایل نوشته می‌شود؛ `Path` برمی‌گردد |
| مسیر پوشه | فایل با نام خودش ذخیره می‌شود؛ `Path` برمی‌گردد |
| stream باینری | در آن نوشته می‌شود؛ همان stream برمی‌گردد |

میانبرها: `message.download(destination)` و `file.download(destination)`. نام دیگر `bot.download` هم `bot.download_file` است.

### پشت صحنهٔ دانلود

```mermaid
sequenceDiagram
    participant B as ربات شما
    participant S as سرور چاپار
    B->>S: getFile(file_id)
    S-->>B: File با file_path
    B->>S: GET /bot-api/file/{file_path} + هدر Authorization Bearer
    S-->>B: بایت‌های فایل (به‌صورت جریانی)
```

- توکن در **هدر** `Authorization: Bearer` فرستاده می‌شود، نه در آدرس؛ پس در لاگ‌ها نمی‌ماند.
- دانلود جریانی (stream) است و فایل یک‌جا در حافظه بار نمی‌شود (مگر `destination=None` بدهید).
- فایل روی دیسک فقط با رسیدن اولین بایت باز می‌شود و اگر دانلود وسط کار خطا بدهد **فایل نیمه‌کاره پاک می‌شود**.
- 429 و خطای اتصال مثل بقیهٔ متدها خودکار تکرار می‌شوند. خطای سرور (مثلاً 403 «ربات به این فایل دسترسی ندارد») همان استثناهای معمول است.

### فقط اطلاعات فایل: `get_file`

```python
info = await bot.get_file(message.document_file.file_id)   # یا خود شیء فایل
print(info.file_path, info.file_size)
```

معمولاً لازمش ندارید؛ `download` خودش آن را صدا می‌زند.

## ارسال دوباره با `file_id`

به `send_photo` / `send_document` (و میانبرهایی مثل `answer_photo`) شیء فایل یا `file_id` آن را بدهید تا **بدون آپلود** فرستاده شود:

=== "async"

    ```python
    @dp.message(F.photo_file)
    async def echo_photo(message, bot):
        await message.answer_photo(message.photo_file, caption="همین عکس، بدون آپلود دوباره")
        await bot.send_photo(ADMIN_ID, message.photo_file.file_id)
    ```

=== "sync"

    ```python
    @dp.message(F.photo_file)
    def echo_photo(message, bot):
        message.answer_photo(message.photo_file, caption="همین عکس، بدون آپلود دوباره")
        bot.send_photo(ADMIN_ID, message.photo_file.file_id)
    ```

- پیام تازه یک `file_id` **تازه** می‌گیرد ولی `file_unique_id` همان می‌ماند. سرور یک نسخهٔ سبک می‌سازد تا حذف یک پیام فایل پیام دیگر را پاک نکند.
- عکس را با `send_photo` و بقیه را با `send_document` بفرستید. اگر `PhotoFile` را به `send_document` بدهید (یا برعکس) پیش از هر درخواستی `ValueError` روشن می‌گیرید.
- `file_id` تا وقتی پیامش حذف نشده و ربات عضو آن گفتگوست معتبر است و منقضی نمی‌شود.

!!! tip "کش با `file_unique_id`"
    برای اینکه یک فایل را دو بار ذخیره نکنید، `file_unique_id` را کلید کش کنید (در [آموزش ربات فایل](../tutorials/file-bot.md) همین کار را می‌کنیم). برای **ارسال**، `file_id` را نگه دارید.

## ارسال با لینک

```python
await bot.send_photo(chat_id, "https://example.com/cat.jpg", caption="از لینک")
await bot.send_document(chat_id, "https://example.com/report.pdf")
```

سرور خودش فایل را دانلود می‌کند. قواعد سرور:

- فقط `http` / `https` روی پورت ۸۰ و ۴۴۳، بدون `user:pass@`.
- میزبان باید IP عمومی داشته باشد؛ آدرس‌های خصوصی و loopback رد می‌شوند.
- حداکثر ۳ ریدایرکت، و همان سقف حجم و بررسی محتوای آپلود.
- اگر دانلود نشود، `BadRequest` با توضیحی مثل `Failed to get document from URL: …` می‌گیرید.

## آپلود

ورودی‌هایی که آپلود می‌شوند:

| ورودی | مثال |
|---|---|
| مسیر فایل روی دیسک | `"product.jpg"`، `Path("a.pdf")` |
| `bytes` | `open("a.jpg", "rb").read()` |
| stream باینری | `open("a.jpg", "rb")`، `io.BytesIO(...)` |
| `FSInputFile(path, filename=None)` | تعیین نام دلخواه برای فایل روی دیسک |
| `BufferedInputFile(data, filename)` | بایت‌های حافظه با نام مشخص |

```python
from chaapar.types import BufferedInputFile, FSInputFile

await bot.send_document(chat_id, FSInputFile("export.csv", filename="گزارش.csv"))
await bot.send_document(chat_id, BufferedInputFile(csv_bytes, "report.csv"), caption="گزارش امروز")
await bot.send_document(chat_id, b"%PDF-1.4 ...", document_name="report.pdf")
```

سقف‌های سرور: عکس **۵ مگابایت** (png، jpg، gif، webp)، فایل **۲۵ مگابایت** و ویدئو **۱۰۰ مگابایت**. کپشن تا ۴۰۰۰ نویسه.

### chaapy چطور تشخیص می‌دهد آپلود کند یا نه؟

```mermaid
flowchart TD
    A["مقدار photo / document"] --> B{"شیء File؟"}
    B -- بله --> R["ارسال file_id بدون آپلود"]
    B -- خیر --> C{"رشته‌ای که با http:// یا https:// شروع می‌شود؟"}
    C -- بله --> U["ارسال لینک؛ سرور دانلود می‌کند"]
    C -- خیر --> D{"رشته‌ای شبیه file_id و فایلی با این نام روی دیسک نیست؟"}
    D -- بله --> R
    D -- خیر --> F["آپلود multipart (مسیر، bytes، stream، InputFile)"]
```

یک `file_id` رشته‌ای حداقل ۱۶ کاراکتر از `A-Z a-z 0-9 _ -` است، بدون نقطه یا اسلش؛ پس با نام فایلی مثل `photo.jpg` اشتباه گرفته نمی‌شود.

### نکته‌های آپلود

- **سرور پسوند را با محتوا مقایسه می‌کند.** برای عکسِ `bytes` بدون نام، chaapy نوع را از چند بایت اول (PNG، JPEG، GIF، WEBP) حدس می‌زند و نام مناسب می‌گذارد.
- **`bytes` در `send_document` نام با پسوند می‌خواهد:** `document_name="report.pdf"`؛ وگرنه `ValueError`. همین برای stream بی‌نام (مثل `BytesIO`) هم صادق است.
- stream تا انتها خوانده می‌شود؛ اگر قبلاً بخشی از آن را خوانده‌اید، اول `seek(0)` کنید.

## اشتباه‌های رایج

??? failure "ارسال `message.photo` یا `message.document`"
    این فیلدهای رشته‌ای قدیمی فقط **مسیر فایل روی سرور چاپار**اند و برای سازگاری مانده‌اند. نه دانلود می‌شوند نه ارسال؛ chaapy خطای `FileNotFoundError` می‌دهد که می‌گوید از `file_id` استفاده کنید. همیشه `message.photo_file` / `message.document_file` را به کار ببرید.

??? failure "`Forbidden: Bot has no access to this file`"
    ربات فقط به فایل گفتگوهایی دسترسی دارد که **الان** عضوشان است. اگر ربات از گروه بیرون رفته یا پیام حذف شده، فایل در دسترس نیست.

??? failure "`File content does not match its extension`"
    نام فایل با محتوایش نمی‌خواند؛ مثلاً بایت‌های PNG با نام `photo.jpg`. نام درست بدهید یا بگذارید chaapy نوع عکس را تشخیص دهد.

??? failure "پیام رمزنگاری‌شده فایل ندارد"
    پیام‌های رمزنگاری سرتاسری هیچ شیء فایلی ندارند و `content_type` آن‌ها `"encrypted"` است.

## تست فایل‌ها بدون شبکه

```python
from chaapar import Dispatcher, F
from chaapar.testing import BotTester

dp = Dispatcher()

@dp.message(F.photo_file)
def got_photo(message, bot):
    size = len(bot.download(message.photo_file))
    message.answer(f"{size} بایت گرفتم")
    bot.send_photo(message.chat.id, message.photo_file)        # بدون آپلود دوباره

tester = BotTester(dp)
result = tester.send_photo(content=b"\xff\xd8\xff" + b"0" * 7)   # bot.download همین بایت‌ها را برمی‌گرداند
assert result.texts == ["10 بایت گرفتم"]
assert result.calls_of("sendPhoto")[0].params["photo"] == result.update.message.photo_file.file_id
```

بیشتر در [تست ربات](../tools/testing.md#files).
