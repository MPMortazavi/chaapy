import pytest

from chaapar import Dispatcher
from chaapar.exceptions import Forbidden, TooManyRequests
from chaapar.filters import ExceptionTypeFilter
from chaapar.testing import AsyncBotTester, AsyncMockBot, BotTester, MockBot
from chaapar.utils import ErrorReporter


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _boom_dp(reporter, exc_factory=lambda text: ValueError(f"bad input: {text}"), asynchronous=False):
    dp = Dispatcher()
    reporter.setup(dp)
    if asynchronous:
        @dp.message()
        async def boom(message):
            raise exc_factory(message.text)
    else:
        @dp.message()
        def boom(message):
            raise exc_factory(message.text)
    return dp


def test_unhandled_error_is_reported_to_every_admin_and_still_raised():
    tester = BotTester(_boom_dp(ErrorReporter([111, 222])))
    with pytest.raises(ValueError):
        tester.send_text("سلام دنیا")
    reports = tester.calls_of("sendMessage")
    assert [r.chat_id for r in reports] == [111, 222]
    text = reports[0].text
    assert text.startswith("⚠️ خطا در ربات\nValueError: bad input: سلام دنیا")
    assert "کاربر: 5 @user" in text and "چت: 5" in text and "متن: سلام دنیا" in text
    assert "Traceback (most recent call last)" in text and "in boom" in text


async def test_async_reporter():
    tester = AsyncBotTester(_boom_dp(ErrorReporter(111), asynchronous=True))
    with pytest.raises(ValueError):
        await tester.send_text("x")
    assert tester.last_call("sendMessage").chat_id == 111


def test_handled_errors_are_not_reported_by_default():
    reporter = ErrorReporter(111)
    dp = _boom_dp(reporter)

    @dp.errors()
    def on_error(event, exception):
        return "handled"

    tester = BotTester(dp)
    assert tester.send_text("x").result == "handled"
    assert tester.calls_of("sendMessage") == []
    reporter.report_handled = True
    tester.send_text("y")
    assert len(tester.calls_of("sendMessage")) == 1


def test_failing_error_handler_is_reported():
    dp = _boom_dp(ErrorReporter(111))

    @dp.errors()
    def on_error(event):
        raise KeyError("handler broke")

    tester = BotTester(dp)
    with pytest.raises(KeyError):
        tester.send_text("x")
    assert "KeyError" in tester.last_call("sendMessage").text


def test_dedup_and_repeat_count():
    clock = Clock()
    tester = BotTester(_boom_dp(ErrorReporter(111, dedup_period=60, clock=clock)))
    for _ in range(3):
        with pytest.raises(ValueError):
            tester.send_text("x")
    assert len(tester.calls_of("sendMessage")) == 1          # same type + line: once
    clock.now += 61
    with pytest.raises(ValueError):
        tester.send_text("x")
    reports = tester.calls_of("sendMessage")
    assert len(reports) == 2 and "(+2 خطای مشابه گزارش‌نشده)" in reports[1].text


def test_per_minute_cap():
    clock = Clock()
    reporter = ErrorReporter(111, dedup_period=0, max_per_minute=2, clock=clock)
    bot = MockBot()
    for i in range(5):
        try:
            raise RuntimeError(f"e{i}")
        except RuntimeError as exc:
            reporter.report(bot, exc)
    assert len(bot.calls) == 2
    clock.now += 60
    try:
        raise RuntimeError("later")
    except RuntimeError as exc:
        assert reporter.report(bot, exc) is True
    assert "(+3 خطای مشابه گزارش‌نشده)" in bot.last_call().text


def test_ignore_and_length_limit():
    reporter = ErrorReporter(111, ignore=[Forbidden], max_length=500)
    bot = MockBot()
    assert reporter.report(bot, Forbidden("sendMessage", 403, "blocked")) is False
    try:
        def deep(n):
            if n == 0:
                raise ValueError("ج" * 3000)
            deep(n - 1)
        deep(30)
    except ValueError as exc:
        assert reporter.report(bot, exc) is True
    text = bot.last_call().text
    assert len(text) <= 500 and "ValueError" in text and "…" in text
    assert text.rstrip().endswith('raise ValueError("ج" * 3000)')  # keeps the end of the traceback


def test_full_size_report_fits_4000_chars():
    reporter = ErrorReporter(111)
    bot = MockBot()  # validate=True rejects > 4000 chars
    try:
        exec("def f(n):\n    if n: return f(n-1)\n    raise RuntimeError('x' * 5000)\nf(200)", {})
    except RuntimeError as exc:
        assert reporter.report(bot, exc) is True
    assert len(bot.last_call().text) <= 4000


def test_send_failure_never_raises(caplog):
    bot = MockBot()
    bot.queue_error("sendMessage", 403, "Forbidden")
    reporter = ErrorReporter([111, 222])
    assert reporter.report(bot, ValueError("x")) is True     # second admin got it
    assert "Could not send the error report to 111" in caplog.text
    bot.set_response("sendMessage", Forbidden("sendMessage", 403, "no"))
    assert reporter.report(bot, KeyError("y")) is False


async def test_async_manual_report_and_separate_bot():
    admin_bot = AsyncMockBot(bot_id=9)
    reporter = ErrorReporter(111, bot=admin_bot)
    assert await reporter.report(AsyncMockBot(), ValueError("x")) is True
    assert admin_bot.last_call("sendMessage").chat_id == 111


def test_requires_admin_ids():
    with pytest.raises(ValueError):
        ErrorReporter([])


def test_callback_query_report_shows_data():
    tester = BotTester(_boom_dp(ErrorReporter(111)))

    @tester.dp.callback_query()
    def cb(query):
        raise ValueError("cb")

    with pytest.raises(ValueError):
        tester.send_callback("buy:12")
    assert "داده: buy:12" in tester.last_call("sendMessage").text


def test_exception_filter_handler_and_reporter_together():
    dp = _boom_dp(ErrorReporter(111), exc_factory=lambda t: Forbidden("sendMessage", 403, "blocked"))

    @dp.errors(ExceptionTypeFilter(Forbidden))
    def forbidden(event):
        return True

    tester = BotTester(dp)
    assert tester.send_text("x").handled
    assert tester.calls_of("sendMessage") == []


def test_rate_limit_errors_are_never_reported():
    bot = MockBot()
    reporter = ErrorReporter(111, dedup_period=0)
    assert reporter.report(bot, TooManyRequests("sendMessage", 429, "Too Many Requests", {"retry_after": 5})) is False
    tester = BotTester(_boom_dp(ErrorReporter(111),
                                exc_factory=lambda t: TooManyRequests("sendMessage", 429, "limit", {})))
    with pytest.raises(TooManyRequests):
        tester.send_text("x")
    assert bot.calls == [] and tester.calls_of("sendMessage") == []
