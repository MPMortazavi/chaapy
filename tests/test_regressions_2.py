"""Regression tests for bugs found in the second review."""
import ast
import asyncio
import importlib.util
import json
import os
import pathlib
import re
import threading

import httpx
import pytest

from chaapar import AsyncBot, Bot, Dispatcher, F, Router
from chaapar.dispatcher import UNHANDLED, CancelHandler
from chaapar.exceptions import Forbidden, TooManyRequests, Unauthorized, error_from_response
from chaapar.filters import StateFilter
from chaapar.fsm import JSONFileStorage, State, StatesGroup, StorageKey
from chaapar.fsm.context import _find_group
from chaapar.types import ReplyKeyboardMarkup
from chaapar.types.keyboards import KeyboardButton
from tests.conftest import TOKEN, FakeServer, make_callback, make_message

ROOT = pathlib.Path(__file__).resolve().parent.parent


# --------------------------------------------------------------- dispatcher
async def test_outer_middleware_data_does_not_leak_to_sibling_router(abot):
    dp = Dispatcher()
    a, b = Router(name="a"), Router(name="b")
    dp.include_routers(a, b)

    async def mw(handler, event, data):
        data["secret"] = "from-a"
        return await handler(event, data)

    a.message.outer_middleware(mw)

    @a.message(F.text == "never")
    async def ha(message):
        return "a"

    @b.message()
    async def hb(message, secret="none"):
        return secret

    assert await dp.feed_update(abot, make_message()) == "none"


async def test_dispatcher_outer_middleware_data_still_reaches_sub_routers_and_errors(abot):
    dp = Dispatcher()
    child = Router()
    dp.include_router(child)

    async def mw(handler, event, data):
        data["db"] = "DB"
        return await handler(event, data)

    dp.message.outer_middleware(mw)

    @child.message()
    async def boom(message, db):
        raise ValueError(db)

    @dp.errors()
    async def on_error(event, exception):
        return f"handled {exception}"

    assert await dp.feed_update(abot, make_message()) == "handled DB"


async def test_cancel_handler_in_error_handler_does_not_escape(abot):
    dp = Dispatcher()

    @dp.message()
    async def boom(message):
        raise ValueError("x")

    @dp.errors()
    async def on_error(event):
        raise CancelHandler

    assert await dp.feed_update(abot, make_message()) is UNHANDLED


async def test_async_polling_survives_malformed_update(abot, server):
    dp = Dispatcher()
    got = []

    @dp.message()
    async def h(message):
        got.append(message.message_id)

    server.queue("getUpdates", {"ok": True, "result": [
        make_message(1), {"update_id": 2, "message": {"message_id": 2}}, None, make_message(3)]})

    task = asyncio.create_task(dp.start_polling(abot, polling_timeout=0, handle_as_tasks=False,
                                                close_bot_session=False))
    for _ in range(200):
        if len([r for r in server.requests if r["method"] == "getUpdates"]) >= 2:
            break
        await asyncio.sleep(0.01)
    await dp.stop_polling()
    await asyncio.wait_for(task, 5)
    assert got == [1, 3]
    offsets = [r["params"].get("offset") for r in server.requests if r["method"] == "getUpdates"]
    assert offsets[1] == "3"  # the offset moved past the malformed update


def test_get_updates_keeps_malformed_update_without_event(bot, server):
    server.queue("getUpdates", {"ok": True, "result": [
        {"update_id": 7, "callback_query": {"id": "7", "message": {"message_id": 1}}},
        {"no_id": True},
        make_message(8),
    ]})
    updates = bot.get_updates()
    assert [u.update_id for u in updates] == [7, 8]
    assert updates[0].event is None and "callback_query" in updates[0].extra
    assert updates[1].message.text == "hi"


