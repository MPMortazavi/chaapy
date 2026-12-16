"""Feed fake updates through a Dispatcher and inspect what the bot did."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Awaitable, Dict, List, Mapping, Optional, Tuple, Union

from ..dispatcher.dispatcher import Dispatcher
from ..dispatcher.event import UNHANDLED
from ..fsm.context import FSMContext, StateType, SyncFSMContext
from ..types import BotInfo, Message, Update
from .factory import UpdateFactory
from .mock_bot import MESSAGE_METHODS, AsyncMockBot, CallRecord, MockBot, MockBotMixin, _norm

UpdateLike = Union[Update, Mapping[str, Any]]


@dataclass
class FeedResult:
    """What happened while one update was processed.

    :ivar update: the update that was fed.
    :ivar result: the handler's return value, or ``UNHANDLED`` when nothing matched.
    :ivar calls: API calls made while processing it, oldest first.
    """

    update: Update
    result: Any
    calls: List[CallRecord] = field(default_factory=list)

    @property
    def handled(self) -> bool:
        """``True`` when a handler (or error handler) processed the update."""
        return self.result is not UNHANDLED

    def calls_of(self, *methods: str) -> List[CallRecord]:
        wanted = {_norm(m) for m in methods}
        return [c for c in self.calls if _norm(c.method) in wanted]

    @property
    def messages(self) -> List[Message]:
        """Messages sent, forwarded or edited while processing, oldest first."""
        return [m for c in self.calls_of(*MESSAGE_METHODS) if (m := c.message) is not None]

    @property
    def message(self) -> Optional[Message]:
        """The last of :attr:`messages`, or ``None``."""
        messages = self.messages
        return messages[-1] if messages else None

    @property
    def texts(self) -> List[str]:
        """Texts/captions of :attr:`messages` (``None`` and forwards skipped)."""
        return [m.text for m in self.messages if m.text is not None]

    @property
    def text(self) -> Optional[str]:
        """Text of the last message, or ``None``."""
        message = self.message
        return message.text if message is not None else None

    @property
    def callback_answer(self) -> Optional[CallRecord]:
        """The last ``answerCallbackQuery`` call (``.params["text"]``, ``["show_alert"]``)."""
        answers = self.calls_of("answerCallbackQuery")
        return answers[-1] if answers else None

    @property
    def inline_answer(self) -> Optional[CallRecord]:
        """The last ``answerInlineQuery`` call (``.params["results"]``, ``["cache_time"]``...)."""
        answers = self.calls_of("answerInlineQuery")
        return answers[-1] if answers else None

    @property
    def inline_results(self) -> List[Dict[str, Any]]:
        """``results`` of :attr:`inline_answer` as plain dicts (empty when not answered)."""
        answer = self.inline_answer
        results = answer.params.get("results") if answer is not None else None
        return list(results) if isinstance(results, list) else []


class _TesterBase:
    _bot_class: type = MockBot

    def __init__(
        self,
        dispatcher: Dispatcher,
        bot: Optional[MockBotMixin] = None,
        *,
        user_id: int = 5,
        chat_id: Optional[int] = None,
        chat_type: str = "private",
        username: Optional[str] = "user",
        name: Optional[str] = "User",
        **workflow_data: Any,
    ) -> None:
        if bot is None:
            bot = self._bot_class()
        if not isinstance(bot, MockBotMixin):
            raise TypeError(f"{type(self).__name__} needs a MockBot/AsyncMockBot, got {type(bot).__name__}")
        if bool(getattr(bot, "is_async", False)) != (self._bot_class is AsyncMockBot):
            expected = self._bot_class.__name__
            raise TypeError(f"{type(self).__name__} needs a {expected} (got {type(bot).__name__})")
        self.dp = dispatcher
        self.bot = bot
        self.workflow_data = workflow_data
        self.updates = UpdateFactory(user_id=user_id, chat_id=chat_id, chat_type=chat_type,
                                     username=username, name=name, message_ids=bot.next_message_id)
        self._chat_types: Dict[int, str] = {}

    # ---- inspecting the bot ---------------------------------------------
    @property
    def calls(self) -> List[CallRecord]:
        """Every API call recorded since the start (or the last :meth:`reset`)."""
        return list(self.bot.calls)

    def calls_of(self, *methods: str) -> List[CallRecord]:
        return self.bot.calls_of(*methods)

    def last_call(self, method: Optional[str] = None) -> Optional[CallRecord]:
        return self.bot.last_call(method)

    @property
    def sent_messages(self) -> List[Message]:
        return self.bot.sent_messages

    @property
    def last_message(self) -> Optional[Message]:
        """The newest message the bot sent/forwarded/edited (``.text``, ``.reply_markup``...)."""
        return self.bot.last_message

    @property
    def last_callback_answer(self) -> Optional[CallRecord]:
        return self.bot.last_call("answerCallbackQuery")

    def reset(self) -> None:
        """Forget recorded calls (FSM states and queued responses are kept)."""
        self.bot.reset_calls()

    # ---- helpers ---------------------------------------------------------
    def _prepare(self, update: UpdateLike) -> Tuple[Update, int]:
        if not isinstance(update, Update):
            update = Update.from_dict(dict(update), bot=self.bot)
        elif getattr(update, "_bot", None) is None:
            update.as_(self.bot)
        message = update.message if update.message is not None else update.channel_post
        if message is not None:  # files in the update can be fetched with getFile / download
            for kind, item in (("photo", message.photo_file), ("document", message.document_file),
                               ("document", message.video), ("document", message.voice),
                               ("document", message.audio)):
                if item is not None:
                    self.bot._register_payload_file(kind, item.to_dict())
            for item in message.media or []:
                self.bot._register_payload_file("photo" if item.type == "photo" else "document", item.to_dict())
        sender = update.from_user
        if sender is not None:  # getChatBannedMembers shows the username / name of known users
            self.bot.add_user(sender.id, sender.username, sender.name, bool(sender.is_bot))
        chat = update.chat
        if chat is not None and chat.type:
            self._chat_types[chat.id] = chat.type
            if chat.type != "private" and chat.id not in self.bot.chats:  # getChat answers for it
                self.bot.add_chat(chat.id, chat.type, title=chat.title or "")
        if self.bot.id not in self.dp._me:  # Command("x@bot") checks; no recorded getMe
            self.dp._me[self.bot.id] = BotInfo(id=self.bot.id, username=self.bot.bot_username,
                                               name=self.bot.bot_name).as_(self.bot)
        return update, len(self.bot.calls)

    def _result(self, update: Update, result: Any, start: int) -> FeedResult:
        return FeedResult(update=update, result=result, calls=list(self.bot.calls[start:]))

    def _ids(self, user_id: Optional[int], chat_id: Optional[int]) -> Tuple[int, int]:
        uid = self.updates.user_id if user_id is None else user_id
        return uid, self.updates.resolve_chat_id(chat_id, None, user_id)

    def _callback_update(self, data: str, message_id: Optional[int], kwargs: Dict[str, Any]) -> Dict[str, Any]:
        if kwargs.get("via_inline"):  # a message sent via inline mode: no chat of the bot's
            return self.updates.callback(data, message_id=message_id, **kwargs)
        if message_id is None:
            last = self.bot.last_message
            if last is not None:
                message_id = last.message_id
                kwargs.setdefault("chat_id", last.chat.id)
                kwargs.setdefault("chat_type", self._chat_types.get(last.chat.id, self.updates.chat_type))
        elif "chat_id" in kwargs:
            kwargs.setdefault("chat_type", self._chat_types.get(kwargs["chat_id"], self.updates.chat_type))
        return self.updates.callback(data, message_id=message_id, **kwargs)

    def _button_update(self, text: str, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        # newest state of each message only: deleted messages and buttons removed by a
        # later edit can no longer be pressed
        seen = {(c.params.get("chat_id"), c.params.get("message_id"))
                for c in self.bot.calls_of("deleteMessage") if c.ok}
        for record in reversed(self.bot.calls_of(*MESSAGE_METHODS)):
            message = record.message
            if message is None or (message.chat.id, message.message_id) in seen:
                continue
            seen.add((message.chat.id, message.message_id))
            for button in record.inline_buttons():
                if button.get("text") != text:
                    continue
                if button.get("callback_data") is None:
                    raise ValueError(f"Button {text!r} has no callback_data (url/copy buttons send no update)")
                kwargs.setdefault("chat_id", message.chat.id)
                kwargs.setdefault("chat_type", self._chat_types.get(message.chat.id, self.updates.chat_type))
                return self.updates.callback(button["callback_data"], message_id=message.message_id, **kwargs)
        raise LookupError(f"No inline button with text {text!r} in the messages sent by the bot")

    def _with_content(self, payload: Dict[str, Any], content: Optional[bytes]) -> Dict[str, Any]:
        """Store ``content`` for the file of a fake update, so ``bot.download`` returns it."""
        if content is not None:
            msg = payload["message"]
            kind, meta = ("photo", msg["photo_file"]) if msg.get("photo_file") else ("document", msg["document_file"])
            meta = dict(meta)
            meta["file_size"] = len(content)
            msg["photo_file" if kind == "photo" else "document_file"] = meta
            self.bot.add_file(content, kind=kind, file_id=meta["file_id"], file_name=meta.get("file_name"),
                              mime_type=meta.get("mime_type"), width=meta.get("width"),
                              height=meta.get("height"), file_unique_id=meta.get("file_unique_id"))
        return payload

    def _workflow(self) -> Dict[str, Any]:
        return {**self.dp.workflow_data, **self.workflow_data, "bots": (self.bot,), "bot": self.bot,
                "dispatcher": self.dp}


def _run_sync(awaitable: Awaitable[Any]) -> Any:
    """Run a coroutine to completion from sync code, even inside a running loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(awaitable)  # type: ignore[arg-type]
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="chaapar-tester") as pool:
        return pool.submit(asyncio.run, awaitable).result()


