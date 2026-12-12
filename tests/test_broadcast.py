import asyncio
import threading
import time

import pytest

from chaapar.exceptions import BadRequest, Forbidden, TooManyRequests
from chaapar.testing import AsyncMockBot, MockBot
from chaapar.types import Message
from chaapar.utils import Broadcast, BroadcastProgress, broadcast


async def _run(value):
    if asyncio.iscoroutine(value):
        return await value
    return value


@pytest.fixture(params=["sync", "async"])
def any_bot(request):
    return MockBot() if request.param == "sync" else AsyncMockBot()


def _responder(forbidden=(), broken=(), limited=None, delay=0.0):
    """sendMessage answer per chat; ``limited``: {chat_id: [retry_after, ...]} 429s first."""
    limited = {k: list(v) for k, v in (limited or {}).items()}
    lock = threading.Lock()
    counter = iter(range(1, 10_000))

    def respond(params):
        if delay:
            time.sleep(delay)
        cid = params.get("chat_id", params.get("user_id"))
        with lock:
            queue = limited.get(cid)
            if queue:
                raise TooManyRequests("sendMessage", 429, "Too Many Requests",
                                      {"retry_after": queue.pop(0), "limit": "per_minute"})
            mid = next(counter)
        if cid in forbidden:
            raise Forbidden("sendMessage", 403, "Bot cannot send message: user has not started the bot")
        if cid in broken:
            raise BadRequest("sendMessage", 400, "chat not found")
        return {"message_id": mid, "chat_id": cid}
    return respond


async def test_results_per_chat_and_order(any_bot):
    any_bot.set_response("sendMessage", _responder(forbidden={2}, broken={4}))
    result = await _run(broadcast(any_bot, [1, 2, 3, 4, 5, 3, 1], "اطلاعیه 📢", rate=None, concurrency=3))
    assert list(result.results) == [1, 2, 3, 4, 5]          # input order, duplicates dropped
    assert result.ok == [1, 3, 5] and result.forbidden == [2] and result.failed == [4]
    assert result.not_sent == [] and result.completed and not result.cancelled
    assert isinstance(result.results[1].result, Message)
    assert isinstance(result.results[4].error, BadRequest)
    texts = {c.params["chat_id"]: c.params["text"] for c in any_bot.calls_of("sendMessage")}
    assert texts == {i: "اطلاعیه 📢" for i in range(1, 6)}
    assert "ok=3" in repr(result)


async def test_custom_send_and_user_id_target(any_bot):
    sent = await _run(broadcast(any_bot, [7, 8], "سلام", by="user_id", rate=None))
    assert sent.ok == [7, 8] and any_bot.calls[0].params == {"user_id": 7, "text": "سلام"}
    any_bot.reset_calls()
    photo = b"\x89PNG\r\n\x1a\nxx"
    result = await _run(broadcast(any_bot, [9], send=lambda bot, cid: bot.send_photo(cid, photo, caption="عکس")))
    assert result.ok == [9] and any_bot.last_call().method == "sendPhoto"


async def test_429_pauses_and_retries(any_bot):
    any_bot.set_response("sendMessage", _responder(limited={2: [1]}))
    started = time.monotonic()
    result = await _run(broadcast(any_bot, [1, 2, 3], "x", rate=None, concurrency=1))
    assert result.ok == [1, 2, 3]
    assert result.results[2].attempts == 2
    assert time.monotonic() - started >= 0.95                # waited retry_after


async def test_429_retries_are_limited(any_bot):
    any_bot.set_response("sendMessage", _responder(limited={1: [0, 0, 0]}))
    result = await _run(broadcast(any_bot, [1, 2], "x", rate=None, max_retries=2))
    assert result.failed == [1] and result.ok == [2]
    assert result.results[1].attempts == 3 and isinstance(result.results[1].error, TooManyRequests)


async def test_daily_limit_stops_the_broadcast(any_bot):
    def respond(params):
        if params["chat_id"] == 2:
            raise TooManyRequests("sendMessage", 429, "daily", {"retry_after": 3600, "limit": "daily"})
        return {"message_id": 1, "chat_id": params["chat_id"]}
    any_bot.set_response("sendMessage", respond)
    result = await _run(broadcast(any_bot, [1, 2, 3, 4], "x", rate=None, concurrency=1))
    assert result.ok == [1] and result.failed == [2] and result.not_sent == [3, 4]
    assert isinstance(result.stop_error, TooManyRequests) and not result.cancelled


async def test_long_wait_over_max_wait_stops(any_bot):
    any_bot.set_response("sendMessage", _responder(limited={1: [500]}))
    result = await _run(broadcast(any_bot, [1, 2], "x", rate=None, concurrency=1, max_wait=60))
    assert result.failed == [1] and result.not_sent == [2] and result.stop_error is not None


