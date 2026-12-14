"""Tests for the offline testing toolkit (chaapar.testing)."""
import asyncio
import datetime as dt
import importlib.util
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from chaapar import BaseMiddleware, Dispatcher, F, InlineKeyboardBuilder, Router, ThrottlingMiddleware
from chaapar.exceptions import BadRequest, ChaaparNetworkError, Forbidden, NotFound, TooManyRequests
from chaapar.filters import Command, CommandStart, ExceptionTypeFilter, IsEdited, IsGroup, StateFilter
from chaapar.fsm import JSONFileStorage, State, StatesGroup, any_state
from chaapar.types import (
    BanResult,
    BotCommand,
    BotInfo,
    Chat,
    ChatActionResult,
    ClearedUpdates,
    InlineKeyboardMarkup,
    Message,
    PromoteResult,
    RestrictResult,
    Update,
    WebhookInfo,
)
from chaapar.testing import (
    AsyncBotTester,
    AsyncMockBot,
    BotTester,
    CallRecord,
    FeedResult,
    MockBot,
    UpdateFactory,
)
from chaapar.dispatcher.event import UNHANDLED

ROOT = Path(__file__).resolve().parent.parent


async def _maybe(value):
    if asyncio.iscoroutine(value):
        return await value
    return value


@pytest.fixture(params=["sync", "async"])
def any_bot(request):
    return MockBot() if request.param == "sync" else AsyncMockBot()


# ---------------------------------------------------------------- import rules
def test_importing_toolkit_does_not_import_pytest():
    code = "import sys, chaapar.testing; assert 'pytest' not in sys.modules; print('ok')"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"


def test_mock_bots_are_real_bots():
    from chaapar import AsyncBot, Bot
    assert isinstance(MockBot(), Bot) and not MockBot().is_async
    assert isinstance(AsyncMockBot(), AsyncBot) and AsyncMockBot().is_async
    assert MockBot().id == 123456
    assert MockBot(bot_id=42).id == 42
    assert MockBot("777:" + "a" * 32).id == 777
    with pytest.raises(ValueError):
        MockBot("not-a-token")


# ---------------------------------------------------------------- MockBot: results
async def test_get_me_configurable(any_bot):
    me = await _maybe(any_bot.get_me())
    assert isinstance(me, BotInfo) and me.id == 123456 and me.username == "test_bot" and me.name == "Test Bot"
    bot = MockBot(bot_id=9, username="shop_bot", name="فروشگاه")
    assert bot.get_me().to_dict() == {"id": 9, "username": "shop_bot", "name": "فروشگاه",
                                      "supports_inline_queries": False}
    assert MockBot(supports_inline_queries=True).get_me().supports_inline_queries is True


async def test_send_message_records_and_increments(any_bot):
    first = await _maybe(any_bot.send_message(77, "سلام", reply_to=3))
    second = await _maybe(any_bot.send_message(user_id=8, text="دوم"))
    assert isinstance(first, Message) and first.bot is any_bot
    assert first.chat.id == 77
    assert first.text is None and first.date is None  # minimal results by default, like the server
    assert second.message_id == first.message_id + 1 and second.chat.id == 8
    call = any_bot.calls[0]
    assert isinstance(call, CallRecord) and call.ok
    assert call.method == "sendMessage" and call.params == {"chat_id": 77, "text": "سلام", "reply_to": 3}
    assert call.result["chat_id"] == 77 and call.text == "سلام" and call.chat_id == 77
    assert any_bot.calls[1].params == {"user_id": 8, "text": "دوم"}
    assert [c.text for c in any_bot.calls_of("sendmessage")] == ["سلام", "دوم"]  # case-insensitive
    assert any_bot.last_call().text == "دوم" and any_bot.last_call("getMe") is None
    assert any_bot.last_message.text == "دوم" and any_bot.last_message.reply_to is None
    assert [m.text for m in any_bot.sent_messages] == ["سلام", "دوم"]
    any_bot.reset_calls()
    assert any_bot.calls == [] and any_bot.last_message is None


async def test_reply_markup_is_recorded_as_plain_dict(any_bot):
    kb = InlineKeyboardBuilder()
    kb.button(text="خرید", callback_data="buy")
    kb.button(text="سایت", url="https://example.com")
    await _maybe(any_bot.send_message(1, "x", reply_markup=kb.as_markup()))
    call = any_bot.last_call()
    assert call.reply_markup == {"inline_keyboard": [[{"text": "خرید", "callback_data": "buy"},
                                                      {"text": "سایت", "url": "https://example.com"}]]}
    assert [b["text"] for b in call.inline_buttons()] == ["خرید", "سایت"]
    assert call.message.reply_markup == call.reply_markup
    await _maybe(any_bot.send_message(1, "y", reply_markup='{"remove_keyboard": true}'))
    assert any_bot.last_call().reply_markup == {"remove_keyboard": True}


async def test_minimal_results_follow_the_docs_exactly():
    assert MockBot().minimal_results is True and AsyncMockBot().minimal_results is True  # the default
    bot = MockBot(minimal_results=True)
    msg = bot.send_message(5, "hi")
    assert bot.last_call().result == {"message_id": 1, "chat_id": 5}
    assert msg.text is None and msg.date is None
    # the CallRecord view still knows what was sent
    assert bot.last_message.text == "hi"
    bot.edit_message(5, 1, "new")
    assert set(bot.last_call().result) == {"message_id", "chat_id", "edited_at"}


