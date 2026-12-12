"""Write sync/async logic once.

A helper that must work for both :class:`~chaapar.Bot` (calls return values) and
:class:`~chaapar.AsyncBot` (calls return awaitables) is written as a generator
that ``yield``\\ s every call result: ``value = yield bot.send_message(...)``.
:func:`drive` then runs it either blocking (sync) or as a coroutine (async), so
the same public method returns a value for a sync bot and an awaitable for an
async bot, exactly like the bot methods themselves.
"""
from __future__ import annotations

import inspect
from typing import Any, Generator

Steps = Generator[Any, Any, Any]


def run_sync(gen: Steps) -> Any:
    try:
        value = next(gen)
        while True:
            if inspect.isawaitable(value):
                close = getattr(value, "close", None)
                if callable(close):  # avoid "coroutine was never awaited" warnings
                    close()
                err = TypeError(
                    "an async function or AsyncBot call was used from sync code; "
                    "use AsyncBot with async handlers/hooks, or Bot with plain def ones"
                )
                value = gen.throw(err)
            else:
                value = gen.send(value)
    except StopIteration as stop:
        return stop.value


async def run_async(gen: Steps) -> Any:
    try:
        value = next(gen)
        while True:
            if inspect.isawaitable(value):
                try:
                    result = await value
                except BaseException as exc:  # noqa: BLE001 - re-raised inside the generator
                    value = gen.throw(exc)
                    continue
                value = gen.send(result)
            else:
                value = gen.send(value)
    except StopIteration as stop:
        return stop.value


def drive(gen: Steps, is_async: bool) -> Any:
    """Run ``gen`` now (sync) or return a coroutine that runs it (async)."""
    return run_async(gen) if is_async else run_sync(gen)


async def maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


__all__ = ["drive", "run_sync", "run_async", "maybe_await"]
