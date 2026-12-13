"""File objects, getFile / download and sending by file_id or URL (Chaapar API update 2026-12-13)."""
import pytest

from chaapar.types import (
    Audio,
    DocumentFile,
    File,
    MediaItem,
    Message,
    PhotoFile,
    Update,
    Video,
    Voice,
)

PHOTO_FILE = {
    "file_id": "AXAAAAAAAAAPJukAAAAAAA8fGSlY-MZM35zh4yDjPnesqJs", "file_unique_id": "fO1CQ4jUqop9mjs0",
    "file_size": 48211, "mime_type": "image/jpeg", "width": 1280, "height": 720,
}
DOC_FILE = {
    "file_id": "AWQAAA0TYxHjMP0AAAAAAA8fGgI6uFeYt6kwMKmTVc3HaGo", "file_unique_id": "4McEWfucRz5FnluX",
    "file_size": 52311, "mime_type": "application/pdf", "file_name": "invoice.pdf",
}

# the documented getUpdates message with a photo (docs.chaapar.ir, "اشیای Update")
PHOTO_UPDATE = {"update_id": 3658000000000001, "message": {
    "message_id": 3658000000000001, "from": {"id": 5, "username": "aydin", "name": "Aydin"},
    "chat": {"id": 3658000000000000, "type": "private", "title": "@aydin"}, "date": 1771000000,
    "text": None, "text_encrypted": False, "location": None, "reply_to": 0, "forward_from": None,
    "photo": "photos/6b1db919ba1a32.31647447.jpg", "document": None, "document_name": None,
    "media_type": "photo", "photo_file": PHOTO_FILE, "document_file": None, "caption": None,
}}


def test_photo_update_has_file_object():
    msg = Update.from_dict(PHOTO_UPDATE).message
    assert isinstance(msg.photo_file, PhotoFile) and isinstance(msg.photo_file, File)
    assert msg.photo_file.file_id == PHOTO_FILE["file_id"] and msg.photo_file.width == 1280
    assert msg.file is msg.photo_file
    assert msg.content_type == "photo" and msg.media_type == "photo"
    assert msg.caption is None and msg.text is None
    assert msg.photo.startswith("photos/")  # legacy string kept


def test_caption_field_and_empty_strings():
    data = {**PHOTO_UPDATE["message"], "text": "عکس محصول", "caption": "عکس محصول"}
    assert Message.from_dict(data).caption == "عکس محصول"
    # empty text/caption are null, and old payloads without "caption" still get one from text
    old = {**PHOTO_UPDATE["message"], "text": ""}
    old.pop("caption")
    msg = Message.from_dict(old)
    assert msg.text is None and msg.caption is None
    old["text"] = "زیرنویس"
    assert Message.from_dict(old).caption == "زیرنویس"
    # a text message never has a caption
    assert Message.from_dict({"message_id": 1, "chat": {"id": 1}, "text": "سلام"}).caption is None


def test_video_voice_audio_and_album():
    base = {"message_id": 1, "chat": {"id": 1}, "text": None, "caption": None}
    video = Message.from_dict({**base, "media_type": "video", "document_file": {**DOC_FILE, "mime_type": "video/mp4"},
                               "video": {**DOC_FILE, "mime_type": "video/mp4"}})
    assert isinstance(video.video, Video) and isinstance(video.document_file, DocumentFile)
    assert video.file is video.video and video.content_type == "document"
    voice = Message.from_dict({**base, "media_type": "voice", "voice": {**DOC_FILE, "duration": 7}})
    assert isinstance(voice.voice, Voice) and voice.voice.duration == 7 and voice.file is voice.voice
    audio = Message.from_dict({**base, "media_type": "audio", "audio": DOC_FILE})
    assert isinstance(audio.audio, Audio)
    album = Message.from_dict({**base, "media_type": "album",
                               "media": [{"type": "photo", **PHOTO_FILE}, {"type": "document", **DOC_FILE}]})
    assert album.content_type == "album" and len(album.media) == 2
    assert isinstance(album.media[0], MediaItem) and album.media[0].type == "photo"
    assert album.file is album.media[0]


def test_send_results_parse_file_objects(bot, server):
    server.queue("sendDocument", {"ok": True, "result": {
        "message_id": 3658000000000011, "chat_id": 123, "document": "documents/a1b2c3d4e5f60718.pdf",
        "document_name": "invoice.pdf", "document_file": DOC_FILE, "caption": "فاکتور سفارش"}})
    sent = bot.send_document(123, b"%PDF-1.4", document_name="invoice.pdf", caption="فاکتور سفارش")
    assert sent.caption == "فاکتور سفارش" and sent.document_file.file_name == "invoice.pdf"
    assert sent.document_file.bot is bot


def test_message_without_file_cannot_download():
    with pytest.raises(ValueError):
        Message.from_dict({"message_id": 1, "chat": {"id": 1}, "text": "x"}).download()
