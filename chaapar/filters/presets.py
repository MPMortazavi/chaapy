"""Ready-made filters for common checks.

They work on messages and, where it makes sense, on callback queries (the
callback's message or sender is used)::

    from chaapar.filters import IsPrivate, IsPhoto, FromUser, HasLink

    @router.message(IsPrivate(), IsPhoto())
    async def photo_in_pv(message): ...

    @router.message(FromUser(ADMIN_ID) & ~HasLink())
    async def admin_text(message): ...
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Union

from .base import ChatTypeFilter, ContentTypeFilter, Filter

__all__ = [
    "IsPrivate", "IsGroup", "IsChannel",
    "IsText", "IsPhoto", "IsDocument", "IsLocation", "IsCommand",
    "IsReply", "IsForwarded", "IsEdited", "HasLink", "HasMention",
    "FromUser", "InChat",
]


def _message(event: Any) -> Any:
    msg = getattr(event, "message", None)  # CallbackQuery
    return msg if msg is not None and not hasattr(event, "message_id") else event


def _text(event: Any) -> str:
    return getattr(_message(event), "text", None) or ""


# --- chat type -------------------------------------------------------------


class IsPrivate(ChatTypeFilter):
    """Private chat. Payloads without ``chat.type`` never match."""

    def __init__(self) -> None:
        super().__init__("private")


class IsGroup(ChatTypeFilter):
    def __init__(self) -> None:
        super().__init__("group")


class IsChannel(ChatTypeFilter):
    def __init__(self) -> None:
        super().__init__("channel")


# --- content type ----------------------------------------------------------


class IsText(ContentTypeFilter):
    def __init__(self) -> None:
        super().__init__("text")


class IsPhoto(ContentTypeFilter):
    def __init__(self) -> None:
        super().__init__("photo")


class IsDocument(ContentTypeFilter):
    def __init__(self) -> None:
        super().__init__("document")


class IsLocation(ContentTypeFilter):
    def __init__(self) -> None:
        super().__init__("location")


class IsCommand(Filter):
    """Any ``/command``. Use :class:`Command` to match specific ones."""

    def __call__(self, event: Any, **data: Any) -> bool:
        return _text(event).startswith("/")


# --- message properties ----------------------------------------------------


class IsReply(Filter):
    def __call__(self, event: Any, **data: Any) -> bool:
        return getattr(_message(event), "reply_to", None) is not None


class IsForwarded(Filter):
    def __call__(self, event: Any, **data: Any) -> bool:
        return getattr(_message(event), "forward_from", None) is not None


class IsEdited(Filter):
    def __call__(self, event: Any, **data: Any) -> bool:
        return bool(getattr(_message(event), "edited_at", None))


_LINK_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:ir|com|org|net|io|me|dev|app)\b(?:/\S*)?")
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_]{3,})")


class HasLink(Filter):
    """Text contains a URL. Injects ``links: list[str]``."""

    def __call__(self, event: Any, **data: Any) -> Union[bool, dict]:
        links = _LINK_RE.findall(_text(event))
        return {"links": links} if links else False


class HasMention(Filter):
    """Text contains ``@username``. Injects ``mentions: list[str]`` (without @)."""

    def __call__(self, event: Any, **data: Any) -> Union[bool, dict]:
        mentions = _MENTION_RE.findall(_text(event))
        return {"mentions": mentions} if mentions else False


# --- who / where -----------------------------------------------------------


class FromUser(Filter):
    """Sender is one of the given ids or usernames (``"@name"`` or ``"name"``).

    Handy for admin-only handlers: ``FromUser(*ADMINS)``.
    """

    def __init__(self, *users: Union[int, str, Iterable[Union[int, str]]]) -> None:
        flat: list = []
        for u in users:
            if isinstance(u, (list, tuple, set, frozenset)):
                flat.extend(u)
            else:
                flat.append(u)
        self.ids = frozenset(u for u in flat if isinstance(u, int))
        self.usernames = frozenset(str(u).lstrip("@").lower() for u in flat if isinstance(u, str))

    def __call__(self, event: Any, **data: Any) -> bool:
        user = getattr(event, "from_user", None)
        if user is None:
            return False
        if user.id in self.ids:
            return True
        name = getattr(user, "username", None)
        return bool(name) and name.lower() in self.usernames


class InChat(Filter):
    """Event comes from one of the given chat ids."""

    def __init__(self, *chat_ids: Union[int, Iterable[int]]) -> None:
        flat: list = []
        for c in chat_ids:
            flat.extend(c) if isinstance(c, (list, tuple, set, frozenset)) else flat.append(c)
        self.chat_ids = frozenset(int(c) for c in flat)

    def __call__(self, event: Any, **data: Any) -> bool:
        chat = getattr(_message(event), "chat", None)
        return chat is not None and chat.id in self.chat_ids
