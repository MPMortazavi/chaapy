"""Shared logic of the sync and async bots.

Every API method is written **once** here. It only builds the request and hands
it to :meth:`BaseBot._call`, which the sync :class:`~chaapar.Bot` implements
blocking and the :class:`~chaapar.AsyncBot` implements as a coroutine. So with
``Bot`` you get the result directly and with ``AsyncBot`` you ``await`` it.
"""
from __future__ import annotations

import datetime as _dt
import io
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union
from urllib.parse import quote

from ..exceptions import error_from_response
from ..types import (
    BanResult,
    BotCommand,
    BotInfo,
    ChaaparObject,
    Chat,
    ChatActionResult,
    ChatBannedMembers,
    ClearedUpdates,
    DocumentFile,
    File,
    InlineQueryResultArticle,
    Message,
    PhotoFile,
    PromoteResult,
    RestrictResult,
    Update,
    WebhookInfo,
)
from ..types.input_file import InputFile, guess_image_extension, to_input_file
from ..types.objects import ReplyMarkup

logger = logging.getLogger("chaapar.bot")

DEFAULT_API_URL = "https://web.chaapar.ir"
TOKEN_RE = re.compile(r"^\d+:[0-9a-fA-F]{32}$")

# an opaque file_id: URL-safe base64-like, no dots or slashes (so never a local file
# name with an extension, a server path or a URL)
FILE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,}$")

Files = Dict[str, Tuple[str, bytes, str]]
Parser = Optional[Callable[[Any], Any]]
FileValue = Union[InputFile, str, bytes, Any]


