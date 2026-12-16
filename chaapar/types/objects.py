"""Core API objects: users, chats, messages, callback queries and updates."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, Iterator, List, Optional, Union

from .base import ChaaparObject
from .keyboards import InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove

if TYPE_CHECKING:  # pragma: no cover
    from .input_file import InputFile

ReplyMarkup = Union[InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove, Dict[str, Any], str]


class ChatType:
    PRIVATE = "private"
    GROUP = "group"
    CHANNEL = "channel"
    #: only in ``inline_query.chat_type``: the user types in their private chat with the bot itself
    SENDER = "sender"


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
    #: set by ``getChatBannedMembers`` (``members[].user``)
    is_bot: Optional[bool] = None

    @property
    def mention(self) -> str:
        return f"@{self.username}" if self.username else (self.name or str(self.id))


@dataclass
class BotRights(ChaaparObject):
    """``getChat`` ``bot_rights``: what this bot may do in a group or channel.

    Bots are never admins; owners/admins grant these rights in the app. Without
    ``can_read_all_messages`` the bot is in privacy mode (in a group it only gets
    commands, mentions of itself and replies to its messages; in a channel it gets
    no posts). ``can_post_messages`` / ``can_edit_messages`` are for channels only.
    """

    can_read_all_messages: bool = False
    can_post_messages: bool = False
    can_edit_messages: bool = False
    can_delete_messages: bool = False
    can_pin_messages: bool = False
    can_restrict_members: bool = False
    can_invite_users: bool = False
    can_change_info: bool = False
    can_promote_members: bool = False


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
    # groups / channels (getChat, v4.44.0)
    bot_rights: Optional[BotRights] = None
    privacy_mode: Optional[bool] = None
    e2ee: Optional[bool] = None

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(data.get("bot_rights"), dict):
            data["bot_rights"] = BotRights.from_dict(data["bot_rights"])
        return data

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

    def get_banned(self, offset: Optional[int] = None, limit: Optional[int] = None) -> Any:
        """Shortcut for ``bot.get_chat_banned_members(self.id, ...)``."""
        return self.bot.get_chat_banned_members(chat_id=self.id, offset=offset, limit=limit)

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
    #: v4.44.0: sent in an end-to-end encrypted chat and decrypted for the bot by the server
    e2ee: Optional[bool] = None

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

    @property
    def is_inline(self) -> bool:
        """``True`` for the message of a ``via_inline`` button press.

        Such a message was sent by a user "via" the bot in inline mode: the bot is not
        told its chat (``chat.id`` is ``0``) and cannot answer in, edit or delete it.
        """
        return bool(getattr(self, "_via_inline", False)) or self.chat.id == 0

    def _chat_id_for(self, action: str) -> int:
        if self.is_inline:
            from ..exceptions import InlineMessageError
            raise InlineMessageError(
                f"Cannot {action} a message sent via inline mode: the bot does not know its chat "
                "(callback_query.via_inline is true); answer the button press with query.answer() instead"
            )
        return self.chat.id

    # shortcuts ---------------------------------------------------------
    def answer(self, text: str, reply_markup: Optional[ReplyMarkup] = None, **kwargs: Any) -> Any:
        """Send a message to the same chat."""
        return self.bot.send_message(chat_id=self._chat_id_for("answer"), text=text, reply_markup=reply_markup,
                                     **kwargs)

    def reply(self, text: str, reply_markup: Optional[ReplyMarkup] = None, **kwargs: Any) -> Any:
        """Reply to this message."""
        return self.bot.send_message(
            chat_id=self._chat_id_for("reply to"), text=text, reply_to=self.message_id, reply_markup=reply_markup,
            **kwargs
        )

    def answer_photo(self, photo: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_photo(chat_id=self._chat_id_for("answer"), photo=photo, caption=caption, **kwargs)

    def reply_photo(self, photo: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_photo(
            chat_id=self._chat_id_for("reply to"), photo=photo, caption=caption, reply_to=self.message_id, **kwargs
        )

    def answer_document(self, document: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_document(chat_id=self._chat_id_for("answer"), document=document, caption=caption,
                                      **kwargs)

    def reply_document(self, document: "InputFile | str | bytes", caption: Optional[str] = None, **kwargs: Any) -> Any:
        return self.bot.send_document(
            chat_id=self._chat_id_for("reply to"), document=document, caption=caption, reply_to=self.message_id,
            **kwargs
        )

    def answer_chat_action(self, action: str = ChatAction.TYPING, ttl: Optional[int] = None) -> Any:
        return self.bot.send_chat_action(chat_id=self._chat_id_for("send a chat action to"), action=action, ttl=ttl)

    def edit_text(self, text: str, reply_markup: Optional[ReplyMarkup] = None) -> Any:
        """Edit this message (only messages sent by the bot itself).

        Without ``reply_markup`` the message keeps its buttons; a new ``reply_markup``
        replaces them.
        """
        return self.bot.edit_message(
            chat_id=self._chat_id_for("edit"), message_id=self.message_id, text=text, reply_markup=reply_markup
        )

    def delete(self) -> Any:
        return self.bot.delete_message(chat_id=self._chat_id_for("delete"), message_id=self.message_id)

    def forward(self, chat_id: int) -> Any:
        return self.bot.forward_message(chat_id=chat_id, from_chat_id=self._chat_id_for("forward"),
                                        message_id=self.message_id)


@dataclass
class CallbackQuery(ChaaparObject):
    """A press on an inline button with ``callback_data``.

    ``via_inline`` is ``True`` when the button is on a message a user sent "via" the
    bot in inline mode: then ``message.chat.id`` is ``0`` (the chat is not revealed)
    and the bot can only :meth:`answer` the press; ``message.edit_text()``,
    ``message.delete()``, ``message.answer()``... raise
    :class:`~chaapar.exceptions.InlineMessageError`.
    """

    id: str
    from_user: Optional[User] = None
    message: Optional[Message] = None
    data: Optional[str] = None
    via_inline: bool = False

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("id") is not None:
            data["id"] = str(data["id"])
        data["via_inline"] = bool(data.get("via_inline"))
        if isinstance(data.get("from_user"), dict):
            data["from_user"] = User.from_dict(data["from_user"])
        message = data.get("message")
        if isinstance(message, dict):
            if data["via_inline"]:
                message = dict(message)
                message.setdefault("message_id", 0)
                if not isinstance(message.get("chat"), dict):
                    message["chat"] = {"id": 0}
            message = Message.from_dict(message)
            if data["via_inline"]:
                object.__setattr__(message, "_via_inline", True)
            data["message"] = message
        return data

    def answer(self, text: Optional[str] = None, show_alert: bool = False) -> Any:
        """Answer the button press (the client waits ~6 seconds)."""
        object.__setattr__(self, "_answered", True)  # lets helpers auto-answer only when needed
        return self.bot.answer_callback_query(callback_query_id=self.id, text=text, show_alert=show_alert)


@dataclass
class InputTextMessageContent(ChaaparObject):
    """The message an inline result sends: ``message_text`` (1-4096 characters)."""

    message_text: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.message_text, str):  # lazy translated texts and the like
            self.message_text = str(self.message_text)


@dataclass
class InlineQueryResultArticle(ChaaparObject):
    """An inline result (the only type the server supports: ``article``).

    >>> InlineQueryResultArticle(id="1", title="سلام!", input_message_content="سلام 👋")

    :param id: unique among the results of one answer, 1-64 bytes.
    :param title: shown in the result list (up to 128 characters).
    :param input_message_content: the text the user sends when choosing the result
        (:class:`InputTextMessageContent` or a plain string, up to 4096 characters).
    :param description: optional second line (up to 256 characters).
    :param reply_markup: optional inline keyboard attached to the sent message.
        Presses on it arrive as callback queries with ``via_inline=True``.
    """

    id: str
    title: str
    input_message_content: InputTextMessageContent
    description: Optional[str] = None
    reply_markup: Optional[Union[InlineKeyboardMarkup, Dict[str, Any]]] = None
    type: str = "article"

    def __post_init__(self) -> None:
        super().__post_init__()
        self.id = str(self.id)
        if not isinstance(self.title, str):
            self.title = str(self.title)
        if self.description is not None and not isinstance(self.description, str):
            self.description = str(self.description)
        content = self.input_message_content
        if isinstance(content, dict):
            self.input_message_content = InputTextMessageContent.from_dict(content)
        elif not isinstance(content, InputTextMessageContent):
            self.input_message_content = InputTextMessageContent(message_text=str(content))
        if isinstance(self.reply_markup, dict) and isinstance(self.reply_markup.get("inline_keyboard"), list):
            self.reply_markup = InlineKeyboardMarkup.from_dict(self.reply_markup)


@dataclass
class InlineQuery(ChaaparObject):
    """``@your_bot query`` typed by a user in any chat (inline mode, v4.45.0).

    Answer it with :meth:`answer` (``answerInlineQuery``). The chat is never revealed:
    ``chat_type`` is ``"sender"`` (the user's private chat with this bot),
    ``"private"``, ``"group"`` or ``"channel"``. ``offset`` is empty for the first
    page and the ``next_offset`` of your previous answer for "more results".
    """

    id: str
    from_user: Optional[User] = None
    query: str = ""
    offset: str = ""
    chat_type: Optional[str] = None

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("id") is not None:
            data["id"] = str(data["id"])
        if isinstance(data.get("from_user"), dict):
            data["from_user"] = User.from_dict(data["from_user"])
        if data.get("query") is None:
            data["query"] = ""
        if data.get("offset") is None:
            data["offset"] = ""
        return data

    def answer(
        self,
        results: Any,
        cache_time: Optional[int] = None,
        is_personal: Optional[bool] = None,
        next_offset: Optional[str] = None,
    ) -> Any:
        """Shortcut for ``bot.answer_inline_query(self.id, ...)``."""
        return self.bot.answer_inline_query(
            self.id, results, cache_time=cache_time, is_personal=is_personal, next_offset=next_offset
        )


@dataclass
class Update(ChaaparObject):
    """One item of ``getUpdates`` (or a webhook body): exactly one event key is set."""

    update_id: int
    message: Optional[Message] = None
    callback_query: Optional[CallbackQuery] = None
    channel_post: Optional[Message] = None
    inline_query: Optional[InlineQuery] = None

    EVENT_TYPES = ("message", "channel_post", "callback_query", "inline_query")

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(data.get("message"), dict):
            data["message"] = Message.from_dict(data["message"])
        if isinstance(data.get("channel_post"), dict):
            data["channel_post"] = Message.from_dict(data["channel_post"])
        if isinstance(data.get("callback_query"), dict):
            data["callback_query"] = CallbackQuery.from_dict(data["callback_query"])
        if isinstance(data.get("inline_query"), dict):
            data["inline_query"] = InlineQuery.from_dict(data["inline_query"])
        return data

    @property
    def event_type(self) -> str:
        """``"message"``, ``"channel_post"``, ``"callback_query"``, ``"inline_query"`` or ``"unknown"``."""
        for name in self.EVENT_TYPES:
            if getattr(self, name) is not None:
                return name
        return "unknown"

    @property
    def event(self) -> Optional[ChaaparObject]:
        for name in self.EVENT_TYPES:
            value = getattr(self, name)
            if value is not None:
                return value  # type: ignore[no-any-return]
        return None

    @property
    def from_user(self) -> Optional[User]:
        ev = self.event
        return getattr(ev, "from_user", None)

    @property
    def chat(self) -> Optional[Chat]:
        """The event's chat; ``None`` for inline queries and ``via_inline`` button presses."""
        if self.message is not None:
            return self.message.chat
        if self.channel_post is not None:
            return self.channel_post.chat
        query = self.callback_query
        if query is not None and query.message is not None and not query.via_inline:
            return query.message.chat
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
    #: inline mode is on (``/setinline`` in BotFather)
    supports_inline_queries: Optional[bool] = None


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
    """Result of ``banChatMember`` / ``unbanChatMember``.

    ``was_banned`` is set only by ``unbanChatMember`` (v4.48.2): whether the user was
    banned before the call (unbanning a user who is not banned also succeeds).
    """

    chat_id: int
    user_id: int
    banned: bool
    was_banned: Optional[bool] = None


@dataclass
class BannedMember(ChaaparObject):
    """One item of ``getChatBannedMembers`` ``members``.

    ``user`` has ``is_bot``; ``banned_by`` (who banned them, without ``is_bot``) is
    ``None`` for old bans; ``banned_at`` is a unix time in seconds.
    """

    user: User
    banned_by: Optional[User] = None
    banned_at: Optional[int] = None

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(data.get("user"), dict):
            data["user"] = User.from_dict(data["user"])
        if isinstance(data.get("banned_by"), dict):
            data["banned_by"] = User.from_dict(data["banned_by"])
        return data

    @property
    def user_id(self) -> int:
        return self.user.id

    @property
    def banned_at_time(self) -> Optional[_dt.datetime]:
        """``banned_at`` as an aware UTC datetime (``None`` when missing)."""
        if self.banned_at is None:
            return None
        return _dt.datetime.fromtimestamp(self.banned_at, tz=_dt.timezone.utc)


@dataclass
class ChatBannedMembers(ChaaparObject):
    """Result of ``getChatBannedMembers``: one page of banned users, newest ban first.

    ``total`` counts every banned user of the chat; when ``has_more`` is true there
    are more rows after ``offset + len(members)``.
    """

    chat_id: int
    total: int = 0
    offset: int = 0
    limit: Optional[int] = None
    has_more: bool = False
    members: List[BannedMember] = field(default_factory=list)

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        members = data.get("members")
        data["members"] = [BannedMember.from_dict(item) if isinstance(item, dict) else item
                           for item in (members if isinstance(members, list) else [])]
        if data.get("total") is None:
            data["total"] = len(data["members"])
        if data.get("offset") is None:
            data["offset"] = 0
        data["has_more"] = bool(data.get("has_more"))
        return data

    @property
    def next_offset(self) -> Optional[int]:
        """``offset`` of the next page, or ``None`` when this is the last one."""
        return self.offset + len(self.members) if self.has_more else None

    def __iter__(self) -> Iterator[BannedMember]:
        return iter(self.members)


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
    "User", "Chat", "BotRights", "Location", "File", "PhotoFile", "DocumentFile", "Video", "Voice", "Audio",
    "MediaItem", "ForwardFrom", "Message", "CallbackQuery", "InlineQuery",
    "InlineQueryResultArticle", "InputTextMessageContent", "Update",
    "BotInfo", "ChatActionResult", "WebhookInfo", "BanResult", "BannedMember", "ChatBannedMembers", "PromoteResult",
    "RestrictResult", "BotCommand", "ClearedUpdates",
]
