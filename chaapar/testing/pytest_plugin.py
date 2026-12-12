"""Optional pytest fixtures for chaapar bots.

Enable them in your ``conftest.py``::

    pytest_plugins = ["chaapar.testing.pytest_plugin"]

Fixtures:

* ``mock_bot`` -- a fresh :class:`~chaapar.testing.MockBot`.
* ``async_mock_bot`` -- a fresh :class:`~chaapar.testing.AsyncMockBot`.
* ``update_factory`` -- an :class:`~chaapar.testing.UpdateFactory`.
* ``bot_tester`` -- ``bot_tester(dp, **options)`` returns a :class:`~chaapar.testing.BotTester`.
* ``async_bot_tester`` -- ``async_bot_tester(dp, **options)`` returns an
  :class:`~chaapar.testing.AsyncBotTester` (use it from ``async def`` tests, e.g. with
  pytest-asyncio or anyio; creating the tester itself needs no event loop).

This module imports pytest; ``chaapar.testing`` itself does not.
"""
from __future__ import annotations

from typing import Any, Callable

import pytest

from . import AsyncBotTester, AsyncMockBot, BotTester, MockBot, UpdateFactory


@pytest.fixture
def mock_bot() -> MockBot:
    return MockBot()


@pytest.fixture
def async_mock_bot() -> AsyncMockBot:
    return AsyncMockBot()


@pytest.fixture
def update_factory() -> UpdateFactory:
    return UpdateFactory()


@pytest.fixture
def bot_tester() -> Callable[..., BotTester]:
    def make(dispatcher: Any, bot: Any = None, **options: Any) -> BotTester:
        return BotTester(dispatcher, bot, **options)
    return make


@pytest.fixture
def async_bot_tester() -> Callable[..., AsyncBotTester]:
    def make(dispatcher: Any, bot: Any = None, **options: Any) -> AsyncBotTester:
        return AsyncBotTester(dispatcher, bot, **options)
    return make
