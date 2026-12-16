"""getChatBannedMembers and unbanChatMember ``was_banned`` (Chaapar Bot API v4.48.2).

Payloads are the examples of the Chaapar Bot API documentation.
"""
import datetime as dt

import pytest

from chaapar.exceptions import BadRequest, Forbidden
from chaapar.testing import AsyncMockBot, BotTester, MockBot
from chaapar.types import BanResult, BannedMember, Chat, ChatBannedMembers, User

DOC_BANNED = {
    "ok": True,
    "result": {
        "chat_id": 123,
        "total": 1,
        "offset": 0,
        "limit": 50,
        "has_more": False,
        "members": [
            {
                "user": {"id": 5, "username": "spammer", "name": "Spammer", "is_bot": False},
                "banned_by": {"id": 42, "username": "my_bot", "name": "My Bot"},
                "banned_at": 1765880000,
            }
        ],
    },
}

DOC_UNBAN = {"ok": True, "result": {"chat_id": 123, "user_id": 5, "banned": False, "was_banned": True}}


# ----------------------------------------------------------------- parsing
def test_parse_doc_sample():
    page = ChatBannedMembers.from_dict(DOC_BANNED["result"])
    assert (page.chat_id, page.total, page.offset, page.limit, page.has_more) == (123, 1, 0, 50, False)
    assert page.next_offset is None
    assert len(page.members) == 1
    member = page.members[0]
    assert isinstance(member, BannedMember)
    assert isinstance(member.user, User) and member.user.is_bot is False
    assert member.user_id == 5 and member.user.mention == "@spammer"
    assert member.banned_by == User(id=42, username="my_bot", name="My Bot")
    assert member.banned_by.is_bot is None
    assert member.banned_at == 1765880000
    assert member.banned_at_time == dt.datetime.fromtimestamp(1765880000, tz=dt.timezone.utc)
    assert [m.user.id for m in page] == [5]
    assert page.to_dict() == DOC_BANNED["result"]


def test_parse_old_ban_and_missing_fields():
    page = ChatBannedMembers.from_dict({
        "chat_id": 1, "has_more": True, "offset": 10, "limit": 2,
        "members": [{"user": {"id": 7, "username": None, "name": "x", "is_bot": True},
                     "banned_by": None, "banned_at": 1}, {"user": {"id": 8}}],
        "new_field": 1,
    })
    assert page.members[0].banned_by is None and page.members[0].user.is_bot is True
    assert page.members[1].banned_at is None and page.members[1].banned_at_time is None
    assert page.total == 2  # falls back to the page size
    assert page.next_offset == 12
    assert page.extra == {"new_field": 1}
    empty = ChatBannedMembers.from_dict({"chat_id": 1, "members": None})
    assert empty.members == [] and empty.total == 0 and empty.has_more is False


def test_ban_result_was_banned():
    assert BanResult.from_dict(DOC_UNBAN["result"]).was_banned is True
    assert BanResult.from_dict({"chat_id": 1, "user_id": 2, "banned": True}).was_banned is None


# ----------------------------------------------------------------- real client
def test_sync_get_chat_banned_members(bot, server):
    server.queue("getChatBannedMembers", DOC_BANNED)
    page = bot.get_chat_banned_members(123, limit=50)
    assert server.last()["method"] == "getChatBannedMembers"
    assert server.last()["params"] == {"chat_id": "123", "limit": "50"}
    assert isinstance(page, ChatBannedMembers) and page.members[0].user.username == "spammer"
    # bound objects: the user can be unbanned through the bot
    assert page.members[0].user.bot is bot


def test_sync_offset_and_defaults(bot, server):
    server.queue("getChatBannedMembers", DOC_BANNED)
    bot.get_chat_banned_members(123)
    assert server.last()["params"] == {"chat_id": "123"}
    server.queue("getChatBannedMembers", DOC_BANNED)
    bot.get_chat_banned_members(123, offset=0, limit=200)
    assert server.last()["params"] == {"chat_id": "123", "offset": "0", "limit": "200"}


def test_sync_unban_was_banned(bot, server):
    server.queue("unbanChatMember", DOC_UNBAN)
    result = bot.unban_chat_member(123, 5)
    assert result.banned is False and result.was_banned is True


def test_sync_errors(bot, server):
    server.queue("getChatBannedMembers", {"ok": False, "error_code": 400,
                                          "description": 'Parameter "limit" must be between 1 and 200'})
    with pytest.raises(BadRequest):
        bot.get_chat_banned_members(123, limit=500)
    server.queue("getChatBannedMembers", {"ok": False, "error_code": 403,
                                          "description": "Bot needs the can_restrict_members admin right in this chat"})
    with pytest.raises(Forbidden):
        bot.get_chat_banned_members(123)