@pytest.mark.parametrize("cls", [MockBot, AsyncMockBot])
async def test_convenience_results_are_opt_in(cls):
    bot = cls(minimal_results=False)
    msg = await _maybe(bot.send_message(5, "hi"))
    assert msg.text == "hi" and isinstance(msg.date, int)
    edited = await _maybe(bot.edit_message(5, msg.message_id, "new"))
    assert edited.text == "new" and edited.edited_at
    photo = await _maybe(bot.send_photo(5, b"\x89PNG\r\n\x1a\nxx", caption="عکس"))
    assert photo.caption == "عکس"


async def test_every_method_has_a_documented_default(any_bot):
    b = any_bot
    photo = await _maybe(b.send_photo(1, b"\x89PNG\r\n\x1a\nxx", caption="عکس"))
    assert photo.photo.startswith("photos/") and photo.text is None  # the server returns no text
    assert photo.caption == "عکس" and photo.photo_file.file_id  # but caption and photo_file (API 2026-12-13)
    assert b.last_message.caption == "عکس"
    assert b.last_call().files["photo"][0] == "photo.png" and b.last_call().files["photo"][1].startswith(b"\x89PNG")
    doc = await _maybe(b.send_document(1, b"%PDF", document_name="invoice.pdf"))
    assert doc.document.endswith(".pdf") and doc.document_name == "invoice.pdf"
    fwd = await _maybe(b.forward_message(2, 1, photo.message_id))
    assert fwd.chat.id == 2 and fwd.message_id > doc.message_id
    assert b.last_message.forward_from.message_id == photo.message_id
    action = await _maybe(b.send_chat_action(1, "typing", ttl=10))
    assert isinstance(action, ChatActionResult) and action.ok and action.action == "typing"
    dt.datetime.strptime(action.expires_at, "%Y-%m-%d %H:%M:%S")
    edited = await _maybe(b.edit_message(1, photo.message_id, "ویرایش"))
    assert edited.message_id == photo.message_id and edited.edited_at
    assert b.last_message.edited_at and b.last_message.text == "ویرایش"
    assert await _maybe(b.delete_message(1, photo.message_id)) is True
    assert await _maybe(b.get_updates()) == []
    cleared = await _maybe(b.get_updates(offset=-1))
    assert isinstance(cleared, ClearedUpdates) and cleared.cleared
    info = await _maybe(b.set_webhook("https://example.com/hook", secret_token="s"))
    assert isinstance(info, WebhookInfo) and info.url == "https://example.com/hook"
    assert (await _maybe(b.get_webhook_info())).url == "https://example.com/hook"
    assert await _maybe(b.delete_webhook()) is True
    assert (await _maybe(b.get_webhook_info())).url == ""
    assert await _maybe(b.answer_callback_query("12", "ok", show_alert=True)) is True
    chat = await _maybe(b.get_chat(55))
    assert isinstance(chat, Chat) and chat.id == 55
    ban = await _maybe(b.ban_chat_member(10, 5))
    assert isinstance(ban, BanResult) and ban.banned
    assert (await _maybe(b.unban_chat_member(10, 5))).banned is False
    promo = await _maybe(b.promote_chat_member(10, 5, can_pin_messages=True))
    assert isinstance(promo, PromoteResult) and promo.moderator and promo.can_pin_messages
    assert promo.can_delete_messages is False
    default_promo = await _maybe(b.promote_chat_member(10, 5))
    assert default_promo.moderator and default_promo.can_delete_messages and not default_promo.can_invite_users
    demoted = await _maybe(b.demote_chat_member(10, 5))
    assert demoted.moderator is False and demoted.can_pin_messages is False
    future = int(dt.datetime.now(dt.timezone.utc).timestamp()) + 3600
    muted = await _maybe(b.restrict_chat_member(10, 5, until=future))
    assert isinstance(muted, RestrictResult) and muted.muted and muted.until == future
    assert (await _maybe(b.restrict_chat_member(10, 5, until=1))).until is None  # past -> unlimited
    unmuted = await _maybe(b.restrict_chat_member(10, 5, mute=False))
    assert unmuted.muted is False and unmuted.until is None
    assert await _maybe(b.set_my_commands([("/Start", "شروع ربات"), BotCommand("help", "راهنما")])) is True
    commands = await _maybe(b.get_my_commands())
    assert [(c.command, c.description) for c in commands] == [("start", "شروع ربات"), ("help", "راهنما")]
    assert await _maybe(b.delete_my_commands()) is True
    assert await _maybe(b.get_my_commands()) == []
    with pytest.raises(NotFound):
        await _maybe(b.call("noSuchMethod"))
    assert b.last_call().error is not None and not b.last_call().ok


# ---------------------------------------------------------------- MockBot: queues & errors
async def test_queue_response_error_and_set_response(any_bot):
    b = any_bot
    b.queue_response("sendMessage", {"message_id": 999, "chat_id": 1})
    err = b.queue_error("sendMessage", 403, "Bot cannot send message: user has not started the bot")
    assert isinstance(err, Forbidden)
    assert (await _maybe(b.send_message(1, "a"))).message_id == 999
    with pytest.raises(Forbidden) as exc:
        await _maybe(b.send_message(1, "b"))
    assert exc.value is err
    assert b.last_call().error is err and b.last_call().result is None and b.last_call().message is None
    assert (await _maybe(b.send_message(1, "c"))).message_id != 999  # queue drained -> default
    assert b.sent_messages[-1].text == "c" and len(b.sent_messages) == 2  # the failed one is not a message

    b.queue_response("GETCHAT", lambda params: {"id": params["chat_id"], "type": "group", "title": "G"})
    assert (await _maybe(b.get_chat(4))).type == "group"
    b.set_response("getChat", {"id": 1, "type": "channel"})
    b.queue_response("getChat", {"id": 2, "type": "group"})
    assert (await _maybe(b.get_chat(1))).type == "group"  # queued wins
    assert (await _maybe(b.get_chat(1))).type == "channel"
    assert (await _maybe(b.get_chat(1))).type == "channel"
    b.set_response("getChat", None)
    assert (await _maybe(b.get_chat(1))).type == "private"

    b.queue_response("getMe", ChaaparNetworkError("boom"), BadRequest)
    with pytest.raises(ChaaparNetworkError):
        await _maybe(b.get_me())
    with pytest.raises(BadRequest):
        await _maybe(b.get_me())


