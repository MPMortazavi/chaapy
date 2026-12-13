"""Updates of one chat are processed in order; different chats run concurrently."""
import asyncio
import io
import json
import threading
import time

import httpx
import pytest

from chaapar import Bot, Dispatcher
from chaapar.dispatcher.ordering import AsyncChatSequencer, SyncChatSequencer, order_key, raw_order_key
from chaapar.filters import Command, StateFilter
from chaapar.fsm import State, StatesGroup
from chaapar.types import Update
from tests.conftest import TOKEN, make_callback, make_message


class Form(StatesGroup):
    name = State()


def _form_dispatcher(log, sync=False):
    """/start sets the state only after a slow step; the answer that follows must see it."""
    dp = Dispatcher()
    if sync:
        @dp.message(Command("start"))
        def start_sync(message, state):
            log.append("start:begin")
            time.sleep(0.05)
            state.set_state(Form.name)
            log.append("start:end")

        @dp.message(StateFilter(Form.name))
        def got_name_sync(message, state):
            log.append(f"name:{message.text}")
            state.clear()

        @dp.message()
        def fallback_sync(message):
            log.append(f"no-state:{message.text}")

        return dp

    @dp.message(Command("start"))
    async def start(message, state):
        log.append("start:begin")
        await asyncio.sleep(0.05)  # slow work before the state is set
        await state.set_state(Form.name)
        log.append("start:end")

    @dp.message(StateFilter(Form.name))
    async def got_name(message, state):
        log.append(f"name:{message.text}")
        await state.clear()

    @dp.message()
    async def fallback(message):
        log.append(f"no-state:{message.text}")

    return dp


async def test_same_chat_is_sequential_with_handle_as_tasks(abot, server):
    log = []
    dp = _form_dispatcher(log)
    server.queue("getMe", {"ok": True, "result": {"id": 1, "username": "t_bot"}})
    # both updates of chat 1 arrive in one getUpdates batch (a quick double send)
    server.queue("getUpdates", {"ok": True, "result": [make_message(1, "/start"), make_message(2, "Ali")]})

    async def stop_later():
        while "name:Ali" not in log and "no-state:Ali" not in log:
            await asyncio.sleep(0.01)
        await dp.stop_polling()

    stopper = asyncio.ensure_future(stop_later())
    await asyncio.wait_for(dp.start_polling(abot, polling_timeout=0, close_bot_session=False), 5)
    await stopper
    assert log == ["start:begin", "start:end", "name:Ali"]  # never "no-state:Ali"


async def test_different_chats_still_run_concurrently(abot, server):
    dp = Dispatcher()
    log = []
    slow_started = asyncio.Event()

    @dp.message()
    async def h(message):
        if message.text == "slow":
            slow_started.set()
            await asyncio.sleep(0.1)
        else:
            await slow_started.wait()
        log.append(f"{message.chat.id}:{message.text}")
        if len(log) == 3:
            await dp.stop_polling()

    server.queue("getMe", {"ok": True, "result": {"id": 1, "username": "t_bot"}})
    server.queue("getUpdates", {"ok": True, "result": [
        make_message(1, "slow", chat_id=1), make_message(2, "after-slow", chat_id=1),
        make_message(3, "fast", chat_id=2),
    ]})
    await asyncio.wait_for(dp.start_polling(abot, polling_timeout=0, close_bot_session=False), 5)
    # chat 2 did not wait for chat 1; chat 1 kept its order
    assert log == ["2:fast", "1:slow", "1:after-slow"]


async def test_async_sequencer_keeps_order_and_survives_errors():
    seq = AsyncChatSequencer()
    log = []

    def job(name, delay, fail=False):
        async def run():
            await asyncio.sleep(delay)
            log.append(name)
            if fail:
                raise RuntimeError("boom")
        return run

    seq.submit("a", job("a1", 0.03, fail=True))
    seq.submit("a", job("a2", 0))
    seq.submit("b", job("b1", 0.01))
    seq.submit(None, job("n1", 0))
    await seq.wait()
    assert log.index("a1") < log.index("a2") and log.index("b1") < log.index("a1")
    assert set(log) == {"a1", "a2", "b1", "n1"} and not seq._pending


def test_sync_sequencer_with_threads():
    from concurrent.futures import ThreadPoolExecutor
    log = []
    lock = threading.Lock()
    with ThreadPoolExecutor(4) as pool:
        seq = SyncChatSequencer(pool)
        for i in range(20):
            def job(i=i):
                time.sleep(0.002 * (i % 3))
                with lock:
                    log.append((i % 2, i))
            seq.submit(i % 2, job)
    for chat in (0, 1):
        order = [i for c, i in log if c == chat]
        assert order == sorted(order) and len(order) == 10


def test_sync_polling_workers_keep_chat_order(server):
    log = []
    dp = Dispatcher()

    @dp.message(Command("start"))
    def start(message, state):
        time.sleep(0.05)
        state.set_state(Form.name)
        log.append("start")

    @dp.message(StateFilter(Form.name))
    def got_name(message, state):
        log.append(f"name:{message.text}")
        state.clear()
        dp.stop()

    @dp.message()
    def fallback(message):
        log.append(f"no-state:{message.text}")
        dp.stop()

    b = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    server.queue("getUpdates", {"ok": True, "result": [make_message(1, "/start"), make_message(2, "Ali")]})
    t = threading.Thread(target=dp.run_polling, args=(b,), kwargs={"polling_timeout": 0, "workers": 4})
    t.start()
    t.join(5)
    assert not t.is_alive()
    assert log == ["start", "name:Ali"]


def test_order_keys():
    bot = Bot(TOKEN)
    msg = make_message(1, "x", chat_id=7, user_id=5)
    cb = make_callback(2, chat_id=8, user_id=5)
    assert order_key(bot, Update.from_dict(msg)) == raw_order_key(bot, msg) == (123456, "chat", 7)
    assert order_key(bot, Update.from_dict(cb)) == raw_order_key(bot, cb) == (123456, "chat", 8)
    assert raw_order_key(bot, {"update_id": 1}) is None and order_key(bot, Update(update_id=1)) is None


def test_wsgi_keeps_chat_order(bot, server):
    from chaapar.webhook.wsgi import make_wsgi_app
    log = []
    dp = _form_dispatcher(log, sync=True)
    server.queue("getMe", {"ok": True, "result": {"id": 123456, "username": "t_bot"}})
    app = make_wsgi_app(dp, bot, path="/hook", workers=4)

    def post(payload):
        body = json.dumps(payload).encode()
        env = {"PATH_INFO": "/hook", "REQUEST_METHOD": "POST", "CONTENT_LENGTH": str(len(body)),
               "wsgi.input": io.BytesIO(body)}
        return b"".join(app(env, lambda *a: None))

    assert post(make_message(1, "/start")) == b'{"ok":true}'
    post(make_message(2, "Ali"))
    app.executor.shutdown(wait=True)
    assert log == ["start:begin", "start:end", "name:Ali"]


async def test_aiohttp_webhook_keeps_chat_order(abot, server):
    pytest.importorskip("aiohttp")
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from chaapar.webhook.aiohttp_server import SimpleRequestHandler
    log = []
    dp = _form_dispatcher(log)
    app = web.Application()
    handler = SimpleRequestHandler(dp, abot)
    handler.register(app, path="/hook")
    async with TestClient(TestServer(app)) as client:
        await client.post("/hook", json=make_message(1, "/start"))
        await client.post("/hook", json=make_message(2, "Ali"))
        await asyncio.wait_for(handler._sequencer.wait(), 5)
    assert log == ["start:begin", "start:end", "name:Ali"]
