"""Regression tests for bugs found in the code review."""
import functools
import io
import json
import threading

import pytest

from chaapar import Dispatcher, F, Router, ThrottlingMiddleware
from chaapar.dispatcher import UNHANDLED
from chaapar.filters import CallbackData
from chaapar.filters.base import call_with_data, run_filter
from chaapar.types import Update
from chaapar.webhook import make_wsgi_app
from tests.conftest import make_callback, make_message


# --------------------------------------------------------------- middlewares
async def test_outer_middleware_wraps_sub_router_handlers(abot):
    dp = Dispatcher()
    child = Router()
    dp.include_router(child)
    order = []

    async def outer(handler, event, data):
        order.append("outer:before")
        data["db"] = "DB"
        result = await handler(event, data)
        order.append("outer:after")
        return result

    dp.message.outer_middleware(outer)

    @child.message()
    async def h(message, db):
        order.append(f"handler:{db}")
        return "ok"

    assert await dp.feed_update(abot, make_message()) == "ok"
    assert order == ["outer:before", "handler:DB", "outer:after"]


async def test_inner_middleware_inherited_by_sub_routers(abot):
    dp = Dispatcher()
    child = Router()
    grandchild = Router()
    dp.include_router(child)
    child.include_router(grandchild)
    order = []

    def mw(name):
        async def inner(handler, event, data):
            order.append(name)
            return await handler(event, data)
        return inner

    dp.message.middleware(mw("dp"))
    child.message.middleware(mw("child"))
    grandchild.message.middleware(mw("grandchild"))

    @grandchild.message()
    async def h(message):
        order.append("handler")

    await dp.feed_update(abot, make_message())
    assert order == ["dp", "child", "grandchild", "handler"]


async def test_router_filter_also_guards_sub_routers(abot):
    dp = Dispatcher()
    admin = Router(name="admin")
    admin_tools = Router(name="admin_tools")
    admin.include_router(admin_tools)
    dp.include_router(admin)
    admin.message.filter(F.from_user.id == 1)

    @admin_tools.message()
    async def secret(message):
        return "secret"

    assert await dp.feed_update(abot, make_message(user_id=2)) is UNHANDLED
    assert await dp.feed_update(abot, make_message(user_id=1)) == "secret"


async def test_throttled_event_does_not_fall_through_to_other_routers(abot):
    dp = Dispatcher()
    other = Router()
    dp.include_router(other)
    dp.message.middleware(ThrottlingMiddleware(limit=1, period=100))
    hits = []

    @dp.message()
    async def first(message):
        hits.append("first")

    @other.message()
    async def fallback(message):
        hits.append("fallback")

    await dp.feed_update(abot, make_message(1))
    assert await dp.feed_update(abot, make_message(2)) is UNHANDLED
    assert hits == ["first"]


async def test_throttling_applies_to_sub_router_handlers(abot):
    dp = Dispatcher()
    child = Router()
    dp.include_router(child)
    dp.message.middleware(ThrottlingMiddleware(limit=1, period=100))
    hits = []

    @child.message()
    async def h(message):
        hits.append(1)

    for i in range(3):
        await dp.feed_update(abot, make_message(i + 1))
    assert hits == [1]


# ------------------------------------------------------------------- filters
def test_signature_cache_distinguishes_partials():
    def f1(event, a):
        return ("f1", a)

    def f2(event, b):
        return ("f2", b)

    data = {"a": 1, "b": 2}
    assert call_with_data(functools.partial(f1), None, data) == ("f1", 1)
    assert call_with_data(functools.partial(f2), None, data) == ("f2", 2)


async def test_magic_alias_survives_and_or():
    msg = Update.from_dict(make_message(1, "order_12")).message
    alias_last = (F.chat.type == "private") & F.text.regexp(r"order_(\d+)").as_("match")
    alias_first = F.text.regexp(r"order_(\d+)").as_("match") & (F.chat.type == "private")
    alias_or = (F.text == "x") | F.text.regexp(r"order_(\d+)").as_("match")
    for flt in (alias_last, alias_first, alias_or):
        res = await run_filter(flt, msg, {})
        assert isinstance(res, dict) and res["match"].group(1) == "12"
    assert not await run_filter((F.chat.type == "group") & F.text.regexp("order").as_("m"), msg, {})


async def test_magic_alias_injected_into_handler(abot):
    dp = Dispatcher()

    @dp.message((F.chat.type == "private") & F.text.regexp(r"^order_(\d+)$").as_("match"))
    async def order(message, match):
        return match.group(1)

    assert await dp.feed_update(abot, make_message(1, "order_7")) == "7"


