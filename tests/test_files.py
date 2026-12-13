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


# ---- client -----------------------------------------------------------------
import httpx  # noqa: E402

from chaapar.exceptions import Forbidden, NotFound, TooManyRequests  # noqa: E402
from tests.conftest import TOKEN  # noqa: E402

FILE_PATH = f"photos/{PHOTO_FILE['file_id']}.jpg"


def test_send_by_file_id_and_url_without_upload(bot, server):
    bot.send_photo(1, PHOTO_FILE["file_id"], caption="دوباره")
    req = server.last("sendPhoto")
    assert req["params"]["photo"] == PHOTO_FILE["file_id"] and req["params"]["caption"] == "دوباره"
    assert "_multipart" not in req["params"]
    bot.send_photo(1, PhotoFile.from_dict(PHOTO_FILE))
    assert server.last("sendPhoto")["params"]["photo"] == PHOTO_FILE["file_id"]
    bot.send_document(1, DocumentFile.from_dict(DOC_FILE), document_name="copy.pdf")
    params = server.last("sendDocument")["params"]
    assert params["document"] == DOC_FILE["file_id"] and params["document_name"] == "copy.pdf"
    bot.send_document(1, "https://example.com/files/report")
    assert server.last("sendDocument")["params"]["document"] == "https://example.com/files/report"


def test_wrong_kind_of_file_object_is_refused(bot):
    with pytest.raises(ValueError, match="send_document"):
        bot.send_photo(1, DocumentFile.from_dict(DOC_FILE))
    with pytest.raises(ValueError, match="send_photo"):
        bot.send_document(1, PhotoFile.from_dict(PHOTO_FILE))


def test_raw_server_path_suggests_file_id(bot):
    with pytest.raises(FileNotFoundError, match="file_id"):
        bot.send_photo(1, "photos/6b1db919ba1a32.31647447.jpg")
    with pytest.raises(FileNotFoundError, match="file_id"):
        bot.send_document(1, "documents/a1b2c3d4e5f60718.pdf")


def test_local_file_wins_over_file_id_lookalike(bot, server, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "ABCDEFGHIJKLMNOPQRST").write_bytes(b"\x89PNG\r\n\x1a\nxx")
    bot.send_photo(1, "ABCDEFGHIJKLMNOPQRST")
    assert "_multipart" in server.last("sendPhoto")["params"]


def test_get_file(bot, server):
    server.queue("getFile", {"ok": True, "result": {**PHOTO_FILE, "file_path": FILE_PATH}})
    info = bot.get_file(PhotoFile.from_dict(PHOTO_FILE))
    assert isinstance(info, File) and info.file_path == FILE_PATH
    assert server.last("getFile")["params"]["file_id"] == PHOTO_FILE["file_id"]


def _file_server(server, content=b"\xff\xd8\xffJPEGDATA", status=200, error=None):
    """getFile through the FakeServer, then the binary download endpoint."""
    server.queue("getFile", {"ok": True, "result": {**PHOTO_FILE, "file_path": FILE_PATH}})
    downloads = []

    def handler(request):
        if "/bot-api/file/" in request.url.path:
            downloads.append(request)
            if error is not None:
                return httpx.Response(error[0], json={"ok": False, "error_code": error[0], "description": error[1]})
            return httpx.Response(status, content=content, headers={"content-type": "image/jpeg"})
        return server.handler(request)

    return handler, downloads


def test_download_to_bytes_path_and_stream(server, tmp_path):
    import io

    from chaapar import Bot
    handler, downloads = _file_server(server)
    with Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(handler))) as b:
        assert b.download(PHOTO_FILE["file_id"]) == b"\xff\xd8\xffJPEGDATA"
        req = downloads[-1]
        assert req.url.path == f"/bot-api/file/{FILE_PATH}"
        assert req.headers["authorization"] == f"Bearer {TOKEN}" and TOKEN not in str(req.url)
        # a File with file_path skips getFile; a directory gets the file's own name
        known = File.from_dict({**PHOTO_FILE, "file_path": FILE_PATH})
        calls = len(server.requests)
        path = b.download(known, tmp_path)
        assert path == tmp_path / f"{PHOTO_FILE['file_id']}.jpg" and path.read_bytes().startswith(b"\xff\xd8")
        assert len(server.requests) == calls
        target = b.download(known, tmp_path / "x.jpg")
        assert target.read_bytes() == b"\xff\xd8\xffJPEGDATA"
        buf = io.BytesIO()
        assert b.download(known, buf) is buf and buf.getvalue() == b"\xff\xd8\xffJPEGDATA"


