"""Core API objects: users, chats, messages, callback queries and updates."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union

from .base import ChaaparObject
from .keyboards import InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove

if TYPE_CHECKING:  # pragma: no cover
    from .input_file import InputFile

ReplyMarkup = Union[InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove, Dict[str, Any], str]


class ChatType:
    PRIVATE = "private"
    GROUP = "group"
    CHANNEL = "channel"


class ChatAction:
    TYPING = "typing"
    THINKING = "thinking"
    UPLOAD_PHOTO = "upload_photo"
    UPLOAD_DOCUMENT = "upload_document"
    UPLOAD_VIDEO = "upload_video"
    RECORD_VOICE = "record_voice"
    UPLOAD_VOICE = "upload_voice"
    RECORD_VIDEO = "record_video"
    FIND_LOCATION = "find_location"

    ALL = (
        TYPING, THINKING, UPLOAD_PHOTO, UPLOAD_DOCUMENT, UPLOAD_VIDEO,
        RECORD_VOICE, UPLOAD_VOICE, RECORD_VIDEO, FIND_LOCATION,
    )


class ContentType:
    TEXT = "text"
    PHOTO = "photo"
    DOCUMENT = "document"
    LOCATION = "location"
    ALBUM = "album"
    ENCRYPTED = "encrypted"
    UNKNOWN = "unknown"


@dataclass
class User(ChaaparObject):
    id: int
    username: Optional[str] = None
    name: Optional[str] = None

    @property
    def mention(self) -> str:
        return f"@{self.username}" if self.username else (self.name or str(self.id))


@dataclass
class Chat(ChaaparObject):
    id: int
    type: Optional[str] = None
    title: Optional[str] = None
    member_count: Optional[int] = None
    profile: Optional[str] = None
    # private chats (getChat)
    username: Optional[str] = None
    first_name: Optional[str] = None
    # groups / channels (getChat)
    is_channel: Optional[bool] = None
    is_verified: Optional[bool] = None
    is_public: Optional[bool] = None

    @property
    def is_private(self) -> bool:
        return self.type == ChatType.PRIVATE

    # shortcuts ---------------------------------------------------------
    def send_message(self, text: str, **kwargs: Any) -> Any:
        return self.bot.send_message(chat_id=self.id, text=text, **kwargs)

    def send_action(self, action: str = ChatAction.TYPING, ttl: Optional[int] = None) -> Any:
        return self.bot.send_chat_action(chat_id=self.id, action=action, ttl=ttl)

    def get_info(self) -> Any:
        return self.bot.get_chat(chat_id=self.id)

    def ban(self, user_id: int) -> Any:
        return self.bot.ban_chat_member(chat_id=self.id, user_id=user_id)

    def unban(self, user_id: int) -> Any:
        return self.bot.unban_chat_member(chat_id=self.id, user_id=user_id)

    def mute(self, user_id: int, until: Optional[Union[int, _dt.datetime, _dt.timedelta]] = None) -> Any:
        return self.bot.restrict_chat_member(chat_id=self.id, user_id=user_id, mute=True, until=until)

    def unmute(self, user_id: int) -> Any:
        return self.bot.restrict_chat_member(chat_id=self.id, user_id=user_id, mute=False)


@dataclass
class Location(ChaaparObject):
    lat: float
    lng: float

    @property
    def latitude(self) -> float:
        return self.lat

    @property
    def longitude(self) -> float:
        return self.lng


@dataclass
class File(ChaaparObject):
    """A file the bot can download or send again (``photo_file``, ``document_file``...).

    ``file_id`` is stable: use it with :meth:`BaseBot.get_file`, :meth:`BaseBot.download`
    or to send the same file again (``send_photo(chat_id, file.file_id)``) without
    uploading it. ``file_unique_id`` is the same for the same file everywhere but can
    only be compared, never downloaded or sent. ``file_path`` is set only by ``getFile``.
    """

    file_id: str
    file_unique_id: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    file_name: Optional[str] = None
    duration: Optional[int] = None
    file_path: Optional[str] = None

    def download(self, destination: Any = None) -> Any:
        """Shortcut for ``bot.download(self, destination)``."""
        return self.bot.download(self, destination)


@dataclass
class PhotoFile(File):
    """``message.photo_file``: a photo (has ``width`` / ``height``)."""


@dataclass
class DocumentFile(File):
    """``message.document_file``: any non-photo file (document, video, voice, audio)."""


@dataclass
class Video(DocumentFile):
    """``message.video``: set only when the file is a video."""


@dataclass
class Voice(DocumentFile):
    """``message.voice``: set only for voice messages (``duration`` in seconds)."""


@dataclass
class Audio(DocumentFile):
    """``message.audio``: set only when the file is audio."""


@dataclass
class MediaItem(File):
    """One item of an album (``message.media``); ``type`` is ``photo``, ``document``, ``video``..."""

    type: Optional[str] = None


_FILE_FIELDS = (("photo_file", PhotoFile), ("document_file", DocumentFile),
                ("video", Video), ("voice", Voice), ("audio", Audio))


@dataclass
class ForwardFrom(ChaaparObject):
    id: Optional[int] = None
    chat_id: Optional[int] = None
    message_id: Optional[int] = None


@dataclass
class Message(ChaaparObject):
    """A message. Also returned (partially filled) by send/edit methods."""

    message_id: int
    chat: Chat
    from_user: Optional[User] = None
    date: Optional[int] = None
    text: Optional[str] = None
    text_encrypted: Optional[bool] = None
    photo: Optional[str] = None
    document: Optional[str] = None
    document_name: Optional[str] = None
    location: Optional[Location] = None
    reply_to: Optional[int] = None
    forward_from: Optional[ForwardFrom] = None
    reply_markup: Optional[Dict[str, Any]] = None
    edited_at: Optional[str] = None
    caption: Optional[str] = None
    media_type: Optional[str] = None
    photo_file: Optional[PhotoFile] = None
    document_file: Optional[DocumentFile] = None
    video: Optional[Video] = None
    voice: Optional[Voice] = None
    audio: Optional[Audio] = None
    media: Optional[List[MediaItem]] = None

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if "chat" not in data and "chat_id" in data:  # results of send*/edit*
            data["chat"] = {"id": data.pop("chat_id")}
        if not data.get("reply_to"):  # the server sends reply_to=0 for "not a reply"
            data["reply_to"] = None
        if isinstance(data.get("chat"), dict):
            data["chat"] = Chat.from_dict(data["chat"])
        if isinstance(data.get("from_user"), dict):
            data["from_user"] = User.from_dict(data["from_user"])
        if isinstance(data.get("location"), dict):
            data["location"] = Location.from_dict(data["location"])
        if isinstance(data.get("forward_from"), dict):
            data["forward_from"] = ForwardFrom.from_dict(data["forward_from"])
        for name, file_cls in _FILE_FIELDS:
            if isinstance(data.get(name), dict):
                data[name] = file_cls.from_dict(data[name])
        if isinstance(data.get("media"), list):
            data["media"] = [MediaItem.from_dict(item) if isinstance(item, dict) else item
                             for item in data["media"]]
        # the server never means anything by an empty text or caption: both are null
        if data.get("text") == "":
            data["text"] = None
        if data.get("caption") == "":
            data["caption"] = None
        if "caption" not in data and any(data.get(k) for k in ("photo", "document", "photo_file", "document_file")):
            data["caption"] = data.get("text")  # payloads without the caption field: caption is in text
        return data

    # helpers -----------------------------------------------------------
    @property
    def chat_id(self) -> int:
        return self.chat.id

    @property
    def date_time(self) -> Optional[_dt.datetime]:
        if self.date is None:
            return None
        return _dt.datetime.fromtimestamp(self.date, tz=_dt.timezone.utc)

    @property
    def file(self) -> Optional[File]:
        """The message's file (photo, document, video...; first album item), or ``None``."""
        if self.photo_file is not None:
            return self.photo_file
        for item in (self.video, self.voice, self.audio, self.document_file):
            if item is not None:
                return item
        return self.media[0] if self.media else None

    def download(self, destination: Any = None) -> Any:
        """Download :attr:`file` (see :meth:`BaseBot.download`)."""
        file = self.file
        if file is None:
            raise ValueError("This message has no file to download")
        return self.bot.download(file, destination)

    @property
    def content_type(self) -> str:
        if self.text_encrypted:
            return ContentType.ENCRYPTED
        if self.media_type == "album" or self.media:
            return ContentType.ALBUM
        if self.photo or self.photo_file is not None:
            return ContentType.PHOTO
        if self.document or self.document_file is not None:
            return ContentType.DOCUMENT
        if self.location:
            return ContentType.LOCATION
        if self.text is not None:
            return ContentType.TEXT
        return ContentType.UNKNOWN

    @property
    def is_forwarded(self) -> bool:
        return self.forward_from is not None

    @property
    def is_reply(self) -> bool:
        return bool(self.reply_to)

    @property
    def is_command(self) -> bool:
        return bool(self.text) and self.text.startswith("/")  # type: ignore[union-attr]

    def get_command(self, pure: bool = False) -> Optional[str]:
        """``"/start@my_bot payload"`` -> ``"/start@my_bot"`` (or ``"start"`` if ``pure``)."""
        if not self.is_command:
            return None
        cmd = self.text.split(maxsplit=1)[0]  # type: ignore[union-attr]
        if pure:
            cmd = cmd[1:].split("@", 1)[0].lower()
        return cmd

    def get_args(self) -> str:
        """Text after the command (empty string if none)."""
        if not self.is_command:
            return ""
        parts = self.text.split(maxsplit=1)  # type: ignore[union-attr]
        return parts[1].strip() if len(parts) > 1 else ""

    # shortcuts ---------------------------------------------------------
    def answer(self, text: str, reply_markup: Optional[ReplyMarkup] = None, **kwargs: Any) -> Any:
        """Send a message to the same chat."""
        return self.bot.send_message(chat_id=self.chat.id, text=text, reply_markup=reply_markup, **kwargs)

    def reply(self, text: str, reply_markup: Optional[ReplyMarkup] = None, **kwargs: Any) -> Any:
        """Reply to this message."""
        return self.bot.send_message(
            chat_id=self.chat.id, text=text, reply_to=self.message_id, reply_markup=reply_markup, **kwargs
        )

    def answer_photo(self, photo: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_photo(chat_id=self.chat.id, photo=photo, caption=caption, **kwargs)

    def reply_photo(self, photo: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_photo(
            chat_id=self.chat.id, photo=photo, caption=caption, reply_to=self.message_id, **kwargs
        )

    def answer_document(self, document: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_document(chat_id=self.chat.id, document=document, caption=caption, **kwargs)

    def reply_document(self, document: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_document(
            chat_id=self.chat.id, document=document, caption=caption, reply_to=self.message_id, **kwargs
        )

    def answer_chat_action(self, action: str = ChatAction.TYPING, ttl: Optional[int] = None) -> Any:
        return self.bot.send_chat_action(chat_id=self.chat.id, action=action, ttl=ttl)

    def edit_text(self, text: str, reply_markup: Optional[ReplyMarkup] = None) -> Any:
        """Edit this message (only messages sent by the bot itself)."""
        return self.bot.edit_message(
            chat_id=self.chat.id, message_id=self.message_id, text=text, reply_markup=reply_markup
        )

    def delete(self) -> Any:
        return self.bot.delete_message(chat_id=self.chat.id, message_id=self.message_id)

    def forward(self, chat_id: int) -> Any:
        return self.bot.forward_message(chat_id=chat_id, from_chat_id=self.chat.id, message_id=self.message_id)


@dataclass
class CallbackQuery(ChaaparObject):
    id: str
    from_user: Optional[User] = None
    message: Optional[Message] = None
    data: Optional[str] = None

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("id") is not None:
            data["id"] = str(data["id"])
        if isinstance(data.get("from_user"), dict):
            data["from_user"] = User.from_dict(data["from_user"])
        if isinstance(data.get("message"), dict):
            data["message"] = Message.from_dict(data["message"])
        return data

    def answer(self, text: Optional[str] = None, show_alert: bool = False) -> Any:
        """Answer the button press (the client waits ~6 seconds)."""
        object.__setattr__(self, "_answered", True)  # lets helpers auto-answer only when needed
        return self.bot.answer_callback_query(callback_query_id=self.id, text=text, show_alert=show_alert)


@dataclass
class Update(ChaaparObject):
    update_id: int
    message: Optional[Message] = None
    callback_query: Optional[CallbackQuery] = None

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(data.get("message"), dict):
            data["message"] = Message.from_dict(data["message"])
        if isinstance(data.get("callback_query"), dict):
            data["callback_query"] = CallbackQuery.from_dict(data["callback_query"])
        return data

    @property
    def event_type(self) -> str:
        if self.message is not None:
            return "message"
        if self.callback_query is not None:
            return "callback_query"
        return "unknown"

    @property
    def event(self) -> Optional[ChaaparObject]:
        return self.message if self.message is not None else self.callback_query

    @property
    def from_user(self) -> Optional[User]:
        ev = self.event
        return getattr(ev, "from_user", None)

    @property
    def chat(self) -> Optional[Chat]:
        if self.message is not None:
            return self.message.chat
        if self.callback_query is not None and self.callback_query.message is not None:
            return self.callback_query.message.chat
        return None


# --------------------------------------------------------------------------
# Method results
# --------------------------------------------------------------------------


@dataclass
class BotInfo(ChaaparObject):
    """Result of ``getMe``."""

    id: int
    username: Optional[str] = None
    name: Optional[str] = None


@dataclass
class ChatActionResult(ChaaparObject):
    chat_id: int
    action: str
    expires_at: Optional[str] = None
    ok: Optional[bool] = None


@dataclass
class WebhookInfo(ChaaparObject):
    url: str = ""
    has_custom_certificate: bool = False
    pending_update_count: int = 0


@dataclass
class BanResult(ChaaparObject):
    chat_id: int
    user_id: int
    banned: bool


@dataclass
class PromoteResult(ChaaparObject):
    chat_id: int
    user_id: int
    moderator: Optional[bool] = None
    can_change_info: Optional[bool] = None
    can_delete_messages: Optional[bool] = None
    can_pin_messages: Optional[bool] = None
    can_invite_users: Optional[bool] = None
    can_restrict_members: Optional[bool] = None
    can_promote_members: Optional[bool] = None


@dataclass
class RestrictResult(ChaaparObject):
    chat_id: int
    user_id: int
    muted: bool
    until: Optional[int] = None


@dataclass
class BotCommand(ChaaparObject):
    command: str
    description: str


@dataclass
class ClearedUpdates(ChaaparObject):
    """Result of ``getUpdates(offset=-1)``."""

    cleared: bool
    resume_from: int


__all__ = [
    "ChatType", "ChatAction", "ContentType", "ReplyMarkup",
    "User", "Chat", "Location", "File", "PhotoFile", "DocumentFile", "Video", "Voice", "Audio",
    "MediaItem", "ForwardFrom", "Message", "CallbackQuery", "Update",
    "BotInfo", "ChatActionResult", "WebhookInfo", "BanResult", "PromoteResult",
    "RestrictResult", "BotCommand", "ClearedUpdates",
]