class Item(CallbackData, prefix="item"):
    id: int


async def test_callback_data_filter_is_composable():
    q = Update.from_dict(make_callback(data="item:5", user_id=9)).callback_query
    flt = Item.filter() & (F.from_user.id == 9)
    res = await run_filter(flt, q, {})
    assert res["callback_data"].id == 5
    assert not await run_filter(Item.filter() & (F.from_user.id == 1), q, {})
    assert await run_filter(~Item.filter(), Update.from_dict(make_callback(data="x")).callback_query, {})


# ------------------------------------------------------------------- webhook
def test_webhook_secret_non_ascii_does_not_crash():
    assert Dispatcher.check_webhook_secret({"X-Chaapar-Secret": "\xe9t\xe9"}, "abc") is False
    assert Dispatcher.check_webhook_secret({"x-chaapar-secret": "رمز"}, "رمز") is True


def _wsgi_call(app, body: bytes, secret: str):
    status = {}
    env = {"PATH_INFO": "/hook", "REQUEST_METHOD": "POST", "CONTENT_LENGTH": str(len(body)),
           "wsgi.input": io.BytesIO(body), "HTTP_X_CHAAPAR_SECRET": secret}
    app(env, lambda s, h: status.setdefault("s", s))
    return status["s"]


def test_wsgi_non_ascii_secret_and_bad_payload(bot, server):
    dp = Dispatcher()
    done = threading.Event()

    @dp.message()
    def h(message):
        done.set()

    app = make_wsgi_app(dp, bot, secret_token="رمز", path="/hook")
    body = json.dumps(make_message(1, "ping")).encode()
    # PEP 3333 servers hand header values over latin-1 decoded
    as_wsgi = "رمز".encode("utf-8").decode("latin-1")
    assert _wsgi_call(app, body, "\xff\xfe").startswith("401")  # no TypeError -> 500
    assert _wsgi_call(app, b"[1, 2]", as_wsgi).startswith("400")
    assert _wsgi_call(app, body, as_wsgi).startswith("200")
    assert done.wait(5)
    app.executor.shutdown(wait=True)


def test_wsgi_prepares_once_before_processing(bot, server):
    dp = Dispatcher()
    seen = []
    lock = threading.Lock()

    @dp.message()
    def h(message, bot_username):
        with lock:
            seen.append(bot_username)

    server.queue("getMe", {"ok": True, "result": {"id": 123456, "username": "my_bot", "name": "B"}})
    app = make_wsgi_app(dp, bot, path="/hook", workers=4)
    for i in range(8):
        body = json.dumps(make_message(i + 1, "x")).encode()
        assert _wsgi_call(app, body, "").startswith("200")
    app.executor.shutdown(wait=True)
    assert seen == ["my_bot"] * 8
    assert len([r for r in server.requests if r["method"] == "getMe"]) == 1


async def test_aiohttp_rejects_non_object_body(abot):
    pytest.importorskip("aiohttp")
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from chaapar.webhook.aiohttp_server import SimpleRequestHandler

    app = web.Application()
    SimpleRequestHandler(Dispatcher(), abot).register(app, path="/hook")
    async with TestClient(TestServer(app)) as client:
        r = await client.post("/hook", data="[1]", headers={"Content-Type": "application/json"})
        assert r.status == 400
        r = await client.post("/hook", data="not json")
        assert r.status == 400


# ------------------------------------------------------------------- uploads
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


def test_send_photo_from_nameless_stream(bot, server):
    bot.send_photo(1, io.BytesIO(PNG))
    body = server.last("sendPhoto")["params"]["_multipart"]
    assert b'filename="photo.png"' in body and b"image/png" in body


async def test_send_photo_from_nameless_stream_async(abot, server):
    await abot.send_photo(1, io.BytesIO(PNG))
    assert b'filename="photo.png"' in server.last("sendPhoto")["params"]["_multipart"]


def test_send_document_from_nameless_stream(bot, server):
    with pytest.raises(ValueError):
        bot.send_document(1, io.BytesIO(b"%PDF-1.4"))
    bot.send_document(1, io.BytesIO(b"%PDF-1.4"), document_name="report.pdf")
    body = server.last("sendDocument")["params"]["_multipart"]
    assert b'filename="report.pdf"' in body


def test_send_document_from_named_file(bot, server, tmp_path):
    p = tmp_path / "data.csv"
    p.write_bytes(b"a,b\n1,2\n")
    with open(p, "rb") as f:
        bot.send_document(1, f)
    assert b'filename="data.csv"' in server.last("sendDocument")["params"]["_multipart"]
