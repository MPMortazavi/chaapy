import datetime as dt
import json

import httpx
import pytest

from chaapar import AsyncBot, Bot
from chaapar.exceptions import (
    BadRequest,
    ChaaparNetworkError,
    EncryptedChatError,
    Forbidden,
    NotFound,
    TooManyRequests,
    Unauthorized,
)
from chaapar.types import (
    BanResult,
    BotCommand,
    BotInfo,
    BufferedInputFile,
    Chat,
    ChatActionResult,
    ClearedUpdates,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    PromoteResult,
    RestrictResult,
    Update,
    WebhookInfo,
)
from tests.conftest import TOKEN, make_message


def test_token_validation():
    with pytest.raises(ValueError):
        Bot("bad-token")
    assert Bot("bad", validate_token=False).token == "bad"
    assert Bot(TOKEN).id == 123456


def test_url_and_bearer(server):
    b = Bot(TOKEN, use_bearer=True, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    b.get_me() if False else None
    server.queue("getMe", {"ok": True, "result": {"id": 1, "username": "x_bot", "name": "X"}})
    me = b.get_me()
    req = server.last("getMe")
    assert req["path"] == "/bot-api/getMe"
    assert req["headers"]["authorization"] == f"Bearer {TOKEN}"
    assert isinstance(me, BotInfo) and me.username == "x_bot"


def test_get_me(bot, server):
    server.queue("getMe", {"ok": True, "result": {"id": 3657999999999999, "username": "myshop_bot", "name": "ربات"}})
    me = bot.get_me()
    assert me.id == 3657999999999999
    assert server.last()["path"] == f"/bot{TOKEN}/getMe"


def test_send_message_params(bot, server):
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("پیگیری", callback_data="track_12")]])
    msg = bot.send_message(123, "سلام", reply_to=7, reply_markup=kb)
    params = server.last("sendMessage")["params"]
    assert params["chat_id"] == "123"
    assert params["text"] == "سلام"
    assert params["reply_to"] == "7"
    assert json.loads(params["reply_markup"]) == {"inline_keyboard": [[{"text": "پیگیری", "callback_data": "track_12"}]]}
    assert isinstance(msg, Message) and msg.message_id == 1000 and msg.chat.id == 123
    assert msg.bot is bot


def test_send_message_user_id_and_dict_markup(bot, server):
    bot.send_message(user_id=5, text="hi", reply_markup={"remove_keyboard": True})
    params = server.last()["params"]
    assert params["user_id"] == "5" and "chat_id" not in params
    assert json.loads(params["reply_markup"]) == {"remove_keyboard": True}


def test_send_requires_target(bot):
    with pytest.raises(ValueError):
        bot.send_message(text="x")


def test_send_photo_multipart(bot, server, tmp_path):
    server.queue("sendPhoto", {"ok": True, "result": {"message_id": 5, "chat_id": 1, "photo": "photos/a.jpg"}})
    f = tmp_path / "p.png"
    f.write_bytes(b"\x89PNG data")
    msg = bot.send_photo(1, str(f), caption="عکس")
    body = server.last("sendPhoto")["params"]["_multipart"]
    assert b'name="photo"; filename="p.png"' in body
    assert b"\x89PNG data" in body
    assert "عکس".encode() in body
    assert msg.photo == "photos/a.jpg"


def test_send_document_bytes_and_buffered(bot, server):
    server.queue("sendDocument", {"ok": True, "result": {"message_id": 6, "chat_id": 1,
                                                          "document": "documents/x.pdf", "document_name": "inv.pdf"}})
    msg = bot.send_document(1, BufferedInputFile(b"%PDF", "inv.pdf"), document_name="inv.pdf")
    body = server.last("sendDocument")["params"]["_multipart"]
    assert b'filename="inv.pdf"' in body and b'name="document_name"' in body
    assert msg.document_name == "inv.pdf"


def test_send_photo_url_is_sent_as_value(bot, server):
    bot.send_photo(1, "https://example.com/a.jpg")
    assert server.last("sendPhoto")["params"]["photo"] == "https://example.com/a.jpg"


def test_forward_edit_delete(bot, server):
    bot.forward_message(456, 123, 3658000000000000)
    assert server.last()["params"] == {"chat_id": "456", "from_chat_id": "123", "message_id": "3658000000000000"}
    server.queue("editMessage", {"ok": True, "result": {"message_id": 9, "chat_id": 1, "edited_at": "2026-08-24 12:00:00"}})
    edited = bot.edit_message(1, 9, "new")
    assert edited.edited_at == "2026-08-24 12:00:00"
    server.queue("deleteMessage", {"ok": True, "result": {"message_id": 9, "chat_id": 1, "deleted": True}})
    assert bot.delete_message(1, 9) is True


