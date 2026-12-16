"""Offline bots for tests: :class:`MockBot` (sync) and :class:`AsyncMockBot` (async).

They are real :class:`~chaapar.Bot` / :class:`~chaapar.AsyncBot` subclasses whose
``_call`` never touches the network: every API call is recorded in
:attr:`MockBotMixin.calls` and answered with the shape documented by the Chaapar
Bot API (or with a response / error you queued).
"""
from __future__ import annotations

import datetime as _dt
import itertools
import json
import mimetypes
import os
import re
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional, Tuple

from ..client.async_bot import AsyncBot
from ..client.base import FILE_ID_RE, FileValue, Parser, _DownloadSink, _plain
from ..client.sync_bot import Bot
from ..exceptions import _ERRORS, ChaaparAPIError, TooManyRequests, error_from_response
from ..types import ChatAction, Message

DEFAULT_BOT_ID = 123456
_SECRET = "0" * 32

# methods whose call creates (or edits) a message shown in a chat
MESSAGE_METHODS = ("sendMessage", "sendPhoto", "sendDocument", "forwardMessage", "editMessage")

_UNSET: Any = object()

_COMMAND_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
MAX_INLINE_RESULTS = 50
#: keys of ``getChat`` ``bot_rights``
BOT_RIGHTS = ("can_read_all_messages", "can_post_messages", "can_edit_messages", "can_delete_messages",
              "can_pin_messages", "can_restrict_members", "can_invite_users", "can_change_info",
              "can_promote_members")
_RIGHTS = ("can_change_info", "can_delete_messages", "can_pin_messages", "can_invite_users",
           "can_restrict_members", "can_promote_members")


@dataclass
class CallRecord:
    """One API call made by a mock bot.

    :ivar method: API method name as called (e.g. ``"sendMessage"``).
    :ivar params: parameters with ``None`` dropped and objects (keyboards...) as plain
        dicts/lists, e.g. ``params["reply_markup"]["inline_keyboard"]``.
    :ivar files: uploaded files: ``{"photo": (filename, bytes, mime)}``.
    :ivar result: the raw ``result`` returned (``None`` when the call raised).
    :ivar error: the exception raised by the call, if any.
    """

    method: str
    params: Dict[str, Any] = field(default_factory=dict)
    files: Dict[str, Tuple[str, bytes, str]] = field(default_factory=dict)
    result: Any = None
    error: Optional[BaseException] = None
    _bot: Any = field(default=None, repr=False, compare=False)
    _shown_markup: Any = field(default=_UNSET, repr=False, compare=False)

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def text(self) -> Optional[str]:
        """``text`` of sendMessage/editMessage or ``caption`` of sendPhoto/sendDocument."""
        value = self.params.get("text", self.params.get("caption"))
        return None if value is None else str(value)

    @property
    def chat_id(self) -> Optional[int]:
        value = self.params.get("chat_id", self.params.get("user_id"))
        return None if value is None else int(value)

    @property
    def reply_markup(self) -> Optional[Dict[str, Any]]:
        """The ``reply_markup`` sent with this call (``None`` when it had none)."""
        markup = self.params.get("reply_markup")
        return markup if isinstance(markup, dict) else None

    @property
    def shown_markup(self) -> Optional[Dict[str, Any]]:
        """The keyboard the message shows after this call.

        Same as :attr:`reply_markup`, except for an ``editMessage`` without
        ``reply_markup``: like the real server, the message keeps the buttons it had.
        """
        if self._shown_markup is not _UNSET:
            return self._shown_markup if isinstance(self._shown_markup, dict) else None
        return self.reply_markup

    @property
    def message(self) -> Optional[Message]:
        """The message this call created/edited, built from the request and the result.

        ``None`` for other methods and for failed calls. The message is bound to the
        bot, so shortcuts such as ``.edit_text()`` work.
        """
        if self.error is not None or _norm(self.method) not in _MESSAGE_METHODS_NORM:
            return None
        result = self.result if isinstance(self.result, dict) else {}
        message_id = result.get("message_id")
        if message_id is None and _norm(self.method) == "editmessage":
            message_id = self.params.get("message_id")  # the edited message keeps its id
        chat_id = result.get("chat_id", self.chat_id)
        if message_id is None or chat_id is None:
            return None
        data: Dict[str, Any] = {"message_id": message_id, "chat": {"id": chat_id}}
        if _norm(self.method) == "forwardmessage":
            data["forward_from"] = {"chat_id": self.params.get("from_chat_id"),
                                    "message_id": self.params.get("message_id")}
        else:
            data["text"] = self.text
            data["reply_to"] = self.params.get("reply_to")
            data["reply_markup"] = self.shown_markup
        for key in ("date", "photo", "document", "document_name", "edited_at", "photo_file", "document_file"):
            if result.get(key) is not None:
                data[key] = result[key]
        if _norm(self.method) in ("sendphoto", "senddocument"):
            data["caption"] = self.params.get("caption")
            data["media_type"] = "photo" if _norm(self.method) == "sendphoto" else "document"
        if "document_name" not in data and self.params.get("document_name") is not None:
            data["document_name"] = self.params["document_name"]
        return Message.from_dict(data, bot=self._bot)

    def inline_buttons(self) -> List[Dict[str, Any]]:
        """All inline buttons the message shows after this call (flattened, as dicts).

        See :attr:`shown_markup`: an edit without ``reply_markup`` keeps the buttons.
        """
        markup = self.shown_markup or {}
        rows = markup.get("inline_keyboard") or []
        return [b for row in rows if isinstance(row, list) for b in row if isinstance(b, dict)]


