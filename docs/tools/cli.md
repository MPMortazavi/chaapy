# خط فرمان (CLI)

با نصب chaapy دستور `chaapy` در دسترس است (نام `chaapar` و `python -m chaapar` هم همین کار را می‌کنند).

## `chaapy new`

یک پروژهٔ آمادهٔ اجرا با یک تست سبز می‌سازد:

```bash
chaapy new mybot            # Bot (sync)؛ همان --sync
chaapy new mybot --async    # AsyncBot
```

```text
mybot/
├── bot.py              # ربات: /start و echo
├── tests/
│   ├── conftest.py     # افزودن پوشهٔ پروژه به sys.path
│   └── test_bot.py     # تست /start با BotTester یا AsyncBotTester
├── requirements.txt    # chaapy، pytest (و pytest-asyncio برای --async)
├── .env.example        # CHAAPAR_TOKEN=
└── .gitignore          # .env، __pycache__/، .venv/
```

اجرا و تست:

```bash
cd mybot
pip install -r requirements.txt
export CHAAPAR_TOKEN=...
python bot.py
pytest
```

`bot.py` تولیدشده در نسخهٔ sync این است:

```python title="mybot/bot.py"
import os

from chaapar import Bot, Dispatcher, F
from chaapar.types import Message

dp = Dispatcher()


@dp.message(F.text == "/start")
def start(message: Message) -> None:
    message.answer("سلام! من mybot هستم.")


@dp.message(F.text)
def echo(message: Message) -> None:
    message.answer(message.text)


if __name__ == "__main__":
    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]))
```

نکته‌ها:

- نام پروژه باید با حرف یا `_` شروع شود و فقط حرف انگلیسی، عدد، `_` و `-` داشته باشد.
- اگر پوشه از قبل وجود داشته باشد، چیزی بازنویسی نمی‌شود و خطا می‌گیرید (کد خروج ۱).
- `.env.example` را به `.env` کپی کنید و توکن را آنجا بگذارید؛ `.gitignore` آن را از گیت بیرون نگه می‌دارد. (`bot.py` تولیدشده توکن را از متغیر محیطی می‌خواند؛ برای خواندن خودکار `.env` از ابزاری مثل `python-dotenv` استفاده کنید.)

## `chaapy version`

```bash
$ chaapy version
0.3.2
```

## از داخل پایتون

```python
from chaapar.cli import create_project

root = create_project("mybot", use_async=True)   # Path پوشهٔ ساخته‌شده
```