def _serialize(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, ChaaparObject):
        return json.dumps(value.to_dict(), ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(_plain(value), ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _plain(value: Any) -> Any:
    if isinstance(value, ChaaparObject):
        return value.to_dict()
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _to_unix(value: Union[int, float, _dt.datetime, _dt.timedelta, None]) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, _dt.timedelta):
        return int((_dt.datetime.now(_dt.timezone.utc) + value).timestamp())
    if isinstance(value, _dt.datetime):
        if value.tzinfo is None:
            value = value.astimezone()
        return int(value.timestamp())
    return int(value)


def _flag(result: Any, key: str) -> bool:
    if isinstance(result, dict):
        return bool(result.get(key, True))
    return bool(result)


def _nameless_stream(value: Any) -> bool:
    """A binary stream (e.g. ``io.BytesIO``) without a file name that has an extension."""
    if isinstance(value, (InputFile, str, bytes, bytearray, os.PathLike)) or not hasattr(value, "read"):
        return False
    name = getattr(value, "name", None)
    return not (isinstance(name, str) and os.path.splitext(name)[1])


def _with_retry_after(payload: Dict[str, Any], status: int, headers: Optional[Any]) -> Dict[str, Any]:
    """A 429 without ``parameters.retry_after`` (e.g. from a proxy): use the ``Retry-After`` header."""
    params = payload.get("parameters")
    if headers is None or (isinstance(params, dict) and params.get("retry_after") is not None):
        return payload
    if str(payload.get("error_code") or status) != "429":
        return payload
    header = headers.get("retry-after")
    try:
        retry_after = float(header)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return payload
    return {**payload, "parameters": {**(params if isinstance(params, dict) else {}), "retry_after": retry_after}}


def _file_reference(value: Any) -> Optional[str]:
    """A value sent as-is instead of an upload: a ``file_id`` or a public http(s) URL.

    Returns ``None`` for something to upload (local path, bytes, stream, InputFile).
    """
    if isinstance(value, File):
        return value.file_id
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.lower().startswith(("http://", "https://")):
        return text
    if FILE_ID_RE.match(text) and not Path(text).is_file():
        return text
    return None


class _DownloadSink:
    """Where downloaded bytes go: memory (returns ``bytes``), a path, or a writable stream."""

    def __init__(self, destination: Any, file_name: str) -> None:
        self.destination = destination
        self.path: Optional[Path] = None
        self._own = False
        if destination is None:
            self.stream: Any = io.BytesIO()
        elif isinstance(destination, (str, os.PathLike)):
            path = Path(destination)
            if path.is_dir():
                path = path / file_name
            self.path = path
            self.stream = None  # opened on the first chunk, so a failed request leaves no file
            self._own = True
        elif hasattr(destination, "write"):
            self.stream = destination
        else:
            raise TypeError("destination must be None, a path or a writable binary stream")

    def write(self, chunk: bytes) -> None:
        if self.stream is None:
            self.stream = open(self.path, "wb")  # type: ignore[arg-type]  # noqa: SIM115
        self.stream.write(chunk)

    def finish(self) -> Any:
        if self.destination is None:
            return self.stream.getvalue()
        if self._own:
            if self.stream is None:  # empty file
                self.stream = open(self.path, "wb")  # type: ignore[arg-type]  # noqa: SIM115
            self.stream.close()
            return self.path
        return self.destination

    def abort(self) -> None:
        if self._own and self.stream is not None:
            self.stream.close()
            try:
                self.path.unlink()  # type: ignore[union-attr]
            except OSError:  # pragma: no cover
                pass


def _target(chat_id: Optional[int], user_id: Optional[int]) -> Dict[str, Any]:
    if chat_id is None and user_id is None:
        raise ValueError('Either "chat_id" or "user_id" is required')
    return {"chat_id": chat_id, "user_id": user_id}


class BaseBot:
    """Common configuration and every Bot API method.

    :param token: token from ``@botfather`` (``<bot_id>:<32 hex>``).
    :param api_url: server address, default ``https://web.chaapar.ir``.
    :param timeout: HTTP timeout in seconds for normal calls.
    :param retry_on_rate_limit: automatically wait and retry on 429.
    :param max_retries: how many times to retry on 429 / network errors.
    :param max_retry_after: never sleep longer than this many seconds for one 429
        (a daily limit can ask for hours; then the error is raised instead).
    :param use_bearer: send the token in an ``Authorization: Bearer`` header
        instead of the URL path (keeps it out of proxy/access logs).
    :param validate_token: check the token format locally.
    """

    def __init__(
        self,
        token: str,
        *,
        api_url: str = DEFAULT_API_URL,
        timeout: float = 30.0,
        retry_on_rate_limit: bool = True,
        max_retries: int = 3,
        max_retry_after: float = 120.0,
        use_bearer: bool = False,
        validate_token: bool = True,
    ) -> None:
        token = (token or "").strip()
        if validate_token and not TOKEN_RE.match(token):
            raise ValueError("Invalid Chaapar bot token format (expected '<bot_id>:<32 hex chars>')")
        self.token = token
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout
        self.retry_on_rate_limit = retry_on_rate_limit
        self.max_retries = max_retries
        self.max_retry_after = max_retry_after
        self.use_bearer = use_bearer
        self._me: Optional[BotInfo] = None

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------
    @property
    def id(self) -> int:
        """Bot id, taken from the token."""
        return int(self.token.split(":", 1)[0])

    def __repr__(self) -> str:
        return f"<{type(self).__name__} id={self.token.split(':', 1)[0] if self.token else '?'}>"

    def build_url(self, method: str) -> str:
        if self.use_bearer:
            return f"{self.api_url}/bot-api/{method}"
        return f"{self.api_url}/bot{self.token}/{method}"

    def file_url(self, file_path: str) -> str:
        """Download address of a ``file_path`` from ``getFile`` (token sent as Bearer header)."""
        return f"{self.api_url}/bot-api/file/{quote(str(file_path).lstrip('/'), safe='/')}"

    def build_download_headers(self) -> Dict[str, str]:
        return {"User-Agent": "chaapy (python)", "Authorization": f"Bearer {self.token}"}

    @staticmethod
    def _download_target(file: Any) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """``(file_id, file_path, file_name)`` of what :meth:`download` was given."""
        if isinstance(file, Message):
            if file.file is None:
                raise ValueError("This message has no file to download")
            file = file.file
        if isinstance(file, File):
            return file.file_id, file.file_path, file.file_name
        if isinstance(file, str) and file.strip():
            return file.strip(), None, None
        raise TypeError("download() needs a file_id, a File object (e.g. message.photo_file) or a Message")

    def _download_error(self, status: int, body: bytes, headers: Any) -> Exception:
        try:
            payload = json.loads(body.decode("utf-8"))
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            payload = {"ok": False, "error_code": status, "description": body[:200].decode("utf-8", "replace")}
        payload.setdefault("error_code", status)
        return error_from_response("downloadFile", _with_retry_after(payload, status, headers), status)

    def build_headers(self) -> Dict[str, str]:
        headers = {"User-Agent": "chaapy (python)"}
        if self.use_bearer:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    @staticmethod
    def prepare_data(params: Dict[str, Any]) -> Dict[str, str]:
        return {k: s for k, v in params.items() if (s := _serialize(v)) is not None}

    def _process_response(self, method: str, status: int, payload: Any,
                          headers: Optional[Any] = None) -> Any:
        if not isinstance(payload, dict):
            raise error_from_response(method, {"description": f"Invalid response: {payload!r}"}, status)
        if not payload.get("ok"):
            raise error_from_response(method, _with_retry_after(payload, status, headers), status)
        return payload.get("result")

    def _call(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, FileValue]] = None,
        parser: Parser = None,
        timeout: Optional[float] = None,
    ) -> Any:  # pragma: no cover - implemented by subclasses
        raise NotImplementedError

    @staticmethod
    def _files(files: Optional[Dict[str, Tuple[FileValue, str]]]) -> Optional[Files]:
        if not files:
            return None
        return {name: to_input_file(value, default).as_tuple() for name, (value, default) in files.items()}

    def _bind(self, cls: Any) -> Callable[[Any], Any]:
        # tolerate unexpected shapes (e.g. a bare ``true``) instead of crashing
        return lambda data: cls.from_dict(data, bot=self) if isinstance(data, dict) else data

    def _bind_list(self, cls: Any) -> Callable[[Any], Any]:
        return lambda data: [cls.from_dict(item, bot=self) if isinstance(item, dict) else item for item in (data or [])]

    def call(self, method: str, **params: Any) -> Any:
        """Call any API method by name and get the raw ``result``.

        Useful for methods added to the server before this library supports them.
        """
        return self._call(method, params)

    # ------------------------------------------------------------------
    # 🤖 basic
    # ------------------------------------------------------------------
    def get_me(self) -> Any:
        """``getMe``: information about the bot. Returns :class:`BotInfo`."""
        return self._call("getMe", parser=self._bind(BotInfo))

    # ------------------------------------------------------------------
    # ✉️ sending
    # ------------------------------------------------------------------
    def send_message(
        self,
        chat_id: Optional[int] = None,
        text: str = "",
        *,
        user_id: Optional[int] = None,
        reply_to: Optional[int] = None,
        reply_markup: Optional[ReplyMarkup] = None,
    ) -> Any:
        """``sendMessage``: send a text (1-4000 chars) to ``chat_id`` or ``user_id``.

        Returns a :class:`Message` with ``message_id`` and ``chat``.
        """
        params = {**_target(chat_id, user_id), "text": text, "reply_to": reply_to, "reply_markup": reply_markup}
        return self._call("sendMessage", params, parser=self._bind(Message))

    def send_photo(
        self,
        chat_id: Optional[int] = None,
        photo: FileValue = None,
        *,
        user_id: Optional[int] = None,
        caption: Optional[str] = None,
        reply_to: Optional[int] = None,
        reply_markup: Optional[ReplyMarkup] = None,
    ) -> Any:
        """``sendPhoto``: send a photo (max 5 MB, png/jpg/gif/webp).

        ``photo`` may be a local path, raw bytes, a binary stream or an :class:`InputFile`
        (uploaded), or a ``file_id`` / :class:`PhotoFile` the bot has seen (sent again
        without uploading) or a public ``http(s)://`` URL (the server downloads it).
        """
        if photo is None:
            raise ValueError('Parameter "photo" is required')
        if isinstance(photo, DocumentFile):
            raise ValueError("This file is not a photo; send it with send_document")
        params = {**_target(chat_id, user_id), "caption": caption, "reply_to": reply_to, "reply_markup": reply_markup}
        reference = _file_reference(photo)
        if reference is not None:
            return self._call("sendPhoto", {**params, "photo": reference}, parser=self._bind(Message))
        default_name = "photo.jpg"
        if _nameless_stream(photo):
            photo = photo.read()  # read it so the image type can be detected below
        if isinstance(photo, (bytes, bytearray)):
            # the server checks that the content matches the extension
            default_name = f"photo.{guess_image_extension(bytes(photo)) or 'jpg'}"
        return self._call("sendPhoto", params, files={"photo": (photo, default_name)}, parser=self._bind(Message))

    def send_document(
        self,
        chat_id: Optional[int] = None,
        document: FileValue = None,
        *,
        user_id: Optional[int] = None,
        document_name: Optional[str] = None,
        caption: Optional[str] = None,
        reply_to: Optional[int] = None,
        reply_markup: Optional[ReplyMarkup] = None,
    ) -> Any:
        """``sendDocument``: send a file (max 25 MB, videos 100 MB).

        ``document`` may be a local path, raw bytes (with ``document_name``), a binary
        stream or an :class:`InputFile` (uploaded), or a ``file_id`` / :class:`File` the
        bot has seen or a public ``http(s)://`` URL (sent without uploading).
        """
        if document is None:
            raise ValueError('Parameter "document" is required')
        if isinstance(document, PhotoFile):
            raise ValueError("This file is a photo; send it with send_photo")
        reference = _file_reference(document)
        if reference is not None:
            params = {
                **_target(chat_id, user_id),
                "document": reference,
                "document_name": document_name,
                "caption": caption,
                "reply_to": reply_to,
                "reply_markup": reply_markup,
            }
            return self._call("sendDocument", params, parser=self._bind(Message))
        if _nameless_stream(document):
            document = document.read()  # same rules as raw bytes (needs document_name)
        if isinstance(document, (bytes, bytearray)) and not (document_name and os.path.splitext(document_name)[1]):
            raise ValueError(
                'Sending raw bytes needs "document_name" with an extension (e.g. "report.pdf"); '
                "the server checks the file extension"
            )
        params = {
            **_target(chat_id, user_id),
            "document_name": document_name,
            "caption": caption,
            "reply_to": reply_to,
            "reply_markup": reply_markup,
        }
        return self._call(
            "sendDocument", params, files={"document": (document, document_name or "document")},
            parser=self._bind(Message),
        )

    def get_file(self, file_id: Union[str, File]) -> Any:
        """``getFile``: file info and ``file_path`` for downloading. Returns :class:`File`.

        The bot can only reach files of chats it is a member of now. Usually you just
        call :meth:`download`, which does this for you.
        """
        if isinstance(file_id, File):
            file_id = file_id.file_id
        return self._call("getFile", {"file_id": file_id}, parser=self._bind(File))

    def forward_message(self, chat_id: int, from_chat_id: int, message_id: int) -> Any:
        """``forwardMessage``: forward a message; the bot must be in both chats."""
        params = {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}
        return self._call("forwardMessage", params, parser=self._bind(Message))

    def send_chat_action(
        self,
        chat_id: Optional[int] = None,
        action: str = "typing",
        *,
        user_id: Optional[int] = None,
        ttl: Optional[int] = None,
    ) -> Any:
        """``sendChatAction``: show a status such as "typing…" (ttl 1-300 s, default 5)."""
        params = {**_target(chat_id, user_id), "action": action, "ttl": ttl}
        return self._call("sendChatAction", params, parser=self._bind(ChatActionResult))

    # ------------------------------------------------------------------
    # ✏️ editing & deleting
    # ------------------------------------------------------------------
    def edit_message(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: Optional[ReplyMarkup] = None,
    ) -> Any:
        """``editMessage``: edit the text (and optionally buttons) of the bot's own message.

        Without ``reply_markup`` the message keeps its current buttons; a ``reply_markup``
        replaces them.
        """
        params = {"chat_id": chat_id, "message_id": message_id, "text": text, "reply_markup": reply_markup}
        return self._call("editMessage", params, parser=self._bind(Message))

    # alias
    edit_message_text = edit_message

    def delete_message(self, chat_id: int, message_id: int) -> Any:
        """``deleteMessage``. Returns ``True`` when deleted."""
        params = {"chat_id": chat_id, "message_id": message_id}
        return self._call("deleteMessage", params, parser=lambda r: _flag(r, "deleted"))

    # ------------------------------------------------------------------
    # 📥 updates & webhook
    # ------------------------------------------------------------------
    def get_updates(
        self,
        offset: Optional[int] = None,
        limit: Optional[int] = None,
        timeout: Optional[int] = None,
    ) -> Any:
        """``getUpdates``: long polling (timeout 0-25 s, limit 1-100).

        Note: pass the ``update_id`` of the *last processed*
        update as ``offset`` (not +1). ``offset=-1`` clears the queue and returns
        :class:`ClearedUpdates`.
        """
        params = {"offset": offset, "limit": limit, "timeout": timeout}
        http_timeout = self.timeout + (timeout or 0)

        def parse(result: Any) -> Any:
            if isinstance(result, dict):
                return ClearedUpdates.from_dict(result, bot=self)
            updates = []
            for item in result or []:
                update = self._parse_update(item)
                if update is not None:
                    updates.append(update)
            return updates

        return self._call("getUpdates", params, parser=parse, timeout=http_timeout)

    def _parse_update(self, item: Any) -> Optional[Update]:
        """Parse one getUpdates item without letting a malformed one break the batch.

        An item that cannot be parsed but has an ``update_id`` becomes an event-less
        :class:`Update` (raw payload kept in ``extra``), so the polling offset still
        moves past it; items without an ``update_id`` are dropped.
        """
        try:
            return Update.from_dict(item, bot=self)
        except Exception:  # noqa: BLE001
            update_id = item.get("update_id") if isinstance(item, dict) else None
            logger.warning("Skipping malformed update: %r", item, exc_info=True)
            if isinstance(update_id, bool) or not isinstance(update_id, int):
                return None
            update = Update(update_id=update_id).as_(self)
            update.extra = {k: v for k, v in item.items() if k != "update_id"}
            return update

    def set_webhook(self, url: str, secret_token: Optional[str] = None) -> Any:
        """``setWebhook``: POST every new update to ``url``. Empty url removes it."""
        return self._call("setWebhook", {"url": url, "secret_token": secret_token}, parser=self._bind(WebhookInfo))

    def delete_webhook(self) -> Any:
        """``deleteWebhook``."""
        return self._call("deleteWebhook", parser=bool)

    def get_webhook_info(self) -> Any:
        """``getWebhookInfo``."""
        return self._call("getWebhookInfo", parser=self._bind(WebhookInfo))

    # ------------------------------------------------------------------
    # 🔘 buttons
    # ------------------------------------------------------------------
    def answer_callback_query(
        self,
        callback_query_id: Union[str, int],
        text: Optional[str] = None,
        show_alert: Optional[bool] = None,
    ) -> Any:
        """``answerCallbackQuery``: notify the user who pressed a button (text ≤200)."""
        params = {"callback_query_id": str(callback_query_id), "text": text, "show_alert": show_alert or None}
        return self._call("answerCallbackQuery", params, parser=lambda r: _flag(r, "answered"))

    def answer_inline_query(
        self,
        inline_query_id: Union[str, int],
        results: Iterable[Union[InlineQueryResultArticle, Dict[str, Any]]],
        cache_time: Optional[int] = None,
        is_personal: Optional[bool] = None,
        next_offset: Optional[str] = None,
    ) -> Any:
        """``answerInlineQuery``: answer an ``inline_query`` (inline mode). Returns ``True``.

        :param inline_query_id: ``inline_query.id``.
        :param results: up to 50 :class:`~chaapar.types.InlineQueryResultArticle`
            (or plain dicts in the API shape); an empty list shows no results.
        :param cache_time: seconds the server answers the same query from its cache
            (server default 300, max 3600).
        :param is_personal: cache the answer only for this user.
        :param next_offset: sent back as ``inline_query.offset`` when the user asks for
            more results (max 64 bytes); empty or ``None`` means no more pages.
        """
        if isinstance(results, (str, bytes, dict, InlineQueryResultArticle)) or not isinstance(results, Iterable):
            raise TypeError("results must be a list of InlineQueryResultArticle (or dicts)")
        items: List[Dict[str, Any]] = []
        for result in results:
            if isinstance(result, InlineQueryResultArticle):
                items.append(result.to_dict())
            elif isinstance(result, dict):
                items.append(_plain(result))
            else:
                raise TypeError(f"Unsupported inline result: {type(result).__name__} "
                                "(use InlineQueryResultArticle or a dict)")
        params = {
            "inline_query_id": str(inline_query_id),
            "results": items,
            "cache_time": cache_time,
            "is_personal": is_personal,
            "next_offset": next_offset,
        }
        return self._call("answerInlineQuery", params, parser=bool)

    # ------------------------------------------------------------------
    # 👥 chats & members
    # ------------------------------------------------------------------
    def get_chat(self, chat_id: int) -> Any:
        """``getChat``. Returns :class:`Chat`.

        For groups and channels the result also has ``bot_rights``
        (:class:`~chaapar.types.BotRights`), ``privacy_mode`` and ``e2ee``.
        """
        return self._call("getChat", {"chat_id": chat_id}, parser=self._bind(Chat))

    def ban_chat_member(self, chat_id: int, user_id: int) -> Any:
        """``banChatMember`` (needs ``can_restrict_members``)."""
        return self._call("banChatMember", {"chat_id": chat_id, "user_id": user_id}, parser=self._bind(BanResult))

    def unban_chat_member(self, chat_id: int, user_id: int) -> Any:
        """``unbanChatMember`` (needs ``can_restrict_members``). Returns :class:`BanResult`.

        Also succeeds for a user who is not banned; ``was_banned`` (v4.48.2) tells
        whether the user was banned before this call.
        """
        return self._call("unbanChatMember", {"chat_id": chat_id, "user_id": user_id}, parser=self._bind(BanResult))

    def get_chat_banned_members(
        self,
        chat_id: int,
        offset: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> Any:
        """``getChatBannedMembers``: banned users of a group or channel, newest ban first.

        Needs a bot that is a member of the chat with ``can_restrict_members``
        (v4.48.2). ``offset`` skips that many rows (server default 0); ``limit`` is
        1-200 (server default 100). Returns :class:`ChatBannedMembers`; when
        ``has_more`` is true, call again with ``offset + len(members)``.
        """
        params = {"chat_id": chat_id, "offset": offset, "limit": limit}
        return self._call("getChatBannedMembers", params, parser=self._bind(ChatBannedMembers))

    def promote_chat_member(
        self,
        chat_id: int,
        user_id: int,
        *,
        can_change_info: Optional[bool] = None,
        can_delete_messages: Optional[bool] = None,
        can_pin_messages: Optional[bool] = None,
        can_invite_users: Optional[bool] = None,
        can_restrict_members: Optional[bool] = None,
        can_promote_members: Optional[bool] = None,
        moderator: Optional[bool] = None,
    ) -> Any:
        """``promoteChatMember``: promote, edit rights or demote (all ``can_*`` False).

        Bots cannot be promoted (the server answers with an API error); their rights
        are granted by chat admins in the app (see ``getChat`` ``bot_rights``).
        """
        params = {
            "chat_id": chat_id,
            "user_id": user_id,
            "can_change_info": can_change_info,
            "can_delete_messages": can_delete_messages,
            "can_pin_messages": can_pin_messages,
            "can_invite_users": can_invite_users,
            "can_restrict_members": can_restrict_members,
            "can_promote_members": can_promote_members,
            "moderator": moderator,
        }
        return self._call("promoteChatMember", params, parser=self._bind(PromoteResult))

    def demote_chat_member(self, chat_id: int, user_id: int) -> Any:
        """Shortcut: remove admin rights (``promoteChatMember`` with ``moderator=false``)."""
        return self.promote_chat_member(chat_id, user_id, moderator=False)

    def restrict_chat_member(
        self,
        chat_id: int,
        user_id: int,
        mute: bool = True,
        until: Union[int, _dt.datetime, _dt.timedelta, None] = None,
    ) -> Any:
        """``restrictChatMember``: mute (optionally ``until`` a time) or unmute."""
        params = {"chat_id": chat_id, "user_id": user_id, "mute": mute, "until": _to_unix(until)}
        return self._call("restrictChatMember", params, parser=self._bind(RestrictResult))

    # ------------------------------------------------------------------
    # ⌨️ commands
    # ------------------------------------------------------------------
    def set_my_commands(self, commands: Iterable[Union[BotCommand, Dict[str, str], Tuple[str, str]]]) -> Any:
        """``setMyCommands``: replace the whole command list (max 20)."""
        items: List[Dict[str, str]] = []
        for c in commands:
            if isinstance(c, BotCommand):
                items.append({"command": c.command, "description": c.description})
            elif isinstance(c, tuple):
                items.append({"command": c[0], "description": c[1]})
            else:
                items.append({"command": c["command"], "description": c["description"]})
        return self._call("setMyCommands", {"commands": items}, parser=bool)

    def get_my_commands(self) -> Any:
        """``getMyCommands``. Returns a list of :class:`BotCommand`."""
        return self._call("getMyCommands", parser=self._bind_list(BotCommand))

    def delete_my_commands(self) -> Any:
        """``deleteMyCommands``."""
        return self._call("deleteMyCommands", parser=bool)