def test_chat_action(bot, server):
    server.queue("sendChatAction", {"ok": True, "result": {"ok": True, "chat_id": 1, "action": "typing",
                                                            "expires_at": "2026-12-10 14:46:24"}})
    res = bot.send_chat_action(1, "typing", ttl=5)
    assert isinstance(res, ChatActionResult) and res.action == "typing"
    assert server.last()["params"]["ttl"] == "5"


def test_get_updates(bot, server):
    server.queue("getUpdates", {"ok": True, "result": [make_message(1, "/start")]})
    updates = bot.get_updates(offset=0, timeout=10, limit=50)
    assert isinstance(updates[0], Update) and updates[0].message.text == "/start"
    assert updates[0].message.bot is bot
    assert server.last()["params"] == {"offset": "0", "limit": "50", "timeout": "10"}
    server.queue("getUpdates", {"ok": True, "result": {"cleared": True, "resume_from": 99}})
    cleared = bot.get_updates(offset=-1)
    assert isinstance(cleared, ClearedUpdates) and cleared.resume_from == 99


def test_webhook_methods(bot, server):
    server.queue("setWebhook", {"ok": True, "result": {"url": "https://e.com/h", "has_custom_certificate": False,
                                                        "pending_update_count": 0}})
    info = bot.set_webhook("https://e.com/h", secret_token="s")
    assert isinstance(info, WebhookInfo) and info.url == "https://e.com/h"
    assert server.last()["params"]["secret_token"] == "s"
    assert bot.delete_webhook() is True
    server.queue("getWebhookInfo", {"ok": True, "result": {"url": "", "has_custom_certificate": False,
                                                            "pending_update_count": 0}})
    assert bot.get_webhook_info().url == ""


def test_answer_callback(bot, server):
    server.queue("answerCallbackQuery", {"ok": True, "result": {"answered": True}})
    assert bot.answer_callback_query(3658000000000002, "ok", show_alert=True) is True
    assert server.last()["params"] == {"callback_query_id": "3658000000000002", "text": "ok", "show_alert": "true"}


def test_chat_and_members(bot, server):
    server.queue("getChat", {"ok": True, "result": {"id": 123, "type": "group", "title": "گروه", "member_count": 42,
                                                     "profile": "groups/default.png", "is_channel": False,
                                                     "is_verified": False, "is_public": True}})
    chat = bot.get_chat(123)
    assert isinstance(chat, Chat) and chat.member_count == 42 and chat.is_public
    server.queue("banChatMember", {"ok": True, "result": {"chat_id": 123, "user_id": 5, "banned": True}})
    assert bot.ban_chat_member(123, 5).banned is True
    server.queue("unbanChatMember", {"ok": True, "result": {"chat_id": 123, "user_id": 5, "banned": False}})
    assert isinstance(bot.unban_chat_member(123, 5), BanResult)
    server.queue("promoteChatMember", {"ok": True, "result": {"chat_id": 123, "user_id": 5, "moderator": True,
                                                               "can_pin_messages": True}})
    res = bot.promote_chat_member(123, 5, can_pin_messages=True, can_restrict_members=False)
    assert isinstance(res, PromoteResult) and res.can_pin_messages
    params = server.last("promoteChatMember")["params"]
    assert params["can_pin_messages"] == "true" and params["can_restrict_members"] == "false"
    assert "can_change_info" not in params
    bot.demote_chat_member(123, 5)
    assert server.last()["params"]["moderator"] == "false"


def test_restrict_until(bot, server):
    server.queue("restrictChatMember", {"ok": True, "result": {"chat_id": 1, "user_id": 5, "muted": True,
                                                                "until": 1771100000}})
    res = bot.restrict_chat_member(1, 5, until=1771100000)
    assert isinstance(res, RestrictResult) and res.until == 1771100000
    bot.restrict_chat_member(1, 5, until=dt.timedelta(hours=1))
    until = int(server.last()["params"]["until"])
    assert abs(until - (dt.datetime.now(dt.timezone.utc).timestamp() + 3600)) < 5
    bot.restrict_chat_member(1, 5, mute=False)
    assert server.last()["params"]["mute"] == "false"


