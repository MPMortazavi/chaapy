"""The Dispatcher: root router, update processing, FSM and polling (sync & async)."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import signal
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Mapping, Optional, Union

from ..client.base import BaseBot
from ..exceptions import ChaaparAPIError, ChaaparNetworkError, TooManyRequests, Unauthorized
from ..fsm.context import FSMContext, SyncFSMContext
from ..fsm.storage import BaseStorage, MemoryStorage, StorageKey
from ..types import ClearedUpdates, Update
from .event import UNHANDLED, CancelHandler, ErrorEvent, _MiddlewareManager
from .ordering import AsyncChatSequencer, SyncChatSequencer, order_key
from .router import Router

logger = logging.getLogger("chaapar.dispatcher")

MAX_POLLING_TIMEOUT = 25  # server limit
FEED_SCRATCH_KEY = "_chaapar_feed"


class _UpdateObserver:
    """``dp.update.outer_middleware(...)`` runs around every update."""

    def __init__(self) -> None:
        self.outer_middleware = _MiddlewareManager()
        self.middleware = self.outer_middleware


class Dispatcher(Router):
    """Root router that turns raw updates into handler calls.

    Works with both :class:`~chaapar.Bot` (sync) and :class:`~chaapar.AsyncBot`.

    :param storage: FSM storage (default :class:`MemoryStorage`).
    :param fsm_strategy: ``"user_in_chat"`` (default), ``"chat"`` (state shared by the
        whole chat) or ``"user"`` (state follows the user across chats).
    :param workflow_data: extra values injected into handlers by parameter name.
    """

    def __init__(
        self,
        *,
        storage: Optional[BaseStorage] = None,
        fsm_strategy: str = "user_in_chat",
        name: Optional[str] = "dispatcher",
        **workflow_data: Any,
    ) -> None:
        super().__init__(name=name)
        if fsm_strategy not in ("user_in_chat", "chat", "user"):
            raise ValueError("fsm_strategy must be 'user_in_chat', 'chat' or 'user'")
        self.storage = storage or MemoryStorage()
        self.fsm_strategy = fsm_strategy
        self.workflow_data: Dict[str, Any] = dict(workflow_data)
        self.update = _UpdateObserver()
        self._me: Dict[int, Any] = {}
        self._stop_event: Optional[asyncio.Event] = None
        self._sync_stop = threading.Event()
        self._running = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    # dict-like access to workflow data --------------------------------------
    def __getitem__(self, key: str) -> Any:
        return self.workflow_data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.workflow_data[key] = value

    def __delitem__(self, key: str) -> None:
        del self.workflow_data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.workflow_data.get(key, default)

    def include_router(self, router: Router) -> Router:
        if isinstance(router, Dispatcher):
            raise RuntimeError("A Dispatcher cannot be included into another router")
        return super().include_router(router)

    # FSM ----------------------------------------------------------------------
    def _storage_key(self, bot: BaseBot, chat_id: Optional[int], user_id: Optional[int]) -> Optional[StorageKey]:
        if user_id is None and chat_id is None:
            return None
        if self.fsm_strategy == "chat":
            cid = chat_id if chat_id is not None else user_id
            return StorageKey(bot.id, cid, cid)  # type: ignore[arg-type]
        if self.fsm_strategy == "user":
            uid = user_id if user_id is not None else chat_id
            return StorageKey(bot.id, uid, uid)  # type: ignore[arg-type]
        return StorageKey(bot.id, chat_id if chat_id is not None else user_id,  # type: ignore[arg-type]
                          user_id if user_id is not None else chat_id)  # type: ignore[arg-type]

    def fsm_context(self, bot: BaseBot, chat_id: int, user_id: int) -> Union[FSMContext, SyncFSMContext]:
        """Get the FSM context of any user (e.g. from an admin command)."""
        key = self._storage_key(bot, chat_id, user_id)
        cls = FSMContext if getattr(bot, "is_async", False) else SyncFSMContext
        return cls(self.storage, key)  # type: ignore[arg-type]

    # processing ---------------------------------------------------------------
    async def prepare(self, bot: BaseBot) -> Any:
        """Fetch and cache ``getMe`` (enables @mention checks in Command filters)."""
        me = bot.get_me()
        if asyncio.iscoroutine(me):
            me = await me
        self._me[bot.id] = me
        return me

    async def feed_update(self, bot: BaseBot, update: Union[Update, Mapping[str, Any]], **kwargs: Any) -> Any:
        """Process one update and return the handler's result (or ``UNHANDLED``)."""
        if not isinstance(update, Update):
            update = Update.from_dict(dict(update), bot=bot)
        elif getattr(update, "_bot", None) is None:
            update.as_(bot)

        event_type = update.event_type
        event = update.event
        user = update.from_user
        chat = update.chat
        me = self._me.get(bot.id)

        data: Dict[str, Any] = {
            **self.workflow_data,
            **kwargs,
            "bot": bot,
            "dispatcher": self,
            "event_update": update,
            "event_from_user": user,
            "event_chat": chat,
            "bot_username": getattr(me, "username", None),
            # scratch space shared by every copy of ``data`` while this one update is
            # processed (e.g. ThrottlingMiddleware counts an event only once even when
            # a handler raises SkipHandler and the next handler runs the middleware again)
            FEED_SCRATCH_KEY: {},
        }

        key = self._storage_key(bot, getattr(chat, "id", None), getattr(user, "id", None))
        if key is not None:
            if getattr(bot, "is_async", False):
                data["state"] = FSMContext(self.storage, key)
                data["raw_state"] = await self.storage.aget_state(key)
            else:
                data["state"] = SyncFSMContext(self.storage, key)
                data["raw_state"] = self.storage.get_state(key)
        else:
            data["state"] = None
            data["raw_state"] = None

        async def process(upd: Update, d: Dict[str, Any]) -> Any:
            if event is None:
                return UNHANDLED
            return await self.propagate_event(event_type, event, d)

        try:
            return await self.update.outer_middleware.wrap(process)(update, data)
        except CancelHandler:
            return UNHANDLED
        except Exception as exc:  # noqa: BLE001
            err = ErrorEvent(update=update, exception=exc)
            try:
                handled = await self.propagate_event("errors", err, {**data, "exception": exc})
            except CancelHandler:  # an error handler/middleware dropped the event
                return UNHANDLED
            if handled is UNHANDLED:
                raise
            return handled

    async def feed_raw_update(self, bot: BaseBot, update: Mapping[str, Any], **kwargs: Any) -> Any:
        return await self.feed_update(bot, Update.from_dict(dict(update), bot=bot), **kwargs)

    def feed_update_sync(self, bot: BaseBot, update: Union[Update, Mapping[str, Any]], **kwargs: Any) -> Any:
        """Blocking helper for sync code (runs :meth:`feed_update` in a fresh loop)."""
        return asyncio.run(self.feed_update(bot, update, **kwargs))

    @staticmethod
    def check_webhook_secret(headers: Mapping[str, str], secret_token: Optional[str]) -> bool:
        if not secret_token:
            return True
        received = None
        for k, v in headers.items():
            if k.lower() == "x-chaapar-secret":
                received = v
                break
        if received is None:
            return False
        # compare bytes: compare_digest() raises TypeError for non-ASCII str
        return hmac.compare_digest(
            str(received).encode("utf-8", "surrogatepass"), str(secret_token).encode("utf-8", "surrogatepass")
        )

    async def feed_webhook_update(
        self,
        bot: BaseBot,
        body: Union[bytes, str, Mapping[str, Any]],
        headers: Optional[Mapping[str, str]] = None,
        secret_token: Optional[str] = None,
        **kwargs: Any,
    ) -> Any:
        """Process a webhook request body. Raises ``PermissionError`` on a wrong secret."""
        if not self.check_webhook_secret(headers or {}, secret_token):
            raise PermissionError("Invalid X-Chaapar-Secret header")
        if isinstance(body, (bytes, bytearray)):
            body = body.decode("utf-8")
        payload = json.loads(body) if isinstance(body, str) else dict(body)
        return await self.feed_update(bot, payload, **kwargs)

    async def _safe_feed(self, bot: BaseBot, update: Update, kwargs: Dict[str, Any]) -> None:
        try:
            await self.feed_update(bot, update, **kwargs)
        except Exception:  # noqa: BLE001
            logger.exception("Unhandled error while processing update %s", update.update_id)

    # ---------------------------------------------------------------------------
    # async polling
    # ---------------------------------------------------------------------------
    async def start_polling(
        self,
        *bots: BaseBot,
        polling_timeout: int = MAX_POLLING_TIMEOUT,
        limit: int = 100,
        handle_as_tasks: bool = True,
        skip_updates: bool = False,
        close_bot_session: bool = True,
        **kwargs: Any,
    ) -> None:
        """Long-poll ``getUpdates`` for one or more :class:`AsyncBot` until stopped."""
        if not bots:
            raise ValueError("At least one bot is required")
        for b in bots:
            if not getattr(b, "is_async", False):
                raise TypeError("start_polling needs AsyncBot instances; use run_polling() for a sync Bot")
        if self._running:
            raise RuntimeError("Polling is already running")
        self._running = True
        self._stop_event = asyncio.Event()
        self._loop = asyncio.get_running_loop()
        workflow = {**self.workflow_data, **kwargs}
        started = False  # shutdown hooks run only if startup hooks ran
        try:
            for b in bots:
                me = await self.prepare(b)
                logger.info("Start polling for bot @%s (id=%s)", getattr(me, "username", "?"), b.id)
            started = True
            await self.emit_startup({**workflow, "bots": bots, "bot": bots[0], "dispatcher": self})
            pollers = [
                asyncio.create_task(self._poll_async(b, polling_timeout, limit, handle_as_tasks, skip_updates, kwargs))
                for b in bots
            ]
            stopper = asyncio.create_task(self._stop_event.wait())
            done, _ = await asyncio.wait([*pollers, stopper], return_when=asyncio.FIRST_COMPLETED)
            for t in pollers:
                t.cancel()
            stopper.cancel()
            await asyncio.gather(*pollers, return_exceptions=True)
            for t in done:  # re-raise fatal errors (e.g. invalid token)
                if t is not stopper and not t.cancelled() and t.exception() is not None:
                    raise t.exception()  # type: ignore[misc]
        finally:
            try:
                if started:
                    await self.emit_shutdown({**workflow, "bots": bots, "bot": bots[0], "dispatcher": self})
            finally:
                self._running = False
                if close_bot_session:
                    for b in bots:
                        await b.close()  # type: ignore[misc]
                await self.storage.aclose()
                logger.info("Polling stopped")

    async def _poll_async(self, bot: BaseBot, timeout: int, limit: int, as_tasks: bool,
                          skip_updates: bool, kwargs: Dict[str, Any]) -> None:
        timeout = max(0, min(int(timeout), MAX_POLLING_TIMEOUT))
        offset: Optional[int] = None
        if skip_updates:
            cleared = await bot.get_updates(offset=-1)  # type: ignore[misc]
            if isinstance(cleared, ClearedUpdates):
                offset = cleared.resume_from
        # concurrent across chats, in order within a chat (no FSM races)
        sequencer = AsyncChatSequencer()
        backoff = 1.0
        while self._stop_event is None or not self._stop_event.is_set():
            await asyncio.sleep(0)  # always yield to the loop (handlers, stop requests)
            try:
                updates = await bot.get_updates(offset=offset, limit=limit, timeout=timeout)  # type: ignore[misc]
                backoff = 1.0
            except asyncio.CancelledError:
                break
            except Unauthorized:
                raise
            except TooManyRequests as e:
                logger.warning("getUpdates rate limited, sleeping %ss", e.retry_after)
                await asyncio.sleep(e.retry_after)
                continue
            except (ChaaparNetworkError, ChaaparAPIError) as e:
                logger.error("getUpdates failed: %s (retry in %.0fs)", e, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
                continue
            if isinstance(updates, ClearedUpdates):
                offset = updates.resume_from
                continue
            for upd in updates:
                offset = upd.update_id
                if as_tasks:
                    sequencer.submit(order_key(bot, upd),
                                     lambda u=upd: self._safe_feed(bot, u, kwargs))  # type: ignore[misc]
                else:
                    await self._safe_feed(bot, upd, kwargs)
        await sequencer.wait()

    async def stop_polling(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        self._sync_stop.set()

    # ---------------------------------------------------------------------------
    # run_polling: entry point for both worlds
    # ---------------------------------------------------------------------------
    def run_polling(self, *bots: BaseBot, **kwargs: Any) -> None:
        """Blocking entry point.

        * ``AsyncBot`` -> runs :meth:`start_polling` in an event loop.
        * ``Bot`` (sync) -> runs a threaded-or-sequential blocking loop
          (pass ``workers=N`` to process updates concurrently).
        """
        if not bots:
            raise ValueError("At least one bot is required")
        if all(getattr(b, "is_async", False) for b in bots):
            try:
                asyncio.run(self._run_async_with_signals(*bots, **kwargs))
            except KeyboardInterrupt:
                pass
            return
        if any(getattr(b, "is_async", False) for b in bots):
            raise TypeError("Don't mix Bot and AsyncBot in one run_polling call")
        if len(bots) != 1:
            self._run_sync_many(bots, kwargs)
            return
        self._run_sync(bots[0], **kwargs)

    def _run_sync_many(self, bots: tuple, kwargs: Dict[str, Any]) -> None:
        """Poll several sync bots, one thread each, like :meth:`start_polling` does for async.

        Startup/shutdown hooks run once (with every bot in ``bots``), the shared storage
        is closed only after every thread stopped, and a fatal error in one thread
        (e.g. :class:`Unauthorized`) stops the others and is re-raised here.
        """
        if self._running:
            raise RuntimeError("Polling is already running")
        close_bot_session = kwargs.pop("close_bot_session", True)
        hook_data = {k: v for k, v in kwargs.items()
                     if k not in ("polling_timeout", "limit", "skip_updates", "workers")}
        workflow = {**self.workflow_data, **hook_data}
        self._running = True
        self._sync_stop.clear()
        loop = asyncio.new_event_loop()
        errors: list = []
        errors_lock = threading.Lock()
        started = False

        def target(bot: BaseBot) -> None:
            try:
                self._run_sync(bot, close_bot_session=close_bot_session, _managed=True, **kwargs)
            except BaseException as exc:  # noqa: BLE001 - reported by the main thread
                logger.error("Polling for bot id=%s stopped: %r", bot.id, exc)
                with errors_lock:
                    errors.append(exc)
                self._sync_stop.set()  # one fatal error stops every bot, as in async mode

        threads: list = []
        try:
            for b in bots:  # an invalid token fails here, before anything starts
                me = b.get_me()
                self._me[b.id] = me
                logger.info("Start polling for bot @%s (id=%s)", getattr(me, "username", "?"), b.id)
            started = True
            loop.run_until_complete(self.emit_startup({**workflow, "bots": bots, "bot": bots[0], "dispatcher": self}))
            threads = [threading.Thread(target=target, args=(b,), name=f"chaapar-poll-{b.id}", daemon=True)
                       for b in bots]
            for t in threads:
                t.start()
            try:
                for t in threads:
                    t.join()
            except KeyboardInterrupt:
                self._sync_stop.set()
                for t in threads:  # let each thread finish its request and its handlers
                    t.join()
        finally:
            self._sync_stop.set()
            try:
                if started:
                    loop.run_until_complete(
                        self.emit_shutdown({**workflow, "bots": bots, "bot": bots[0], "dispatcher": self})
                    )
            finally:
                loop.close()
                if close_bot_session and not threads:  # threads close their own bot
                    for b in bots:
                        b.close()  # type: ignore[call-arg]
                self.storage.close()  # only now: every thread is done with it
                self._running = False
                logger.info("Polling stopped")
        if errors:
            raise errors[0]

    async def _run_async_with_signals(self, *bots: BaseBot, **kwargs: Any) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, lambda: asyncio.ensure_future(self.stop_polling()))
            except (NotImplementedError, RuntimeError, ValueError):  # Windows / non-main thread
                pass
        await self.start_polling(*bots, **kwargs)

    def stop(self) -> None:
        """Stop polling from any thread (sync or async mode)."""
        self._sync_stop.set()
        if self._stop_event is not None and self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._stop_event.set)

    def _run_sync(
        self,
        bot: BaseBot,
        polling_timeout: int = MAX_POLLING_TIMEOUT,
        limit: int = 100,
        skip_updates: bool = False,
        workers: int = 1,
        close_bot_session: bool = True,
        _managed: bool = False,
        **kwargs: Any,
    ) -> None:
        # ``_managed``: one thread of :meth:`_run_sync_many`, which owns the stop flag,
        # the startup/shutdown hooks and the shared storage
        timeout = max(0, min(int(polling_timeout), MAX_POLLING_TIMEOUT))
        if not _managed:
            if self._running:
                raise RuntimeError("Polling is already running")
            self._running = True
            self._sync_stop.clear()
        loop = asyncio.new_event_loop()
        workflow = {**self.workflow_data, **kwargs}
        executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="chaapar") if workers > 1 else None
        sequencer = SyncChatSequencer(executor) if executor is not None else None
        started = False  # shutdown hooks run only if startup hooks ran
        try:
            if not _managed:
                me = bot.get_me()
                self._me[bot.id] = me
                logger.info("Start polling for bot @%s (id=%s)", getattr(me, "username", "?"), bot.id)
                started = True
                loop.run_until_complete(
                    self.emit_startup({**workflow, "bots": (bot,), "bot": bot, "dispatcher": self})
                )
            offset: Optional[int] = None
            if skip_updates:
                cleared = bot.get_updates(offset=-1)
                if isinstance(cleared, ClearedUpdates):
                    offset = cleared.resume_from
            backoff = 1.0
            while not self._sync_stop.is_set():
                try:
                    updates = bot.get_updates(offset=offset, limit=limit, timeout=timeout)
                    backoff = 1.0
                except Unauthorized:
                    raise
                except TooManyRequests as e:
                    logger.warning("getUpdates rate limited, sleeping %ss", e.retry_after)
                    self._sync_stop.wait(e.retry_after)
                    continue
                except (ChaaparNetworkError, ChaaparAPIError) as e:
                    logger.error("getUpdates failed: %s (retry in %.0fs)", e, backoff)
                    self._sync_stop.wait(backoff)
                    backoff = min(backoff * 2, 30)
                    continue
                if isinstance(updates, ClearedUpdates):
                    offset = updates.resume_from
                    continue
                for upd in updates:
                    offset = upd.update_id
                    if sequencer is not None:  # concurrent across chats, in order within a chat
                        sequencer.submit(order_key(bot, upd),
                                         lambda u=upd: asyncio.run(self._safe_feed(bot, u, kwargs)))
                    else:
                        loop.run_until_complete(self._safe_feed(bot, upd, kwargs))
        except KeyboardInterrupt:
            pass
        finally:
            if executor is not None:
                executor.shutdown(wait=True)
            try:
                if started:
                    loop.run_until_complete(
                        self.emit_shutdown({**workflow, "bots": (bot,), "bot": bot, "dispatcher": self})
                    )
            finally:
                loop.close()
                if close_bot_session:
                    bot.close()  # type: ignore[call-arg]
                if not _managed:
                    self.storage.close()
                    self._running = False
                    logger.info("Polling stopped")


__all__ = ["Dispatcher"]
