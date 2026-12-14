"""0.4.0: inline mode, channel posts, via_inline presses, bot rights and E2EE fields.

Payloads are the examples of the Chaapar Bot API documentation (v4.44.0 / v4.45.0).
"""
import json

import pytest

from chaapar import Bot, Dispatcher, F, Router
from chaapar.dispatcher.event import UNHANDLED
from chaapar.dispatcher.ordering import order_key, raw_order_key
from chaapar.exceptions import (
    BadRequest,
    EncryptedChatError,
    EncryptedMessageError,
    InlineMessageError,
)
from chaapar.filters import ChatTypeFilter, Command, IsChannel, IsGroup, IsPrivate, Regexp, Text
from chaapar.fsm.state import State, StatesGroup
from chaapar.testing import AsyncBotTester, AsyncMockBot, BotTester, MockBot, UpdateFactory, as_channel_post
from chaapar.types import (
    BotInfo,
    BotRights,
    CallbackQuery,
    Chat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Message,
    Update,
)
from tests.conftest import make_message

# ----------------------------------------------------------------- doc payloads
INLINE_UPDATE = {
    "update_id": 3680000000000003,
    "inline_query": {
        "id": "3680000000000003",
        "from": {"id": 5, "username": "aydin", "name": "Aydin"},
        "query": "سلام",
        "offset": "",
        "chat_type": "group",
    },
}

CALLBACK_UPDATE = {
    "update_id": 3658000000000002,
    "callback_query": {
        "id": "3658000000000002",
        "from": {"id": 5, "username": "aydin", "name": "Aydin"},
        "message": {"message_id": 3657999999999999,
                    "chat": {"id": 3658000000000000, "type": "private", "title": "@aydin"}},
        "via_inline": False,
        "data": "track_12",
    },
}

INLINE_CALLBACK_UPDATE = {
    "update_id": 3680000000000009,
    "callback_query": {
        "id": "3680000000000009",
        "from": {"id": 5, "username": "aydin", "name": "Aydin"},
        "message": {"message_id": 3680000000000007, "chat": {"id": 0}},
        "via_inline": True,
        "data": "like",
    },
}

MESSAGE = {
    "message_id": 3658000000000001,
    "from": {"id": 5, "username": "aydin", "name": "Aydin"},
    "chat": {"id": 3658000000000000, "type": "private", "title": "@aydin"},
    "date": 1771000000, "text": None, "text_encrypted": False, "e2ee": False, "location": None,
    "reply_to": 0, "forward_from": None, "photo": "photos/6b1db919ba1a32.31647447.jpg",
    "document": None, "document_name": None, "media_type": "photo",
    "photo_file": {"file_id": "AXAAAAAAAAAPJukAAAAAAA8fGSlY-MZM35zh4yDjPnesqJs",
                   "file_unique_id": "fO1CQ4jUqop9mjs0", "file_size": 48211,
                   "mime_type": "image/jpeg", "width": 1280, "height": 720},
    "document_file": None, "caption": None,
}

CHANNEL_POST_UPDATE = {
    "update_id": 3680000000000011,
    "channel_post": {
        "message_id": 3680000000000011,
        "from": {"id": 5, "username": "aydin", "name": "Aydin"},
        "chat": {"id": -1001, "type": "channel", "title": "کانال فروشگاه"},
        "date": 1771000000, "text": "/sale امروز", "text_encrypted": False, "e2ee": False,
        "location": None, "reply_to": 0, "forward_from": None, "photo": None, "document": None,
        "document_name": None, "media_type": None, "photo_file": None, "document_file": None, "caption": None,
    },
}

GET_CHAT_RESULT = {
    "id": 123, "type": "group", "title": "گروه فروشگاه", "member_count": 42,
    "profile": "groups/default.png", "is_channel": False, "is_verified": False, "is_public": True,
    "bot_rights": {
        "can_read_all_messages": False, "can_post_messages": False, "can_edit_messages": False,
        "can_delete_messages": False, "can_pin_messages": False, "can_restrict_members": False,
        "can_invite_users": False, "can_change_info": False, "can_promote_members": False,
    },
    "privacy_mode": True,
    "e2ee": True,
}


def _ok(result):
    return {"ok": True, "result": result}


