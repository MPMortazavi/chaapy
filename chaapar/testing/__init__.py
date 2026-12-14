"""Test your bot offline, without a token or network.

>>> from chaapar.testing import BotTester
>>> tester = BotTester(dp)                 # dp: your Dispatcher (sync handlers)
>>> result = tester.send_text("/start")
>>> result.text                            # what the bot answered
>>> tester.get_state()                     # FSM state of the test user

* :class:`MockBot` / :class:`AsyncMockBot`: bots that record every API call and
  answer with the documented result shapes (or queued responses / errors).
* :class:`UpdateFactory`: builds raw updates (text, command, photo, document,
  video, voice, audio, album, location, edited message, callback query, channel
  post, inline query) for private chats, groups or channels, with file objects
  (``photo_file``, ``document_file``...).
* Files: mock bots answer ``getFile``, ``download`` and sends by ``file_id`` / URL;
  ``add_file()`` or ``tester.send_photo(content=...)`` sets what a download returns.
* :class:`BotTester` / :class:`AsyncBotTester`: feed updates through a Dispatcher
  and inspect what the bot sent and the FSM state.
* ``chaapar.testing.pytest_plugin``: optional pytest fixtures (imports pytest only there).
"""
from .factory import UpdateFactory, as_channel_post
from .mock_bot import DEFAULT_BOT_ID, MESSAGE_METHODS, AsyncMockBot, CallRecord, MockBot, MockBotMixin
from .tester import AsyncBotTester, BotTester, FeedResult

__all__ = [
    "MockBot", "AsyncMockBot", "MockBotMixin", "CallRecord", "MESSAGE_METHODS", "DEFAULT_BOT_ID",
    "UpdateFactory", "as_channel_post", "BotTester", "AsyncBotTester", "FeedResult",
]