async def test_queued_429_raises_by_default(any_bot):
    any_bot.queue_error("sendMessage", 429, "Too Many Requests", {"retry_after": 14, "limit": "per_minute"})
    with pytest.raises(TooManyRequests) as exc:
        await _maybe(any_bot.send_message(1, "x"))
    assert exc.value.retry_after == 14 and exc.value.limit == "per_minute"
    assert len(any_bot.calls) == 1


@pytest.mark.parametrize("cls", [MockBot, AsyncMockBot])
async def test_rate_limit_retries_are_emulated_without_sleeping(cls):
    bot = cls(retry_on_rate_limit=True, max_retries=2, max_retry_after=60)
    for _ in range(2):
        bot.queue_error("sendMessage", 429, "slow down", {"retry_after": 30})
    started = asyncio.get_running_loop().time()
    msg = await _maybe(bot.send_message(1, "x"))
    assert asyncio.get_running_loop().time() - started < 1
    assert msg.message_id == 1
    assert [c.ok for c in bot.calls] == [False, False, True]

    for _ in range(3):
        bot.queue_error("sendMessage", 429, "slow down", {"retry_after": 1})
    with pytest.raises(TooManyRequests):  # more than max_retries
        await _maybe(bot.send_message(1, "y"))
    bot.queue_error("sendMessage", 429, "daily", {"retry_after": 3600})
    with pytest.raises(TooManyRequests):  # longer than max_retry_after
        await _maybe(bot.send_message(1, "z"))


async def test_server_like_validation(any_bot):
    b = any_bot
    for bad in ("", "   ", "x" * 4001):
        with pytest.raises(BadRequest):
            await _maybe(b.send_message(1, bad))
    await _maybe(b.send_message(1, "x" * 4000))
    with pytest.raises(BadRequest):
        await _maybe(b.edit_message(1, 1, ""))
    with pytest.raises(BadRequest):
        await _maybe(b.send_photo(1, b"\xff\xd8\xffxx", caption="x" * 4001))
    await _maybe(b.send_photo(1, b"\xff\xd8\xffxx"))  # no caption is fine
    with pytest.raises(BadRequest):
        await _maybe(b.answer_callback_query("1", "x" * 201))
    with pytest.raises(BadRequest):
        await _maybe(b.send_chat_action(1, "dancing"))
    with pytest.raises(BadRequest):
        await _maybe(b.send_chat_action(1, "typing", ttl=301))
    for commands in ([], [("Bad-Name", "توضیح")], [("ok", "ab")], [("a", "abc"), ("a", "abcd")],
                     [(f"c{i}", "desc") for i in range(21)]):
        with pytest.raises(BadRequest):
            await _maybe(b.set_my_commands(commands))
    # validate=False turns it off
    loose = type(b)(validate=False)
    await _maybe(loose.send_message(1, ""))
    await _maybe(loose.set_my_commands([("Bad-Name", "x")]))


async def test_files_are_read_like_the_real_client(any_bot, tmp_path):
    with pytest.raises(FileNotFoundError):
        await _maybe(any_bot.send_photo(1, "missing.jpg"))
    with pytest.raises(ValueError):
        await _maybe(any_bot.send_document(1, b"raw"))  # needs document_name
    path = tmp_path / "report.csv"
    path.write_bytes(b"a,b\n")
    msg = await _maybe(any_bot.send_document(1, str(path)))
    assert any_bot.last_call().files["document"][:2] == ("report.csv", b"a,b\n")
    assert msg.document_name == "report.csv" and msg.document.endswith(".csv")


# ---------------------------------------------------------------- UpdateFactory
def test_factory_shapes_parse_like_server_payloads():
    f = UpdateFactory(user_id=7, username="parsa", name="پارسا")
    raw = f.text("سلام")
    msg = raw["message"]
    assert raw["update_id"] == 1 and msg["message_id"] == 1
    assert msg["from"] == {"id": 7, "username": "parsa", "name": "پارسا"}
    assert msg["chat"] == {"id": 7, "type": "private", "title": "@parsa"}
    assert msg["reply_to"] == 0 and msg["text_encrypted"] is False
    upd = Update.from_dict(raw)
    assert upd.message.text == "سلام" and upd.message.reply_to is None and upd.chat.is_private

    group = Update.from_dict(f.text("hi", chat_type="group"))
    assert group.chat.id == 1000 and group.chat.type == "group" and group.chat.title == "Test group"
    other = Update.from_dict(f.text("hi", user_id=9))
    assert other.from_user.id == 9 and other.chat.id == 9  # private chat follows the user
    assert Update.from_dict(f.text("hi", chat_id=3, chat_type="channel")).chat.id == 3

    cmd = Update.from_dict(f.command("start", "ref_12", bot_username="test_bot")).message
    assert cmd.text == "/start@test_bot ref_12" and cmd.get_command(pure=True) == "start"
    assert cmd.get_args() == "ref_12"
    assert Update.from_dict(f.command("/help")).message.text == "/help"

    photo = Update.from_dict(f.photo()).message
    assert photo.content_type == "photo" and photo.caption is None
    assert Update.from_dict(f.photo("زیرنویس")).message.caption == "زیرنویس"
    doc = Update.from_dict(f.document("a.zip", "فایل")).message
    assert doc.content_type == "document" and doc.document_name == "a.zip" and doc.document.endswith(".zip")
    loc = Update.from_dict(f.location(1.5, 2.5)).message
    assert loc.content_type == "location" and loc.location.latitude == 1.5
    edited = Update.from_dict(f.edited("new", message_id=1)).message
    assert edited.message_id == 1 and edited.edited_at
    enc = Update.from_dict(f.message("secret", text_encrypted=True)).message
    assert enc.content_type == "encrypted" and enc.text is None
    reply = Update.from_dict(f.text("r", reply_to=1)).message
    assert reply.is_reply and reply.reply_to == 1

    cb = f.callback("buy_1", message_id=50)
    q = Update.from_dict(cb).callback_query
    assert q.data == "buy_1" and q.id == str(cb["update_id"]) and q.message.message_id == 50
    assert q.message.chat.id == 7 and q.from_user.id == 7
    assert Update.from_dict(f.callback("x", query_id=99)).callback_query.id == "99"
    ids = [u for u in (f.text("a")["update_id"], f.callback("b")["update_id"])]
    assert ids[1] == ids[0] + 1  # one sequence for messages and clicks, like the server


