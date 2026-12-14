"""Process the updates of one chat in order while different chats run concurrently.

With concurrent handling (``handle_as_tasks=True``, the aiohttp webhook in the
background, sync ``workers > 1``) two updates of the same chat could otherwise
run at the same time and race on the FSM state (e.g. two quick answers to a form
both reading the old state). Updates are keyed by bot and chat (the user when the
update has no chat); each key gets a FIFO queue drained by one worker at a time.
"""
from __future__ import annotations

import asyncio
import logging
import threading
from collections import deque
from concurrent.futures import Executor
from typing import Any, Awaitable, Callable, Deque, Dict, Hashable, Optional, Set

logger = logging.getLogger("chaapar.dispatcher")


def order_key(bot: Any, update: Any) -> Optional[Hashable]:
    """``(bot id, "chat", chat id)``, or the user when there is no chat, or ``None``."""
    bot_id = getattr(bot, "id", id(bot))
    chat = getattr(update, "chat", None)
    if chat is not None and getattr(chat, "id", None) is not None:
        return (bot_id, "chat", chat.id)
    user = getattr(update, "from_user", None)
    if user is not None and getattr(user, "id", None) is not None:
        return (bot_id, "user", user.id)
    return None


def raw_order_key(bot: Any, payload: Any) -> Optional[Hashable]:
    """:func:`order_key` for a raw update dict (e.g. a webhook body)."""
    if not isinstance(payload, dict):
        return None
    bot_id = getattr(bot, "id", id(bot))
    chat: Any = None
    user: Any = None
    for name in ("message", "channel_post"):
        event = payload.get(name)
        if isinstance(event, dict):
            chat, user = event.get("chat"), event.get("from")
            break
    else:
        query = payload.get("callback_query")
        if isinstance(query, dict):
            message = query.get("message")
            if isinstance(message, dict) and not query.get("via_inline"):  # via_inline: chat.id is 0
                chat = message.get("chat")
            user = query.get("from")
        else:
            inline = payload.get("inline_query")
            if not isinstance(inline, dict):
                return None
            user = inline.get("from")
    if isinstance(chat, dict) and chat.get("id") is not None:
        return (bot_id, "chat", chat["id"])
    return (bot_id, "user", user["id"]) if isinstance(user, dict) and user.get("id") is not None else None


class AsyncChatSequencer:
    """Runs coroutines of the same key one after another (one event loop)."""

    def __init__(self) -> None:
        self._pending: Dict[Hashable, Deque[Callable[[], Awaitable[Any]]]] = {}
        self.tasks: Set["asyncio.Task[Any]"] = set()

    def submit(self, key: Optional[Hashable], factory: Callable[[], Awaitable[Any]]) -> None:
        if key is not None:
            queue = self._pending.get(key)
            if queue is not None:  # this chat is busy: run after the updates before it
                queue.append(factory)
                return
            self._pending[key] = deque()
        task = asyncio.ensure_future(self._drain(key, factory))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _drain(self, key: Optional[Hashable], factory: Callable[[], Awaitable[Any]]) -> None:
        try:
            while True:
                try:
                    await factory()
                except Exception:  # noqa: BLE001 - one failing update must not stop the chat's queue
                    logger.exception("Unhandled error while processing an update")
                queue = self._pending.get(key) if key is not None else None
                if not queue:
                    return
                factory = queue.popleft()
        finally:
            if key is not None:
                self._pending.pop(key, None)

    async def wait(self) -> None:
        """Wait until every queued update was processed."""
        while True:
            pending = [t for t in self.tasks if not t.done()]
            if not pending:
                return
            await asyncio.gather(*pending, return_exceptions=True)


class SyncChatSequencer:
    """Runs callables of the same key one after another on a thread pool."""

    def __init__(self, executor: Executor) -> None:
        self.executor = executor
        self._pending: Dict[Hashable, Deque[Callable[[], Any]]] = {}
        self._lock = threading.Lock()

    def submit(self, key: Optional[Hashable], fn: Callable[[], Any]) -> None:
        if key is not None:
            with self._lock:
                queue = self._pending.get(key)
                if queue is not None:
                    queue.append(fn)
                    return
                self._pending[key] = deque()
        self.executor.submit(self._drain, key, fn)

    def _drain(self, key: Optional[Hashable], fn: Callable[[], Any]) -> None:
        while True:
            try:
                fn()
            except Exception:  # noqa: BLE001
                logger.exception("Unhandled error while processing an update")
            if key is None:
                return
            with self._lock:
                queue = self._pending.get(key)
                if not queue:
                    self._pending.pop(key, None)
                    return
                fn = queue.popleft()


__all__ = ["order_key", "raw_order_key", "AsyncChatSequencer", "SyncChatSequencer"]