def test_commands(bot, server):
    assert bot.set_my_commands([BotCommand("start", "شروع ربات"), ("help", "راهنما"),
                                {"command": "about", "description": "درباره"}]) is True
    cmds = json.loads(server.last()["params"]["commands"])
    assert cmds[1] == {"command": "help", "description": "راهنما"} and len(cmds) == 3
    server.queue("getMyCommands", {"ok": True, "result": [{"command": "start", "description": "شروع ربات"}]})
    got = bot.get_my_commands()
    assert got[0] == BotCommand("start", "شروع ربات")
    assert bot.delete_my_commands() is True


def test_raw_call(bot, server):
    server.queue("futureMethod", {"ok": True, "result": {"x": 1}})
    assert bot.call("futureMethod", a=1, flag=True) == {"x": 1}
    assert server.last()["params"] == {"a": "1", "flag": "true"}


@pytest.mark.parametrize("code,exc", [(400, BadRequest), (401, Unauthorized), (403, Forbidden),
                                      (404, NotFound), (409, EncryptedChatError)])
def test_errors(bot, server, code, exc):
    server.queue("sendMessage", {"ok": False, "error_code": code, "description": "boom"})
    with pytest.raises(exc) as info:
        bot.send_message(1, "x")
    assert info.value.error_code == code and info.value.description == "boom"


def test_forbidden_banned_flag(bot, server):
    server.queue("getMe", {"ok": False, "error_code": 403, "description": "Bot is banned",
                           "parameters": {"banned": True, "reason": "spam"}})
    with pytest.raises(Forbidden) as info:
        bot.get_me()
    assert info.value.bot_banned


def test_rate_limit_retry(bot, server, monkeypatch):
    slept = []
    monkeypatch.setattr("chaapar.client.sync_bot.time.sleep", lambda s: slept.append(s))
    server.queue("sendMessage", {"ok": False, "error_code": 429, "description": "Too Many Requests",
                                 "parameters": {"retry_after": 2, "limit": "per_minute"}})
    msg = bot.send_message(1, "x")
    assert slept == [2] and msg.message_id == 1000


def test_rate_limit_daily_raises(bot, server):
    server.queue("sendMessage", {"ok": False, "error_code": 429, "description": "daily",
                                 "parameters": {"retry_after": 30000, "limit": "daily"}})
    with pytest.raises(TooManyRequests) as info:
        bot.send_message(1, "x")
    assert info.value.limit == "daily"


def test_rate_limit_disabled(server):
    b = Bot(TOKEN, retry_on_rate_limit=False, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    server.queue("getMe", {"ok": False, "error_code": 429, "description": "x", "parameters": {"retry_after": 1}})
    with pytest.raises(TooManyRequests):
        b.get_me()


def test_network_error_not_retried_after_send(server):
    calls = []

    def boom(request):
        calls.append(1)
        raise httpx.ReadTimeout("slow", request=request)

    b = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(boom)))
    with pytest.raises(ChaaparNetworkError):
        b.send_message(1, "x")
    assert len(calls) == 1  # never duplicate a possibly delivered message


def test_connect_error_retried(monkeypatch):
    monkeypatch.setattr("chaapar.client.sync_bot.time.sleep", lambda s: None)
    calls = []

    def flaky(request):
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ConnectError("down", request=request)
        return httpx.Response(200, json={"ok": True, "result": True})

    b = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(flaky)))
    assert b.delete_webhook() is True and len(calls) == 3


def test_non_json_response():
    b = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(502, text="<html>"))))
    with pytest.raises(Exception) as info:
        b.get_me()
    assert "502" in str(info.value)


async def test_async_bot(abot, server):
    msg = await abot.send_message(1, "سلام")
    assert msg.message_id == 1000
    edited = await msg.edit_text("ویرایش")
    assert server.last("editMessage")["params"]["text"] == "ویرایش"
    assert isinstance(edited, Message)
    server.queue("getUpdates", {"ok": True, "result": [make_message(3, "x")]})
    ups = await abot.get_updates(timeout=1)
    assert ups[0].update_id == 3


async def test_async_rate_limit(abot, server, monkeypatch):
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr("chaapar.client.async_bot.asyncio.sleep", fake_sleep)
    server.queue("getMe", {"ok": False, "error_code": 429, "description": "x", "parameters": {"retry_after": 3}},
                 {"ok": True, "result": {"id": 1}})
    me = await abot.get_me()
    assert me.id == 1 and slept == [3]


async def test_async_context_manager(server):
    async with AsyncBot(TOKEN, client=httpx.AsyncClient(transport=httpx.MockTransport(server.handler))) as b:
        assert await b.delete_webhook() is True


def test_sync_context_manager(server):
    with Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler))) as b:
        assert b.delete_webhook() is True
