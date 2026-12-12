"""Sync echo bot: plain `def` handlers, no asyncio knowledge needed."""
import logging
import os

from chaapar import Bot, Dispatcher, F
from chaapar.filters import Command

dp = Dispatcher()


@dp.message(Command("start"))
def start(message):
    message.answer("سلام! من یه ربات sync هستم.")


@dp.message(F.text)
def echo(message):
    sent = message.reply(message.text)  # result is returned directly
    print("sent message", sent.message_id)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    # workers=4 -> up to 4 updates are processed at the same time
    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]), workers=4)
