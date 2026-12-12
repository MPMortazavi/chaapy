"""Build fake updates shaped like the ones ``getUpdates`` returns."""
from __future__ import annotations

import datetime as _dt
import itertools
import threading
from typing import Any, Callable, Dict, Optional

from ..types import ChatType

Payload = Dict[str, Any]


def _now() -> int:
    return int(_dt.datetime.now(_dt.timezone.utc).timestamp())


class UpdateFactory:
    """Creates raw update payloads (plain dicts, as received from ``getUpdates``).

    Pass them to ``dp.feed_update(bot, payload)`` or ``Update.from_dict(payload)``.
    Every method accepts ``user_id``, ``chat_id``, ``chat_type`` (``"private"``,
    ``"group"`` or ``"channel"``), ``username``, ``name``, ``message_id``,
    ``update_id`` and ``date`` to override the defaults given here.

    :param user_id: default sender id.
    :param chat_id: default chat id; for a private chat it defaults to ``user_id``,
        for a group/channel to ``group_chat_id``.
    :param chat_type: default chat type.
    :param message_ids: callable returning the next message id (a bot tester passes the
        mock bot's sequence so user and bot messages never share an id).
    """

    def __init__(
        self,
        *,
        user_id: int = 5,
        chat_id: Optional[int] = None,
        chat_type: str = ChatType.PRIVATE,
        username: Optional[str] = "user",
        name: Optional[str] = "User",
        group_chat_id: int = 1000,
        group_title: str = "Test group",
        message_ids: Optional[Callable[[], int]] = None,
    ) -> None:
        self.user_id = user_id
        self.chat_id = chat_id
        self.chat_type = chat_type
        self.username = username
        self.name = name
        self.group_chat_id = group_chat_id
        self.group_title = group_title
        self._update_ids = itertools.count(1)
        self._own_message_ids = itertools.count(1)
        self._message_ids = message_ids
        self._lock = threading.Lock()

    # ---- ids --------------------------------------------------------------
    def next_update_id(self) -> int:
        with self._lock:
            return next(self._update_ids)

    def next_message_id(self) -> int:
        if self._message_ids is not None:
            return self._message_ids()
        with self._lock:
            return next(self._own_message_ids)

    # ---- building blocks ----------------------------------------------------
    def user(self, user_id: Optional[int] = None, username: Optional[str] = ..., name: Optional[str] = ...) -> Payload:  # type: ignore[assignment]
        """``from`` object: ``{"id", "username", "name"}``."""
        return {
            "id": self.user_id if user_id is None else user_id,
            "username": self.username if username is ... else username,
            "name": self.name if name is ... else name,
        }

    def resolve_chat_id(self, chat_id: Optional[int] = None, chat_type: Optional[str] = None,
                        user_id: Optional[int] = None) -> int:
        """The chat id a message would use with these overrides."""
        if chat_id is not None:
            return chat_id
        chat_type = chat_type or self.chat_type
        if chat_type == ChatType.PRIVATE and user_id is not None:
            return user_id  # a private chat belongs to its user
        if self.chat_id is not None and chat_type == self.chat_type:
            return self.chat_id
        if chat_type == ChatType.PRIVATE:
            return self.user_id
        return self.group_chat_id

    def chat(self, chat_id: Optional[int] = None, chat_type: Optional[str] = None,
             user_id: Optional[int] = None, username: Optional[str] = ...,  # type: ignore[assignment]
             name: Optional[str] = ...) -> Payload:  # type: ignore[assignment]
        """``chat`` object: ``{"id", "type", "title"}`` (private title is ``"@username"``)."""
        chat_type = chat_type or self.chat_type
        cid = self.resolve_chat_id(chat_id, chat_type, user_id)
        if chat_type == ChatType.PRIVATE:
            uname = self.username if username is ... else username
            title = f"@{uname}" if uname else ((self.name if name is ... else name) or "")
        else:
            title = self.group_title
        return {"id": cid, "type": chat_type, "title": title}

    # ---- messages -------------------------------------------------------------
    def message(
        self,
        text: Optional[str] = None,
        *,
        photo: Optional[str] = None,
        document: Optional[str] = None,
        document_name: Optional[str] = None,
        location: Optional[Dict[str, float]] = None,
        reply_to: Optional[int] = None,
        forward_from: Optional[Payload] = None,
        edited_at: Optional[str] = None,
        reply_markup: Optional[Payload] = None,
        text_encrypted: bool = False,
        user_id: Optional[int] = None,
        chat_id: Optional[int] = None,
        chat_type: Optional[str] = None,
        username: Optional[str] = ...,  # type: ignore[assignment]
        name: Optional[str] = ...,  # type: ignore[assignment]
        message_id: Optional[int] = None,
        update_id: Optional[int] = None,
        date: Optional[int] = None,
    ) -> Payload:
        """A ``message`` update with every documented field (``reply_to: 0`` = not a reply)."""
        msg: Payload = {
            "message_id": self.next_message_id() if message_id is None else message_id,
            "from": self.user(user_id, username, name),
            "chat": self.chat(chat_id, chat_type, user_id, username, name),
            "date": _now() if date is None else date,
            "text": None if text_encrypted else text,
            "text_encrypted": text_encrypted,
            "photo": photo,
            "document": document,
            "document_name": document_name,
            "location": location,
            "reply_to": reply_to or 0,
            "forward_from": forward_from,
        }
        if edited_at is not None:
            msg["edited_at"] = edited_at
        if reply_markup is not None:
            msg["reply_markup"] = reply_markup
        return {"update_id": self.next_update_id() if update_id is None else update_id, "message": msg}

    def text(self, text: str, **kwargs: Any) -> Payload:
        """A text message."""
        return self.message(text, **kwargs)

    def command(self, command: str, args: Optional[str] = None, *, bot_username: Optional[str] = None,
                **kwargs: Any) -> Payload:
        """``/command[@bot_username] [args]`` (``command`` with or without the slash)."""
        text = "/" + command.lstrip("/")
        if bot_username:
            text += "@" + bot_username.lstrip("@")
        if args:
            text += " " + args
        return self.message(text, **kwargs)

    def photo(self, caption: Optional[str] = None, *, path: str = "photos/test.jpg", **kwargs: Any) -> Payload:
        """A photo (``photo`` is a server path; a missing caption is ``""`` like the server)."""
        return self.message("" if caption is None else caption, photo=path, **kwargs)

    def document(self, document_name: str = "file.pdf", caption: Optional[str] = None, *,
                 path: Optional[str] = None, **kwargs: Any) -> Payload:
        """A file message."""
        ext = document_name[document_name.rfind("."):] if "." in document_name else ""
        return self.message("" if caption is None else caption, document=path or f"documents/test{ext}",
                            document_name=document_name, **kwargs)

    def location(self, lat: float = 35.6892, lng: float = 51.389, **kwargs: Any) -> Payload:
        """A location message (``{"lat", "lng"}``)."""
        return self.message(None, location={"lat": lat, "lng": lng}, **kwargs)

    def edited(self, text: str, message_id: int, *, edited_at: Optional[str] = None, **kwargs: Any) -> Payload:
        """An edited message: same ``message_id`` with ``edited_at`` set (matches ``IsEdited``)."""
        stamp = edited_at or _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return self.message(text, message_id=message_id, edited_at=stamp, **kwargs)

    # ---- callback queries ---------------------------------------------------
    def callback(
        self,
        data: str,
        *,
        message_id: Optional[int] = None,
        query_id: Optional[str] = None,
        user_id: Optional[int] = None,
        chat_id: Optional[int] = None,
        chat_type: Optional[str] = None,
        username: Optional[str] = ...,  # type: ignore[assignment]
        name: Optional[str] = ...,  # type: ignore[assignment]
        update_id: Optional[int] = None,
    ) -> Payload:
        """A ``callback_query`` update (a press on an inline button with ``callback_data``).

        Like the server, ``message`` only has ``message_id`` and ``chat``; ``id`` is the
        ``update_id`` as a string unless ``query_id`` is given.
        """
        uid = self.next_update_id() if update_id is None else update_id
        return {"update_id": uid, "callback_query": {
            "id": str(uid) if query_id is None else str(query_id),
            "from": self.user(user_id, username, name),
            "message": {
                "message_id": self.next_message_id() if message_id is None else message_id,
                "chat": self.chat(chat_id, chat_type, user_id, username, name),
            },
            "data": data,
        }}


__all__ = ["UpdateFactory"]