def test_factory_default_chat_id_and_shared_message_ids():
    f = UpdateFactory(chat_id=500, chat_type="group")
    assert f.text("x")["message"]["chat"]["id"] == 500
    assert f.text("x", chat_type="private")["message"]["chat"]["id"] == 5
    bot = MockBot()
    shared = UpdateFactory(message_ids=bot.next_message_id)
    assert shared.text("a")["message"]["message_id"] == 1
    assert bot.send_message(1, "b").message_id == 2


# ---------------------------------------------------------------- testers: basics
def _build_sync_dp():
    dp = Dispatcher()

    @dp.message(CommandStart())
    def start(message):
        message.answer(f"سلام {message.from_user.name}!")

    @dp.message(Command("help"))
    def help_(message):
        return "helped"

    @dp.message(F.photo)
    def photo(message):
        message.reply("عکس رسید")

    return dp


def test_sync_tester_send_text_and_asserts():
    tester = BotTester(_build_sync_dp(), name="پارسا")
    result = tester.send_text("/start")
    assert isinstance(result, FeedResult) and result.handled
    assert result.text == "سلام پارسا!" and result.texts == ["سلام پارسا!"]
    assert tester.last_message.text == "سلام پارسا!" and tester.last_message.chat.id == 5
    assert len(tester.calls_of("sendMessage")) == 1
    assert tester.send_command("help").result == "helped"
    photo = tester.send_photo()
    assert photo.message.reply_to == photo.update.message.message_id
    unhandled = tester.send_text("nothing matches")
    assert not unhandled.handled and unhandled.result is UNHANDLED and unhandled.calls == []
    assert unhandled.text is None and unhandled.message is None and unhandled.callback_answer is None
    tester.reset()
    assert tester.calls == []


async def test_async_tester_send_text_and_asserts():
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def start(message):
        await message.answer_chat_action("typing")
        await message.answer("سلام!")

    tester = AsyncBotTester(dp)
    result = await tester.send_text("/start")
    assert [c.method for c in result.calls] == ["sendChatAction", "sendMessage"]
    assert result.text == "سلام!" and tester.last_message.text == "سلام!"


async def test_sync_tester_works_inside_a_running_event_loop():
    tester = BotTester(_build_sync_dp())
    assert tester.send_text("/start").text == "سلام User!"


def test_tester_requires_matching_mock_bot():
    with pytest.raises(TypeError):
        BotTester(Dispatcher(), AsyncMockBot())
    with pytest.raises(TypeError):
        AsyncBotTester(Dispatcher(), MockBot())
    from chaapar import Bot
    with pytest.raises(TypeError):
        BotTester(Dispatcher(), Bot("1:" + "a" * 32))
    custom = MockBot(username="shop_bot")
    assert BotTester(Dispatcher(), custom).bot is custom


def test_command_with_mention_uses_mock_username_without_recording_get_me():
    dp = Dispatcher()

    @dp.message(Command("start"))
    def start(message):
        message.answer("ok")

    tester = BotTester(dp, MockBot(username="shop_bot"))
    assert tester.send_text("/start@shop_bot").handled
    assert not tester.send_text("/start@other_bot").handled
    assert tester.calls_of("getMe") == []


def test_group_vs_private_and_custom_ids():
    dp = Dispatcher()

    @dp.message(IsGroup())
    def in_group(message):
        message.answer(f"group {message.chat.id} from {message.from_user.id}")

    @dp.message()
    def private(message):
        message.answer(f"private {message.chat.id}")

    tester = BotTester(dp, user_id=42)
    assert tester.send_text("hi").text == "private 42"
    assert tester.send_text("hi", chat_type="group").text == "group 1000 from 42"
    assert tester.send_text("hi", chat_type="group", chat_id=77, user_id=3).text == "group 77 from 3"
    group_tester = BotTester(dp, chat_type="group", chat_id=88)
    assert group_tester.send_text("x").text == "group 88 from 5"


async def test_edited_document_location_updates():
    dp = Dispatcher()

    @dp.message(IsEdited())
    async def edited(message):
        await message.answer("edited " + message.text)

    @dp.message(F.document)
    async def document(message):
        await message.answer(message.document_name)

    @dp.message(F.location)
    async def location(message):
        await message.answer(f"{message.location.lat},{message.location.lng}")

    tester = AsyncBotTester(dp)
    assert (await tester.send_edited("new", message_id=3)).text == "edited new"
    assert (await tester.send_document("a.pdf")).text == "a.pdf"
    assert (await tester.send_location(1.0, 2.0)).text == "1.0,2.0"