async def test_rate_is_respected(any_bot):
    started = time.monotonic()
    result = await _run(broadcast(any_bot, list(range(6)), "x", rate=20, concurrency=4))
    assert len(result.ok) == 6
    assert time.monotonic() - started >= 5 / 20 - 0.02      # 6 sends -> 5 gaps of 50 ms


async def test_progress_and_cancel_from_callback(any_bot):
    seen = []
    job = None

    def progress(p):
        seen.append((p.done, p.ok, p.total, p.remaining))
        if p.done >= 3:
            job.cancel()

    job = Broadcast(any_bot, range(10), "x", rate=None, concurrency=1, on_progress=progress, progress_interval=0)
    result = await _run(job.run())
    assert result.cancelled and job.cancelled
    assert result.ok == [0, 1, 2] and result.not_sent == list(range(3, 10))
    assert seen[0] == (1, 1, 10, 9) and seen[-1][0] == 3
    with pytest.raises(RuntimeError):
        job.run()


async def test_progress_interval_limits_calls_and_reports_final(any_bot):
    seen = []
    await _run(broadcast(any_bot, range(20), "x", rate=None, on_progress=lambda p: seen.append(p.done),
                         progress_interval=60))
    assert seen == [1, 20]  # the first finished chat, then the final report


async def test_async_progress_callback_and_errors_are_ignored():
    bot = AsyncMockBot()
    seen = []

    async def progress(p: BroadcastProgress):
        seen.append(p.done)
        raise RuntimeError("callback bug")

    result = await broadcast(bot, [1, 2], "x", rate=None, on_progress=progress, progress_interval=0)
    assert result.ok == [1, 2] and seen


def test_cancel_from_another_thread_sync():
    bot = MockBot()
    bot.set_response("sendMessage", _responder(delay=0.01))
    job = Broadcast(bot, range(200), "x", rate=None, concurrency=4)
    threading.Timer(0.05, job.cancel).start()
    result = job.run()
    assert result.cancelled and result.ok and result.not_sent
    assert len(result.ok) + len(result.not_sent) == 200


async def test_cancel_from_another_thread_async():
    bot = AsyncMockBot()
    job = Broadcast(bot, range(1000), "x", rate=50, concurrency=2)
    threading.Timer(0.1, job.cancel).start()
    started = time.monotonic()
    result = await job.run()
    assert time.monotonic() - started < 2
    assert result.cancelled and result.not_sent


async def test_task_cancellation_propagates():
    bot = AsyncMockBot()
    job = Broadcast(bot, range(1000), "x", rate=20)
    task = asyncio.ensure_future(job.run())
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert job.result.not_sent


def test_empty_and_validation():
    assert broadcast(MockBot(), [], "x").total == 0
    with pytest.raises(ValueError):
        Broadcast(MockBot(), [1])
    with pytest.raises(ValueError):
        Broadcast(MockBot(), [1], "x", send=lambda b, c: None)
    with pytest.raises(ValueError):
        Broadcast(MockBot(), [1], "x", by="username")
    with pytest.raises(ValueError):
        Broadcast(MockBot(), [1], "x", concurrency=0)
    with pytest.raises(ValueError):
        Broadcast(MockBot(), [1], "x", rate=0)


def test_async_send_with_sync_bot_is_an_error_per_chat():
    async def send(bot, cid):
        return None
    result = broadcast(MockBot(), [1], send=send)
    assert result.failed == [1] and isinstance(result.results[1].error, TypeError)


def test_validation_errors_are_collected():
    result = broadcast(MockBot(), [1, 2], "")  # MockBot rejects empty text like the server
    assert result.failed == [1, 2] and isinstance(result.results[1].error, BadRequest)


async def test_resume_with_skip_and_on_result(any_bot):
    any_bot.set_response("sendMessage", _responder(forbidden={3}))
    done = set()

    def save(r):
        done.add(r.chat_id)                                 # e.g. persist to a file / database
        if len(done) == 2:
            job.cancel()                                     # simulate an interrupted run

    job = Broadcast(any_bot, [1, 2, 3, 4, 5], "x", rate=None, concurrency=1, on_result=save)
    first = await _run(job.run())
    assert first.ok == [1, 2] and first.not_sent == [3, 4, 5] and done == {1, 2}

    any_bot.reset_calls()
    second = await _run(broadcast(any_bot, [1, 2, 3, 4, 5], "x", rate=None, skip=done, on_result=save))
    assert second.skipped == [1, 2] and second.ok == [4, 5] and second.forbidden == [3]
    assert sorted(c.params["chat_id"] for c in any_bot.calls_of("sendMessage")) == [3, 4, 5]
    assert second.completed and "skipped=2" in repr(second)
    assert second.results[3].attempts == 1                   # 403 is never retried


async def test_async_on_result_callback():
    bot = AsyncMockBot()
    seen = []

    async def save(r):
        seen.append((r.chat_id, r.status))

    await broadcast(bot, [1, 2], "x", rate=None, on_result=save)
    assert sorted(seen) == [(1, "ok"), (2, "ok")]