class BotTester(_TesterBase):
    """Drive a Dispatcher with a sync :class:`MockBot` (plain ``def`` handlers).

    >>> tester = BotTester(dp)
    >>> tester.send_text("/start").text
    'سلام!'

    Extra keyword arguments are injected into handlers like ``Dispatcher`` workflow
    data. Exceptions not handled by an error handler propagate to the test.
    """

    _bot_class = MockBot
    bot: MockBot

    def feed(self, update: UpdateLike, **kwargs: Any) -> FeedResult:
        """Process any update (``Update`` or raw dict) and return a :class:`FeedResult`."""
        upd, start = self._prepare(update)
        result = _run_sync(self.dp.feed_update(self.bot, upd, **{**self.workflow_data, **kwargs}))
        return self._result(upd, result, start)

    def send_text(self, text: str, **kwargs: Any) -> FeedResult:
        """The user sends a text (``user_id=``, ``chat_type="group"``... override defaults)."""
        return self.feed(self.updates.text(text, **kwargs))

    def send_command(self, command: str, args: Optional[str] = None, **kwargs: Any) -> FeedResult:
        return self.feed(self.updates.command(command, args, **kwargs))

    def send_photo(self, caption: Optional[str] = None, *, content: Optional[bytes] = None,
                   **kwargs: Any) -> FeedResult:
        """The user sends a photo; ``content`` is what ``bot.download`` returns for it."""
        return self.feed(self._with_content(self.updates.photo(caption, **kwargs), content))

    def send_document(self, document_name: str = "file.pdf", caption: Optional[str] = None, *,
                      content: Optional[bytes] = None, **kwargs: Any) -> FeedResult:
        """The user sends a file (``media_type="video"``... for other kinds)."""
        return self.feed(self._with_content(self.updates.document(document_name, caption, **kwargs), content))

    def send_location(self, lat: float = 35.6892, lng: float = 51.389, **kwargs: Any) -> FeedResult:
        return self.feed(self.updates.location(lat, lng, **kwargs))

    def send_edited(self, text: str, message_id: int, **kwargs: Any) -> FeedResult:
        """The user edits one of their messages."""
        return self.feed(self.updates.edited(text, message_id, **kwargs))

    def send_callback(self, data: str, message_id: Optional[int] = None, **kwargs: Any) -> FeedResult:
        """The user presses an inline button with this ``callback_data``.

        Without ``message_id`` the press is on the bot's last message (when there is one).
        ``via_inline=True`` presses a button on a message sent via inline mode
        (``message.chat.id`` is ``0``).
        """
        return self.feed(self._callback_update(data, message_id, kwargs))

    def send_inline_query(self, query: str = "", **kwargs: Any) -> FeedResult:
        """The user types ``@bot query`` (``offset=``, ``chat_type=``... override defaults).

        The answer is in :attr:`FeedResult.inline_answer` / :attr:`FeedResult.inline_results`.
        """
        return self.feed(self.updates.inline_query(query, **kwargs))

    def send_channel_post(self, text: Optional[str] = None, **kwargs: Any) -> FeedResult:
        """A post in a channel the bot reads (``chat_id=`` picks the channel)."""
        return self.feed(self.updates.channel_post(text, **kwargs))

    def press_button(self, text: str, **kwargs: Any) -> FeedResult:
        """Press the inline button with this visible text on the newest bot message showing it.

        Only the newest state of each message counts: deleted messages are skipped, an
        ``editMessage`` with a new ``reply_markup`` replaces the buttons and, like the
        real server, an ``editMessage`` without ``reply_markup`` keeps them.
        Raises ``LookupError`` when no such button is shown and ``ValueError`` for a
        url/copy button (pressing those sends no update).
        """
        return self.feed(self._button_update(text, kwargs))

    def startup(self) -> None:
        """Run the dispatcher's ``startup`` hooks like polling would."""
        _run_sync(self.dp.emit_startup(self._workflow()))

    def shutdown(self) -> None:
        _run_sync(self.dp.emit_shutdown(self._workflow()))

    # ---- FSM -------------------------------------------------------------
    def fsm_context(self, *, user_id: Optional[int] = None, chat_id: Optional[int] = None) -> SyncFSMContext:
        uid, cid = self._ids(user_id, chat_id)
        return self.dp.fsm_context(self.bot, cid, uid)  # type: ignore[return-value]

    def get_state(self, *, user_id: Optional[int] = None, chat_id: Optional[int] = None) -> Optional[str]:
        """Current FSM state of the user (default: the tester's user and chat)."""
        return self.fsm_context(user_id=user_id, chat_id=chat_id).get_state()

    def get_data(self, *, user_id: Optional[int] = None, chat_id: Optional[int] = None) -> Dict[str, Any]:
        return self.fsm_context(user_id=user_id, chat_id=chat_id).get_data()

    def set_state(self, state: StateType, data: Optional[Dict[str, Any]] = None, *,
                  user_id: Optional[int] = None, chat_id: Optional[int] = None) -> None:
        """Put the user in ``state`` (and replace the data when ``data`` is given)."""
        ctx = self.fsm_context(user_id=user_id, chat_id=chat_id)
        ctx.set_state(state)
        if data is not None:
            ctx.set_data(data)


