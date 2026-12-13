# آموزش: ربات فایل

یک ربات «کتابخانهٔ فایل» می‌سازیم که:

- مشخصات هر عکس را می‌گوید و همان عکس را **بدون آپلود دوباره** برمی‌گرداند؛
- هر فایل را روی دیسک **دانلود** می‌کند و فایل تکراری را با `file_unique_id` تشخیص می‌دهد؛
- با `/files` فهرست فایل‌های کاربر را با دکمه نشان می‌دهد و با کلیک، فایل را از `file_id` دوباره می‌فرستد؛
- با `/url` عکسی را از یک لینک عمومی می‌فرستد.

```mermaid
sequenceDiagram
    actor U as کاربر
    participant B as ربات
    participant S as سرور چاپار
    U->>B: فایل report.pdf
    B->>S: getFile + دانلود (Bearer)
    S-->>B: بایت‌ها → downloads/report.pdf
    B-->>U: «ذخیره شد»
    U->>B: /files
    B-->>U: فهرست با دکمه
    U->>B: کلیک روی report.pdf
    B->>S: sendDocument(file_id) بدون آپلود
    S-->>U: همان فایل
```

## <span class="chaapy-step">۱</span> ایمپورت‌ها و تنظیمات

```python
--8<-- "docs/snippets/file_bot_async.py:imports"
```

```python
--8<-- "docs/snippets/file_bot_async.py:setup"
```

- **کلید کتابخانه `file_unique_id` است**، نه `file_id`: یک فایل اگر دو بار فرستاده شود (حتی از پیام‌ها یا کاربران مختلف) `file_unique_id` یکسان ولی `file_id` متفاوت دارد. برای تشخیص تکراری بودن، `file_unique_id` درست است؛ برای **ارسال**، `file_id` را نگه می‌داریم.
- `FileCb` فقط `file_unique_id` را در callback_data می‌گذارد که کوتاه است و در ۶۴ بایت جا می‌شود. `file_id` معمولاً طولانی‌تر است و ممکن است جا نشود.

## <span class="chaapy-step">۲</span> عکس: اندازه و ارسال دوباره

```python
--8<-- "docs/snippets/file_bot_async.py:photo"
```

- `F.photo_file` یعنی «پیام عکس دارد». برای فایل‌های دیگر `F.document_file`.
- `bot.download(photo)` بدون مقصد، محتوا را به‌صورت `bytes` برمی‌گرداند. برای عکس‌های کوچک مناسب است؛ برای فایل‌های بزرگ مستقیم روی دیسک بنویسید.
- `photo.width`، `photo.height` و `message.caption` بدون هیچ درخواست اضافه در دسترس‌اند.
- `bot.send_photo(chat_id, photo)` شیء فایل را می‌گیرد و فقط `file_id` را می‌فرستد؛ آپلودی انجام نمی‌شود.

## <span class="chaapy-step">۳</span> فایل: دانلود روی دیسک و تشخیص تکراری

```python
--8<-- "docs/snippets/file_bot_async.py:document"
```

- `f.file_size` پیش از دانلود معلوم است؛ فایل خیلی بزرگ را بدون مصرف پهنای باند رد می‌کنیم.
- اگر `destination` یک **پوشه** باشد، فایل با نام خودش در آن ذخیره می‌شود و `Path` برمی‌گردد. پوشه باید وجود داشته باشد؛ برای همین `mkdir(exist_ok=True)`.
- اگر دانلود وسط کار خطا بدهد، chaapy فایل نیمه‌کاره را پاک می‌کند.

!!! warning "امنیت نام فایل"
    chaapy فقط بخش آخر نام فایل (`basename`) را به کار می‌برد، پس نامی مثل `../../etc/passwd` بیرون از پوشه نوشته نمی‌شود. با این حال دو کاربر می‌توانند فایل هم‌نام بفرستند و دومی اولی را بازنویسی کند؛ در ربات واقعی برای هر کاربر پوشهٔ جدا بسازید یا نام را با `file_unique_id` یکتا کنید.