# ----------------------------------------------------------------- types
def test_inline_query_update_from_doc(bot):
    update = Update.from_dict(INLINE_UPDATE, bot=bot)
    assert update.event_type == "inline_query"
    query = update.inline_query
    assert isinstance(query, InlineQuery) and update.event is query
    assert query.id == "3680000000000003" and query.query == "سلام" and query.offset == ""
    assert query.chat_type == "group" and query.from_user.username == "aydin"
    assert update.from_user is query.from_user
    assert update.chat is None  # the chat is never revealed
    assert query.bot is bot and query.from_user.bot is bot


def test_inline_query_null_fields_become_empty_strings():
    query = InlineQuery.from_dict({"id": 7, "from": {"id": 5}, "query": None, "offset": None})
    assert query.id == "7" and query.query == "" and query.offset == "" and query.chat_type is None


def test_callback_query_via_inline_flag():
    normal = Update.from_dict(CALLBACK_UPDATE).callback_query
    assert normal.via_inline is False and not normal.message.is_inline
    assert Update.from_dict(CALLBACK_UPDATE).chat.id == 3658000000000000
    old_shape = {k: v for k, v in CALLBACK_UPDATE["callback_query"].items() if k != "via_inline"}
    assert CallbackQuery.from_dict(old_shape).via_inline is False  # payloads before v4.45.0

    update = Update.from_dict(INLINE_CALLBACK_UPDATE)
    query = update.callback_query
    assert query.via_inline is True and query.data == "like"
    assert query.message.chat.id == 0 and query.message.message_id == 3680000000000007
    assert query.message.is_inline
    assert update.chat is None and update.from_user.id == 5


def test_via_inline_callback_without_message_id_still_parses():
    payload = {"update_id": 9, "callback_query": {"id": "9", "from": {"id": 5}, "message": {"chat": {"id": 0}},
                                                   "via_inline": True, "data": "x"}}
    query = Update.from_dict(payload).callback_query
    assert isinstance(query, CallbackQuery) and query.message.message_id == 0 and query.message.is_inline


def test_message_e2ee_field():
    msg = Message.from_dict(MESSAGE)
    assert msg.e2ee is False and msg.content_type == "photo"
    assert Message.from_dict({**MESSAGE, "e2ee": True}).e2ee is True
    assert Message.from_dict({"message_id": 1, "chat": {"id": 1}}).e2ee is None


def test_channel_post_update_from_doc():
    update = Update.from_dict(CHANNEL_POST_UPDATE)
    assert update.event_type == "channel_post" and update.message is None
    post = update.channel_post
    assert isinstance(post, Message) and update.event is post
    assert post.chat.type == "channel" and update.chat is post.chat and post.e2ee is False
    assert post.get_command(pure=True) == "sale" and post.get_args() == "امروز"


def test_event_type_order_and_unknown():
    assert Update.from_dict({"update_id": 1}).event_type == "unknown"
    assert Update.from_dict({"update_id": 1}).event is None
    assert Update.EVENT_TYPES == ("message", "channel_post", "callback_query", "inline_query")


def test_get_chat_bot_rights(bot, server):
    server.queue("getChat", _ok(GET_CHAT_RESULT))
    chat = bot.get_chat(123)
    assert isinstance(chat, Chat) and isinstance(chat.bot_rights, BotRights)
    assert chat.privacy_mode is True and chat.e2ee is True and chat.is_public is True
    assert chat.bot_rights.can_read_all_messages is False and chat.bot_rights.bot is bot
    assert chat.bot_rights.to_dict() == GET_CHAT_RESULT["bot_rights"]
    assert chat.to_dict() == GET_CHAT_RESULT


def test_get_chat_private_has_no_bot_rights(bot, server):
    server.queue("getChat", _ok({"id": 5, "type": "private", "title": "@a", "member_count": 2,
                                 "profile": "", "username": "a", "first_name": "A"}))
    chat = bot.get_chat(5)
    assert chat.bot_rights is None and chat.privacy_mode is None and chat.e2ee is None


def test_bot_rights_missing_keys_default_false():
    rights = BotRights.from_dict({"can_post_messages": True, "can_new_thing": True})
    assert rights.can_post_messages is True and rights.can_pin_messages is False
    assert rights.extra == {"can_new_thing": True}


