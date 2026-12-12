from chaapar.filters import (
    FromUser, HasLink, HasMention, InChat, IsChannel, IsCommand, IsDocument,
    IsEdited, IsForwarded, IsGroup, IsPhoto, IsPrivate, IsReply, IsText,
)
from chaapar.types import Update
from tests.conftest import make_callback, make_message


def msg(text="hi", **kw):
    return Update.from_dict(make_message(text=text, **kw)).message


def cb(**kw):
    return Update.from_dict(make_callback(**kw)).callback_query


def test_chat_type_presets():
    assert IsPrivate()(msg())
    assert not IsGroup()(msg())
    assert IsGroup()(msg(chat_type="group"))
    assert IsChannel()(msg(chat_type="channel"))
    assert IsPrivate()(cb())


def test_content_presets():
    assert IsText()(msg())
    assert IsPhoto()(msg(text=None, photo="p1"))
    assert IsDocument()(msg(text=None, document="d1"))
    assert not IsPhoto()(msg())
    assert IsCommand()(msg("/start"))
    assert not IsCommand()(msg("start"))


def test_message_properties():
    assert IsReply()(msg(reply_to=3))
    assert not IsReply()(msg())
    assert not IsReply()(msg(reply_to=0))  # real server sends 0
    assert msg(reply_to=0).reply_to is None
    assert IsForwarded()(msg(forward_from={"id": 9}))
    assert IsEdited()(msg(edited_at="2026-12-13T00:00:00Z"))
    assert not IsEdited()(msg())


def test_link_and_mention():
    assert HasLink()(msg("see https://chaapar.ir/x now")) == {"links": ["https://chaapar.ir/x"]}
    assert HasLink()(msg("go to docs.chaapar.ir"))
    assert HasLink()(msg("no links here")) is False
    assert HasMention()(msg("hi @parsa_dev and @bot1")) == {"mentions": ["parsa_dev", "bot1"]}
    assert HasMention()(msg("mail a@b.com")) is False


def test_from_user_and_in_chat():
    assert FromUser(5)(msg())
    assert FromUser([1, 2, 5])(msg())
    assert FromUser("@U")(msg())
    assert not FromUser(6, "other")(msg())
    assert FromUser(5)(cb())
    assert InChat(1)(msg())
    assert InChat(1)(cb())
    assert not InChat(2)(msg())


def test_combination():
    f = IsPrivate() & FromUser(5) & ~HasLink()
    import asyncio
    from chaapar.filters.base import run_filter
    assert asyncio.run(run_filter(f, msg("hello"), {})) is True
    assert asyncio.run(run_filter(f, msg("www.x.com"), {})) is False