def test_workflow_data_and_startup_hooks():
    dp = Dispatcher(prefix="»")
    seen = {}

    @dp.startup()
    def on_startup(bot, db):
        bot.set_my_commands([("start", "شروع ربات")])
        seen["db"] = db

    @dp.shutdown()
    def on_shutdown(bot):
        seen["down"] = True

    @dp.message()
    def handler(message, db, prefix):
        message.answer(prefix + db["greeting"])

    tester = BotTester(dp, db={"greeting": "سلام"})
    tester.startup()
    assert seen["db"] == {"greeting": "سلام"}
    assert [c.command for c in tester.bot.get_my_commands()] == ["start"]
    assert tester.send_text("x").text == "»سلام"
    assert tester.feed(tester.updates.text("y"), db={"greeting": "درود"}).text == "»درود"
    tester.shutdown()
    assert seen["down"]


async def test_async_startup_hooks():
    dp = Dispatcher()

    @dp.startup()
    async def on_startup(bot):
        await bot.set_my_commands([("start", "شروع ربات")])

    tester = AsyncBotTester(dp)
    await tester.startup()
    await tester.shutdown()
    assert tester.last_call().method == "setMyCommands"


# ---------------------------------------------------------------- middlewares, filters, errors
@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_middlewares_routers_and_filters(mode):
    log = []

    class Outer(BaseMiddleware):
        async def __call__(self, handler, event, data):
            log.append("outer")
            data["role"] = "admin" if data["event_from_user"].id == 1 else "user"
            return await handler(event, data)

    def inner(handler, event, data):
        log.append("inner")
        return handler(event, data)

    dp = Dispatcher()
    dp.update.outer_middleware(Outer())
    dp.message.middleware(inner)
    admin = Router(name="admin")
    admin.message.filter(F.from_user.id == 1)
    fallback = Router(name="fallback")
    dp.include_routers(admin, fallback)

    if mode == "sync":
        @admin.message(Command("panel"))
        def panel(message, role):
            message.answer(f"panel for {role}")

        @fallback.message(Command("panel"))
        def denied(message, role):
            message.answer(f"denied ({role})")
    else:
        @admin.message(Command("panel"))
        async def panel(message, role):
            await message.answer(f"panel for {role}")

        @fallback.message(Command("panel"))
        async def denied(message, role):
            await message.answer(f"denied ({role})")

    tester = BotTester(dp) if mode == "sync" else AsyncBotTester(dp)
    r1 = await _maybe(tester.send_text("/panel", user_id=1))
    r2 = await _maybe(tester.send_text("/panel", user_id=2))
    assert r1.text == "panel for admin" and r2.text == "denied (user)"
    assert log == ["outer", "inner", "outer", "inner"]


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_queued_api_error_reaches_error_handler(mode):
    dp = Dispatcher()
    caught = []

    if mode == "sync":
        @dp.message()
        def handler(message):
            message.answer("hi")

        @dp.errors(ExceptionTypeFilter(Forbidden))
        def on_forbidden(event, exception):
            caught.append(exception.description)
            return "handled"
    else:
        @dp.message()
        async def handler(message):
            await message.answer("hi")

        @dp.errors(ExceptionTypeFilter(Forbidden))
        async def on_forbidden(event, exception):
            caught.append(exception.description)
            return "handled"

    tester = BotTester(dp) if mode == "sync" else AsyncBotTester(dp)
    tester.bot.queue_error("sendMessage", 403, "Bot cannot send message: user has not started the bot")
    result = await _maybe(tester.send_text("x"))
    assert result.result == "handled" and caught == ["Bot cannot send message: user has not started the bot"]
    assert result.calls[0].error is not None and result.messages == []
    # an error without an error handler propagates to the test
    tester.bot.queue_error("sendMessage", 429, "Too Many Requests", {"retry_after": 3})
    with pytest.raises(TooManyRequests):
        await _maybe(tester.send_text("y"))


async def test_handler_exceptions_propagate():
    dp = Dispatcher()

    @dp.message()
    def boom(message):
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        BotTester(dp).send_text("x")


def test_throttling_middleware_with_tester():
    dp = Dispatcher()
    now = [0.0]
    dp.message.middleware(ThrottlingMiddleware(limit=1, period=10, notify="یواش‌تر", clock=lambda: now[0]))

    @dp.message()
    def echo(message):
        message.answer(message.text)

    tester = BotTester(dp)
    assert tester.send_text("1").text == "1"
    assert tester.send_text("2").text == "یواش‌تر"
    assert tester.send_text("3").calls == []
    now[0] = 11
    assert tester.send_text("4").text == "4"


