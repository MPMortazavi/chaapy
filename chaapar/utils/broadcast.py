"""Send one message to many chats with rate control and per-chat results.

sync::

    result = broadcast(bot, user_ids, "اطلاعیه 📢", rate=10)
    print(result.ok, result.forbidden)        # chat id lists

async (same call, awaited)::

    result = await broadcast(abot, user_ids, "اطلاعیه 📢")

Anything else can be sent with ``send=``: ``send=lambda bot, chat_id: bot.send_photo(chat_id, data)``.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional

from ..exceptions import Forbidden, TooManyRequests

logger = logging.getLogger("chaapar.broadcast")

OK = "ok"
FORBIDDEN = "forbidden"
ERROR = "error"
NOT_SENT = "not_sent"
SKIPPED = "skipped"

SendFunc = Callable[[Any, int], Any]


@dataclass
class ChatResult:
    """Outcome for one chat.

    :ivar status: ``"ok"``, ``"forbidden"`` (403: blocked, not started, not a member),
        ``"error"`` (any other failure), ``"not_sent"`` (cancelled/stopped before it) or
        ``"skipped"`` (listed in ``skip``, e.g. already sent by an earlier run).
    :ivar result: what the send returned (e.g. the :class:`Message`) when ok.
    :ivar error: the exception when it failed.
    :ivar attempts: send attempts made (429 retries included).
    """

    chat_id: int
    status: str = NOT_SENT
    result: Any = None
    error: Optional[BaseException] = None
    attempts: int = 0


@dataclass
class BroadcastProgress:
    """Passed to ``on_progress``."""

    total: int
    done: int = 0
    ok: int = 0
    forbidden: int = 0
    failed: int = 0

    @property
    def remaining(self) -> int:
        return self.total - self.done


@dataclass
class BroadcastResult:
    """Every chat's :class:`ChatResult`, in the order the chats were given (duplicates dropped).

    :ivar cancelled: :meth:`Broadcast.cancel` was called before the end.
    :ivar stop_error: the 429 that stopped the broadcast (daily limit or a wait longer
        than ``max_wait``), if any.
    :ivar elapsed: seconds the broadcast took.
    """

    results: Dict[int, ChatResult] = field(default_factory=dict)
    cancelled: bool = False
    stop_error: Optional[BaseException] = None
    elapsed: float = 0.0

    def _ids(self, status: str) -> List[int]:
        return [cid for cid, r in self.results.items() if r.status == status]

    @property
    def ok(self) -> List[int]:
        return self._ids(OK)

    @property
    def forbidden(self) -> List[int]:
        """Chats that refused the bot (good candidates to deactivate)."""
        return self._ids(FORBIDDEN)

    @property
    def failed(self) -> List[int]:
        return self._ids(ERROR)

    @property
    def not_sent(self) -> List[int]:
        """Chats never attempted: pass ``skip=`` the others to resume later."""
        return self._ids(NOT_SENT)

    @property
    def skipped(self) -> List[int]:
        return self._ids(SKIPPED)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def completed(self) -> bool:
        """Every chat was attempted (nothing left as ``not_sent``)."""
        return not self.not_sent

    def __repr__(self) -> str:
        skipped = f" skipped={len(self.skipped)}" if self.skipped else ""
        return (f"<BroadcastResult total={self.total} ok={len(self.ok)} forbidden={len(self.forbidden)} "
                f"failed={len(self.failed)} not_sent={len(self.not_sent)}{skipped}>")


class Broadcast:
    """A cancellable broadcast. :meth:`run` sends; :meth:`cancel` stops it from anywhere.

    :param bot: :class:`~chaapar.Bot` (runs in threads) or :class:`~chaapar.AsyncBot` (tasks).
    :param chat_ids: target ids (duplicates are sent once).
    :param text: message text (with optional ``reply_markup``), or use ``send``.
    :param send: ``send(bot, chat_id)`` for any other call (sync or async to match the bot).
    :param by: ``"chat_id"`` (default) or ``"user_id"``: how ``text`` messages target ids.
    :param rate: max sends started per second for the whole broadcast (``None`` = no cap).
    :param concurrency: sends in flight at once (threads for ``Bot``, tasks for ``AsyncBot``).
    :param max_retries: retries of one chat after a 429 (``TooManyRequests``).
    :param max_wait: a 429 asking to wait longer than this (or a ``daily`` limit) stops
        the broadcast; the rest is left ``not_sent`` and ``stop_error`` is set.
    :param skip: ids not to send to (status ``"skipped"``), e.g. the ones an interrupted
        run already finished: resume with ``skip=done_ids``.
    :param on_result: ``on_result(chat_result)`` right after each chat is finished (ok,
        forbidden or error; sync or async to match the bot), e.g. to save progress
        so a crashed broadcast can be resumed. Its errors are logged and ignored.
    :param on_progress: ``on_progress(progress)`` (``async`` allowed with ``AsyncBot``),
        at most once per ``progress_interval`` seconds and once at the end. Its errors are
        logged and ignored.

    A 403 (``Forbidden``: the user blocked the bot or never started it) is final and
    never retried. A 429 pauses *every* worker for ``retry_after`` seconds (the limit is per bot), then
    the chat is retried. The bot's own 429 retry (``retry_on_rate_limit``) still applies
    first; the broadcaster handles what it lets through.
    """

    def __init__(self, bot: Any, chat_ids: Iterable[int], text: Optional[str] = None, *,
                 send: Optional[SendFunc] = None, reply_markup: Any = None, by: str = "chat_id",
                 rate: Optional[float] = 10.0, concurrency: int = 4, max_retries: int = 3,
                 max_wait: float = 300.0, skip: Iterable[int] = (),
                 on_result: Optional[Callable[[ChatResult], Any]] = None,
                 on_progress: Optional[Callable[[BroadcastProgress], Any]] = None,
                 progress_interval: float = 1.0) -> None:
        if (text is None) == (send is None):
            raise ValueError("pass either text or send")
        if by not in ("chat_id", "user_id"):
            raise ValueError("by must be 'chat_id' or 'user_id'")
        if concurrency < 1:
            raise ValueError("concurrency must be >= 1")
        if rate is not None and rate <= 0:
            raise ValueError("rate must be > 0 (or None for no cap)")
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        self.bot = bot
        self.chat_ids: List[int] = list(dict.fromkeys(chat_ids))
        self.text = text
        self.reply_markup = reply_markup
        self.by = by
        self._send_func = send
        self.rate = rate
        self.concurrency = concurrency
        self.max_retries = max_retries
        self.max_wait = max_wait
        self.on_progress = on_progress
        self.on_result = on_result
        skip_set = set(skip)
        self.progress_interval = progress_interval
        self.is_async = bool(getattr(bot, "is_async", False))
        self._cancel = threading.Event()
        self._stop_error: Optional[BaseException] = None
        self._lock = threading.Lock()
        self._progress_lock = threading.Lock()
        self._result_lock = threading.Lock()
        self._next_at = 0.0
        self._pause_until = 0.0
        self._last_progress = float("-inf")
        self._started = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._aevent: Optional[asyncio.Event] = None
        self.result = BroadcastResult({cid: ChatResult(cid, SKIPPED if cid in skip_set else NOT_SENT)
                                       for cid in self.chat_ids})
        self._todo = [r for r in self.result.results.values() if r.status == NOT_SENT]
        self.progress = BroadcastProgress(total=len(self._todo))

    # -- control ---------------------------------------------------------------
    def cancel(self) -> None:
        """Stop starting new sends (thread-safe; sends in flight finish)."""
        self._cancel.set()
        loop, event = self._loop, self._aevent
        if loop is not None and event is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(event.set)
            except RuntimeError:  # loop already closed
                pass

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set() and self._stop_error is None

    def _stopping(self) -> bool:
        return self._cancel.is_set()

    def run(self) -> Any:
        """Send to every chat. Returns :class:`BroadcastResult` (an awaitable of it for ``AsyncBot``)."""
        if self._started:
            raise RuntimeError("a Broadcast runs once; create a new one")
        self._started = True
        return self._run_async() if self.is_async else self._run_sync()

    # -- shared ----------------------------------------------------------------
    def _call(self, chat_id: int) -> Any:
        if self._send_func is not None:
            return self._send_func(self.bot, chat_id)
        return self.bot.send_message(text=self.text, reply_markup=self.reply_markup, **{self.by: chat_id})

    def _slot(self) -> float:
        """Seconds to wait before the next send may start (reserves the slot)."""
        now = time.monotonic()
        with self._lock:
            start = max(now, self._next_at, self._pause_until)
            if self.rate is not None:
                self._next_at = start + 1.0 / self.rate
            return start - now

    def _paused(self) -> bool:
        with self._lock:
            return time.monotonic() < self._pause_until - 0.001

    def _on_429(self, item: ChatResult, exc: TooManyRequests) -> bool:
        """``True`` to retry this chat; ``False`` when it is final (the broadcast may stop)."""
        wait = float(exc.retry_after)
        if exc.limit == "daily" or wait > self.max_wait:
            with self._lock:
                if self._stop_error is None:
                    self._stop_error = exc
            self._cancel.set()
            return False
        if item.attempts > self.max_retries:
            return False
        with self._lock:
            self._pause_until = max(self._pause_until, time.monotonic() + wait)
        logger.warning("Broadcast rate limited, pausing %ss", wait)
        return True

    def _finish(self, item: ChatResult, status: str, result: Any = None, error: Optional[BaseException] = None) -> bool:
        """Record the outcome; ``True`` when a progress report is due."""
        with self._lock:
            item.status, item.result, item.error = status, result, error
            p = self.progress
            p.done += 1
            if status == OK:
                p.ok += 1
            elif status == FORBIDDEN:
                p.forbidden += 1
            else:
                p.failed += 1
            now = time.monotonic()
            if now - self._last_progress >= self.progress_interval:
                self._last_progress = now
                return True
            return False

    def _snapshot(self) -> BroadcastProgress:
        with self._lock:
            p = self.progress
            return BroadcastProgress(p.total, p.done, p.ok, p.forbidden, p.failed)

    def _final(self, started: float) -> BroadcastResult:
        self.result.cancelled = self.cancelled and not self.result.completed
        self.result.stop_error = self._stop_error
        self.result.elapsed = time.monotonic() - started
        return self.result

    # -- sync ------------------------------------------------------------------
    def _report_sync(self) -> None:
        if self.on_progress is None:
            return
        with self._progress_lock:  # never two callbacks at once
            try:
                value = self.on_progress(self._snapshot())
                if inspect.isawaitable(value):
                    getattr(value, "close", lambda: None)()
                    logger.warning("on_progress returned an awaitable with a sync Bot; it was not run")
            except Exception:  # noqa: BLE001
                logger.exception("Broadcast on_progress failed")

    def _notify_sync(self, item: ChatResult) -> None:
        if self.on_result is None:
            return
        try:
            with self._result_lock:  # one call at a time, even with several threads
                value = self.on_result(item)
            if inspect.isawaitable(value):
                getattr(value, "close", lambda: None)()
                logger.warning("on_result returned an awaitable with a sync Bot; it was not run")
        except Exception:  # noqa: BLE001
            logger.exception("Broadcast on_result failed")

    def _send_one_sync(self, item: ChatResult) -> None:
        while True:
            delay = self._slot()
            if delay > 0 and self._cancel.wait(delay):
                return  # cancelled while waiting: stays not_sent
            if self._stopping():
                return
            if self._paused():
                continue  # a 429 arrived while this worker was waiting for its slot
            item.attempts += 1
            try:
                result = self._call(item.chat_id)
                if inspect.isawaitable(result):
                    getattr(result, "close", lambda: None)()
                    raise TypeError("send returned an awaitable with a sync Bot; use AsyncBot or a plain function")
            except TooManyRequests as exc:
                if self._on_429(item, exc):
                    continue
                due = self._finish(item, ERROR, error=exc)
            except Forbidden as exc:
                due = self._finish(item, FORBIDDEN, error=exc)
            except Exception as exc:  # noqa: BLE001
                due = self._finish(item, ERROR, error=exc)
            else:
                due = self._finish(item, OK, result=result)
            self._notify_sync(item)
            if due:
                self._report_sync()
            return

    def _run_sync(self) -> BroadcastResult:
        started = time.monotonic()
        items = self._todo
        position = iter(items)
        take_lock = threading.Lock()

        def worker() -> None:
            while not self._stopping():
                with take_lock:
                    item = next(position, None)
                if item is None:
                    return
                self._send_one_sync(item)

        workers = min(self.concurrency, len(items))
        try:
            if workers <= 1:
                worker()
            else:
                with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="chaapar-broadcast") as pool:
                    futures = [pool.submit(worker) for _ in range(workers)]
                    try:
                        for f in futures:
                            f.result()
                    except BaseException:
                        self.cancel()
                        raise
        finally:
            self._report_sync()
        return self._final(started)

    # -- async -----------------------------------------------------------------
    async def _report_async(self) -> None:
        if self.on_progress is None:
            return
        try:
            value = self.on_progress(self._snapshot())
            if inspect.isawaitable(value):
                await value
        except Exception:  # noqa: BLE001
            logger.exception("Broadcast on_progress failed")

    async def _notify_async(self, item: ChatResult) -> None:
        if self.on_result is None:
            return
        try:
            value = self.on_result(item)
            if inspect.isawaitable(value):
                await value
        except Exception:  # noqa: BLE001
            logger.exception("Broadcast on_result failed")

    async def _wait(self, delay: float) -> bool:
        """Sleep ``delay`` seconds; ``True`` when cancelled meanwhile."""
        assert self._aevent is not None
        try:
            await asyncio.wait_for(self._aevent.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass
        return self._stopping()

    async def _send_one_async(self, item: ChatResult) -> None:
        while True:
            delay = self._slot()
            if delay > 0 and await self._wait(delay):
                return
            if self._stopping():
                return
            if self._paused():
                continue
            item.attempts += 1
            try:
                result = self._call(item.chat_id)
                if inspect.isawaitable(result):
                    result = await result
            except TooManyRequests as exc:
                if self._on_429(item, exc):
                    continue
                due = self._finish(item, ERROR, error=exc)
            except Forbidden as exc:
                due = self._finish(item, FORBIDDEN, error=exc)
            except Exception as exc:  # noqa: BLE001
                due = self._finish(item, ERROR, error=exc)
            else:
                due = self._finish(item, OK, result=result)
            await self._notify_async(item)
            if due:
                await self._report_async()
            return

    async def _run_async(self) -> BroadcastResult:
        started = time.monotonic()
        self._loop = asyncio.get_running_loop()
        self._aevent = asyncio.Event()
        if self._cancel.is_set():
            self._aevent.set()
        items = self._todo
        position = iter(items)

        async def worker() -> None:
            while not self._stopping():
                item = next(position, None)
                if item is None:
                    return
                await self._send_one_async(item)

        tasks = [asyncio.ensure_future(worker()) for _ in range(min(self.concurrency, len(items)))]
        try:
            if tasks:
                await asyncio.gather(*tasks)
        except BaseException:
            self.cancel()
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise
        finally:
            self._loop = None
        await self._report_async()
        return self._final(started)


def broadcast(bot: Any, chat_ids: Iterable[int], text: Optional[str] = None, **kwargs: Any) -> Any:
    """Shortcut for ``Broadcast(bot, chat_ids, text, **kwargs).run()``.

    Returns a :class:`BroadcastResult` for ``Bot`` and an awaitable of it for ``AsyncBot``.
    """
    return Broadcast(bot, chat_ids, text, **kwargs).run()


__all__ = ["Broadcast", "BroadcastResult", "BroadcastProgress", "ChatResult", "broadcast",
           "OK", "FORBIDDEN", "ERROR", "NOT_SENT", "SKIPPED"]