async def test_shutdown_hooks_not_run_when_startup_never_ran(abot, server):
    dp = Dispatcher()
    events = []
    dp.startup(lambda: events.append("start"))
    dp.shutdown(lambda: events.append("stop"))
    server.queue("getMe", {"ok": False, "error_code": 401, "description": "Unauthorized: invalid bot token"})
    with pytest.raises(Unauthorized):
        await dp.start_polling(abot, close_bot_session=False)
    assert events == []


def test_sync_shutdown_hooks_not_run_when_startup_never_ran(bot, server):
    dp = Dispatcher()
    events = []
    dp.startup(lambda: events.append("start"))
    dp.shutdown(lambda: events.append("stop"))
    server.queue("getMe", {"ok": False, "error_code": 401, "description": "Unauthorized: invalid bot token"})
    with pytest.raises(Unauthorized):
        dp.run_polling(bot, close_bot_session=False)
    assert events == []


# ------------------------------------------------------------------- client
def test_retry_after_header_used_when_parameters_missing(server, monkeypatch):
    slept = []
    monkeypatch.setattr("chaapar.client.sync_bot.time.sleep", slept.append)
    bot = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    server.queue("sendMessage",
                 httpx.Response(429, json={"ok": False, "error_code": 429, "description": "Too Many Requests"},
                                headers={"Retry-After": "7"}),
                 httpx.Response(429, text="slow down", headers={"Retry-After": "3"}))
    assert bot.send_message(1, "x").message_id == 1000
    assert slept == [7, 3]


async def test_async_retry_after_header_and_max_retry_after(server, monkeypatch):
    slept = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr("chaapar.client.async_bot.asyncio.sleep", fake_sleep)
    bot = AsyncBot(TOKEN, client=httpx.AsyncClient(transport=httpx.MockTransport(server.handler)),
                   max_retry_after=60)
    server.queue("getMe", httpx.Response(429, json={"ok": False, "error_code": 429}, headers={"Retry-After": "5"}))
    await bot.get_me()
    server.queue("getMe", httpx.Response(429, json={"ok": False, "error_code": 429}, headers={"Retry-After": "3600"}))
    with pytest.raises(TooManyRequests) as e:
        await bot.get_me()
    assert e.value.retry_after == 3600
    assert slept == [5]
    await bot.close()


def test_error_parameters_are_robust():
    e = error_from_response("m", {"ok": False, "error_code": 429, "parameters": {"retry_after": "14.5"}})
    assert isinstance(e, TooManyRequests) and e.retry_after == 15
    e = error_from_response("m", {"ok": False, "error_code": 403, "parameters": ["x"]})
    assert isinstance(e, Forbidden) and e.bot_banned is False and e.parameters == {}
    e = error_from_response("m", {"ok": False, "error_code": "oops"}, 404)
    assert e.error_code == 404


# ---------------------------------------------------------------------- FSM
def test_json_storage_rejects_unserialisable_data_without_poisoning(tmp_path):
    path = tmp_path / "fsm.json"
    s = JSONFileStorage(str(path))
    key, other = StorageKey(1, 2, 3), StorageKey(1, 4, 4)
    with pytest.raises(TypeError):
        s.set_data(key, {"obj": object()})
    assert s.get_data(key) == {}
    s.set_state(other, "Form:name")  # later saves still work
    assert JSONFileStorage(str(path)).get_state(other) == "Form:name"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["fsm.json"]  # no stale temp file


def test_json_storage_memory_matches_disk(tmp_path):
    path = str(tmp_path / "fsm.json")
    s = JSONFileStorage(path)
    key = StorageKey(1, -100, 5)
    s.set_data(key, {"نام": "پارسا", 1: (2, 3)})
    assert s.get_data(key) == {"نام": "پارسا", "1": [2, 3]}
    assert JSONFileStorage(path).get_data(key) == s.get_data(key)
    assert "پارسا" in pathlib.Path(path).read_text(encoding="utf-8")


