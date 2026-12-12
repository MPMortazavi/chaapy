"""Sync bot behind a webhook using only the standard library (or gunicorn)."""
import os
from wsgiref.simple_server import make_server

from chaapar import Bot, Dispatcher, F
from chaapar.webhook import make_wsgi_app

SECRET = os.environ.get("WEBHOOK_SECRET", "change-me")
bot = Bot(os.environ["CHAAPAR_TOKEN"])
dp = Dispatcher()


@dp.message(F.text)
def echo(message):
    message.answer(message.text)


app = make_wsgi_app(dp, bot, secret_token=SECRET, path="/chaapar")  # gunicorn examples.webhook_wsgi:app

if __name__ == "__main__":
    bot.set_webhook(os.environ["WEBHOOK_BASE_URL"] + "/chaapar", secret_token=SECRET)
    make_server("0.0.0.0", 8080, app).serve_forever()
