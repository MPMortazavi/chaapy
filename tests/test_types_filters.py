import re
from typing import Optional

import pytest

from chaapar import F, InlineKeyboardBuilder, ReplyKeyboardBuilder
from chaapar.filters import (
    CallbackData,
    ChatTypeFilter,
    Command,
    CommandStart,
    ContentTypeFilter,
    Regexp,
    Text,
)
from chaapar.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
    Update,
)
from chaapar.utils import inline_keyboard, remove_keyboard
from tests.conftest import make_callback, make_message


def msg(text="hi", **kw) -> Message:
    return Update.from_dict(make_message(text=text, **kw)).message


# ---------------------------------------------------------------- types
def test_update_parsing_and_unknown_fields():
    upd = Update.from_dict({**make_message(text="سلام", location={"lat": 35.7, "lng": 51.4},
                                           forward_from={"id": 9, "chat_id": 2, "message_id": 3},
                                           brand_new_field=1)})
    m = upd.message
    assert m.location.latitude == 35.7
    assert m.forward_from.chat_id == 2 and m.is_forwarded
    assert m.extra == {"brand_new_field": 1}
    assert upd.event_type == "message" and upd.from_user.id == 5 and upd.chat.id == 1
    assert m.content_type == "location"
    assert upd.to_dict()["message"]["from"]["id"] == 5


def test_callback_parsing():
    upd = Update.from_dict(make_callback(data="buy"))
    assert isinstance(upd.callback_query, CallbackQuery)
    assert upd.callback_query.id == "1" and upd.chat.id == 1
    assert upd.event_type == "callback_query"


def test_encrypted_message():
    m = msg(text=None, text_encrypted=True)
    assert m.content_type == "encrypted"


def test_unbound_shortcut_raises():
    with pytest.raises(RuntimeError):
        msg().answer("x")


def test_message_command_helpers():
    m = msg("/start@my_bot ref_1 extra")
    assert m.is_command and m.get_command(pure=True) == "start" and m.get_args() == "ref_1 extra"


def test_markup_from_dict_roundtrip():
    data = {"keyboard": [["بله", {"text": "📍", "request_location": True}]], "resize_keyboard": True}
    mk = ReplyKeyboardMarkup.from_dict(data)
    assert mk.to_dict() == {"keyboard": [[{"text": "بله"}, {"text": "📍", "request_location": True}]],
                            "resize_keyboard": True}
    with pytest.raises(ValueError):
        InlineKeyboardButton("x")
    with pytest.raises(ValueError):
        InlineKeyboardButton("x", url="https://a", callback_data="b")


# ---------------------------------------------------------------- keyboards
def test_inline_builder():
    kb = InlineKeyboardBuilder()
    for i in range(5):
        kb.button(text=str(i), callback_data=f"n{i}")
    kb.button(text="site", url="https://example.com")
    kb.button(text="code", copy="CHAAPAR-20")
    kb.adjust(3, 2)
    mk = kb.as_markup()
    assert [len(r) for r in mk.inline_keyboard] == [3, 2, 2]
    assert mk.inline_keyboard[2][1].copy == "CHAAPAR-20"


def test_inline_builder_limits():
    kb = InlineKeyboardBuilder()
    kb.button(text="x", callback_data="a" * 65)
    with pytest.raises(ValueError):
        kb.as_markup()
    kb = InlineKeyboardBuilder()
    for i in range(9):
        kb.row(InlineKeyboardButton(str(i), callback_data="x"))
    with pytest.raises(ValueError):
        kb.as_markup()


def test_reply_builder_and_helpers():
    kb = ReplyKeyboardBuilder()
    kb.button(text="بله").button(text="خیر").button(text="📍", request_location=True)
    kb.adjust(2)
    mk = kb.as_markup(one_time_keyboard=True, input_field_placeholder="یکی را بزنید")
    assert [len(r) for r in mk.keyboard] == [2, 1] and mk.resize_keyboard
    assert remove_keyboard().to_dict() == {"remove_keyboard": True}
    ik = inline_keyboard([[("Yes", "yes"), ("Site", "https://e.com")]])
    assert ik.inline_keyboard[0][1].url == "https://e.com"


