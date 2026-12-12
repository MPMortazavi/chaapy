import pytest

from chaapar import Dispatcher, ThrottlingMiddleware
from chaapar.dispatcher import UNHANDLED
from chaapar.filters import Command
from tests.conftest import make_callback, make_message


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def setup(**kw):
    clock = Clock()
    dp = Dispatcher()
    mw = ThrottlingMiddleware(clock=clock, **kw)
    dp.message.middleware(mw)
    dp.callback_query.middleware(mw)
    hits = []

    @dp.message(Command("free"), flags={"throttling": False})
    async def free(message):
        hits.append("free")

    @dp.message(Command("slow"), flags={"throttling": (1, 10)})
    async def slow(message):
        hits.append("slow")

    @dp.message()
    async def any_(message):
        hits.append("msg")

    @dp.callback_query()
    async def cb(query):
        hits.append("cb")

    return dp, clock, hits


async def test_limit_and_window(abot, server):
    dp, clock, hits = setup(limit=2, period=1, notify="slow down {retry_after}")
    for i in range(4):
        await dp.feed_update(abot, make_message(update_id=i + 1))
    assert hits == ["msg", "msg"]
    sends = [r for r in server.requests if r["method"] == "sendMessage"]
    assert len(sends) == 1 and sends[0]["params"]["text"].startswith("slow down")
    clock.t += 1.01
    await dp.feed_update(abot, make_message(update_id=9))
    assert hits == ["msg", "msg", "msg"]


async def test_per_user_and_exempt(abot):
    dp, clock, hits = setup(limit=1, period=5, exempt=[7])
    await dp.feed_update(abot, make_message(user_id=5))
    assert await dp.feed_update(abot, make_message(user_id=5)) is UNHANDLED
    await dp.feed_update(abot, make_message(user_id=6))
    for _ in range(3):
        await dp.feed_update(abot, make_message(user_id=7))
    assert hits == ["msg", "msg", "msg", "msg", "msg"]


async def test_flags(abot):
    dp, clock, hits = setup(limit=1, period=5)
    for _ in range(3):
        await dp.feed_update(abot, make_message(text="/free"))
    await dp.feed_update(abot, make_message(text="/slow"))
    await dp.feed_update(abot, make_message(text="/slow"))
    clock.t += 6
    await dp.feed_update(abot, make_message(text="/slow"))
    assert hits == ["free", "free", "free", "slow"]
    clock.t += 5
    await dp.feed_update(abot, make_message(text="/slow"))
    assert hits[-1] == "slow"


async def test_callbacks_always_answered(abot, server):
    dp, clock, hits = setup(limit=1, period=5, notify="wait")
    for i in range(3):
        await dp.feed_update(abot, make_callback(update_id=i + 1))
    assert hits == ["cb"]
    answers = [r for r in server.requests if r["method"] == "answerCallbackQuery"]
    assert len(answers) == 2
    assert answers[0]["params"].get("text") == "wait"
    assert not answers[1]["params"].get("text")


async def test_custom_key_and_hook(abot):
    seen = []
    dp, clock, hits = setup(limit=1, period=5, key="chat",
                            on_throttled=lambda e, d, r: seen.append(round(r)))
    await dp.feed_update(abot, make_message(user_id=1, chat_id=50))
    await dp.feed_update(abot, make_message(user_id=2, chat_id=50))
    assert hits == ["msg"] and seen == [5]


def test_bad_args():
    with pytest.raises(ValueError):
        ThrottlingMiddleware(limit=0)
