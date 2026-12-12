import re

import pytest

from chaapar import Dispatcher, F, Router
from chaapar.filters import Command, CommandStart
from chaapar.types import BotCommand
from chaapar.utils import collect_commands, setup_auto_commands
from chaapar.testing import AsyncBotTester, BotTester


def _dp():
    dp = Dispatcher()

    @dp.message(CommandStart(description="شروع ربات"))
    def start(message): ...

    @dp.message(Command("help", "h", description="راهنما"))   # "h" is an alias
    def help_(message): ...

    @dp.message(Command("secret"))                            # no description: private
    def secret(message): ...

    shop = dp.include_router(Router(name="shop"))

    @shop.message(Command("Shop") & F.text, flags={"description": "فروشگاه"})
    def shop_(message): ...

    @shop.message(Command("help", description="another"))     # duplicate: first wins
    def help2(message): ...

    @shop.message(Command(re.compile(r"item_\d+"), description="regex is skipped"))
    def item(message): ...

    @shop.message(Command("bang", prefix="!", description="no slash prefix"))
    def bang(message): ...

    @shop.message(~Command("neg", description="negated"))
    def neg(message): ...
    return dp


def test_collect_commands_order_aliases_duplicates_and_flags():
    commands = collect_commands(_dp(), extra=[("about", "درباره ما"), BotCommand("start", "dup")])
    assert [(c.command, c.description) for c in commands] == [
        ("start", "شروع ربات"), ("help", "راهنما"), ("shop", "فروشگاه"), ("about", "درباره ما"),
    ]


@pytest.mark.parametrize("command,description,message", [
    ("1bad", "valid text", "a-z"),
    ("ok", "ab", "3-64"),
    ("ok", "x" * 65, "3-64"),
    ("سلام", "توضیح", "a-z"),
])
def test_invalid_commands_raise_clearly(command, description, message):
    dp = Dispatcher()
    dp.message.register(lambda m: None, Command(command, description=description))
    with pytest.raises(ValueError, match=message):
        collect_commands(dp)


def test_more_than_twenty_raises():
    dp = Dispatcher()
    for i in range(21):
        dp.message.register(lambda m: None, Command(f"c{i}", description="desc"))
    with pytest.raises(ValueError, match="at most 20"):
        collect_commands(dp)


def test_persian_description_length_counts_characters():
    dp = Dispatcher()
    dp.message.register(lambda m: None, Command("fa", description="ب" * 64))  # 128 bytes, 64 chars
    assert collect_commands(dp)[0].description == "ب" * 64


def test_setup_auto_commands_sync_publishes_once_on_startup():
    dp = _dp()
    hook = setup_auto_commands(dp, extra=[("about", "درباره ما")])
    assert setup_auto_commands(dp) is hook          # idempotent
    tester = BotTester(dp)
    tester.startup()
    calls = tester.calls_of("setMyCommands")
    assert len(calls) == 1
    assert tester.calls[0].method == "getMyCommands"          # read before replacing
    assert [c["command"] for c in calls[0].params["commands"]] == ["start", "help", "shop", "about"]
    assert [c["command"] for c in tester.bot.commands] == ["start", "help", "shop", "about"]


async def test_setup_auto_commands_async_and_empty_list():
    dp = Dispatcher()

    @dp.message(Command("x"))
    async def x(message): ...

    setup_auto_commands(dp)
    tester = AsyncBotTester(dp)
    await tester.startup()
    assert tester.calls_of("setMyCommands", "deleteMyCommands") == []  # nothing to publish

    dp2 = Dispatcher()
    setup_auto_commands(dp2, delete_if_empty=True)
    tester2 = AsyncBotTester(dp2)
    await tester2.startup()
    assert [c.method for c in tester2.calls] == ["getMyCommands"]  # already empty: nothing to delete
    tester2.bot.commands = [{"command": "old", "description": "old one"}]
    await tester2.startup()
    assert [c.method for c in tester2.calls][-2:] == ["getMyCommands", "deleteMyCommands"]


def test_api_error_is_logged_not_raised(caplog):
    dp = _dp()
    setup_auto_commands(dp)
    tester = BotTester(dp)
    tester.bot.queue_error("setMyCommands", 500, "Internal error")
    tester.startup()  # does not raise
    assert "Could not publish" in caplog.text


def test_handlers_registered_after_setup_are_included():
    dp = Dispatcher()
    setup_auto_commands(dp)

    @dp.message(Command("late", description="ثبت بعدی"))
    def late(message): ...

    tester = BotTester(dp)
    tester.startup()
    assert tester.bot.commands == [{"command": "late", "description": "ثبت بعدی"}]


def test_unchanged_list_is_not_rewritten():
    dp = _dp()
    setup_auto_commands(dp)
    tester = BotTester(dp)
    tester.startup()
    tester.startup()                                    # second start: same list on the server
    assert len(tester.calls_of("setMyCommands")) == 1
    tester.bot.commands[0]["description"] = "changed elsewhere"
    tester.startup()
    assert len(tester.calls_of("setMyCommands")) == 2


def test_read_failure_still_publishes(caplog):
    dp = _dp()
    setup_auto_commands(dp)
    tester = BotTester(dp)
    tester.bot.queue_error("getMyCommands", 500, "Internal error")
    tester.startup()
    assert len(tester.calls_of("setMyCommands")) == 1 and "Could not read" in caplog.text
