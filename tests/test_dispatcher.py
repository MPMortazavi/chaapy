import asyncio
import io
import json
import threading

import httpx
import pytest

from chaapar import AsyncBot, BaseMiddleware, Bot, Dispatcher, F, Router
from chaapar.dispatcher import UNHANDLED, CancelHandler, SkipHandler
from chaapar.exceptions import Forbidden
from chaapar.filters import Command, ExceptionTypeFilter, StateFilter
from chaapar.fsm import JSONFileStorage, State, StatesGroup, any_state
from chaapar.webhook import make_wsgi_app
from tests.conftest import TOKEN, make_callback, make_message


class Form(StatesGroup):
    name = State()
    age = State()


def sent_texts(server, method="sendMessage"):
    return [r["params"].get("text") for r in server.requests if r["method"] == method]


# ------------------------------------------------------------- async handlers
async def test_routing_and_injection(abot, server):
    dp = Dispatcher(db="DB")
    seen = {}

    @dp.message(Command("start"))
    async def start(message, command, db, bot, event_from_user):
        seen.update(cmd=command.args, db=db, bot=bot, user=event_from_user.id)
        await message.answer("welcome")

    @dp.message(F.text)
    async def echo(message):
        await message.reply(message.text)

    await dp.feed_update(abot, make_message(1, "/start ref"))
    await dp.feed_update(abot, make_message(2, "ping"))
    assert seen == {"cmd": "ref", "db": "DB", "bot": abot, "user": 5}
    assert sent_texts(server) == ["welcome", "ping"]
    assert server.last("sendMessage")["params"]["reply_to"] == "2"


async def test_unhandled_and_callbacks(abot, server):
    dp = Dispatcher()

    @dp.callback_query(F.data == "ok")
    async def ok(query):
        await query.answer("done", show_alert=True)
        await query.message.edit_text("edited")

    assert await dp.feed_update(abot, make_message(1, "x")) is UNHANDLED
    await dp.feed_update(abot, make_callback(2, "ok", message_id=77))
    assert server.last("answerCallbackQuery")["params"]["show_alert"] == "true"
    assert server.last("editMessage")["params"]["message_id"] == "77"


async def test_nested_routers_order_and_observer_filters(abot):
    dp = Dispatcher()
    admin = Router(name="admin")
    users = Router(name="users")
    admin.message.filter(F.from_user.id == 1)
    calls = []

    @admin.message()
    async def a(message):
        calls.append("admin")

    @users.message()
    async def u(message):
        calls.append("user")

    dp.include_routers(admin, users)
    await dp.feed_update(abot, make_message(1, "x", user_id=1))
    await dp.feed_update(abot, make_message(2, "x", user_id=2))
    assert calls == ["admin", "user"]
    with pytest.raises(RuntimeError):
        users.include_router(admin)  # already attached


async def test_skip_and_cancel(abot):
    dp = Dispatcher()
    calls = []

    @dp.message()
    async def first(message):
        calls.append(1)
        raise SkipHandler

    @dp.message()
    async def second(message):
        calls.append(2)
        return "second"

    assert await dp.feed_update(abot, make_message()) == "second"
    assert calls == [1, 2]

    async def blocker(handler, event, data):
        raise CancelHandler

    dp.update.outer_middleware(blocker)
    assert await dp.feed_update(abot, make_message()) is UNHANDLED


async def test_middlewares(abot):
    dp = Dispatcher()
    order = []

    class Outer(BaseMiddleware):
        async def __call__(self, handler, event, data):
            order.append("outer")
            data["injected"] = 42
            return await handler(event, data)

    def inner(handler, event, data):  # sync middleware also works
        order.append("inner")
        return handler(event, data)

    dp.message.outer_middleware(Outer())
    dp.message.middleware(inner)

    @dp.message()
    async def h(message, injected):
        order.append(f"handler:{injected}")

    await dp.feed_update(abot, make_message())
    assert order == ["outer", "inner", "handler:42"]