# ---------------------------------------------------------------- callbacks
@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_callbacks_buttons_and_answers(mode):
    dp = Dispatcher()

    def menu():
        kb = InlineKeyboardBuilder()
        kb.button(text="خرید", callback_data="buy")
        kb.button(text="سایت", url="https://example.com")
        return kb.as_markup()

    if mode == "sync":
        @dp.message(Command("menu"))
        def show(message):
            message.answer("منو", reply_markup=menu())

        @dp.callback_query(F.data == "buy")
        def buy(query):
            query.answer("خریده شد ✅", show_alert=True)
            query.message.edit_text("ممنون")
    else:
        @dp.message(Command("menu"))
        async def show(message):
            await message.answer("منو", reply_markup=menu())

        @dp.callback_query(F.data == "buy")
        async def buy(query):
            await query.answer("خریده شد ✅", show_alert=True)
            await query.message.edit_text("ممنون")

    tester = BotTester(dp) if mode == "sync" else AsyncBotTester(dp)
    menu_msg = (await _maybe(tester.send_text("/menu"))).message
    with pytest.raises(ValueError):  # url button: pressing it sends no update
        await _maybe(tester.press_button("سایت"))
    pressed = await _maybe(tester.press_button("خرید"))
    assert pressed.handled
    assert pressed.callback_answer.params == {"callback_query_id": str(pressed.update.update_id),
                                              "text": "خریده شد ✅", "show_alert": True}
    assert tester.last_callback_answer is pressed.callback_answer
    edit = pressed.calls_of("editMessage")[0]
    assert edit.params["message_id"] == menu_msg.message_id and edit.params["chat_id"] == 5
    assert pressed.text == "ممنون" and tester.last_message.message_id == menu_msg.message_id
    with pytest.raises(ValueError):  # an edit without reply_markup keeps the keyboard
        await _maybe(tester.press_button("سایت"))
    assert tester.last_message.reply_markup == menu_msg.reply_markup
    with pytest.raises(LookupError):
        await _maybe(tester.press_button("ناموجود"))

    # send_callback defaults to the bot's last message
    again = await _maybe(tester.send_callback("buy"))
    assert again.update.callback_query.message.message_id == menu_msg.message_id
    other = await _maybe(tester.send_callback("buy", message_id=12345))
    assert other.calls_of("editMessage")[0].params["message_id"] == 12345
    assert not (await _maybe(tester.send_callback("unknown"))).handled


def test_press_button_skips_deleted_messages_and_keeps_group_chat():
    dp = Dispatcher()

    @dp.message(Command("ask"))
    def ask(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="بله", callback_data=f"yes:{message.text}")
        message.answer("مطمئنی؟", reply_markup=kb.as_markup())

    @dp.message(Command("drop"))
    def drop(message, bot):
        bot.delete_message(message.chat.id, bot.last_message.message_id)

    @dp.callback_query()
    def answer(query):
        query.answer(f"{query.data} in {query.message.chat.type}")

    tester = BotTester(dp, chat_type="group")
    tester.send_text("/ask 1")
    tester.send_text("/ask 2")
    assert tester.press_button("بله").callback_answer.params["text"] == "yes:/ask 2 in group"
    tester.send_text("/drop")
    assert tester.press_button("بله").callback_answer.params["text"] == "yes:/ask 1 in group"


# ---------------------------------------------------------------- FSM
class Order(StatesGroup):
    item = State()
    count = State()


def _order_dp_sync(storage=None):
    dp = Dispatcher(storage=storage)

    @dp.message(Command("order"))
    def order(message, state):
        state.set_state(Order.item)
        message.answer("چی می‌خوای؟")

    @dp.message(Command("cancel"), StateFilter(any_state))
    def cancel(message, state):
        state.clear()
        message.answer("لغو شد")

    @dp.message(Order.item, F.text)
    def item(message, state):
        state.update_data(item=message.text)
        state.set_state(Order.count)
        message.answer("چندتا؟")

    @dp.message(Order.count, F.text.func(str.isdigit))
    def count(message, state):
        data = state.update_data(count=int(message.text))
        state.clear()
        message.answer(f"{data['count']} × {data['item']}")

    return dp


def test_sync_fsm_flow_and_inspection(tmp_path):
    tester = BotTester(_order_dp_sync())
    assert tester.get_state() is None and tester.get_data() == {}
    tester.send_text("/order")
    assert tester.get_state() == Order.item.state
    tester.send_text("کتاب")
    assert tester.get_state() == "Order:count" and tester.get_data() == {"item": "کتاب"}
    assert not tester.send_text("abc").handled
    assert tester.send_text("2").text == "2 × کتاب"
    assert tester.get_state() is None and tester.get_data() == {}

    # preset a state, other users are independent
    tester.set_state(Order.count, {"item": "ماگ"})
    assert tester.get_state(user_id=99) is None
    assert tester.send_text("3").text == "3 × ماگ"
    tester.set_state(Order.item, user_id=99)
    assert tester.get_state(user_id=99) == "Order:item" and tester.get_state() is None
    assert tester.send_text("/cancel", user_id=99).text == "لغو شد"
    assert tester.get_state(user_id=99) is None

    # group chat: user_in_chat keys by chat and user
    tester.send_text("/order", chat_type="group")
    assert tester.get_state(chat_id=1000) == "Order:item" and tester.get_state() is None

    # works with persistent storages too
    file_tester = BotTester(_order_dp_sync(JSONFileStorage(str(tmp_path / "fsm.json"))))
    file_tester.send_text("/order")
    file_tester.send_text("قلم")
    assert file_tester.get_data() == {"item": "قلم"}
    assert isinstance(file_tester.fsm_context().get_state(), str)


async def test_async_fsm_flow_and_inspection():
    dp = Dispatcher(fsm_strategy="chat")

    @dp.message(Command("order"))
    async def order(message, state):
        await state.set_state(Order.item)
        await message.answer("چی می‌خوای؟")

    @dp.message(Order.item)
    async def item(message, state):
        await state.update_data(item=message.text, by=message.from_user.id)
        await state.set_state(Order.count)
        await message.answer("ok")

    tester = AsyncBotTester(dp, chat_type="group")
    await tester.send_text("/order", user_id=1)
    await tester.send_text("کتاب", user_id=2)  # chat strategy: shared by the group
    assert await tester.get_state() == "Order:count"
    assert await tester.get_data() == {"item": "کتاب", "by": 2}
    await tester.set_state(None, {})
    assert await tester.get_state() is None and await tester.get_data() == {}
    ctx = tester.fsm_context()
    await ctx.set_state(Order.item)
    assert await tester.get_state() == "Order:item"


