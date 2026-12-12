"""Async bot behind a webhook (aiohttp). pip install chaapar-bot[aiohttp]"""
import os

from aiohttp import web

from chaapar import AsyncBot, Dispatcher, F
from chaapar.webhook.aiohttp_server import SimpleRequestHandler, setup_application

SECRET = os.environ.get("WEBHOOK_SECRET", "change-me")
BASE_URL = os.environ["WEBHOOK_BASE_URL"]  # e.g. https://bot.example.com

dp = Dispatcher()


@dp.message(F.text)
async def echo(message):
    await message.answer(message.text)


def main() -> None:
    bot = AsyncBot(os.environ["CHAAPAR_TOKEN"])
    app = web.Application()
    SimpleRequestHandler(dp, bot, secret_token=SECRET).register(app, path="/chaapar")
    setup_application(app, dp, bot=bot, webhook_url=f"{BASE_URL}/chaapar", secret_token=SECRET)
    web.run_app(app, host="0.0.0.0", port=8080)


if __name__ == "__main__":
    main()