def test_get_me_supports_inline_queries(bot, server):
    server.queue("getMe", _ok({"id": 3657999999999999, "username": "myshop_bot", "name": "ربات فروشگاه",
                               "supports_inline_queries": True}))
    me = bot.get_me()
    assert isinstance(me, BotInfo) and me.supports_inline_queries is True
    server.queue("getMe", _ok({"id": 1, "username": "x_bot", "name": "X"}))
    assert bot.get_me().supports_inline_queries is None


def test_inline_result_article_shapes():
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👍", callback_data="like")]])
    article = InlineQueryResultArticle(id=1, title="سلام!", input_message_content="سلام 👋",
                                       description="پیام خوش‌آمد", reply_markup=kb)
    assert article.id == "1" and article.type == "article"
    assert isinstance(article.input_message_content, InputTextMessageContent)
    assert article.to_dict() == {
        "id": "1", "title": "سلام!", "input_message_content": {"message_text": "سلام 👋"},
        "description": "پیام خوش‌آمد",
        "reply_markup": {"inline_keyboard": [[{"text": "👍", "callback_data": "like"}]]},
        "type": "article",
    }
    from_dicts = InlineQueryResultArticle(id="2", title="t", input_message_content={"message_text": "m"},
                                          reply_markup={"inline_keyboard": [[{"text": "a", "url": "https://x.ir"}]]})
    assert from_dicts.input_message_content.message_text == "m"
    assert isinstance(from_dicts.reply_markup, InlineKeyboardMarkup)
    parsed = InlineQueryResultArticle.from_dict(article.to_dict())
    assert parsed.to_dict() == article.to_dict()


# ----------------------------------------------------------------- answerInlineQuery
def test_answer_inline_query_request(bot, server):
    server.queue("answerInlineQuery", _ok(True))
    ok = bot.answer_inline_query(
        1846000000000001,
        [InlineQueryResultArticle(id="1", title="سلام!", input_message_content=InputTextMessageContent("سلام 👋"))],
        cache_time=60, is_personal=True, next_offset="20",
    )
    assert ok is True
    params = server.last("answerInlineQuery")["params"]
    assert params["inline_query_id"] == "1846000000000001"
    assert params["cache_time"] == "60" and params["is_personal"] == "true" and params["next_offset"] == "20"
    assert json.loads(params["results"]) == [
        {"id": "1", "title": "سلام!", "input_message_content": {"message_text": "سلام 👋"}, "type": "article"}
    ]


def test_answer_inline_query_dicts_and_optional_params(bot, server):
    server.queue("answerInlineQuery", _ok(True))
    raw = {"type": "article", "id": "a", "title": "T", "input_message_content": {"message_text": "M"}}
    assert bot.answer_inline_query("q", (r for r in [raw])) is True
    params = server.last()["params"]
    assert set(params) == {"inline_query_id", "results"}
    assert json.loads(params["results"]) == [raw]
    server.queue("answerInlineQuery", _ok(True))
    bot.answer_inline_query("q", [])  # no results is a valid answer
    assert json.loads(server.last()["params"]["results"]) == []


@pytest.mark.parametrize("bad", ["text", {"id": "1"}, InlineQueryResultArticle("1", "t", "m"), [42], None])
def test_answer_inline_query_rejects_wrong_results(bot, server, bad):
    with pytest.raises(TypeError):
        bot.answer_inline_query("q", bad)
    assert not server.requests


async def test_answer_inline_query_async_and_shortcut(abot, server):
    server.queue("answerInlineQuery", _ok(True), _ok(True))
    query = Update.from_dict(INLINE_UPDATE, bot=abot).inline_query
    assert await query.answer([InlineQueryResultArticle("1", "t", "m")], cache_time=0) is True
    params = server.last()["params"]
    assert params["inline_query_id"] == "3680000000000003" and params["cache_time"] == "0"
    assert await abot.answer_inline_query("x", []) is True


def test_inline_query_answer_shortcut_sync(bot, server):
    server.queue("answerInlineQuery", _ok(True))
    query = Update.from_dict(INLINE_UPDATE, bot=bot).inline_query
    assert query.answer([], is_personal=False, next_offset="") is True
    params = server.last()["params"]
    assert params["is_personal"] == "false"
    assert Bot.prepare_data({"next_offset": ""}) == {"next_offset": ""}  # "no more pages" is still sent


