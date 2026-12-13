# نمایش وضعیت (ChatActionSender)

وقتی ربات چند ثانیه مشغول کاری است (فراخوانی یک سرویس هوش مصنوعی، ساختن گزارش، آپلود فایل بزرگ)، بهتر است کاربر «در حال نوشتن…» یا «در حال ارسال فایل…» را ببیند. `sendChatAction` این وضعیت را فقط چند ثانیه نشان می‌دهد؛ `ChatActionSender` تا وقتی کارتان تمام نشده آن را تکرار می‌کند.

## استفاده

=== "async"

    ```python
    from chaapar import ChatActionSender
    from chaapar.filters import Command

    @dp.message(Command("ask"))
    async def ask(message):
        async with ChatActionSender.typing(message.bot, message.chat.id):
            answer = await slow_ai_call(message.text)
        await message.answer(answer)
    ```

=== "sync"

    ```python
    from chaapar import ChatActionSender
    from chaapar.filters import Command

    @dp.message(Command("ask"))
    def ask(message):
        with ChatActionSender.typing(message.bot, message.chat.id):
            answer = slow_ai_call(message.text)
        message.answer(answer)
    ```

میانبرها: `ChatActionSender.typing(...)`، `.thinking(...)`، `.upload_photo(...)` و `.upload_document(...)`. برای اکشن‌های دیگر سازنده را مستقیم صدا بزنید:

```python
from chaapar.types import ChatAction

async with ChatActionSender(bot, chat_id, ChatAction.RECORD_VOICE, interval=4.0, initial_sleep=1.0):
    ...
```

| پارامتر | پیش‌فرض | توضیح |
|---|---|---|
| `bot` | — | ربات (`Bot` یا `AsyncBot`) |
| `chat_id` / `user_id` | — | یکی لازم است |
| `action` | `"typing"` | یکی از مقدارهای `ChatAction` |
| `interval` | `4.0` | هر چند ثانیه اکشن دوباره فرستاده شود |
| `initial_sleep` | `0.0` | اگر کار زودتر از این تمام شود اصلاً اکشنی فرستاده نمی‌شود |

## پشت صحنه

- در async یک task پس‌زمینه و در sync یک thread پس‌زمینه اکشن را تکرار می‌کند. با تمام شدن بلوک (حتی با خطا) متوقف می‌شود.
- `ttl` هر اکشن کمی بیشتر از `interval` تنظیم می‌شود (`interval + 2`، بین ۱ تا ۳۰۰) تا بین دو ارسال وضعیت خاموش نشود.
- خطای ارسال اکشن نادیده گرفته می‌شود؛ هیچ‌وقت هندلر شما را خراب نمی‌کند.
- چاپار هر ربات را در هر گفتگو فقط با یک وضعیت فعال نگه می‌دارد و با ارسال پیام بعدی آن را برمی‌دارد.

!!! tip "initial_sleep برای کارهای گاهی کوتاه"
    اگر کار معمولاً سریع است ولی گاهی طول می‌کشد، `initial_sleep=1.0` بگذارید تا برای پاسخ‌های فوری وضعیتی چشمک نزند.

!!! warning "هر اکشن یک فراخوانی API است"
    اگر ربات سقف نرخ دارد، `interval` خیلی کوچک سهمیه را هدر می‌دهد. پیش‌فرض ۴ ثانیه مناسب است.
