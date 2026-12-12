"""Payloads captured from the real Chaapar server (2026-12-13 smoke test)."""
import pytest

from chaapar.types import CallbackQuery, Chat, Update

PHOTO_UPDATE = {
    "update_id": 3680481500000000,
    "message": {
        "message_id": 3680481500000000, "from": {"id": 43, "username": "u", "name": "U"},
        "chat": {"id": 368048114, "type": "private", "title": "@u"}, "date": 1797109934,
        "text": "", "text_encrypted": False, "photo": "photos/6b1db919ba1a32.31647447.jpg",
        "document": None, "document_name": None, "location": None, "reply_to": 0, "forward_from": None,
    },
}


def test_photo_without_caption():
    msg = Update.from_dict(PHOTO_UPDATE).message
    assert msg.content_type == "photo"
    assert msg.caption is None
    assert msg.reply_to is None and not msg.is_reply


def test_location_update():
    data = {**PHOTO_UPDATE["message"], "photo": None, "text": None,
            "location": {"lat": 35.6892, "lng": 51.389000000000003}}
    msg = Update.from_dict({"update_id": 1, "message": data}).message
    assert msg.content_type == "location"
    assert msg.location.latitude == pytest.approx(35.6892)


def test_callback_query_minimal_message(bot):
    cq = CallbackQuery.from_dict({
        "id": "3680481178103259", "from": {"id": 43, "username": "u", "name": "U"},
        "message": {"message_id": 36804811514, "chat": {"id": 368048114, "type": "private", "title": "@u"}},
        "data": "ping",
    }, bot=bot)
    assert cq.message.chat.id == 368048114
    assert cq.message.bot is bot and cq.message.chat.bot is bot


def test_get_chat_private_fields():
    chat = Chat.from_dict({"id": 1, "type": "private", "title": "@u", "member_count": 2, "username": "u",
                           "first_name": "U", "profile": "profiles/a.jpg"})
    assert chat.is_private and chat.first_name == "U" and chat.extra == {}


def test_send_photo_bytes_gets_matching_extension(bot, server):
    bot.send_photo(1, b"\x89PNG\r\n\x1a\nxxxx")
    assert b'filename="photo.png"' in server.last("sendPhoto")["params"]["_multipart"]
    bot.send_photo(1, b"RIFF\x00\x00\x00\x00WEBPVP8 ")
    assert b'filename="photo.webp"' in server.last("sendPhoto")["params"]["_multipart"]


def test_send_document_bytes_needs_name(bot):
    with pytest.raises(ValueError):
        bot.send_document(1, b"%PDF-1.4")
    with pytest.raises(ValueError):
        bot.send_document(1, b"%PDF-1.4", document_name="report")


def test_send_document_bytes_with_name(bot, server):
    bot.send_document(1, b"%PDF-1.4", document_name="report.pdf")
    assert b'filename="report.pdf"' in server.last("sendDocument")["params"]["_multipart"]


def test_server_path_is_not_a_local_file(bot):
    with pytest.raises(FileNotFoundError, match="Chaapar server"):
        bot.send_photo(1, "photos/6b1db919ba1a32.31647447.jpg")


def test_callback_data_enum_roundtrip():
    import enum
    from typing import Optional

    from chaapar.filters import CallbackData

    class Color(enum.Enum):
        RED = "r"
        BLUE = "b"

    class Level(enum.IntEnum):
        LOW = 1
        HIGH = 2

    class Pick(CallbackData, prefix="pick"):
        color: Color
        level: Level
        note: Optional[str] = None

    packed = Pick(color=Color.BLUE, level=Level.HIGH).pack()
    assert packed == "pick:b:2:"
    obj = Pick.unpack(packed)
    assert obj.color is Color.BLUE and obj.level is Level.HIGH and obj.note is None
    assert not Pick.filter()(type("E", (), {"data": "pick:x:2:"})())