_MESSAGE_METHODS_NORM = {m.lower() for m in MESSAGE_METHODS}


def _norm(method: str) -> str:
    return str(method).lower()


def _plain_params(params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in (params or {}).items():
        if value is None:
            continue
        value = _plain(value)
        if key == "reply_markup" and isinstance(value, str):
            try:  # a raw JSON string is allowed by the API
                value = json.loads(value)
            except ValueError:
                pass
        out[key] = value
    return out


def _bad(method: str, description: str, code: int = 400, **parameters: Any) -> ChaaparAPIError:
    payload: Dict[str, Any] = {"error_code": code, "description": description}
    if parameters:
        payload["parameters"] = parameters
    return error_from_response(method, payload, code)


def _now() -> int:
    return int(_dt.datetime.now(_dt.timezone.utc).timestamp())


def _server_time(seconds_from_now: int = 0) -> str:
    moment = _dt.datetime.now() + _dt.timedelta(seconds=seconds_from_now)
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def _bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.lower() in ("true", "1", "yes")
    return bool(value)


class MockBotMixin:
    """Recording, queued responses and documented default results (shared by both mocks).

    :param bot_id: bot id (also used to build a valid fake token).
    :param username: ``getMe`` username.
    :param name: ``getMe`` name.
    :param validate: answer like the server with ``BadRequest`` for documented limits
        (empty/too long text, caption > 4000, callback answer > 200, unknown chat
        action, ttl out of range, invalid command list, inline answers out of limits,
        ``getChatBannedMembers`` ``limit`` outside 1-200).
    :param supports_inline_queries: ``getMe`` ``supports_inline_queries`` (inline mode on).
    :param minimal_results: return exactly the fields the real server returns
        (default; e.g. ``sendMessage`` -> only ``message_id`` and ``chat_id``), so code
        that reads ``sent.text`` or ``sent.date`` fails in tests like it would in
        production. ``minimal_results=False`` also adds ``date`` and ``text`` to
        send/edit results. :attr:`CallRecord.message` always rebuilds ``text`` from
        the request, whatever this setting is.
    """

    calls: List[CallRecord]

    def _setup_mock(self, bot_id: int, username: Optional[str], name: Optional[str],
                    validate: bool, minimal_results: bool, supports_inline_queries: bool = False) -> None:
        self.bot_username = username
        self.bot_name = name
        self.supports_inline_queries = supports_inline_queries
        self.chats: Dict[int, Dict[str, Any]] = {}
        self._markups: Dict[Tuple[Any, Any], Optional[Dict[str, Any]]] = {}
        self.validate = validate
        self.minimal_results = minimal_results
        self.calls = []
        self._queued: Dict[str, Deque[Any]] = {}
        self._fixed: Dict[str, Any] = {}
        self._lock = threading.RLock()
        self._message_id = 0
        self.webhook_url = ""
        self.commands: List[Dict[str, str]] = []
        self.files: Dict[str, Dict[str, Any]] = {}
        self._file_ids = itertools.count(1)
        #: known users (``add_user``; testers add the senders of the updates they feed)
        self.users: Dict[int, Dict[str, Any]] = {}
        #: ``{chat_id: {user_id: {"user", "banned_by", "banned_at"}}}`` kept by ban/unban
        self.banned: Dict[int, Dict[int, Dict[str, Any]]] = {}
        self._ban_seq = itertools.count(1)

    # ---- chats --------------------------------------------------------------
    def add_chat(self, chat_id: int, chat_type: str = "group", *, title: Optional[str] = None,
                 member_count: int = 2, bot_rights: Optional[Dict[str, bool]] = None,
                 privacy_mode: Optional[bool] = None, e2ee: bool = False,
                 is_public: bool = False, is_verified: bool = False, username: Optional[str] = None,
                 first_name: Optional[str] = None) -> Dict[str, Any]:
        """Make ``getChat`` answer for this chat with the documented shape; returns it.

        For a group or channel the result has ``bot_rights`` (every right ``False``
        unless given), ``privacy_mode`` (default: ``not can_read_all_messages``) and
        ``e2ee`` (always ``False`` for a channel). Unknown chats get a private chat.
        A bot tester adds the groups and channels of the updates it feeds.
        """
        if chat_type == "private":
            info: Dict[str, Any] = {"id": chat_id, "type": "private", "title": title or "",
                                    "member_count": member_count, "profile": "",
                                    "username": username, "first_name": first_name}
            info = {k: v for k, v in info.items() if v is not None}
        else:
            rights = {r: False for r in BOT_RIGHTS}
            unknown = set(bot_rights or ()) - set(BOT_RIGHTS)
            if unknown:
                raise ValueError(f"Unknown bot rights: {', '.join(sorted(unknown))}")
            rights.update({k: bool(v) for k, v in (bot_rights or {}).items()})
            info = {"id": chat_id, "type": chat_type, "title": title or "", "member_count": member_count,
                    "profile": "groups/default.png", "is_channel": chat_type == "channel",
                    "is_verified": is_verified, "is_public": is_public, "bot_rights": rights,
                    "privacy_mode": (not rights["can_read_all_messages"]) if privacy_mode is None
                    else bool(privacy_mode),
                    "e2ee": False if chat_type == "channel" else bool(e2ee)}
        with self._lock:
            self.chats[int(chat_id)] = info
        return dict(info)

    # ---- users & bans -------------------------------------------------------
    def add_user(self, user_id: int, username: Optional[str] = None, name: Optional[str] = None,
                 is_bot: bool = False) -> Dict[str, Any]:
        """Remember a user, so ``getChatBannedMembers`` shows their ``username`` / ``name``."""
        info = {"id": int(user_id), "username": username, "name": name, "is_bot": bool(is_bot)}
        with self._lock:
            self.users[int(user_id)] = info
        return dict(info)

    def _user_info(self, user_id: int) -> Dict[str, Any]:
        known = self.users.get(int(user_id))
        if known is not None:
            return dict(known)
        return {"id": int(user_id), "username": None, "name": None, "is_bot": False}

    def _bot_user(self) -> Dict[str, Any]:
        return {"id": self.id, "username": self.bot_username, "name": self.bot_name}  # type: ignore[attr-defined]

    def add_banned(self, chat_id: int, user_id: int, *, banned_by: Any = _UNSET,
                   banned_at: Optional[int] = None) -> Dict[str, Any]:
        """Mark a user as banned in a chat (as if ``banChatMember`` had been called).

        ``banned_by`` defaults to this bot; pass a user dict (``id``, ``username``,
        ``name``) or a :class:`~chaapar.types.User` for someone else, or ``None`` like the server does for old bans.
        ``banned_at`` (unix seconds) defaults to now.
        """
        by = self._bot_user() if banned_by is _UNSET else (None if banned_by is None else dict(_plain(banned_by)))
        if by is not None:
            by.pop("is_bot", None)  # banned_by has the user shape without is_bot
        entry = {"user": self._user_info(user_id), "banned_by": by,
                 "banned_at": _now() if banned_at is None else int(banned_at), "_seq": next(self._ban_seq)}
        with self._lock:
            self.banned.setdefault(int(chat_id), {})[int(user_id)] = entry
        return {k: v for k, v in entry.items() if k != "_seq"}

    def is_banned(self, chat_id: int, user_id: int) -> bool:
        """Whether the user is banned in the chat (by ``banChatMember`` or :meth:`add_banned`)."""
        with self._lock:
            return int(user_id) in self.banned.get(int(chat_id), {})

    def _banned_page(self, method: str, p: Dict[str, Any]) -> Dict[str, Any]:
        try:
            chat_id = int(p["chat_id"])
        except (KeyError, TypeError, ValueError):
            raise _bad(method, 'Parameter "chat_id" is required') from None
        try:
            offset = max(0, int(p.get("offset", 0)))
        except (TypeError, ValueError):
            offset = 0
        try:
            limit = int(p.get("limit", 100))
        except (TypeError, ValueError):
            limit = 0
        if not 1 <= limit <= 200:
            if self.validate:
                raise _bad(method, 'Parameter "limit" must be between 1 and 200')
            limit = min(max(limit, 1), 200)
        rows = sorted(self.banned.get(chat_id, {}).values(),
                      key=lambda e: (e["banned_at"], e["_seq"]), reverse=True)  # newest ban first
        page = rows[offset:offset + limit]
        members = [{"user": dict(e["user"]), "banned_by": None if e["banned_by"] is None else dict(e["banned_by"]),
                    "banned_at": e["banned_at"]} for e in page]
        return {"chat_id": chat_id, "total": len(rows), "offset": offset, "limit": limit,
                "has_more": offset + len(page) < len(rows), "members": members}

    # ---- files ------------------------------------------------------------
    def add_file(self, content: bytes = b"", *, kind: str = "document", file_id: Optional[str] = None,
                 file_name: Optional[str] = None, mime_type: Optional[str] = None,
                 width: Optional[int] = None, height: Optional[int] = None,
                 duration: Optional[int] = None, file_unique_id: Optional[str] = None) -> Dict[str, Any]:
        """Make a file reachable by ``getFile`` / ``download`` and return its file object.

        ``kind`` is ``"photo"`` or ``"document"`` (``"video"``, ``"voice"`` and ``"audio"``
        count as documents). Files the bot sends are added automatically, and a bot
        tester adds the files of the updates it feeds. Unknown ``file_id`` values are
        accepted too: ``getFile`` answers with a made-up path and ``download`` returns
        ``b""``.
        """
        with self._lock:
            n = next(self._file_ids)
            if file_id is None:
                file_id = f"mock-{'photo' if kind == 'photo' else 'file'}-{self.id:d}-{n:08d}"  # type: ignore[attr-defined]
            meta: Dict[str, Any] = {
                "file_id": file_id,
                "file_unique_id": file_unique_id or f"mock-u{n:010d}",
                "file_size": len(content),
                "mime_type": mime_type or (mimetypes.guess_type(file_name or "")[0] if file_name else None)
                or ("image/jpeg" if kind == "photo" else "application/octet-stream"),
            }
            if kind == "photo":
                meta["width"], meta["height"] = width, height
            else:
                meta["file_name"] = file_name
                if duration is not None:
                    meta["duration"] = duration
            meta = {k: v for k, v in meta.items() if v is not None}
            folder = "photos" if kind == "photo" else "documents"
            ext = _ext(file_name or "") or (".jpg" if kind == "photo" else "")
            self.files[file_id] = {"kind": "photo" if kind == "photo" else "document", "meta": meta,
                                   "content": bytes(content), "file_path": f"{folder}/{file_id}{ext}"}
            return dict(meta)

    def _register_payload_file(self, kind: str, meta: Any) -> None:
        """Remember a file object seen in an update (bot testers call this)."""
        if not isinstance(meta, dict) or not meta.get("file_id"):
            return
        with self._lock:
            if meta["file_id"] in self.files:
                return
            ext = _ext(str(meta.get("file_name") or "")) or (".jpg" if kind == "photo" else "")
            folder = "photos" if kind == "photo" else "documents"
            self.files[meta["file_id"]] = {"kind": kind, "meta": dict(meta), "content": b"",
                                           "file_path": f"{folder}/{meta['file_id']}{ext}"}

    def _file_from_send(self, method: str, kind: str, p: Dict[str, Any],
                        uploads: Dict[str, Tuple[str, bytes, str]]) -> Dict[str, Any]:
        field_name = "photo" if kind == "photo" else "document"
        if field_name in uploads:
            name, content, mime = uploads[field_name]
            return self.add_file(content, kind=kind, file_name=p.get("document_name") or name, mime_type=mime)
        value = str(p.get(field_name) or "")
        if value.lower().startswith(("http://", "https://")):
            name = os.path.basename(value.split("?", 1)[0].rstrip("/")) or field_name
            return self.add_file(b"", kind=kind, file_name=p.get("document_name") or name)
        known = self.files.get(value)
        if known is not None:
            if self.validate and kind == "photo" and known["kind"] != "photo":
                raise _bad(method, "file_id does not refer to a photo")
            if self.validate and kind != "photo" and known["kind"] == "photo":
                raise _bad(method, "file_id refers to a photo; use sendPhoto")
            # like the server: a new file_id for the new message, the same file_unique_id
            old = known["meta"]
            return self.add_file(known["content"], kind=kind,
                                 file_name=p.get("document_name") or old.get("file_name"),
                                 mime_type=old.get("mime_type"), width=old.get("width"),
                                 height=old.get("height"), duration=old.get("duration"),
                                 file_unique_id=old.get("file_unique_id"))
        if self.validate and not FILE_ID_RE.match(value):
            raise _bad(method, "Invalid file_id")
        meta = {"file_id": value}
        self._register_payload_file(kind, {**meta, "file_name": p.get("document_name")}
                                    if kind != "photo" else meta)
        return dict(self.files[value]["meta"]) if value in self.files else meta

    # ---- ids ------------------------------------------------------------
    def next_message_id(self) -> int:
        """Next id of the shared message sequence (bot messages and fake updates)."""
        with self._lock:
            self._message_id += 1
            return self._message_id

    # ---- configuring responses ------------------------------------------
    def queue_response(self, method: str, *responses: Any) -> None:
        """Answer the next call(s) of ``method`` with these, one per call (FIFO).

        Each item is a raw ``result`` (dict/list/bool, parsed like a real response),
        an exception instance to raise (e.g. ``TooManyRequests(...)``), or a callable
        ``(params) -> result`` (it may raise).
        """
        with self._lock:
            self._queued.setdefault(_norm(method), deque()).extend(responses)

    def queue_error(self, method: str, error_code: int, description: str = "Error",
                    parameters: Optional[Dict[str, Any]] = None) -> ChaaparAPIError:
        """Make the next call of ``method`` fail like the server would.

        The exception class follows the code (429 -> ``TooManyRequests``, 403 ->
        ``Forbidden``...). Returns the exception that will be raised.
        """
        payload: Dict[str, Any] = {"error_code": error_code, "description": description}
        if parameters:
            payload["parameters"] = parameters
        error = error_from_response(method, payload, error_code)
        self.queue_response(method, error)
        return error

    def set_response(self, method: str, response: Any) -> None:
        """Answer *every* call of ``method`` with ``response`` (same forms as
        :meth:`queue_response`). Queued responses win. ``set_response(m, None)`` removes it.
        """
        with self._lock:
            if response is None:
                self._fixed.pop(_norm(method), None)
            else:
                self._fixed[_norm(method)] = response

    # ---- inspecting -------------------------------------------------------
    def calls_of(self, *methods: str) -> List[CallRecord]:
        """Recorded calls of these methods (case-insensitive), oldest first."""
        wanted = {_norm(m) for m in methods}
        with self._lock:
            return [c for c in self.calls if _norm(c.method) in wanted]

    def last_call(self, method: Optional[str] = None) -> Optional[CallRecord]:
        """The newest recorded call (of ``method`` if given), or ``None``."""
        with self._lock:
            calls = self.calls if method is None else self.calls_of(method)
            return calls[-1] if calls else None

    @property
    def sent_messages(self) -> List[Message]:
        """Messages the bot sent, forwarded or edited, oldest first."""
        return [m for c in self.calls_of(*MESSAGE_METHODS) if (m := c.message) is not None]

    @property
    def last_message(self) -> Optional[Message]:
        """The newest message the bot sent/forwarded/edited, or ``None``."""
        messages = self.sent_messages
        return messages[-1] if messages else None

    def reset_calls(self) -> None:
        """Forget the recorded calls (queued responses and state are kept)."""
        with self._lock:
            self.calls.clear()

    # ---- the fake transport ----------------------------------------------
    def _mock_call(self, method: str, params: Optional[Dict[str, Any]],
                   files: Optional[Dict[str, Any]], parser: Parser) -> Any:
        # read uploads exactly like the real client (missing path, URL... raise here)
        prepared = self._files(files) or {}  # type: ignore[attr-defined]
        plain = _plain_params(params)
        attempt = 0
        while True:
            attempt += 1
            record = CallRecord(method=method, params=dict(plain), files=dict(prepared), _bot=self)
            with self._lock:
                self.calls.append(record)
            try:
                result = self._respond(method, plain, prepared)
            except TooManyRequests as e:
                record.error = e
                if (not self.retry_on_rate_limit or attempt > self.max_retries  # type: ignore[attr-defined]
                        or e.retry_after > self.max_retry_after):  # type: ignore[attr-defined]
                    raise
                continue  # like the real client, but without sleeping
            except BaseException as e:
                record.error = e
                raise
            record.result = result
            self._track_markup(record)
            return parser(result) if parser else result

    def _track_markup(self, record: CallRecord) -> None:
        """Remember each message's keyboard: an edit without ``reply_markup`` keeps it."""
        key = _norm(record.method)
        if key not in _MESSAGE_METHODS_NORM:
            return
        result = record.result if isinstance(record.result, dict) else {}
        if key == "editmessage":
            msg_key = _message_key(record.params.get("chat_id"), record.params.get("message_id"))
            with self._lock:
                if "reply_markup" in record.params:
                    self._markups[msg_key] = record.reply_markup
                else:
                    record._shown_markup = self._markups.get(msg_key)
            return
        msg_key = _message_key(result.get("chat_id", record.chat_id), result.get("message_id"))
        with self._lock:
            self._markups[msg_key] = record.reply_markup if key != "forwardmessage" else None

    def _respond(self, method: str, params: Dict[str, Any], uploads: Dict[str, Tuple[str, bytes, str]]) -> Any:
        key = _norm(method)
        with self._lock:
            queue = self._queued.get(key)
            if queue:
                response = queue.popleft()
            elif key in self._fixed:
                response = self._fixed[key]
            else:
                response = _DEFAULT
        if response is _DEFAULT:
            with self._lock:  # default results update the mock's webhook/commands state
                return self._default_result(method, params, uploads)
        if isinstance(response, BaseException):
            raise response
        if isinstance(response, type) and issubclass(response, ChaaparAPIError):
            code = _CODES.get(response, 400)
            raise response(method, code, (response.__doc__ or "Error").strip().splitlines()[0])
        if isinstance(response, type) and issubclass(response, BaseException):
            raise response()
        if callable(response):
            return response(dict(params))
        return response

    def _mock_download_path(self, file: Any) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        return self._download_target(file)  # type: ignore[attr-defined]

    @staticmethod
    def _finish_download(content: Any, destination: Any, file_path: str, file_name: Optional[str]) -> Any:
        name = os.path.basename(file_name or "") or os.path.basename(file_path) or "file"
        sink = _DownloadSink(destination, name)
        try:
            sink.write(bytes(content or b""))
        except BaseException:
            sink.abort()
            raise
        return sink.finish()

    # ---- documented default results -------------------------------------
    def _check_text(self, method: str, text: Any, name: str = "text", required: bool = True) -> None:
        if not self.validate:
            return
        value = "" if text is None else str(text).strip()
        if required and not value:
            raise _bad(method, f'Parameter "{name}" is required (max 4000 chars)')
        if len(value) > 4000:
            raise _bad(method, f'Parameter "{name}" is too long (max 4000 chars)')

    def _default_result(self, method: str, p: Dict[str, Any], uploads: Dict[str, Tuple[str, bytes, str]]) -> Any:
        key = _norm(method)
        target = p.get("chat_id", p.get("user_id"))
        if key == "getme":
            return {"id": self.id, "username": self.bot_username, "name": self.bot_name,  # type: ignore[attr-defined]
                    "supports_inline_queries": bool(self.supports_inline_queries)}
        if key in ("sendmessage", "sendphoto", "senddocument"):
            if key == "sendmessage":
                self._check_text(method, p.get("text"))
            else:
                self._check_text(method, p.get("caption"), "caption", required=False)
            file_meta = None
            if key == "sendphoto":
                file_meta = self._file_from_send(method, "photo", p, uploads)
            elif key == "senddocument":
                file_meta = self._file_from_send(method, "document", p, uploads)
            result: Dict[str, Any] = {"message_id": self.next_message_id(), "chat_id": target}
            if key == "sendphoto":
                result["photo"] = f"photos/mock_{result['message_id']}.jpg"
                result["photo_file"] = file_meta
            elif key == "senddocument":
                upload = (file_meta or {}).get("file_name") or "document"
                result["document"] = f"documents/mock_{result['message_id']}{_ext(upload)}"
                result["document_name"] = p.get("document_name") or upload
                result["document_file"] = file_meta
            if key != "sendmessage":
                caption = p.get("caption")
                result["caption"] = str(caption) if caption not in (None, "") else None
            if not self.minimal_results:
                result["date"] = _now()
                text = p.get("text", p.get("caption"))
                if text is not None:
                    result["text"] = str(text)
            return result
        if key == "getfile":
            file_id = str(p.get("file_id") or "")
            if not file_id:
                raise _bad(method, 'Parameter "file_id" is required')
            known = self.files.get(file_id)
            if known is None:
                return {"file_id": file_id, "file_path": f"documents/{file_id}"}
            return {**known["meta"], "file_path": known["file_path"]}
        if key == "downloadfile":
            path = str(p.get("file_path") or "")
            for item in self.files.values():
                if item["file_path"] == path:
                    return item["content"]
            return b""
        if key == "forwardmessage":
            result = {"message_id": self.next_message_id(), "chat_id": p.get("chat_id")}
            if not self.minimal_results:
                result["date"] = _now()
            return result
        if key == "editmessage":
            self._check_text(method, p.get("text"))
            result = {"message_id": p.get("message_id"), "chat_id": p.get("chat_id"), "edited_at": _server_time()}
            if not self.minimal_results:
                result["text"] = str(p.get("text"))
            return result
        if key == "deletemessage":
            return {"message_id": p.get("message_id"), "chat_id": p.get("chat_id"), "deleted": True}
        if key == "sendchataction":
            action = p.get("action")
            ttl = int(p.get("ttl", 5))
            if self.validate and action not in ChatAction.ALL:
                raise _bad(method, 'Parameter "action" is required and must be one of: ' + ", ".join(ChatAction.ALL))
            if self.validate and not 1 <= ttl <= 300:
                raise _bad(method, 'Parameter "ttl" must be between 1 and 300')
            return {"ok": True, "chat_id": target, "action": action, "expires_at": _server_time(ttl)}
        if key == "getupdates":
            if str(p.get("offset")) == "-1":
                return {"cleared": True, "resume_from": 0}
            return []
        if key == "setwebhook":
            self.webhook_url = str(p.get("url") or "")
            return {"url": self.webhook_url, "has_custom_certificate": False, "pending_update_count": 0}
        if key == "deletewebhook":
            self.webhook_url = ""
            return True
        if key == "getwebhookinfo":
            return {"url": self.webhook_url, "has_custom_certificate": False, "pending_update_count": 0}
        if key == "answercallbackquery":
            if self.validate and len(str(p.get("text") or "")) > 200:
                raise _bad(method, 'Parameter "text" is too long (max 200 chars)')
            return {"answered": True}
        if key == "getchat":
            if self.validate and p.get("chat_id") is None:
                raise _bad(method, 'Parameter "chat_id" is required')
            try:
                known = self.chats.get(int(p.get("chat_id")))
            except (TypeError, ValueError):
                known = None
            if known is not None:
                return {**known, "bot_rights": dict(known["bot_rights"])} if "bot_rights" in known else dict(known)
            return {"id": p.get("chat_id"), "type": "private", "title": "", "member_count": 2, "profile": ""}
        if key == "answerinlinequery":
            if self.validate:
                _validate_inline_answer(method, p)
            return True
        if key == "banchatmember":
            chat_id, user_id = p.get("chat_id"), p.get("user_id")
            ids = _int_pair(chat_id, user_id)
            if ids is not None and not self.is_banned(*ids):
                self.add_banned(*ids)  # banning again keeps the first ban
            return {"chat_id": chat_id, "user_id": user_id, "banned": True}
        if key == "unbanchatmember":
            chat_id, user_id = p.get("chat_id"), p.get("user_id")
            ids = _int_pair(chat_id, user_id)
            was_banned = ids is not None and self.banned.get(ids[0], {}).pop(ids[1], None) is not None
            return {"chat_id": chat_id, "user_id": user_id, "banned": False, "was_banned": was_banned}
        if key == "getchatbannedmembers":
            return self._banned_page(method, p)
        if key == "promotechatmember":
            given = {r: _bool(p[r]) for r in _RIGHTS if r in p}
            if given:
                rights = {r: given.get(r, False) for r in _RIGHTS}
                moderator = any(rights.values())
            else:
                moderator = _bool(p.get("moderator"), default=True)
                rights = {r: moderator and r not in ("can_invite_users", "can_promote_members") for r in _RIGHTS}
            return {"chat_id": p.get("chat_id"), "user_id": p.get("user_id"), "moderator": moderator, **rights}
        if key == "restrictchatmember":
            muted = _bool(p.get("mute"), default=True)
            until = p.get("until")
            until = int(until) if muted and until is not None and int(until) > _now() else None
            return {"chat_id": p.get("chat_id"), "user_id": p.get("user_id"), "muted": muted, "until": until}
        if key == "setmycommands":
            commands = [dict(c) for c in (p.get("commands") or [])]
            if self.validate:
                _validate_commands(method, commands)
            self.commands = [{"command": c["command"].lstrip("/").lower(), "description": c["description"]}
                             for c in commands]
            return True
        if key == "getmycommands":
            return [dict(c) for c in self.commands]
        if key == "deletemycommands":
            self.commands = []
            return True
        raise _bad(method, "Method not found", 404)


def _int_pair(chat_id: Any, user_id: Any) -> Optional[Tuple[int, int]]:
    try:
        return int(chat_id), int(user_id)
    except (TypeError, ValueError):
        return None


def _ext(name: str) -> str:
    dot = name.rfind(".")
    return name[dot:] if dot > 0 else ""


def _validate_commands(method: str, commands: List[Dict[str, Any]]) -> None:
    if not commands:
        raise _bad(method, 'Parameter "commands" is required (JSON array of {command, description})')
    if len(commands) > 20:
        raise _bad(method, "Maximum 20 commands per bot")
    seen = set()
    for i, c in enumerate(commands):
        command = str(c.get("command") or "").lstrip("/").lower()
        description = str(c.get("description") or "")
        if not _COMMAND_RE.match(command):
            raise _bad(method, f"commands[{i}].command: 1-32 chars of a-z, 0-9 and _, starting with a letter")
        if not description.strip() or len(description) > 64:
            raise _bad(method, f"commands[{i}].description is required (1-64 chars)")
        if len(description) < 3:
            raise _bad(method, f"commands[{i}].description is too short (min 3 chars)")
        if command in seen:
            raise _bad(method, f"Duplicate command: {command}")
        seen.add(command)


def _validate_inline_answer(method: str, p: Dict[str, Any]) -> None:
    """The documented limits of ``answerInlineQuery``."""
    if not str(p.get("inline_query_id") or "").strip():
        raise _bad(method, 'Parameter "inline_query_id" is required')
    results = p.get("results")
    if isinstance(results, str):
        try:
            results = json.loads(results)
        except ValueError:
            raise _bad(method, 'Parameter "results" must be a JSON array') from None
    if not isinstance(results, list):
        raise _bad(method, 'Parameter "results" is required (JSON array)')
    if len(results) > MAX_INLINE_RESULTS:
        raise _bad(method, f"Maximum {MAX_INLINE_RESULTS} results")
    seen = set()
    for i, r in enumerate(results):
        if not isinstance(r, dict):
            raise _bad(method, f"results[{i}] must be an object")
        if r.get("type") != "article":
            raise _bad(method, f'results[{i}].type: only "article" is supported')
        rid = str(r.get("id") if r.get("id") is not None else "")
        if not 1 <= len(rid.encode("utf-8")) <= 64:
            raise _bad(method, f"results[{i}].id must be 1-64 bytes")
        if rid in seen:
            raise _bad(method, f"Duplicate result id: {rid}")
        seen.add(rid)
        title = str(r.get("title") or "")
        if not title.strip() or len(title) > 128:
            raise _bad(method, f"results[{i}].title is required (max 128 chars)")
        description = r.get("description")
        if description is not None and len(str(description)) > 256:
            raise _bad(method, f"results[{i}].description is too long (max 256 chars)")
        content = r.get("input_message_content")
        text = str(content.get("message_text") or "") if isinstance(content, dict) else ""
        if not text.strip() or len(text) > 4096:
            raise _bad(method, f"results[{i}].input_message_content.message_text is required (max 4096 chars)")
    if p.get("cache_time") is not None:
        try:
            cache_time = int(p["cache_time"])
        except (TypeError, ValueError):
            raise _bad(method, 'Parameter "cache_time" must be an integer') from None
        if not 0 <= cache_time <= 3600:
            raise _bad(method, 'Parameter "cache_time" must be between 0 and 3600')
    if len(str(p.get("next_offset") or "").encode("utf-8")) > 64:
        raise _bad(method, 'Parameter "next_offset" is too long (max 64 bytes)')


def _message_key(chat_id: Any, message_id: Any) -> Tuple[Any, Any]:
    def norm(value: Any) -> Any:
        try:
            return int(value)
        except (TypeError, ValueError):
            return value
    return norm(chat_id), norm(message_id)


_DEFAULT = object()
_CODES = {cls: code for code, cls in _ERRORS.items()}


def _mock_init(token: Optional[str], bot_id: int, kwargs: Dict[str, Any]) -> Dict[str, Any]:
    kwargs.setdefault("retry_on_rate_limit", False)
    if token is None:
        token = f"{int(bot_id)}:{_SECRET}"
    return {"token": token, **kwargs}


class MockBot(MockBotMixin, Bot):
    """Sync :class:`~chaapar.Bot` that never uses the network.

    >>> bot = MockBot()
    >>> bot.send_message(1, "سلام").message_id
    1
    >>> bot.last_call().params
    {'chat_id': 1, 'text': 'سلام'}

    Any :class:`~chaapar.Bot` keyword (``max_retries``...) is accepted. A ``token``
    given explicitly wins over ``bot_id``.
    ``retry_on_rate_limit`` defaults to ``False`` so a queued 429 is raised; with
    ``True`` the retries are emulated without sleeping.
    """

    def __init__(self, token: Optional[str] = None, *, bot_id: int = DEFAULT_BOT_ID,
                 username: Optional[str] = "test_bot", name: Optional[str] = "Test Bot",
                 validate: bool = True, minimal_results: bool = True, supports_inline_queries: bool = False,
                 **kwargs: Any) -> None:
        super().__init__(**_mock_init(token, bot_id, kwargs))
        self._setup_mock(bot_id, username, name, validate, minimal_results, supports_inline_queries)

    def _call(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, FileValue]] = None,
        parser: Parser = None,
        timeout: Optional[float] = None,
    ) -> Any:
        return self._mock_call(method, params, files, parser)

    def download(self, file: Any, destination: Any = None, *, timeout: Optional[float] = None) -> Any:
        """Like :meth:`Bot.download`, offline: ``getFile`` and ``downloadFile`` are recorded
        calls, and the content is what :meth:`add_file` (or a sent upload) stored."""
        file_id, file_path, file_name = self._mock_download_path(file)
        if file_path is None:
            info = self.get_file(file_id)
            file_path, file_name = info.file_path, file_name or info.file_name
        content = self._mock_call("downloadFile", {"file_path": file_path}, None, None)
        return self._finish_download(content, destination, file_path, file_name)

    download_file = download