# ---------------------------------------------------------------- the examples, tested with the toolkit
def _load_example(name, monkeypatch):
    monkeypatch.setenv("CHAAPAR_TOKEN", "1:" + "a" * 32)
    spec = importlib.util.spec_from_file_location(f"toolkit_example_{name}", ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_example_echo_sync(monkeypatch, capsys):
    tester = BotTester(_load_example("echo_sync", monkeypatch).dp)
    assert tester.send_text("/start").text == "سلام! من یه ربات sync هستم."
    echoed = tester.send_text("تست")
    assert echoed.text == "تست" and echoed.message.reply_to == echoed.update.message.message_id
    assert "sent message" in capsys.readouterr().out


async def test_example_echo_async(monkeypatch):
    tester = AsyncBotTester(_load_example("echo_async", monkeypatch).dp, name="پارسا")
    assert (await tester.send_text("/start")).text.startswith("سلام پارسا!")
    echoed = await tester.send_text("سلام")
    assert [c.method for c in echoed.calls] == ["sendChatAction", "sendMessage"] and echoed.text == "سلام"
    assert (await tester.send_photo()).text == "عکس قشنگیه 📸"


async def test_example_fsm_form(monkeypatch):
    tester = AsyncBotTester(_load_example("fsm_form", monkeypatch).dp)
    await tester.send_text("/register")
    assert await tester.get_state() == "Register:name"
    await tester.send_text("پارسا")
    assert (await tester.send_text("abc")).text == "لطفاً فقط عدد بفرست."
    city_prompt = await tester.send_text("15")
    keyboard = city_prompt.message.reply_markup["keyboard"]
    assert keyboard[0] == [{"text": "تهران"}, {"text": "مشهد"}]
    assert await tester.get_data() == {"name": "پارسا", "age": 15}
    done = await tester.send_text("تهران")
    assert done.text == "ثبت شد ✅\nپارسا، 15 ساله از تهران"
    assert done.message.reply_markup == {"remove_keyboard": True}
    assert await tester.get_state() is None
    await tester.send_text("/register")
    assert (await tester.send_text("/cancel")).text == "لغو شد." and await tester.get_state() is None


async def test_example_shop_callbacks(monkeypatch):
    shop = _load_example("shop_callbacks", monkeypatch)
    tester = AsyncBotTester(shop.dp)
    await tester.startup()
    assert [c.command for c in await tester.bot.get_my_commands()] == ["shop", "start"]
    listing = await tester.send_text("/shop")
    assert listing.text == "محصولات:" and len(listing.calls[0].inline_buttons()) == 4
    viewed = await tester.press_button("کتاب – 120,000 تومان")
    assert viewed.callback_answer.params == {"callback_query_id": str(viewed.update.update_id)}
    assert viewed.text == "کتاب\nقیمت: 120,000 تومان"
    bought = await tester.press_button("🛒 خرید")
    assert bought.callback_answer.params["text"] == "به سبد اضافه شد ✅"
    assert bought.callback_answer.params["show_alert"] is True
    with pytest.raises(ValueError):  # copy button: no update
        await tester.press_button("کد تخفیف")
    # Forbidden is swallowed by the example's error handler
    tester.bot.queue_error("sendMessage", 403, "Bot cannot send message: user has not started the bot")
    assert (await tester.send_text("/shop")).handled


# ---------------------------------------------------------------- pytest plugin
def test_pytest_plugin_fixtures(tmp_path):
    (tmp_path / "conftest.py").write_text('pytest_plugins = ["chaapar.testing.pytest_plugin"]\n')
    (tmp_path / "pytest.ini").write_text("[pytest]\nasyncio_mode = auto\n"
                                         "asyncio_default_fixture_loop_scope = function\n")
    (tmp_path / "test_bot.py").write_text(textwrap.dedent('''
        from chaapar import Dispatcher
        from chaapar.testing import AsyncMockBot, MockBot, UpdateFactory

        dp = Dispatcher()

        @dp.message()
        async def echo(message):
            await message.answer(message.text)

        sync_dp = Dispatcher()

        @sync_dp.message()
        def sync_echo(message):
            message.answer(message.text)

        def test_fixtures(mock_bot, async_mock_bot, update_factory):
            assert isinstance(mock_bot, MockBot) and isinstance(async_mock_bot, AsyncMockBot)
            assert isinstance(update_factory, UpdateFactory)
            assert mock_bot.send_message(1, "x").text is None   # minimal results, like the server
            assert mock_bot.last_message.text == "x"

        def test_sync_tester(bot_tester):
            assert bot_tester(sync_dp).send_text("سلام").text == "سلام"

        async def test_async_tester(async_bot_tester):
            tester = async_bot_tester(dp, user_id=9)
            result = await tester.send_text("hi")
            assert result.text == "hi" and result.message.chat.id == 9
    '''))
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)],
                         cwd=tmp_path, capture_output=True, text=True,
                         env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))})
    assert out.returncode == 0, out.stdout + out.stderr
    assert "3 passed" in out.stdout


# ---------------------------------------------------------------- edge cases
async def test_exception_classes_and_raising_callables(any_bot):
    any_bot.queue_response("sendMessage", BadRequest, TooManyRequests)
    with pytest.raises(BadRequest) as bad:
        await _maybe(any_bot.send_message(1, "x"))
    assert bad.value.error_code == 400 and bad.value.method == "sendMessage"
    with pytest.raises(TooManyRequests) as slow:
        await _maybe(any_bot.send_message(1, "x"))
    assert slow.value.error_code == 429

    def explode(params):
        raise Forbidden("sendMessage", 403, f"no access to {params['chat_id']}")

    any_bot.queue_response("sendMessage", explode)
    with pytest.raises(Forbidden, match="no access to 9"):
        await _maybe(any_bot.send_message(9, "x"))
    assert isinstance(any_bot.last_call().error, Forbidden)