# ----------------------------------------------------------------- errors
@pytest.mark.parametrize("code,cls,description", [
    (422, EncryptedMessageError, "E2EE messages cannot be edited by the server"),
    (409, EncryptedChatError, "Target chat is end-to-end encrypted"),
    # the docs give no status code for this one; whatever it is, it maps like any other error
    (400, BadRequest, "Bots cannot be promoted to admin; bot rights are granted by chat admins in the app"),
])
def test_e2ee_and_promote_errors(bot, server, code, cls, description):
    server.queue("editMessage", {"ok": False, "error_code": code, "description": description})
    with pytest.raises(cls) as info:
        bot.edit_message(1, 2, "x")
    assert info.value.error_code == code and info.value.description == description


def test_via_inline_message_shortcuts_raise_locally(bot, server):
    query = Update.from_dict(INLINE_CALLBACK_UPDATE, bot=bot).callback_query
    for call in (lambda: query.message.edit_text("x"), query.message.delete,
                 lambda: query.message.answer("x"), lambda: query.message.reply("x"),
                 lambda: query.message.forward(5), query.message.answer_chat_action,
                 lambda: query.message.answer_photo(b"x"), lambda: query.message.reply_document(b"x")):
        with pytest.raises(InlineMessageError, match="inline mode"):
            call()
    assert not server.requests  # nothing reached the server
    assert issubclass(InlineMessageError, RuntimeError)
    server.queue("answerCallbackQuery", _ok({"answered": True}))
    assert query.answer("👍") is True  # answering the press works as always


def test_normal_callback_shortcuts_still_work(bot, server):
    query = Update.from_dict(CALLBACK_UPDATE, bot=bot).callback_query
    query.message.edit_text("ok")
    assert server.last("editMessage")["params"]["chat_id"] == "3658000000000000"


# ----------------------------------------------------------------- dispatcher
async def test_dispatcher_routes_new_events(abot):
    dp = Dispatcher()
    seen = []
    router = Router()
    dp.include_router(router)

    @router.message()
    async def on_message(message):
        seen.append("message")
        return "message"

    @router.channel_post(Command("sale"))
    async def on_sale(post, command, event_chat):
        seen.append(("sale", command.args, event_chat.type))
        return "sale"

    @router.channel_post()
    async def on_post(post):
        return "post"

    @router.inline_query(Text(startswith="سل"))
    async def on_inline(query, event_chat, event_from_user):
        seen.append(("inline", event_chat, event_from_user.id))
        return "inline"

    assert await dp.feed_update(abot, CHANNEL_POST_UPDATE) == "sale"
    assert await dp.feed_update(abot, INLINE_UPDATE) == "inline"
    assert await dp.feed_update(abot, make_message(text="hi")) == "message"
    other = {**CHANNEL_POST_UPDATE, "channel_post": {**CHANNEL_POST_UPDATE["channel_post"], "text": "متن"}}
    assert await dp.feed_update(abot, other) == "post"
    no_match = {**INLINE_UPDATE, "inline_query": {**INLINE_UPDATE["inline_query"], "query": "x"}}
    assert await dp.feed_update(abot, no_match) is UNHANDLED
    assert seen == [("sale", "امروز", "channel"), ("inline", None, 5), "message"]


async def test_channel_post_not_delivered_to_message_handlers(abot):
    dp = Dispatcher()

    @dp.message()
    async def on_message(message):
        return "message"

    assert await dp.feed_update(abot, CHANNEL_POST_UPDATE) is UNHANDLED


async def test_filters_on_inline_queries(abot):
    dp = Dispatcher()

    @dp.inline_query(ChatTypeFilter("sender"))
    async def own_chat(query):
        return "sender"

    @dp.inline_query(IsGroup(), Regexp(r"^(\d+)$"))
    async def number(query, match):
        return f"number {match.group(1)}"

    @dp.inline_query(F.query == "")
    async def empty(query):
        return "empty"

    @dp.inline_query(IsPrivate() | IsChannel())
    async def other(query):
        return "other"

    f = UpdateFactory()
    assert await dp.feed_update(abot, f.inline_query("x", chat_type="sender")) == "sender"
    assert await dp.feed_update(abot, f.inline_query("42", chat_type="group")) == "number 42"
    assert await dp.feed_update(abot, f.inline_query("", chat_type="group")) == "empty"
    assert await dp.feed_update(abot, f.inline_query("a", chat_type="channel")) == "other"
    assert await dp.feed_update(abot, f.inline_query("a", chat_type="group")) is UNHANDLED


