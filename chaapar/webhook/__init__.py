"""Webhook integrations.

* :mod:`chaapar.webhook.aiohttp_server` – for ``AsyncBot`` (needs ``aiohttp``)
* :mod:`chaapar.webhook.wsgi` – for the sync ``Bot`` (no extra dependency)

Any other framework (FastAPI, Django, Flask...) can call
``await dispatcher.feed_webhook_update(bot, body, headers, secret_token)``.
"""
from .wsgi import make_wsgi_app

__all__ = ["make_wsgi_app"]
