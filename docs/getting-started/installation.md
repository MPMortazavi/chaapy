# نصب

chaapy روی پایتون **۳.۱۰ تا ۳.۱۴** کار می‌کند و تنها وابستگی اجباری‌اش [`httpx`](https://www.python-httpx.org/) است.

## نصب از PyPI

```bash
pip install chaapy
```

بستهٔ PyPI `chaapy` نام دارد ولی در کد با `chaapar` ایمپورت می‌شود:

```python
import chaapar
print(chaapar.__version__)   # 0.4.0
```

## قابلیت‌های اختیاری

بعضی قابلیت‌ها وابستگی اضافه دارند. فقط وقتی لازمشان دارید نصبشان کنید:

| دستور | برای چه |
|---|---|
| `pip install "chaapy[aiohttp]"` | سرور وب‌هوک async با [aiohttp](../guide/polling-webhook.md#aiohttp) |
| `pip install "chaapy[redis]"` | ذخیرهٔ [FSM روی Redis](../guide/fsm.md#redis) |
| `pip install "chaapy[aiohttp,redis]"` | هر دو |

!!! tip "بقیه‌اش بدون وابستگی است"
    وب‌هوک WSGI، ضداسپم، ارسال همگانی، صفحه‌بندی، منو، چندزبانه و ابزار تست هیچ وابستگی تازه‌ای نمی‌خواهند.

## محیط مجازی (پیشنهادی)

=== "Linux / macOS"

    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    pip install chaapy
    ```

=== "Windows"

    ```powershell
    py -m venv .venv
    .venv\Scripts\activate
    pip install chaapy
    ```

## گرفتن توکن ربات

1. در چاپار با `@botfather` گفتگو کنید و `/newbot` را بفرستید.
2. یک نام و بعد یک نام کاربری بدهید که با `bot` تمام شود (مثل `myshop_bot`).
3. توکنی به شکل `<bot_id>:<32 hex>` می‌گیرید.
4. از حساب خودتان به ربات پیام بدهید (مثلاً `/start`)؛ ربات فقط به کسانی پیام خصوصی می‌دهد که استارتش کرده‌اند.

توکن را در متغیر محیطی نگه دارید، نه در کد:

=== "Linux / macOS"

    ```bash
    export CHAAPAR_TOKEN="123456:0123456789abcdef0123456789abcdef"
    ```

=== "Windows"

    ```powershell
    $env:CHAAPAR_TOKEN = "123456:0123456789abcdef0123456789abcdef"
    ```

!!! warning "توکن مثل گذرواژه است"
    توکن را در مخزن گیت نگذارید. اگر لو رفت، فوراً با `/revoke @username` در بات‌فادر توکن تازه بگیرید. chaapy قالب توکن را همان ابتدا بررسی می‌کند و برای توکن بدشکل `ValueError` می‌دهد.

## سریع‌ترین راه: ساخت پروژه با CLI

```bash
chaapy new mybot          # نسخهٔ sync؛ برای async: chaapy new mybot --async
cd mybot
export CHAAPAR_TOKEN=...
python bot.py
```

این دستور یک پروژهٔ آماده با `bot.py`، یک تست، `requirements.txt` و `.env.example` می‌سازد. جزئیات در [خط فرمان (CLI)](../tools/cli.md).

## نصب برای توسعهٔ خود کتابخانه

```bash
git clone https://github.com/MPMortazavi/chaapy.git
cd chaapy
pip install -e ".[dev]"
pytest
```

برای ساختن همین مستندات روی سیستم خودتان:

```bash
pip install -e ".[docs]"
mkdocs serve
```