def test_download_from_message_shortcut(server):
    from chaapar import Bot
    handler, _ = _file_server(server)
    with Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(handler))) as b:
        msg = Update.from_dict(PHOTO_UPDATE, bot=b).message
        assert msg.download() == b"\xff\xd8\xffJPEGDATA"
        server.queue("getFile", {"ok": True, "result": {**PHOTO_FILE, "file_path": FILE_PATH}})
        assert msg.photo_file.download() == b"\xff\xd8\xffJPEGDATA"


def test_download_errors_and_no_partial_file(server, tmp_path):
    from chaapar import Bot
    handler, _ = _file_server(server, error=(403, "Bot has no access to this file"))
    with Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(handler))) as b:
        with pytest.raises(Forbidden):
            b.download(PHOTO_FILE["file_id"], tmp_path / "a.jpg")
        assert not (tmp_path / "a.jpg").exists()
    server.queue("getFile", {"ok": False, "error_code": 404, "description": "File not found (message deleted)"})
    with Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler))) as b:
        with pytest.raises(NotFound):
            b.download("AXAAAAAAAAAPJukAAAAAAA8fGSlY")
        with pytest.raises(TypeError):
            b.download(123)


def test_download_retries_rate_limit(server):
    from chaapar import Bot
    state = {"n": 0}

    def handler(request):
        if "/bot-api/file/" in request.url.path:
            state["n"] += 1
            if state["n"] == 1:
                return httpx.Response(429, json={"ok": False, "error_code": 429, "description": "Too Many Requests",
                                                 "parameters": {"retry_after": 0, "limit": "per_minute"}})
            return httpx.Response(200, content=b"ok")
        return server.handler(request)

    with Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(handler))) as b:
        assert b.download(File.from_dict({**PHOTO_FILE, "file_path": FILE_PATH})) == b"ok"
    with Bot(TOKEN, retry_on_rate_limit=False, client=httpx.Client(transport=httpx.MockTransport(handler))) as b:
        state["n"] = 0
        with pytest.raises(TooManyRequests):
            b.download(File.from_dict({**PHOTO_FILE, "file_path": FILE_PATH}))


async def test_async_get_file_and_download(server, tmp_path):
    from chaapar import AsyncBot
    handler, downloads = _file_server(server, content=b"\x89PNG-async")
    async with AsyncBot(TOKEN, client=httpx.AsyncClient(transport=httpx.MockTransport(handler))) as b:
        assert await b.download(PHOTO_FILE["file_id"]) == b"\x89PNG-async"
        path = await b.download(File.from_dict({**PHOTO_FILE, "file_path": FILE_PATH}), tmp_path / "p.png")
        assert path.read_bytes() == b"\x89PNG-async"
        msg = Update.from_dict(PHOTO_UPDATE, bot=b).message
        server.queue("getFile", {"ok": True, "result": {**PHOTO_FILE, "file_path": FILE_PATH}})
        assert await msg.download() == b"\x89PNG-async"
        await b.send_photo(1, msg.photo_file)
        assert server.last("sendPhoto")["params"]["photo"] == PHOTO_FILE["file_id"]


# ---- testing toolkit ----------------------------------------------------------
import inspect  # noqa: E402

from chaapar import Dispatcher, F  # noqa: E402
from chaapar.exceptions import BadRequest  # noqa: E402
from chaapar.testing import AsyncBotTester, AsyncMockBot, BotTester, MockBot, UpdateFactory  # noqa: E402


async def _maybe(value):
    return await value if inspect.isawaitable(value) else value


@pytest.fixture(params=["sync", "async"])
def mock(request):
    return MockBot() if request.param == "sync" else AsyncMockBot()