async def test_error_handlers(abot, server):
    dp = Dispatcher()
    caught = []

    @dp.message()
    async def boom(message):
        await message.answer("x")

    @dp.errors(ExceptionTypeFilter(Forbidden))
    async def on_forbidden(event, exception):
        caught.append((event.update.update_id, type(exception).__name__))
        return "handled"

    server.queue("sendMessage", {"ok": False, "error_code": 403,
                                 "description": "Bot cannot send message: user has not started the bot"})
    assert await dp.feed_update(abot, make_message(7)) == "handled"
    assert caught == [(7, "Forbidden")]

    dp2 = Dispatcher()

    @dp2.message()
    async def bad(message):
        raise ValueError("x")

    with pytest.raises(ValueError):
        await dp2.feed_update(abot, make_message())


async def test_fsm_async(abot, server):
    dp = Dispatcher()

    @dp.message(Command("form"))
    async def start(message, state):
        await state.set_state(Form.name)
        await message.answer("name?")

    @dp.message(Form.name)
    async def name(message, state):
        await state.update_data(name=message.text)
        assert await state.next() == Form.age.state
        await message.answer("age?")

    @dp.message(StateFilter(Form.age), F.text.func(str.isdigit))
    async def age(message, state):
        data = await state.get_data()
        await state.clear()
        await message.answer(f"{data['name']}:{message.text}")

    @dp.message(StateFilter(Form.age))
    async def bad_age(message):
        await message.answer("number please")

    @dp.message(Command("cancel"), StateFilter(any_state))
    async def cancel(message, state, raw_state):
        await message.answer(f"cancel {raw_state}")

    for i, text in enumerate(["/form", "Ali", "abc", "30", "/cancel"], 1):
        await dp.feed_update(abot, make_message(i, text))
    assert sent_texts(server) == ["name?", "age?", "number please", "Ali:30", "cancel None"]
    # other users are isolated
    ctx = dp.fsm_context(abot, chat_id=1, user_id=999)
    assert await ctx.get_state() is None


async def test_fsm_strategies(abot):
    dp = Dispatcher(fsm_strategy="chat")

    @dp.message(Command("lock"))
    async def lock(message, state):
        await state.set_state("locked")

    @dp.message(StateFilter("locked"))
    async def locked(message):
        return "locked"

    await dp.feed_update(abot, make_message(1, "/lock", user_id=1, chat_id=50, chat_type="group"))
    assert await dp.feed_update(abot, make_message(2, "hi", user_id=2, chat_id=50, chat_type="group")) == "locked"
    with pytest.raises(ValueError):
        Dispatcher(fsm_strategy="nope")


async def test_magic_with_class_filter_combo(abot):
    dp = Dispatcher()

    @dp.message(F.chat.type == "private", Command("x") | Command("y"))
    async def h(message, command):
        return command.command

    assert await dp.feed_update(abot, make_message(1, "/y")) == "y"


async def test_startup_shutdown_hooks(abot, server):
    dp = Dispatcher()
    events = []

    @dp.startup()
    async def on_start(bot, dispatcher):
        events.append(("start", bot is abot))

    @dp.shutdown()
    def on_stop():
        events.append(("stop",))

    server.queue("getMe", {"ok": True, "result": {"id": 1, "username": "t_bot"}})

    @dp.message()
    async def h(message):
        await dp.stop_polling()

    server.queue("getUpdates", {"ok": True, "result": [make_message(1, "x")]})
    await asyncio.wait_for(dp.start_polling(abot, polling_timeout=0, close_bot_session=False), 5)
    assert events == [("start", True), ("stop",)]


async def test_async_polling_offset_and_errors(abot, server, monkeypatch):
    dp = Dispatcher()
    got = []

    real_sleep = asyncio.sleep

    async def fast_sleep(s):
        await real_sleep(0)

    monkeypatch.setattr("chaapar.dispatcher.dispatcher.asyncio.sleep", fast_sleep)

    @dp.message()
    async def h(message):
        got.append(message.text)
        if len(got) == 3:
            await dp.stop_polling()

    server.queue("getUpdates",
                 {"ok": True, "result": {"cleared": True, "resume_from": 10}},
                 {"ok": True, "result": [make_message(11, "a"), make_message(12, "b")]},
                 {"ok": False, "error_code": 500, "description": "Internal server error"},
                 {"ok": True, "result": [make_message(13, "c")]})
    await asyncio.wait_for(dp.start_polling(abot, polling_timeout=0, skip_updates=True,
                                            close_bot_session=False), 5)
    assert got == ["a", "b", "c"]
    offsets = [r["params"].get("offset") for r in server.requests if r["method"] == "getUpdates"]
    assert offsets[:4] == ["-1", "10", "12", "12"]