async def test_call_record_message_edge_cases(any_bot):
    any_bot.queue_response("forwardMessage", {"chat_id": 2})  # odd result without message_id
    await _maybe(any_bot.call("forwardMessage", chat_id=2, from_chat_id=1, message_id=50))  # raw, no parser
    assert any_bot.last_call().message is None  # never mistakes the source id for the new one
    any_bot.queue_response("editMessage", {"chat_id": 1})
    await _maybe(any_bot.call("editMessage", chat_id=1, message_id=7, text="x"))
    assert any_bot.last_call().message.message_id == 7
    assert any_bot.last_call("getChat") is None
    await _maybe(any_bot.get_chat(1))
    assert any_bot.last_call().message is None and any_bot.last_call().text is None


async def test_last_message_shortcuts_are_bound(any_bot):
    await _maybe(any_bot.send_message(3, "old"))
    await _maybe(any_bot.last_message.edit_text("new"))
    assert any_bot.last_call().method == "editMessage"
    assert any_bot.last_call().params == {"chat_id": 3, "message_id": 1, "text": "new"}


def test_feed_accepts_update_objects_and_dispatcher_works_with_mock_directly():
    dp = Dispatcher()

    @dp.message()
    def echo(message):
        message.answer(message.text)

    bot = MockBot()
    factory = UpdateFactory()
    dp.feed_update_sync(bot, factory.text("مستقیم"))
    assert bot.last_message.text == "مستقیم"
    tester = BotTester(dp)
    assert tester.feed(Update.from_dict(tester.updates.text("شیء"))).text == "شیء"


async def test_sync_tester_errors_propagate_inside_running_loop():
    dp = Dispatcher()

    @dp.message()
    def boom(message):
        raise KeyError("x")

    with pytest.raises(KeyError):
        BotTester(dp).send_text("x")


def test_press_button_ignores_buttons_removed_by_an_edit():
    dp = Dispatcher()

    @dp.message(Command("menu"))
    def menu(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="یک", callback_data="one")
        message.answer("منو", reply_markup=kb.as_markup())

    @dp.callback_query(F.data == "one")
    def one(query):
        query.answer()
        query.message.edit_text("تمام", reply_markup=InlineKeyboardMarkup())  # buttons replaced by none

    tester = BotTester(dp)
    tester.send_text("/menu")
    assert tester.press_button("یک").text == "تمام"
    with pytest.raises(LookupError):
        tester.press_button("یک")


def _menu_dp():
    dp = Dispatcher()

    @dp.message(Command("menu"))
    def menu(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="یک", callback_data="one")
        kb.button(text="دو", callback_data="two")
        message.answer("منو", reply_markup=kb.as_markup())

    @dp.callback_query(F.data == "one")
    def one(query):
        query.answer()
        query.message.edit_text("یک انتخاب شد")  # no reply_markup: the buttons stay

    @dp.callback_query(F.data == "two")
    def two(query):
        query.answer()
        kb = InlineKeyboardBuilder()
        kb.button(text="سه", callback_data="three")
        query.message.edit_text("دو", reply_markup=kb.as_markup())  # replaces the buttons

    return dp


def test_press_button_keeps_buttons_after_edit_without_reply_markup():
    """Regression: the real server keeps the keyboard when editMessage has no reply_markup."""
    tester = BotTester(_menu_dp())
    menu = tester.send_text("/menu").message
    first = tester.press_button("یک")
    assert first.text == "یک انتخاب شد"
    edit = first.calls_of("editMessage")[0]
    assert edit.reply_markup is None  # nothing was sent...
    assert edit.shown_markup == menu.reply_markup  # ...and the message still shows its buttons
    assert first.message.reply_markup == menu.reply_markup
    assert tester.last_message.reply_markup == menu.reply_markup
    again = tester.press_button("یک")  # still pressable
    assert again.text == "یک انتخاب شد" and again.update.callback_query.message.message_id == menu.message_id
    replaced = tester.press_button("دو")
    assert [b["text"] for b in replaced.calls_of("editMessage")[0].inline_buttons()] == ["سه"]
    with pytest.raises(LookupError):
        tester.press_button("یک")  # replaced by the new keyboard


async def test_async_press_button_keeps_buttons_after_edit():
    dp = Dispatcher()

    @dp.message(Command("menu"))
    async def menu(message):
        kb = InlineKeyboardBuilder()
        kb.button(text="یک", callback_data="one")
        await message.answer("منو", reply_markup=kb.as_markup())

    @dp.callback_query(F.data == "one")
    async def one(query):
        await query.answer()
        await query.message.edit_text("بعد")

    tester = AsyncBotTester(dp)
    await tester.send_text("/menu")
    assert (await tester.press_button("یک")).text == "بعد"
    assert (await tester.press_button("یک")).text == "بعد"


def test_edit_keeps_markup_with_queued_results_and_raw_json():
    bot = MockBot()
    sent = bot.send_message(1, "x", reply_markup='{"inline_keyboard":[[{"text":"a","callback_data":"a"}]]}')
    bot.queue_response("editMessage", {"message_id": sent.message_id, "chat_id": 1, "edited_at": "now"})
    bot.edit_message(1, sent.message_id, "y")
    assert bot.last_message.reply_markup == {"inline_keyboard": [[{"text": "a", "callback_data": "a"}]]}
    bot.edit_message(1, sent.message_id, "z", reply_markup={"remove_keyboard": True})
    assert bot.last_call().inline_buttons() == []
    bot.edit_message(1, sent.message_id, "w")
    assert bot.last_message.reply_markup == {"remove_keyboard": True}
    unknown = bot.edit_message(1, 999, "v")  # a message the mock never sent: no buttons known
    assert unknown.message_id == 999 and bot.last_call().shown_markup is None
