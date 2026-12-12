"""Publish the bot's command list from the handlers themselves.

>>> @dp.message(Command("help", description="راهنما"))
... async def help_(message): ...
>>> setup_auto_commands(dp)          # opt-in: setMyCommands on every startup

Only commands with a description are published (that is the opt-in per command).
The description comes from ``Command(..., description=...)`` or, when the filter
has none, from the handler flag ``flags={"description": "..."}``.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Iterable, List, Optional, Tuple, Union

from ..exceptions import ChaaparError
from ..filters.base import Command, _And, _Or
from ..types import BotCommand
from ._maybe import maybe_await

logger = logging.getLogger("chaapar.commands")

MAX_COMMANDS = 20
COMMAND_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")

CommandLike = Union[BotCommand, Tuple[str, str]]


def _command_filters(flt: Any) -> Iterable[Command]:
    if isinstance(flt, Command):
        yield flt
    elif isinstance(flt, (_And, _Or)):  # ~Command(...) (a _Not) is never an entry point
        for inner in flt.filters:
            yield from _command_filters(inner)


def _check(command: str, description: Any, where: str) -> BotCommand:
    name = str(command).lstrip("/").lower()
    if not COMMAND_RE.match(name):
        raise ValueError(f"{where}: command {command!r} can't be published: 1-32 chars of a-z, 0-9 and _, "
                         "starting with a letter (Chaapar setMyCommands rule)")
    text = str(description).strip()
    if not 3 <= len(text) <= 64:
        raise ValueError(f"{where}: description of /{name} must be 3-64 characters, got {len(text)}: {text!r}")
    return BotCommand(command=name, description=text)


def collect_commands(router: Any, *, extra: Iterable[CommandLike] = ()) -> List[BotCommand]:
    """Commands to publish, in handler order (the router and all of its sub-routers).

    * the first name of each ``Command`` filter is published (other names are
      aliases); regex commands and filters whose prefix has no ``/`` are skipped;
    * a command handled in several places is listed once (the first description wins);
    * ``extra``: more ``(command, description)`` pairs or :class:`BotCommand`\\ s,
      appended at the end.

    Raises ``ValueError`` for a name or description that breaks the server's rules
    or for more than 20 commands, so a mistake shows up at startup and not as a 400.
    """
    found: List[BotCommand] = []
    seen = set()

    def add(cmd: BotCommand) -> None:
        if cmd.command not in seen:
            seen.add(cmd.command)
            found.append(cmd)

    for r in router.chain_tail:
        for handler in r.message.handlers:
            flag = handler.flags.get("description") if isinstance(handler.flags, dict) else None
            for flt in handler.filters:
                for command in _command_filters(flt):
                    description: Optional[Any] = command.description if command.description is not None else flag
                    if description is None or "/" not in command.prefix:
                        continue
                    names = [c for c in command.commands if isinstance(c, str)]
                    if not names:
                        continue
                    add(_check(names[0], description, f"handler {getattr(handler.callback, '__name__', handler)!r}"))
    for item in extra:
        if isinstance(item, BotCommand):
            add(_check(item.command, item.description, "extra"))
        else:
            add(_check(item[0], item[1], "extra"))
    if len(found) > MAX_COMMANDS:
        raise ValueError(f"Chaapar allows at most {MAX_COMMANDS} commands, {len(found)} have a description: "
                         + ", ".join("/" + c.command for c in found))
    return found


def setup_auto_commands(dispatcher: Any, *, extra: Iterable[CommandLike] = (),
                        delete_if_empty: bool = False) -> Any:
    """Opt-in: publish :func:`collect_commands` with ``setMyCommands`` on every startup.

    The current list is read with ``getMyCommands`` first and only replaced when it
    differs (same commands, descriptions and order means no write).

    Works with polling (``run_polling`` / ``start_polling``, every bot), the aiohttp
    webhook ``setup_application`` and anything else that runs the startup hooks.
    With no command to publish nothing is sent, unless ``delete_if_empty=True``
    (then ``deleteMyCommands`` clears an old list). An API error is logged and
    does not stop the bot. Returns the registered startup hook.
    """
    existing = getattr(dispatcher, "_chaapar_auto_commands", None)
    if existing is not None:  # calling it twice must not publish twice
        return existing
    extra = tuple(extra)

    async def publish_commands(bots: Any = (), bot: Any = None) -> None:
        commands = collect_commands(dispatcher, extra=extra)
        targets = tuple(bots) or ((bot,) if bot is not None else ())
        wanted = [(c.command, c.description) for c in commands]
        for target in targets:
            # setMyCommands replaces the whole list: read it first and only write a change
            try:
                current = await maybe_await(target.get_my_commands())
                current_pairs: Optional[list] = [(c.command, c.description) for c in current or []]
            except ChaaparError as exc:
                logger.warning("Could not read the command list of bot id=%s: %s", target.id, exc)
                current_pairs = None
            if current_pairs == wanted:
                continue
            try:
                if commands:
                    await maybe_await(target.set_my_commands(commands))
                elif delete_if_empty and current_pairs != []:
                    await maybe_await(target.delete_my_commands())
            except ChaaparError as exc:
                logger.warning("Could not publish the command list of bot id=%s: %s", target.id, exc)

    dispatcher.startup.register(publish_commands)
    dispatcher._chaapar_auto_commands = publish_commands
    return publish_commands


__all__ = ["collect_commands", "setup_auto_commands", "MAX_COMMANDS"]
