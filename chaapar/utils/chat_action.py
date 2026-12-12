"""Keep a chat action ("typing…", "upload_photo"…) visible while work runs."""
from __future__ import annotations

import asyncio
import threading
from typing import Any, Optional

from ..types.objects import ChatAction


class ChatActionSender:
    """Context manager that repeats ``sendChatAction`` until the block ends.

    async::

        async with ChatActionSender(bot, chat_id=message.chat.id):
            answer = await slow_ai_call()
        await message.answer(answer)

    sync::

        with ChatActionSender(bot, chat_id=message.chat.id, action="upload_photo"):
            photo = render_chart()

    Shortcuts: ``ChatActionSender.typing(bot, chat_id)``, ``.upload_photo(...)``,
    ``.upload_document(...)``, ``.thinking(...)``. Errors while sending the action
    are ignored so they never break your handler.
    """

    def __init__(self, bot: Any, chat_id: Optional[int] = None, action: str = ChatAction.TYPING, *,
                 user_id: Optional[int] = None, interval: float = 4.0, initial_sleep: float = 0.0) -> None:
        if chat_id is None and user_id is None:
            raise ValueError("chat_id or user_id is required")
        self.bot = bot
        self.chat_id = chat_id
        self.user_id = user_id
        self.action = action
        self.interval = interval
        self.initial_sleep = initial_sleep
        # Chaapar keeps the action for ``ttl`` seconds; refresh slightly before it lapses.
        self.ttl = max(1, min(300, int(interval) + 2))
        self._task: Optional["asyncio.Task[None]"] = None
        self._aclose: Optional[asyncio.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._close = threading.Event()

    # -- factories -------------------------------------------------------------
    @classmethod
    def typing(cls, bot: Any, chat_id: Optional[int] = None, **kw: Any) -> "ChatActionSender":
        return cls(bot, chat_id, ChatAction.TYPING, **kw)

    @classmethod
    def thinking(cls, bot: Any, chat_id: Optional[int] = None, **kw: Any) -> "ChatActionSender":
        return cls(bot, chat_id, ChatAction.THINKING, **kw)

    @classmethod
    def upload_photo(cls, bot: Any, chat_id: Optional[int] = None, **kw: Any) -> "ChatActionSender":
        return cls(bot, chat_id, ChatAction.UPLOAD_PHOTO, **kw)

    @classmethod
    def upload_document(cls, bot: Any, chat_id: Optional[int] = None, **kw: Any) -> "ChatActionSender":
        return cls(bot, chat_id, ChatAction.UPLOAD_DOCUMENT, **kw)

    def _send(self) -> Any:
        return self.bot.send_chat_action(chat_id=self.chat_id, user_id=self.user_id,
                                         action=self.action, ttl=self.ttl)

    # -- async -----------------------------------------------------------------
    async def _aworker(self) -> None:
        assert self._aclose is not None
        if self.initial_sleep > 0:
            try:
                await asyncio.wait_for(self._aclose.wait(), self.initial_sleep)
                return
            except asyncio.TimeoutError:
                pass
        while not self._aclose.is_set():
            try:
                await self._send()
            except Exception:
                pass
            try:
                await asyncio.wait_for(self._aclose.wait(), self.interval)
            except asyncio.TimeoutError:
                pass

    async def __aenter__(self) -> "ChatActionSender":
        self._aclose = asyncio.Event()
        self._task = asyncio.ensure_future(self._aworker())
        await asyncio.sleep(0)  # let the first action go out right away
        return self

    async def __aexit__(self, *exc: Any) -> None:
        assert self._aclose is not None and self._task is not None
        self._aclose.set()
        try:
            await self._task
        except Exception:
            pass

    # -- sync ------------------------------------------------------------------
    def _worker(self) -> None:
        if self.initial_sleep > 0 and self._close.wait(self.initial_sleep):
            return
        while not self._close.is_set():
            try:
                self._send()
            except Exception:
                pass
            self._close.wait(self.interval)

    def __enter__(self) -> "ChatActionSender":
        self._close.clear()
        self._thread = threading.Thread(target=self._worker, name="chaapar-chat-action", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._close.set()
        if self._thread is not None:
            self._thread.join(timeout=5)


__all__ = ["ChatActionSender"]
