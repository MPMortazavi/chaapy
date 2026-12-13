"""Dependency-free WSGI webhook app for the sync :class:`~chaapar.Bot`.

Works with Flask/Django-style deployments (gunicorn, uWSGI, waitress...) or the
standard library:

>>> from wsgiref.simple_server import make_server
>>> app = make_wsgi_app(dp, bot, secret_token="s3cr3t", path="/hook")
>>> make_server("0.0.0.0", 8080, app).serve_forever()

The update is processed in a background thread so the server answers inside
Chaapar's 4 s deadline; updates of one chat are processed in the order received.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Iterable, Optional

from ..client.base import BaseBot
from ..dispatcher.dispatcher import Dispatcher
from ..dispatcher.ordering import SyncChatSequencer, raw_order_key

logger = logging.getLogger("chaapar.webhook")


def make_wsgi_app(
    dispatcher: Dispatcher,
    bot: BaseBot,
    secret_token: Optional[str] = None,
    path: str = "/webhook",
    workers: int = 4,
    **kwargs: Any,
) -> Callable[..., Iterable[bytes]]:
    executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="chaapar-webhook")
    sequencer = SyncChatSequencer(executor)  # in order within a chat, concurrent across chats
    prepared = threading.Event()
    prepare_lock = threading.Lock()

    def process(payload: Any) -> None:
        try:
            if not prepared.is_set():
                # other workers wait for getMe instead of running without bot_username
                with prepare_lock:
                    if not prepared.is_set():
                        try:
                            asyncio.run(dispatcher.prepare(bot))
                        except Exception:  # noqa: BLE001
                            logger.warning("getMe failed; @mention checks are disabled")
                        prepared.set()
            asyncio.run(dispatcher.feed_update(bot, payload, **kwargs))
        except Exception:  # noqa: BLE001
            logger.exception("Error while processing webhook update")

    def app(environ: dict, start_response: Callable[..., Any]) -> Iterable[bytes]:
        if environ.get("PATH_INFO", "") != path:
            start_response("404 Not Found", [("Content-Type", "text/plain")])
            return [b"not found"]
        if environ.get("REQUEST_METHOD") != "POST":
            start_response("405 Method Not Allowed", [("Content-Type", "text/plain")])
            return [b"method not allowed"]
        received = environ.get("HTTP_X_CHAAPAR_SECRET", "")
        try:  # PEP 3333: header values are latin-1 decoded; the server sends UTF-8
            received = received.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
        headers = {"X-Chaapar-Secret": received}
        if not dispatcher.check_webhook_secret(headers, secret_token):
            start_response("401 Unauthorized", [("Content-Type", "text/plain")])
            return [b"unauthorized"]
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        body = environ["wsgi.input"].read(length) if length else b""
        try:
            payload = json.loads(body or b"{}")
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            start_response("400 Bad Request", [("Content-Type", "text/plain")])
            return [b"bad json"]
        sequencer.submit(raw_order_key(bot, payload), lambda: process(payload))
        start_response("200 OK", [("Content-Type", "application/json")])
        return [b'{"ok":true}']

    app.executor = executor  # type: ignore[attr-defined]
    return app


__all__ = ["make_wsgi_app"]