def test_builder_accepts_callback_data_object():
    class Item(CallbackData, prefix="it"):
        id: int

    kb = InlineKeyboardBuilder().button(text="a", callback_data=Item(id=3))
    assert kb.as_markup().inline_keyboard[0][0].callback_data == "it:3"


# ---------------------------------------------------------------- magic filter
def test_magic_filter():
    m = msg("Hello World", chat_type="group")
    assert (F.text == "Hello World").check(m)
    assert not (F.text == "x").check(m)
    assert (F.text.startswith("Hel")).check(m)
    assert (F.text.lower().contains("world")).check(m)
    assert (F.chat.type.in_({"group", "channel"})).check(m)
    assert (F.text.len() > 5).check(m)
    assert ((F.text.len() > 5) & ~F.photo).check(m)
    assert ((F.photo) | (F.text == "Hello World")).check(m)
    assert not F.photo.check(m)
    assert not F.location.lat.check(m)  # None in chain -> False, no exception
    assert (F.from_user.id == 5).check(m)
    assert (F.text != "x").check(m)
    assert (F.text.func(str.istitle)).check(m)
    res = F.text.regexp(r"(\w+) (\w+)").as_("match").check(m)
    assert res["match"].group(2) == "World"
    with pytest.raises(TypeError):
        bool(F.text)


def test_magic_filter_on_callback():
    q = Update.from_dict(make_callback(data="buy_12")).callback_query
    assert (F.data == "buy_12").check(q)
    assert F.data.regexp(r"buy_(\d+)").check(q)
    assert (F.message.chat.id == 1).check(q)


# ---------------------------------------------------------------- filters
def test_command_filter():
    f = Command("start", "help")
    res = f(msg("/start ref_123"))
    assert res["command"].command == "start" and res["command"].args == "ref_123"
    assert f(msg("/HELP"))
    assert not f(msg("/other"))
    assert not f(msg("start"))
    assert f(msg("/start@MyBot"), bot_username="mybot")
    assert not f(msg("/start@other_bot"), bot_username="mybot")
    assert Command("start", ignore_mention=True)(msg("/start@other_bot"), bot_username="mybot")
    r = Command(re.compile(r"item_(\d+)"))(msg("/item_42"))
    assert r["command"].regexp_match.group(1) == "42"
    assert Command("a", prefix="!/")(msg("!a"))


def test_command_start_deep_link():
    assert CommandStart()(msg("/start"))
    assert not CommandStart(deep_link=True)(msg("/start"))
    r = CommandStart(deep_link_pattern=r"ref_(\d+)")(msg("/start ref_7"))
    assert r["command"].regexp_match.group(1) == "7"


def test_text_regexp_chattype_content():
    assert Text("hi")(msg("hi"))
    assert Text(["HI"], ignore_case=True)(msg("hi"))
    assert Text(startswith="buy_")(Update.from_dict(make_callback(data="buy_1")).callback_query)
    assert not Text(contains="zzz")(msg("hi"))
    assert Regexp(r"\d+")(msg("a12"))["match"].group() == "12"
    assert ChatTypeFilter("private")(msg())
    assert not ChatTypeFilter("group")(msg())
    assert ContentTypeFilter("text")(msg())


def test_callback_data_factory():
    class Product(CallbackData, prefix="prod"):
        id: int
        action: str
        qty: Optional[int] = None
        gift: bool = False

    p = Product(id=12, action="buy", gift=True)
    packed = p.pack()
    assert packed == "prod:12:buy::1"
    assert Product.unpack(packed) == p
    q = Update.from_dict(make_callback(data=packed)).callback_query
    assert Product.filter(action="buy")(q)["callback_data"].id == 12
    assert not Product.filter(action="sell")(q)
    assert Product.filter(action={"buy", "sell"})(q)
    assert not Product.filter()(Update.from_dict(make_callback(data="other:1")).callback_query)
    with pytest.raises(ValueError):
        Product(id=1, action="a:b").pack()
    with pytest.raises(ValueError):
        Product(id=1, action="x" * 70).pack()
