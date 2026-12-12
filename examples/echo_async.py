"""Async echo bot (polling). Run: CHAAPAR_TOKEN=... python examples/echo_async.py"""
import logging
import os

from chaapar import AsyncBot, Dispatcher, F
from chaapar.filters import CommandStart
from chaapar.types import Message

dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(f"سلام {message.from_user.name}! هر چی بفرستی تکرارش می‌کنم.")


@dp.message(F.text)
async def echo(message: Message) -> None:
    await message.answer_chat_action("typing")
    await message.reply(message.text)


@dp.message(F.photo)
async def photo(message: Message) -> None:
    await message.answer("عکس قشنگیه 📸")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    dp.run_polling(AsyncBot(os.environ["CHAAPAR_TOKEN"]))