## <span class="chaapy-step">۴</span> کتابخانه و ارسال دوباره

```python
--8<-- "docs/snippets/file_bot_async.py:library"
```

- دکمه‌ها حداکثر ۸ فایل اول را نشان می‌دهند (سقف ۸ ردیف دکمهٔ شیشه‌ای). برای فهرست بلند از [Pagination](../tools/pagination-menu.md) استفاده کنید.
- در `send_back` اول `query.answer()` می‌کنیم تا دکمه منتظر نماند، بعد فایل را می‌فرستیم.
- `ChatActionSender.upload_document` تا پایان ارسال «در حال ارسال فایل…» را نشان می‌دهد.

## <span class="chaapy-step">۵</span> ارسال با لینک

```python
--8<-- "docs/snippets/file_bot_async.py:url"
```

سرور چاپار خودش فایل را از لینک دانلود می‌کند؛ فقط `http(s)` عمومی روی پورت ۸۰/۴۴۳ با همان سقف حجم آپلود. اگر دانلود نشود (۴۰۴، آدرس خصوصی، حجم زیاد)، `BadRequest` با توضیح سرور می‌رسد و ما آن را به کاربر نشان می‌دهیم.

## <span class="chaapy-step">۶</span> اجرا

```python
--8<-- "docs/snippets/file_bot_async.py:main"
```

## تست

```python title="test_file_bot.py"
import file_bot
from chaapar.testing import BotTester

def test_photo_is_measured_and_sent_back(tmp_path):
    t = BotTester(file_bot.dp)
    r = t.send_photo("عکس من", content=b"\xff\xd8\xff" + b"0" * 997)
    assert "1,000 بایت" in r.texts[0]
    assert r.calls_of("sendPhoto")[0].params["photo"] == r.update.message.photo_file.file_id

def test_documents_are_saved_once(tmp_path):
    file_bot.DOWNLOAD_DIR = tmp_path
    t = BotTester(file_bot.dp, user_id=11)
    r = t.send_document("report.pdf", content=b"%PDF-1.4 hello")
    assert "ذخیره شد" in r.text
    assert (tmp_path / "report.pdf").read_bytes() == b"%PDF-1.4 hello"

    again = t.updates.document("report.pdf", file_id="test-doc-again-0000001")
    again["message"]["document_file"]["file_unique_id"] = r.update.message.document_file.file_unique_id
    assert "قبلاً" in t.feed(again).text

    assert "report.pdf" in t.send_text("/files").text
    sent = t.press_button("report.pdf").calls_of("sendDocument")[0]
    assert sent.params["document"] == r.update.message.document_file.file_id

def test_big_files_are_refused():
    t = BotTester(file_bot.dp, user_id=12)
    r = t.feed(t.updates.document("movie.mkv", file_size=200 * 1024 * 1024))
    assert "بزرگ" in r.text

def test_send_by_url():
    t = BotTester(file_bot.dp)
    r = t.send_text("/url https://example.com/cat.jpg")
    assert r.calls_of("sendPhoto")[0].params["photo"] == "https://example.com/cat.jpg"
```

## کد کامل

=== "async"

    ```python title="file_bot.py"
    --8<-- "docs/snippets/file_bot_async.py"
    ```

=== "sync"

    ```python title="file_bot.py"
    --8<-- "docs/snippets/file_bot_sync.py"
    ```

## ایده‌های بعدی

- `LIBRARY` را در دیتابیس بگذارید (کاربر، `file_unique_id`، `file_id`، نام).
- آلبوم‌ها را با `message.media` پردازش کنید؛ هر آیتم یک شیء فایل با `type` است.
- پیام صوتی: `message.voice.duration` را بخوانید و فایل را برای تبدیل گفتار به متن بفرستید.