async def test_mock_send_returns_file_objects_and_resend_by_file_id(mock):
    sent = await _maybe(mock.send_photo(1, b"\x89PNG\r\n\x1a\nimg", caption="عکس"))
    assert sent.caption == "عکس" and sent.photo_file.file_id and sent.photo_file.mime_type == "image/png"
    again = await _maybe(mock.send_photo(2, sent.photo_file))
    assert mock.last_call().params["photo"] == sent.photo_file.file_id and not mock.last_call().files
    assert again.photo_file.file_unique_id == sent.photo_file.file_unique_id and again.caption is None
    # a new file_id for the new message, same file_unique_id (as seen on the real server)
    assert again.photo_file.file_id != sent.photo_file.file_id
    assert await _maybe(mock.download(again.photo_file)) == b"\x89PNG\r\n\x1a\nimg"
    doc = await _maybe(mock.send_document(1, b"%PDF", document_name="a.pdf"))
    assert doc.document_file.file_name == "a.pdf" and doc.document_file.file_size == 4
    with pytest.raises(BadRequest, match="sendPhoto"):
        await _maybe(mock.send_document(1, sent.photo_file.file_id))
    with pytest.raises(BadRequest, match="not refer to a photo"):
        await _maybe(mock.send_photo(1, doc.document_file.file_id))
    url = await _maybe(mock.send_photo(1, "https://example.com/p.jpg"))
    assert mock.last_call().params["photo"] == "https://example.com/p.jpg" and url.photo_file.file_id


async def test_mock_get_file_and_download(mock, tmp_path):
    sent = await _maybe(mock.send_document(1, b"a,b\n", document_name="r.csv"))
    info = await _maybe(mock.get_file(sent.document_file.file_id))
    assert info.file_path.startswith("documents/") and info.file_path.endswith(".csv")
    assert await _maybe(mock.download(sent.document_file)) == b"a,b\n"
    path = await _maybe(mock.download(info, tmp_path))
    assert path.name.endswith(".csv") and path.read_bytes() == b"a,b\n"
    # getFile is called only when the File has no file_path yet
    assert [c.method for c in mock.calls_of("getFile", "downloadFile")] == [
        "getFile", "getFile", "downloadFile", "downloadFile"]
    stored = mock.add_file(b"hello", kind="document", file_name="h.txt")
    assert await _maybe(mock.download(stored["file_id"])) == b"hello"
    assert await _maybe(mock.download("unknown-file-id-0000")) == b""  # unknown ids are accepted
    mock.queue_error("downloadFile", 403, "Bot has no access to this file")
    with pytest.raises(Exception, match="no access"):
        await _maybe(mock.download(stored["file_id"]))


def test_factory_file_updates():
    f = UpdateFactory()
    photo = f.photo("زیرنویس")["message"]
    assert photo["photo_file"]["file_id"].startswith("test-photo-") and photo["caption"] == "زیرنویس"
    assert f.photo()["message"]["text"] is None and f.photo()["message"]["caption"] is None
    assert f.text("")["message"]["text"] is None
    video = Update.from_dict(f.video()).message
    assert video.video.file_id == video.document_file.file_id and video.media_type == "video"
    voice = Update.from_dict(f.voice(duration=9)).message
    assert voice.voice.duration == 9 and voice.content_type == "document"
    assert Update.from_dict(f.audio()).message.audio.file_name == "song.mp3"
    album = Update.from_dict(f.album()).message
    assert album.content_type == "album" and len(album.media) == 2


def test_tester_download_user_photo():
    dp = Dispatcher()

    @dp.message(F.photo_file)
    def got_photo(message, bot):
        data = bot.download(message.photo_file)
        message.answer(f"{len(data)} bytes")
        bot.send_photo(message.chat.id, message.photo_file, caption="برگشت")

    tester = BotTester(dp)
    result = tester.send_photo(content=b"\xff\xd8\xff" + b"x" * 7)
    assert result.texts == ["10 bytes", "برگشت"]
    assert result.calls_of("sendPhoto")[0].params["photo"] == result.update.message.photo_file.file_id


async def test_async_tester_download_document():
    dp = Dispatcher()

    @dp.message(F.document_file)
    async def got_doc(message):
        data = await message.download()
        await message.answer(data.decode())

    tester = AsyncBotTester(dp)
    assert (await tester.send_document("notes.txt", content=b"salam")).text == "salam"
