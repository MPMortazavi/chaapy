import asyncio

import pytest

aiohttp = pytest.importorskip("aiohttp")
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from chaapar import Dispatcher  # noqa: E402
from chaapar.webhook.aiohttp_server import SimpleRequestHandler  # noqa: E402
from tests.conftest import make_message  # noqa: E402


async def test_aiohttp_handler(abot, server):
    dp = Dispatcher()
    done = asyncio.Event()

    @dp.message()
    async def h(message):
        await message.answer("pong")
        done.set()

    app = web.Application()
    SimpleRequestHandler(dp, abot, secret_token="s").register(app, path="/hook")
    async with TestClient(TestServer(app)) as client:
        r = await client.post("/hook", json=make_message(1, "ping"), headers={"X-Chaapar-Secret": "bad"})
        assert r.status == 401
        r = await client.post("/hook", json=make_message(1, "ping"), headers={"X-Chaapar-Secret": "s"})
        assert r.status == 200 and (await r.json()) == {"ok": True}
        await asyncio.wait_for(done.wait(), 5)
    assert server.last("sendMessage")["params"]["text"] == "pong"