async def test_async_get_chat_banned_members(abot, server):
    server.queue("getChatBannedMembers", DOC_BANNED)
    page = await abot.get_chat_banned_members(123, offset=5, limit=50)
    assert server.last()["params"] == {"chat_id": "123", "offset": "5", "limit": "50"}
    assert page.total == 1 and page.members[0].banned_by.id == 42
    server.queue("unbanChatMember", DOC_UNBAN)
    assert (await abot.unban_chat_member(123, 5)).was_banned is True


def test_chat_shortcut(bot, server):
    chat = Chat(id=123, type="group").as_(bot)
    server.queue("getChatBannedMembers", DOC_BANNED)
    page = chat.get_banned(limit=50)
    assert server.last()["params"] == {"chat_id": "123", "limit": "50"}
    assert page.total == 1


# ----------------------------------------------------------------- mock bots
def test_mock_ban_list_newest_first_and_unban():
    bot = MockBot()
    bot.add_user(5, "spammer", "Spammer")
    bot.add_banned(-100, 9, banned_by=None, banned_at=1000)  # old data
    bot.ban_chat_member(-100, 5)
    bot.ban_chat_member(-100, 6)
    page = bot.get_chat_banned_members(-100)
    assert [m.user.id for m in page.members] == [6, 5, 9]
    assert (page.total, page.offset, page.limit, page.has_more) == (3, 0, 100, False)
    first = page.members[1]
    assert first.user == User(id=5, username="spammer", name="Spammer", is_bot=False)
    assert first.banned_by == User(id=bot.id, username="test_bot", name="Test Bot")
    assert "is_bot" not in first.banned_by.to_dict()
    assert page.members[2].banned_by is None and page.members[2].banned_at == 1000
    assert bot.is_banned(-100, 5)

    assert bot.unban_chat_member(-100, 5).was_banned is True
    assert bot.unban_chat_member(-100, 5).was_banned is False  # unbanning again also succeeds
    assert bot.unban_chat_member(-100, 77).was_banned is False
    assert not bot.is_banned(-100, 5)
    assert [m.user.id for m in bot.get_chat_banned_members(-100).members] == [6, 9]
    assert bot.get_chat_banned_members(-200).members == []


def test_mock_ban_again_keeps_first_ban():
    bot = MockBot()
    bot.add_banned(1, 5, banned_at=1000)
    assert bot.ban_chat_member(1, 5).banned is True
    assert bot.get_chat_banned_members(1).members[0].banned_at == 1000
    bot.add_banned(1, 6, banned_by=User(id=9, username="admin", name="Admin", is_bot=False))
    assert bot.get_chat_banned_members(1).members[0].banned_by == User(id=9, username="admin", name="Admin")


def test_mock_pagination():
    bot = MockBot()
    for user_id in range(1, 6):
        bot.add_banned(1, user_id, banned_at=1000 + user_id)
    page = bot.get_chat_banned_members(1, limit=2)
    assert [m.user.id for m in page] == [5, 4] and page.has_more and page.next_offset == 2
    page = bot.get_chat_banned_members(1, offset=page.next_offset, limit=2)
    assert [m.user.id for m in page] == [3, 2] and page.has_more
    page = bot.get_chat_banned_members(1, offset=4, limit=2)
    assert [m.user.id for m in page] == [1] and not page.has_more and page.next_offset is None
    page = bot.get_chat_banned_members(1, offset=10)
    assert page.members == [] and page.total == 5 and not page.has_more


@pytest.mark.parametrize("limit", [0, 201, -1])
def test_mock_limit_errors(limit):
    bot = MockBot()
    with pytest.raises(BadRequest, match="between 1 and 200"):
        bot.get_chat_banned_members(1, limit=limit)
    assert bot.get_chat_banned_members(1, limit=200).limit == 200
    assert bot.get_chat_banned_members(1, limit=1).limit == 1


def test_mock_chat_id_required_and_queued_403():
    bot = MockBot()
    with pytest.raises(BadRequest, match="chat_id"):
        bot.call("getChatBannedMembers")
    bot.queue_error("getChatBannedMembers", 403, "Bot is not a member of this chat")
    with pytest.raises(Forbidden):
        bot.get_chat_banned_members(1)


def test_mock_without_validation_clamps_limit():
    bot = MockBot(validate=False)
    assert bot.get_chat_banned_members(1, limit=500).limit == 200


async def test_async_mock():
    bot = AsyncMockBot()
    await bot.ban_chat_member(1, 5)
    page = await bot.get_chat_banned_members(1)
    assert [m.user.id for m in page] == [5]
    assert page.members[0].banned_at_time is not None
    assert (await bot.unban_chat_member(1, 5)).was_banned is True
    assert (await bot.get_chat_banned_members(1)).total == 0


def test_tester_remembers_senders():
    from chaapar import Dispatcher

    dp = Dispatcher()

    @dp.message()
    def ban(message):
        message.bot.ban_chat_member(message.chat.id, message.from_user.id)

    tester = BotTester(dp)
    tester.send_text("spam", user_id=5, chat_id=-100, chat_type="group")
    page = tester.bot.get_chat_banned_members(-100)
    assert page.members[0].user.id == 5
    assert page.members[0].user.username is not None
