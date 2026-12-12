"""Webhook server for :class:`~chaapar.AsyncBot` on top of aiohttp.

>>> from aiohttp import web
>>> from chaapar.webhook.aiohttp_server import SimpleRequestHandler, setup_application
>>> app = web.Application()
>>> SimpleRequestHandler(dp, bot, secret_token="s3cr3t").register(app, path="/hook")
>>> setup_application(app, dp, bot=bot)
>>> web.run_app(app, port=8080)

Chaapar delivers each update once, with a 4 s deadline, and ignores the response,
so the handler answers immediately and processes the update in the background.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional, Set

try:
    from aiohttp import web
except ImportError as e:  # pragma: no cover
    raise ImportError("Install aiohttp to use the webhook server: pip install chaapar-bot[aiohttp]") from e

from ..client.base import BaseBot
from ..dispatcher.dispatcher import Dispatcher

logger = logging.getLogger("chaapar.webhook")


class SimpleRequestHandler:
    def __init__(
        self,
        dispatcher: Dispatcher,
        bot: BaseBot,
        secret_token: Optional[str] = None,
        handle_in_background: bool = True,
        **kwargs: Any,
    ) -> None:
        self.dispatcher = dispatcher
        self.bot = bot
        self.secret_token = secret_token
        self.handle_in_background = handle_in_background
        self.kwargs = kwargs
        self._tasks: Set[asyncio.Task] = set()

    def register(self, app: "web.Application", path: str = "/webhook") -> None:
        app.router.add_post(path, self.handle)
        app.on_shutdown.append(self._on_shutdown)

    async def _on_shutdown(self, app: "web.Application") -> None:
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def handle(self, request: "web.Request") -> "web.Response":
        if not self.dispatcher.check_webhook_secret(request.headers, self.secret_token):
            return web.Response(status=401, text="unauthorized")
        try:
            payload = await request.json()
        except Exception:  # noqa: BLE001
            payload = None
        if not isinstance(payload, dict):
            return web.Response(status=400, text="bad json")
        coro = self._process(payload)
        if self.handle_in_background:
            task = asyncio.create_task(coro)
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        else:
            await coro
        return web.json_response({"ok": True})

    async def _process(self, payload: Any) -> None:
        try:
            await self.dispatcher.feed_update(self.bot, payload, **self.kwargs)
        except Exception:  # noqa: BLE001
            logger.exception("Error while processing webhook update")


def setup_application(app: "web.Application", dispatcher: Dispatcher, bot: BaseBot,
                      webhook_url: Optional[str] = None, secret_token: Optional[str] = None,
                      **kwargs: Any) -> None:
    """Run startup/shutdown hooks with the app; optionally call ``setWebhook``."""

    async def on_startup(_: "web.Application") -> None:
        await dispatcher.prepare(bot)
        if webhook_url:
            await bot.set_webhook(webhook_url, secret_token=secret_token)  # type: ignore[misc]
        await dispatcher.emit_startup({**dispatcher.workflow_data, **kwargs, "bot": bot, "bots": (bot,),
                                       "dispatcher": dispatcher})

    async def on_shutdown(_: "web.Application") -> None:
        await dispatcher.emit_shutdown({**dispatcher.workflow_data, **kwargs, "bot": bot, "bots": (bot,),
                                        "dispatcher": dispatcher})
        await bot.close()  # type: ignore[misc]
        await dispatcher.storage.aclose()

    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)


__all__ = ["SimpleRequestHandler", "setup_application"]