def test_json_storage_two_instances_same_path(tmp_path):
    path = str(tmp_path / "fsm.json")
    a, b = JSONFileStorage(path), JSONFileStorage(path)
    errors = []

    def work(storage, n):
        try:
            for i in range(50):
                storage.set_state(StorageKey(1, n, i), f"S:{i}")
        except Exception as exc:  # pragma: no cover - the bug
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(a, 1)), threading.Thread(target=work, args=(b, 2))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["fsm.json"]


def test_nested_states_groups_get_parent_prefix():
    class Shop(StatesGroup):
        start = State()

        class Edit(StatesGroup):
            field = State()

    class Profile(StatesGroup):
        class Edit(StatesGroup):
            field = State()

            class Deep(StatesGroup):
                x = State()

    class Custom(StatesGroup):
        class Named(StatesGroup):
            __group_name__ = "named"
            y = State()

    assert Shop.Edit.field.state == "Shop.Edit:field"
    assert Profile.Edit.field.state == "Profile.Edit:field"
    assert Profile.Edit.Deep.x.state == "Profile.Edit.Deep:x"
    assert Custom.Named.y.state == "named:y"
    assert Shop.__all_states_names__ == ("Shop:start", "Shop.Edit:field")
    assert not StateFilter(Shop.Edit)(None, raw_state=Profile.Edit.field.state)
    assert _find_group("Profile.Edit:field") is Profile.Edit


# -------------------------------------------------------------------- types
def test_reply_keyboard_plain_strings_serialised_as_buttons(bot, server):
    markup = ReplyKeyboardMarkup(keyboard=[["بله", KeyboardButton("خیر")], [{"text": "📍", "request_location": True}]],
                                 resize_keyboard=True)
    assert markup.to_dict()["keyboard"] == [[{"text": "بله"}, {"text": "خیر"}],
                                            [{"text": "📍", "request_location": True}]]
    bot.send_message(1, "x", reply_markup=markup)
    sent = json.loads(server.last("sendMessage")["params"]["reply_markup"])
    assert sent == {"keyboard": [[{"text": "بله"}, {"text": "خیر"}], [{"text": "📍", "request_location": True}]],
                    "resize_keyboard": True}


# --------------------------------------------------------- README / examples
def _load_example(name):
    spec = importlib.util.spec_from_file_location(f"example_{name}", ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readme_snippets_run_with_their_own_imports(server):
    """Every README snippet compiles; those without top-level await/blocking calls run."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    assert len(blocks) > 10
    bot = AsyncBot(TOKEN, client=httpx.AsyncClient(transport=httpx.MockTransport(server.handler)))
    executed = 0
    for block in blocks:
        compile(block, "README", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        try:
            code = compile(block, "README", "exec")
        except SyntaxError:  # top-level ``await message.answer(...)`` fragments
            continue
        if any(x in block for x in ("run_polling", "run_app", "with Bot(")):
            continue
        # only user-provided placeholders are predefined; library names must be imported
        namespace = {"dp": Dispatcher(), "bot": bot, "my_db": object(), "config": {}, "SECRET": "s"}
        exec(code, namespace)
        executed += 1
    assert executed >= 8


async def test_examples_shop_and_fsm_flows(abot, server, monkeypatch):
    monkeypatch.setenv("CHAAPAR_TOKEN", TOKEN)
    shop = _load_example("shop_callbacks")
    await shop.dp.feed_update(abot, make_message(1, "/shop"))
    markup = json.loads(server.last("sendMessage")["params"]["reply_markup"])
    await shop.dp.feed_update(abot, make_callback(2, markup["inline_keyboard"][0][0]["callback_data"]))
    assert "کتاب" in server.last("editMessage")["params"]["text"]

    form = _load_example("fsm_form")
    for i, text in enumerate(["/register", "پارسا", "abc", "15", "تهران"]):
        await form.dp.feed_update(abot, make_message(10 + i, text))
    assert server.last("sendMessage")["params"]["text"].startswith("ثبت شد ✅\nپارسا، 15 ساله از تهران")