async def test_polling_requires_async_bot(bot):
    with pytest.raises(TypeError):
        await Dispatcher().start_polling(bot)


async def test_webhook_feed_secret(abot):
    dp = Dispatcher()

    @dp.message()
    async def h(message):
        return message.text

    body = json.dumps({"update_id": 1, "message": {"message_id": 1, "from": {"id": 5},
                                                   "chat": {"id": 1}, "text": "سلام"}}).encode()
    assert await dp.feed_webhook_update(abot, body, {"X-Chaapar-Secret": "s"}, secret_token="s") == "سلام"
    with pytest.raises(PermissionError):
        await dp.feed_webhook_update(abot, body, {"X-Chaapar-Secret": "wrong"}, secret_token="s")


# ------------------------------------------------------------- sync world
def test_sync_bot_with_sync_handlers(bot, server):
    dp = Dispatcher()

    @dp.message(Command("start"))
    def start(message, state):
        state.set_state(Form.name)
        sent = message.answer("name?")
        assert sent.message_id == 1000  # sync bot returns the result directly

    @dp.message(Form.name)
    def name(message, state):
        state.update_data(name=message.text)
        state.clear()
        message.answer(f"hi {message.text}")

    dp.feed_update_sync(bot, make_message(1, "/start"))
    dp.feed_update_sync(bot, make_message(2, "Sara"))
    assert sent_texts(server) == ["name?", "hi Sara"]


def test_sync_polling(bot, server):
    dp = Dispatcher()
    got = []

    @dp.message()
    def h(message):
        got.append(message.text)
        if len(got) == 2:
            dp.stop()

    server.queue("getMe", {"ok": True, "result": {"id": 1, "username": "t_bot"}})
    server.queue("getUpdates", {"ok": True, "result": [make_message(1, "a")]},
                 {"ok": True, "result": [make_message(2, "b")]})
    t = threading.Thread(target=dp.run_polling, args=(bot,), kwargs={"polling_timeout": 0, "close_bot_session": False})
    t.start()
    t.join(5)
    assert not t.is_alive()
    assert got == ["a", "b"]


def test_sync_polling_workers(server):
    b = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    dp = Dispatcher()
    got = []
    lock = threading.Lock()

    @dp.message()
    def h(message):
        with lock:
            got.append(message.text)
            if len(got) == 3:
                dp.stop()

    server.queue("getUpdates", {"ok": True, "result": [make_message(i, str(i)) for i in range(1, 4)]})
    t = threading.Thread(target=dp.run_polling, args=(b,), kwargs={"polling_timeout": 0, "workers": 3})
    t.start()
    t.join(5)
    assert sorted(got) == ["1", "2", "3"]


def test_json_storage_persists(tmp_path, bot):
    path = str(tmp_path / "fsm.json")
    dp = Dispatcher(storage=JSONFileStorage(path))
    ctx = dp.fsm_context(bot, 1, 5)
    ctx.set_state(Form.age)
    ctx.update_data(name="Ali")
    dp2 = Dispatcher(storage=JSONFileStorage(path))
    ctx2 = dp2.fsm_context(bot, 1, 5)
    assert ctx2.get_state() == "Form:age" and ctx2.get_data() == {"name": "Ali"}
    assert ctx2.previous() == "Form:name"


def test_wsgi_webhook(bot, server):
    dp = Dispatcher()
    done = threading.Event()

    @dp.message()
    def h(message):
        message.answer("pong")
        done.set()

    app = make_wsgi_app(dp, bot, secret_token="s", path="/hook")
    body = json.dumps(make_message(1, "ping")).encode()

    def call(secret, path="/hook"):
        status = {}
        env = {"PATH_INFO": path, "REQUEST_METHOD": "POST", "CONTENT_LENGTH": str(len(body)),
               "wsgi.input": io.BytesIO(body), "HTTP_X_CHAAPAR_SECRET": secret}
        app(env, lambda s, h: status.setdefault("s", s))
        return status["s"]

    assert call("bad").startswith("401")
    assert call("s", "/other").startswith("404")
    assert call("s").startswith("200")
    assert done.wait(5)
    app.executor.shutdown(wait=True)
    assert "pong" in sent_texts(server)