class AsyncMockBot(MockBotMixin, AsyncBot):
    """Async :class:`~chaapar.AsyncBot` that never uses the network (same API as :class:`MockBot`)."""

    def __init__(self, token: Optional[str] = None, *, bot_id: int = DEFAULT_BOT_ID,
                 username: Optional[str] = "test_bot", name: Optional[str] = "Test Bot",
                 validate: bool = True, minimal_results: bool = True, supports_inline_queries: bool = False,
                 **kwargs: Any) -> None:
        super().__init__(**_mock_init(token, bot_id, kwargs))
        self._setup_mock(bot_id, username, name, validate, minimal_results, supports_inline_queries)

    async def _call(  # type: ignore[override]
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, FileValue]] = None,
        parser: Parser = None,
        timeout: Optional[float] = None,
    ) -> Any:
        return self._mock_call(method, params, files, parser)

    async def download(self, file: Any, destination: Any = None, *, timeout: Optional[float] = None) -> Any:
        """Like :meth:`AsyncBot.download`, offline (see :meth:`MockBot.download`)."""
        file_id, file_path, file_name = self._mock_download_path(file)
        if file_path is None:
            info = await self.get_file(file_id)
            file_path, file_name = info.file_path, file_name or info.file_name
        content = self._mock_call("downloadFile", {"file_path": file_path}, None, None)
        return self._finish_download(content, destination, file_path, file_name)

    download_file = download


__all__ = ["MockBot", "AsyncMockBot", "MockBotMixin", "CallRecord", "MESSAGE_METHODS", "DEFAULT_BOT_ID"]
