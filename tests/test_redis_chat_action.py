import asyncio
import time

import pytest

from chaapar import ChatActionSender
from chaapar.fsm import StorageKey
from chaapar.fsm.redis import RedisStorage


class FakeRedis:
    def __init__(self):
        self.store, self.ttls = {}, {}

    def get(self, k):
        v = self.store.get(k)
        return v.encode() if isinstance(v, str) else v

    def set(self, k, v, ex=None):
        self.store[k] = v
        self.ttls[k] = ex

    def delete(self, k):
        self.store.pop(k, None)


class FakeAsyncRedis(FakeRedis):
    async def get(self, k):
        return FakeRedis.get(self, k)

    async def set(self, k, v, ex=None):
        FakeRedis.set(self, k, v, ex)

    async def delete(self, k):
        FakeRedis.delete(self, k)


KEY = StorageKey(1, 2, 3)


def test_redis_sync():
    r = FakeRedis()
    s = RedisStorage(r, state_ttl=60)
    assert s.get_state(KEY) is None and s.get_data(KEY) == {}
    s.set_state(KEY, "Form:name")
    s.set_data(KEY, {"name": "پارسا", "n": 1})
    assert s.get_state(KEY) == "Form:name"
    assert s.get_data(KEY) == {"name": "پارسا", "n": 1}
    assert r.ttls["fsm:1:2:3:state"] == 60 and r.ttls["fsm:1:2:3:data"] is None
    s.set_state(KEY, None)
    s.set_data(KEY, {})
    assert r.store == {}


async def test_redis_async():
    s = RedisStorage(aredis=FakeAsyncRedis(), prefix="bot")
    await s.aset_state(KEY, "A:b")
    await s.aset_data(KEY, {"x": [1, 2]})
    assert await s.aget_state(KEY) == "A:b"
    assert await s.aget_data(KEY) == {"x": [1, 2]}
    assert "bot:1:2:3:state" in s.aredis.store


def test_redis_requires_target():
    with pytest.raises(ValueError):
        RedisStorage()


def test_redis_lazy_export():
    from chaapar.fsm import RedisStorage as R
    assert R is RedisStorage


async def test_chat_action_async(abot, server):
    async with ChatActionSender.typing(abot, chat_id=7, interval=0.05):
        await asyncio.sleep(0.12)
    calls = [r for r in server.requests if r["method"] == "sendChatAction"]
    assert len(calls) >= 2
    assert calls[0]["params"]["action"] == "typing" and int(calls[0]["params"]["chat_id"]) == 7
    n = len(calls)
    await asyncio.sleep(0.1)
    assert len([r for r in server.requests if r["method"] == "sendChatAction"]) == n


def test_chat_action_sync(bot, server):
    with ChatActionSender(bot, chat_id=7, action="upload_photo", interval=0.05):
        time.sleep(0.12)
    calls = [r for r in server.requests if r["method"] == "sendChatAction"]
    assert len(calls) >= 2 and calls[0]["params"]["action"] == "upload_photo"


def test_chat_action_needs_target(bot):
    with pytest.raises(ValueError):
        ChatActionSender(bot)