class AsyncBotTester(_TesterBase):
    """Async twin of :class:`BotTester` using an :class:`AsyncMockBot` (``async def`` handlers).

    >>> result = await tester.send_text("/start")
    """

    _bot_class = AsyncMockBot
    bot: AsyncMockBot

    async def feed(self, update: UpdateLike, **kwargs: Any) -> FeedResult:
        upd, start = self._prepare(update)
        result = await self.dp.feed_update(self.bot, upd, **{**self.workflow_data, **kwargs})
        return self._result(upd, result, start)

    async def send_text(self, text: str, **kwargs: Any) -> FeedResult:
        return await self.feed(self.updates.text(text, **kwargs))

    async def send_command(self, command: str, args: Optional[str] = None, **kwargs: Any) -> FeedResult:
        return await self.feed(self.updates.command(command, args, **kwargs))

    async def send_photo(self, caption: Optional[str] = None, *, content: Optional[bytes] = None,
                         **kwargs: Any) -> FeedResult:
        return await self.feed(self._with_content(self.updates.photo(caption, **kwargs), content))

    async def send_document(self, document_name: str = "file.pdf", caption: Optional[str] = None, *,
                            content: Optional[bytes] = None, **kwargs: Any) -> FeedResult:
        return await self.feed(self._with_content(self.updates.document(document_name, caption, **kwargs),
                                                  content))

    async def send_location(self, lat: float = 35.6892, lng: float = 51.389, **kwargs: Any) -> FeedResult:
        return await self.feed(self.updates.location(lat, lng, **kwargs))

    async def send_edited(self, text: str, message_id: int, **kwargs: Any) -> FeedResult:
        return await self.feed(self.updates.edited(text, message_id, **kwargs))

    async def send_callback(self, data: str, message_id: Optional[int] = None, **kwargs: Any) -> FeedResult:
        return await self.feed(self._callback_update(data, message_id, kwargs))

    async def send_inline_query(self, query: str = "", **kwargs: Any) -> FeedResult:
        return await self.feed(self.updates.inline_query(query, **kwargs))

    async def send_channel_post(self, text: Optional[str] = None, **kwargs: Any) -> FeedResult:
        return await self.feed(self.updates.channel_post(text, **kwargs))

    async def press_button(self, text: str, **kwargs: Any) -> FeedResult:
        return await self.feed(self._button_update(text, kwargs))

    async def startup(self) -> None:
        await self.dp.emit_startup(self._workflow())

    async def shutdown(self) -> None:
        await self.dp.emit_shutdown(self._workflow())

    # ---- FSM -------------------------------------------------------------
    def fsm_context(self, *, user_id: Optional[int] = None, chat_id: Optional[int] = None) -> FSMContext:
        uid, cid = self._ids(user_id, chat_id)
        return self.dp.fsm_context(self.bot, cid, uid)  # type: ignore[return-value]

    async def get_state(self, *, user_id: Optional[int] = None, chat_id: Optional[int] = None) -> Optional[str]:
        return await self.fsm_context(user_id=user_id, chat_id=chat_id).get_state()

    async def get_data(self, *, user_id: Optional[int] = None, chat_id: Optional[int] = None) -> Dict[str, Any]:
        return await self.fsm_context(user_id=user_id, chat_id=chat_id).get_data()

    async def set_state(self, state: StateType, data: Optional[Dict[str, Any]] = None, *,
                        user_id: Optional[int] = None, chat_id: Optional[int] = None) -> None:
        ctx = self.fsm_context(user_id=user_id, chat_id=chat_id)
        await ctx.set_state(state)
        if data is not None:
            await ctx.set_data(data)


__all__ = ["BotTester", "AsyncBotTester", "FeedResult"]