async def test_filters_on_channel_posts_and_via_inline(abot):
    dp = Dispatcher()

    @dp.channel_post(IsChannel(), F.text == "سلام")
    async def hello(post):
        return "hello"

    @dp.callback_query(IsPrivate())
    async def private_press(query):
        return "private"

    @dp.callback_query(F.via_inline)
    async def inline_press(query, event_chat):
        return f"inline {event_chat}"

    f = UpdateFactory()
    assert await dp.feed_update(abot, f.channel_post("سلام")) == "hello"
    assert await dp.feed_update(abot, f.callback("x")) == "private"
    # a via_inline press has no chat: IsPrivate() does not match it, event_chat is None
    assert await dp.feed_update(abot, f.callback("x", via_inline=True)) == "inline None"


async def test_fsm_state_for_inline_queries_and_via_inline_presses(abot):
    class Form(StatesGroup):
        waiting = State()

    dp = Dispatcher(fsm_strategy="chat")

    @dp.callback_query()
    async def press(query, state):
        await state.set_state(Form.waiting)
        return state.key

    @dp.inline_query()
    async def inline(query, state, raw_state):
        return state.key, raw_state

    f = UpdateFactory(user_id=7)
    key = await dp.feed_update(abot, f.callback("x", via_inline=True))
    assert (key.chat_id, key.user_id) == (7, 7)  # keyed by the user, never by chat 0
    other = await dp.feed_update(abot, f.callback("x", via_inline=True, user_id=8))
    assert (other.chat_id, other.user_id) == (8, 8)
    inline_key, raw_state = await dp.feed_update(abot, f.inline_query("q"))
    assert (inline_key.chat_id, inline_key.user_id) == (7, 7) and raw_state == Form.waiting.state


async def test_webhook_body_with_new_events(abot):
    dp = Dispatcher()

    @dp.inline_query()
    async def inline(query):
        return query.query

    @dp.channel_post()
    async def post(message):
        return message.chat.id

    assert await dp.feed_webhook_update(abot, json.dumps(INLINE_UPDATE).encode()) == "سلام"
    light = {"update_id": 1, "channel_post": {"message_id": 1, "chat": {"id": -1001}, "text": "x"}}
    assert await dp.feed_webhook_update(abot, json.dumps(light)) == -1001


def test_get_updates_parses_new_events(bot, server):
    server.queue("getUpdates", _ok([CALLBACK_UPDATE, CHANNEL_POST_UPDATE, INLINE_UPDATE, INLINE_CALLBACK_UPDATE]))
    updates = bot.get_updates(offset=0)
    assert [u.event_type for u in updates] == ["callback_query", "channel_post", "inline_query", "callback_query"]
    assert updates[3].callback_query.via_inline is True


def test_sync_polling_feeds_inline_queries(server):
    import httpx

    from tests.conftest import TOKEN
    bot = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    dp = Dispatcher()
    answered = []

    @dp.inline_query()
    def inline(query):
        answered.append(query.answer([InlineQueryResultArticle("1", "t", query.query or "-")]))
        dp.stop()

    server.queue("getMe", _ok({"id": 123456, "username": "b", "name": "B", "supports_inline_queries": True}))
    server.queue("getUpdates", _ok([INLINE_UPDATE]))
    server.queue("answerInlineQuery", _ok(True))
    dp.run_polling(bot, polling_timeout=0)
    assert answered == [True]
    results = json.loads(server.last("answerInlineQuery")["params"]["results"])
    assert results[0]["input_message_content"] == {"message_text": "سلام"}


def test_order_keys_for_new_events():
    bot = MockBot()
    assert raw_order_key(bot, INLINE_UPDATE) == (bot.id, "user", 5)
    assert raw_order_key(bot, INLINE_CALLBACK_UPDATE) == (bot.id, "user", 5)
    assert raw_order_key(bot, CALLBACK_UPDATE) == (bot.id, "chat", 3658000000000000)
    assert raw_order_key(bot, CHANNEL_POST_UPDATE) == (bot.id, "chat", -1001)
    assert raw_order_key(bot, {"update_id": 1, "inline_query": "bad"}) is None
    assert raw_order_key(bot, make_message(chat_id=9)) == (bot.id, "chat", 9)
    for payload in (INLINE_UPDATE, INLINE_CALLBACK_UPDATE, CALLBACK_UPDATE, CHANNEL_POST_UPDATE):
        assert order_key(bot, Update.from_dict(payload)) == raw_order_key(bot, payload)


