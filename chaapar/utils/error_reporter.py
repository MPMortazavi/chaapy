"""Send a short report of handler errors to admin chats (opt-in).

>>> ErrorReporter(admin_ids=[111]).setup(dp)

The reporter is an outer middleware of ``dp.errors``: your own error handlers
still run first, and by default only errors that none of them handled are
reported. Reports are deduplicated (the same error is sent once per
``dedup_period``, with a count of the repeats), capped per minute and cut to
the 4000-character message limit, keeping the end of the traceback.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback
from collections import deque
from typing import Any, Callable, Deque, Dict, Hashable, Iterable, Optional, Tuple, Type, Union

from ..dispatcher.event import UNHANDLED, BaseMiddleware, CancelHandler
from ..exceptions import TooManyRequests
from ._maybe import drive, maybe_await

logger = logging.getLogger("chaapar.error_reporter")

MAX_TEXT = 4000  # sendMessage limit (characters)


class ErrorReporter(BaseMiddleware):
    """Report errors to ``admin_ids`` (one chat id or several).

    :param bot: bot used to send reports (default: the bot that got the update).
    :param report_handled: also report errors an error handler handled.
    :param ignore: exception classes that are never reported (e.g. ``Forbidden``).
        Rate-limit errors (``TooManyRequests``) are never reported: a report would only
        add more calls to a bot that is already over its limit.
    :param dedup_period: seconds during which the same error (same type and place)
        is reported only once; the next report says how many were skipped.
    :param max_per_minute: at most this many reports per minute in total.
    :param max_length: report length in characters (at most 4000).
    :param include_update: add the event type, user, chat and text to the report.
    """

    def __init__(self, admin_ids: Union[int, Iterable[int]], *, bot: Any = None,
                 report_handled: bool = False,
                 ignore: Iterable[Type[BaseException]] = (),
                 dedup_period: float = 60.0, max_per_minute: int = 20,
                 max_length: int = MAX_TEXT, include_update: bool = True,
                 clock: Callable[[], float] = time.monotonic) -> None:
        ids = (admin_ids,) if isinstance(admin_ids, int) else tuple(admin_ids)
        if not ids:
            raise ValueError("admin_ids needs at least one chat id")
        if max_per_minute < 1 or dedup_period < 0:
            raise ValueError("max_per_minute must be >= 1 and dedup_period >= 0")
        self.admin_ids = ids
        self.bot = bot
        self.report_handled = report_handled
        self.ignore = tuple(ignore)
        self.dedup_period = dedup_period
        self.max_per_minute = max_per_minute
        self.max_length = max(200, min(int(max_length), MAX_TEXT))
        self.include_update = include_update
        self._clock = clock
        self._lock = threading.Lock()
        self._last: Dict[Hashable, float] = {}
        self._repeats: Dict[Hashable, int] = {}
        self._sent: Deque[float] = deque()
        self._dropped = 0  # skipped by the per-minute cap, told in the next report

    def setup(self, dispatcher: Any) -> "ErrorReporter":
        """Register on ``dispatcher.errors`` (outer middleware). Returns ``self``."""
        dispatcher.errors.outer_middleware(self)
        return self

    # -- middleware ------------------------------------------------------------
    async def __call__(self, handler: Callable[..., Any], event: Any, data: Dict[str, Any]) -> Any:
        try:
            result = await handler(event, data)
        except CancelHandler:
            raise
        except Exception as exc:  # an error handler failed: report that error too
            await self._areport(data.get("bot"), exc, getattr(event, "update", None))
            raise
        if result is UNHANDLED or self.report_handled:
            await self._areport(data.get("bot"), getattr(event, "exception", None), getattr(event, "update", None))
        return result

    async def _areport(self, bot: Any, exception: Optional[BaseException], update: Any) -> None:
        bot = self.bot or bot
        if exception is None or bot is None:
            return
        await maybe_await(self.report(bot, exception, update))

    # -- public API ------------------------------------------------------------
    def report(self, bot: Any, exception: BaseException, update: Any = None) -> Any:
        """Report one error now (also usable outside handlers, e.g. in a background job).

        Follows the same dedup / rate rules. Returns ``True`` when a report was sent
        to at least one admin (an awaitable of it for an async bot). Never raises
        because of a failed send.
        """
        bot = self.bot or bot
        return drive(self._report_steps(bot, exception, update), bool(getattr(bot, "is_async", False)))

    def signature(self, exception: BaseException) -> Hashable:
        """What makes two errors "the same": type + innermost source line."""
        frames = traceback.extract_tb(exception.__traceback__) if exception.__traceback__ else []
        where: Tuple[Any, ...] = (frames[-1].filename, frames[-1].lineno) if frames else (str(exception)[:200],)
        return (type(exception).__module__, type(exception).__qualname__, *where)

    def format(self, exception: BaseException, update: Any = None, repeats: int = 0) -> str:
        """The report text (override to customise). Always fits ``max_length``."""
        name = type(exception).__qualname__
        message = _cut(str(exception), min(500, self.max_length // 4))
        head = [f"⚠️ خطا در ربات\n{name}: {message}" if message else f"⚠️ خطا در ربات\n{name}"]
        if self.include_update and update is not None:
            head.append(_describe(update))
        if repeats:
            head.append(f"(+{repeats} خطای مشابه گزارش‌نشده)")
        header = "\n".join(h for h in head if h)
        lines = traceback.format_exception(type(exception), exception, exception.__traceback__)
        # the final "Type: message" lines are already in the header
        tail = len(traceback.format_exception_only(type(exception), exception))
        tb = "".join(lines[:-tail] if 0 < tail < len(lines) else lines).strip()
        room = self.max_length - len(header) - 2
        if room < 40:
            return _cut(header, self.max_length)
        if len(tb) > room:
            tb = "…" + tb[-(room - 1):]
        return f"{header}\n\n{tb}"

    # -- internals -------------------------------------------------------------
    def _admit(self, exception: BaseException) -> Optional[int]:
        """``None`` to skip; otherwise how many similar errors were skipped before."""
        if isinstance(exception, TooManyRequests) or (self.ignore and isinstance(exception, self.ignore)):
            return None
        sig = self.signature(exception)
        now = self._clock()
        with self._lock:
            last = self._last.get(sig)
            if last is not None and now - last < self.dedup_period:
                self._repeats[sig] = self._repeats.get(sig, 0) + 1
                return None
            while self._sent and now - self._sent[0] >= 60:
                self._sent.popleft()
            if len(self._sent) >= self.max_per_minute:
                self._dropped += 1
                return None
            self._sent.append(now)
            self._last[sig] = now
            repeats = self._repeats.pop(sig, 0) + self._dropped
            self._dropped = 0
            if len(self._last) > 1000:  # forget old signatures
                for k in [k for k, t in self._last.items() if now - t >= self.dedup_period]:
                    self._last.pop(k, None)
            return repeats

    def _report_steps(self, bot: Any, exception: BaseException, update: Any):  # type: ignore[no-untyped-def]
        repeats = self._admit(exception)
        if repeats is None:
            return False
        try:
            text = self.format(exception, update, repeats)
        except Exception:  # noqa: BLE001 - a broken formatter must not hide the error
            logger.exception("ErrorReporter.format failed")
            text = _cut(f"⚠️ خطا در ربات\n{type(exception).__qualname__}: {exception}", self.max_length)
        sent = False
        for chat_id in self.admin_ids:
            try:
                yield bot.send_message(chat_id=chat_id, text=text)
                sent = True
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not send the error report to %s: %s", chat_id, exc)
        return sent


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def _describe(update: Any) -> str:
    parts = [f"رویداد: {getattr(update, 'event_type', '?')}"]
    user = getattr(update, "from_user", None)
    chat = getattr(update, "chat", None)
    if user is not None:
        uname = f" @{user.username}" if getattr(user, "username", None) else ""
        parts.append(f"کاربر: {user.id}{uname}")
    if chat is not None:
        parts.append(f"چت: {chat.id}")
    line = " · ".join(parts)
    event = getattr(update, "event", None)
    text = getattr(event, "text", None)
    if text is None:
        text = getattr(event, "data", None)
        label = "داده"
    else:
        label = "متن"
    if isinstance(text, str) and text:
        line += f"\n{label}: {_cut(text, 200)}"
    return line


__all__ = ["ErrorReporter"]
