"""Design fixes from the 0.3.0 review: throttling + SkipHandler, sync multi-bot polling."""
import threading
import time

import pytest

from chaapar import Dispatcher, Router, ThrottlingMiddleware
from chaapar.dispatcher import SkipHandler
from chaapar.exceptions import Unauthorized
from chaapar.fsm import MemoryStorage
from chaapar.testing import AsyncBotTester, BotTester, MockBot


# ---------------------------------------------------------------- throttling
def _skip_then_answer(dp, router=None):
    target = router or dp
    seen = []

    @dp.message()
    def first(message):
        seen.append("first")
        raise SkipHandler

    @target.message()
    def second(message):
        seen.append("second")
        message.answer("ok")

    return seen


def test_skip_handler_does_not_count_the_event_twice():
    dp = Dispatcher()
    dp.message.middleware(ThrottlingMiddleware(limit=2, period=60))
    seen = _skip_then_answer(dp)
    tester = BotTester(dp)
    assert tester.send_text("1").text == "ok"
    assert tester.send_text("2").text == "ok"      # before the fix this one was throttled
    assert not tester.send_text("3").handled        # the 3rd event really is over the limit
    assert seen == ["first", "second", "first", "second"]


def test_skip_handler_into_a_sub_router_counts_once():
    dp = Dispatcher()
    dp.message.middleware(ThrottlingMiddleware(limit=1, period=60))
    child = dp.include_router(Router(name="child"))
    _skip_then_answer(dp, child)
    tester = BotTester(dp)
    assert tester.send_text("1").text == "ok"
    assert not tester.send_text("2").handled


def test_per_handler_rules_still_count_separately():
    dp = Dispatcher()
    dp.message.middleware(ThrottlingMiddleware(limit=5, period=60))

    @dp.message(flags={"throttling": (1, 60)})
    def strict(message):
        raise SkipHandler

    @dp.message()
    def normal(message):
        message.answer("ok")

    tester = BotTester(dp)
    assert tester.send_text("1").text == "ok"
    # the strict handler's own rule is exhausted: the event is dropped there
    assert not tester.send_text("2").handled


async def test_async_skip_handler_counts_once():
    dp = Dispatcher()
    dp.message.middleware(ThrottlingMiddleware(limit=2, period=60))

    @dp.message()
    async def first(message):
        raise SkipHandler

    @dp.message()
    async def second(message):
        await message.answer("ok")

    tester = AsyncBotTester(dp)
    assert (await tester.send_text("1")).text == "ok"
    assert (await tester.send_text("2")).text == "ok"
    assert not (await tester.send_text("3")).handled


def test_refeeding_the_same_update_object_counts_again():
    dp = Dispatcher()
    dp.message.middleware(ThrottlingMiddleware(limit=1, period=60))

    @dp.message()
    def h(message):
        message.answer("ok")

    tester = BotTester(dp)
    update = tester.updates.text("x")
    assert tester.feed(update).handled
    assert not tester.feed(update).handled  # a new feed is a new event for the limiter


# ---------------------------------------------------------------- sync multi-bot polling
class TrackingStorage(MemoryStorage):
    def __init__(self):
        super().__init__()
        self.closed = 0
        self.alive_at_close = None

    def close(self):
        self.closed += 1
        self.alive_at_close = [t.name for t in threading.enumerate() if t.name.startswith("chaapar-poll-")]


def _slow_updates(params):
    time.sleep(0.02)
    return []


def _bots(n=2):
    bots = [MockBot(bot_id=100 + i, username=f"b{i}") for i in range(n)]
    for b in bots:
        b.set_response("getUpdates", _slow_updates)
    return bots


def test_unauthorized_in_one_thread_stops_all_and_is_raised():
    storage = TrackingStorage()
    dp = Dispatcher(storage=storage)
    events = []

    @dp.startup()
    def on_start(bots):
        events.append(("startup", tuple(b.id for b in bots)))

    @dp.shutdown()
    def on_stop(bots):
        events.append(("shutdown", tuple(b.id for b in bots)))

    good, bad = _bots()

    def revoked(params):
        time.sleep(0.05)
        raise Unauthorized("getUpdates", 401, "Unauthorized: invalid token")

    bad.set_response("getUpdates", revoked)
    with pytest.raises(Unauthorized):
        dp.run_polling(good, bad, polling_timeout=0)
    assert events == [("startup", (100, 101)), ("shutdown", (100, 101))]  # once each, all bots
    assert storage.closed == 1 and storage.alive_at_close == []  # closed after every thread ended
    assert len(good.calls_of("getUpdates")) >= 1
    assert dp._running is False


def test_invalid_token_before_start_runs_no_hooks():
    storage = TrackingStorage()
    dp = Dispatcher(storage=storage)
    events = []
    dp.startup.register(lambda: events.append("startup"))
    dp.shutdown.register(lambda: events.append("shutdown"))
    good, bad = _bots()
    bad.queue_error("getMe", 401, "Unauthorized")
    with pytest.raises(Unauthorized):
        dp.run_polling(good, bad)
    assert events == [] and storage.closed == 1


def test_stop_ends_every_thread_and_closes_storage_once():
    storage = TrackingStorage()
    dp = Dispatcher(storage=storage)
    bots = _bots(3)
    timer = threading.Timer(0.15, dp.stop)
    timer.start()
    dp.run_polling(*bots, polling_timeout=0)
    timer.join()
    assert storage.closed == 1 and storage.alive_at_close == []
    # polling can be started again afterwards
    timer = threading.Timer(0.05, dp.stop)
    timer.start()
    dp.run_polling(*bots, polling_timeout=0)
    assert storage.closed == 2


def test_multi_bot_threads_process_their_own_updates():
    dp = Dispatcher()
    seen = []
    lock = threading.Lock()

    @dp.message()
    def h(message, bot):
        with lock:
            seen.append((bot.id, message.text))
        if len(seen) == 2:
            dp.stop()

    a, b = _bots()
    a.queue_response("getUpdates", [{"update_id": 1, "message": {
        "message_id": 1, "chat": {"id": 1, "type": "private"}, "from": {"id": 1}, "text": "to a"}}])
    b.queue_response("getUpdates", [{"update_id": 1, "message": {
        "message_id": 1, "chat": {"id": 1, "type": "private"}, "from": {"id": 1}, "text": "to b"}}])
    dp.run_polling(a, b, polling_timeout=0)
    assert sorted(seen) == [(100, "to a"), (101, "to b")]


def test_running_twice_at_once_is_refused():
    dp = Dispatcher()
    dp._running = True
    with pytest.raises(RuntimeError):
        dp.run_polling(*_bots())
    with pytest.raises(RuntimeError):
        dp.run_polling(_bots(1)[0])