# ----------------------------------------------------------------- testing toolkit
@pytest.fixture(params=["sync", "async"])
def any_mock(request):
    return MockBot() if request.param == "sync" else AsyncMockBot()


async def _maybe(value):
    import asyncio
    if asyncio.iscoroutine(value):
        return await value
    return value


async def test_mock_records_inline_answers(any_mock):
    ok = await _maybe(any_mock.answer_inline_query("5", [InlineQueryResultArticle("1", "t", "m")], cache_time=10))
    assert ok is True
    call = any_mock.last_call("answerInlineQuery")
    assert call.params == {"inline_query_id": "5", "cache_time": 10, "results": [
        {"id": "1", "title": "t", "input_message_content": {"message_text": "m"}, "type": "article"}]}
    assert any_mock.sent_messages == []  # an inline answer sends no message


def _article(i="1", **over):
    base = {"type": "article", "id": i, "title": "t", "input_message_content": {"message_text": "m"}}
    base.update(over)
    return base


@pytest.mark.parametrize("kwargs,match", [
    ({"results": [_article(str(i)) for i in range(51)]}, "Maximum 50"),
    ({"results": [_article("1"), _article("1")]}, "Duplicate"),
    ({"results": [_article("")]}, "1-64 bytes"),
    ({"results": [_article("ی" * 33)]}, "1-64 bytes"),  # 66 bytes
    ({"results": [_article(title="x" * 129)]}, "title"),
    ({"results": [_article(title=" ")]}, "title"),
    ({"results": [_article(description="x" * 257)]}, "description"),
    ({"results": [_article(input_message_content={"message_text": "x" * 4097})]}, "message_text"),
    ({"results": [_article(input_message_content={})]}, "message_text"),
    ({"results": [_article(type="photo")]}, "article"),
    ({"results": [], "cache_time": 3601}, "cache_time"),
    ({"results": [], "cache_time": -1}, "cache_time"),
    ({"results": [], "next_offset": "ی" * 33}, "next_offset"),
    ({"results": [], "inline_query_id": " "}, "inline_query_id"),
])
def test_mock_validates_inline_limits(kwargs, match):
    bot = MockBot()
    kwargs.setdefault("inline_query_id", "1")
    with pytest.raises(BadRequest, match=match):
        bot.answer_inline_query(**kwargs)
    assert bot.last_call().error is not None


def test_mock_inline_limits_edges_pass_and_validate_false():
    bot = MockBot()
    results = [_article(str(i)) for i in range(49)] + [
        _article("ی" * 32, title="x" * 128, description="d" * 256,
                 input_message_content={"message_text": "m" * 4096})]
    assert bot.answer_inline_query("1", results, cache_time=3600, next_offset="ی" * 32) is True
    assert MockBot(validate=False).answer_inline_query("1", [_article("1")] * 60) is True


async def test_mock_get_chat_with_add_chat(any_mock):
    group = any_mock.add_chat(-100, "group", title="گروه", bot_rights={"can_read_all_messages": True,
                                                                     "can_pin_messages": True}, e2ee=True)
    assert group["privacy_mode"] is False and group["e2ee"] is True
    chat = await _maybe(any_mock.get_chat(-100))
    assert chat.type == "group" and chat.title == "گروه" and chat.e2ee is True
    assert chat.bot_rights.can_pin_messages and not chat.bot_rights.can_post_messages
    assert set(chat.bot_rights.to_dict()) == set(GET_CHAT_RESULT["bot_rights"])
    channel = any_mock.add_chat(-200, "channel", e2ee=True)
    assert channel["e2ee"] is False and channel["privacy_mode"] is True and channel["is_channel"] is True
    unknown = await _maybe(any_mock.get_chat(42))
    assert unknown.type == "private" and unknown.bot_rights is None
    with pytest.raises(ValueError):
        any_mock.add_chat(-1, "group", bot_rights={"can_fly": True})
    private = any_mock.add_chat(5, "private", username="ali", first_name="علی")
    assert "bot_rights" not in private and private["username"] == "ali"


