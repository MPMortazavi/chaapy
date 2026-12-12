"""Anti-flood (throttling) middleware. Pure Python, no extra dependencies."""
from __future__ import annotations

import inspect
import threading
import time
from collections import deque
from typing import Any, Awaitable, Callable, Deque, Dict, Hashable, Optional, Union

from .event import BaseMiddleware, CancelHandler

OnThrottled = Callable[[Any, Dict[str, Any], float], Any]


class ThrottlingMiddleware(BaseMiddleware):
    """Allow at most ``limit`` events per ``period`` seconds for each user (or chat).

    >>> dp.message.middleware(ThrottlingMiddleware(limit=3, period=2, notify="یواش‌تر 🙂"))

    * ``key``: ``"user"`` (default), ``"chat"``, ``"user_chat"`` or a function
      ``(event, data) -> hashable``.
    * ``notify``: text sent once per flood burst (callbacks get it as a toast).
    * ``on_throttled(event, data, retry_after)``: custom reaction instead of ``notify``.
    * ``exempt``: user ids that are never throttled (e.g. admins).

    Per-handler override when registered as an inner middleware
    (``dp.message.middleware(...)``)::

        @dp.message(Command("start"), flags={"throttling": False})       # never throttled
        @dp.message(Command("search"), flags={"throttling": (1, 10)})    # 1 per 10 s

    Throttled events are dropped and the handler is not called.
    """

    def __init__(self, limit: int = 1, period: float = 0.5, *,
                 key: Union[str, Callable[[Any, Dict[str, Any]], Hashable]] = "user",
                 notify: Optional[str] = None,
                 on_throttled: Optional[OnThrottled] = None,
                 exempt: Any = (),
                 clock: Callable[[], float] = time.monotonic) -> None:
        if limit < 1 or period <= 0:
            raise ValueError("limit must be >= 1 and period > 0")
        self.limit = limit
        self.period = period
        self.key = key
        self.notify = notify
        self.on_throttled = on_throttled
        self.exempt = frozenset(exempt)
        self._clock = clock
        self._hits: Dict[Hashable, Deque[float]] = {}
        self._notified: Dict[Hashable, float] = {}
        self._lock = threading.Lock()
        self._last_cleanup = clock()

    # -- helpers ---------------------------------------------------------------
    def _make_key(self, event: Any, data: Dict[str, Any]) -> Optional[Hashable]:
        if callable(self.key):
            return self.key(event, data)
        user = data.get("event_from_user")
        chat = data.get("event_chat")
        uid = getattr(user, "id", None)
        cid = getattr(chat, "id", None)
        if self.key == "user":
            return ("u", uid if uid is not None else cid)
        if self.key == "chat":
            return ("c", cid if cid is not None else uid)
        if self.key == "user_chat":
            return ("uc", uid, cid)
        raise ValueError(f"unknown throttling key: {self.key!r}")

    def _rule(self, data: Dict[str, Any]) -> Optional[tuple]:
        handler = data.get("handler")
        flag = getattr(handler, "flags", {}).get("throttling", True) if handler is not None else True
        if flag is False or flag is None:
            return None
        if isinstance(flag, (tuple, list)):
            return int(flag[0]), float(flag[1]), id(handler)
        if isinstance(flag, (int, float)) and not isinstance(flag, bool):
            return 1, float(flag), id(handler)
        return self.limit, self.period, None

    def _cleanup(self, now: float) -> None:
        if now - self._last_cleanup < 60:
            return
        self._last_cleanup = now
        for k in [k for k, q in self._hits.items() if not q or now - q[-1] > 3600]:
            self._hits.pop(k, None)
            self._notified.pop(k, None)

    def check(self, key: Hashable, limit: int, period: float) -> float:
        """Register a hit; return 0 if allowed, else seconds until the next allowed hit."""
        now = self._clock()
        with self._lock:
            self._cleanup(now)
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= period:
                q.popleft()
            if len(q) < limit:
                q.append(now)
                self._notified.pop(key, None)
                return 0.0
            return max(period - (now - q[0]), 0.001)

    # -- middleware ------------------------------------------------------------
    async def __call__(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
                       event: Any, data: Dict[str, Any]) -> Any:
        user = data.get("event_from_user")
        if getattr(user, "id", None) in self.exempt:
            return await handler(event, data)
        rule = self._rule(data)
        if rule is None:
            return await handler(event, data)
        limit, period, scope = rule
        key = self._make_key(event, data)
        if key is None:
            return await handler(event, data)
        if scope is not None:
            key = (key, scope)
        # an event is counted once per rule: when a handler raises SkipHandler, the next
        # matching handler runs this (inner) middleware again for the same event
        scratch = data.get("_chaapar_feed")
        if isinstance(scratch, dict):
            counted = scratch.setdefault(("throttling", id(self)), set())
            if key in counted:
                return await handler(event, data)
            counted.add(key)
        retry_after = self.check(key, limit, period)
        if not retry_after:
            return await handler(event, data)
        await self._react(key, event, data, retry_after)
        # drop the event completely: returning UNHANDLED would let it fall through
        # to the handlers of the next routers
        raise CancelHandler

    async def _react(self, key: Hashable, event: Any, data: Dict[str, Any], retry_after: float) -> None:
        if self.on_throttled is not None:
            result = self.on_throttled(event, data, retry_after)
            if inspect.isawaitable(result):
                await result
            return
        is_callback = not hasattr(event, "message_id") and hasattr(event, "data") and hasattr(event, "answer")
        first = False
        if self.notify:
            with self._lock:
                if key not in self._notified:  # notify once per burst
                    self._notified[key] = self._clock()
                    first = True
        text = self.notify.format(retry_after=round(retry_after, 1)) if first and self.notify else None
        try:
            if is_callback:  # always answer, or the button keeps spinning
                result = event.answer(text=text)
            elif text and hasattr(event, "message_id"):
                result = event.answer(text)
            else:
                return
            if inspect.isawaitable(result):
                await result
        except Exception:  # never let a notification break the update
            pass