def test_factory_new_shapes():
    f = UpdateFactory(user_id=9)
    inline = f.inline_query("کتاب", offset="20", chat_type="sender")
    assert inline["inline_query"] == {"id": str(inline["update_id"]), "from": {"id": 9, "username": "user",
                                      "name": "User"}, "query": "کتاب", "offset": "20", "chat_type": "sender"}
    assert f.inline_query(query_id="abc")["inline_query"]["id"] == "abc"
    press = f.callback("x", via_inline=True, message_id=4)["callback_query"]
    assert press["via_inline"] is True and press["message"] == {"message_id": 4, "chat": {"id": 0}}
    assert f.callback("x")["callback_query"]["via_inline"] is False
    post = f.channel_post("خبر", chat_id=-5)
    assert "message" not in post and post["channel_post"]["chat"]["type"] == "channel"
    assert post["channel_post"]["chat"]["id"] == -5 and post["channel_post"]["e2ee"] is False
    photo_post = as_channel_post(f.photo("کپشن", chat_id=-5, chat_type="channel"))
    assert Update.from_dict(photo_post).channel_post.content_type == "photo"
    assert f.text("x", e2ee=True)["message"]["e2ee"] is True
    with pytest.raises(ValueError):
        as_channel_post(f.callback("x"))


def _inline_dp(sync: bool):
    dp = Dispatcher()

    if sync:
        @dp.inline_query()
        def inline(query):
            items = [InlineQueryResultArticle(id=str(i), title=f"{query.query} {i}", input_message_content=query.query)
                     for i in range(2)]
            query.answer(items, cache_time=0, next_offset="2")
            return "answered"

        @dp.callback_query(F.via_inline)
        def press(query):
            query.answer("ثبت شد")
            query.message.edit_text("x")  # not allowed: raises InlineMessageError

        @dp.channel_post(Command("ping"))
        def ping(post):
            post.answer("pong")
    else:
        @dp.inline_query()
        async def inline(query):
            items = [InlineQueryResultArticle(id=str(i), title=f"{query.query} {i}", input_message_content=query.query)
                     for i in range(2)]
            await query.answer(items, cache_time=0, next_offset="2")
            return "answered"

        @dp.callback_query(F.via_inline)
        async def press(query):
            await query.answer("ثبت شد")
            await query.message.edit_text("x")

        @dp.channel_post(Command("ping"))
        async def ping(post):
            await post.answer("pong")
    return dp


async def test_tester_inline_query_channel_post_and_via_inline():
    for mode in ("sync", "async"):
        dp = _inline_dp(mode == "sync")
        tester = BotTester(dp) if mode == "sync" else AsyncBotTester(dp)
        result = await _maybe(tester.send_inline_query("کتاب", chat_type="group"))
        assert result.handled and result.result == "answered"
        assert result.inline_answer.params["cache_time"] == 0
        assert [r["title"] for r in result.inline_results] == ["کتاب 0", "کتاب 1"]
        assert result.messages == [] and result.update.inline_query.chat_type == "group"

        with pytest.raises(InlineMessageError):
            await _maybe(tester.send_callback("like", via_inline=True))
        assert tester.last_callback_answer.params["text"] == "ثبت شد"
        assert not tester.calls_of("editMessage")

        post = await _maybe(tester.send_channel_post("/ping", chat_id=-300))
        assert post.text == "pong" and post.message.chat.id == -300
        assert tester.bot.chats[-300]["type"] == "channel"  # getChat now answers for the channel
        info = await _maybe(tester.bot.get_chat(-300))
        assert info.type == "channel" and info.bot_rights is not None

        empty = await _maybe(tester.send_text("hi"))
        assert empty.inline_answer is None and empty.inline_results == []


def test_new_fields_keep_positional_construction():
    msg = Message(1, Chat(5))
    query = CallbackQuery("7", None, msg, "x")
    update = Update(1, msg, query)
    assert update.message is msg and update.callback_query is query and update.channel_post is None
    assert query.via_inline is False and msg.e2ee is None
    assert Chat(5, "group", "t").bot_rights is None


def test_mock_get_chat_requires_chat_id_only_when_validating():
    with pytest.raises(BadRequest, match="chat_id"):
        MockBot().get_chat(None)
    assert MockBot(validate=False).get_chat(None).type == "private"
