"""Filter protocol and the built-in filters.

A filter is any callable ``(event, **data) -> bool | dict`` (sync or async), a
:class:`~chaapar.filters.magic.MagicFilter` or a :class:`Filter` subclass. When
it returns a ``dict``, those values are injected into the handler's arguments.
"""
from __future__ import annotations

import functools
import inspect
import re
from dataclasses import dataclass, field, replace
from typing import Any, Awaitable, Callable, Dict, Iterable, Optional, Pattern, Sequence, Tuple, Type, Union

from .magic import MagicFilter

FilterResult = Union[bool, Dict[str, Any]]


class Filter:
    """Base class for class-based filters. Override :meth:`__call__`.

    Filters support ``&``, ``|`` and ``~``.
    """

    def __call__(self, event: Any, **data: Any) -> Union[FilterResult, Awaitable[FilterResult]]:  # pragma: no cover
        raise NotImplementedError

    def __and__(self, other: Any) -> "Filter":
        return and_f(self, other)

    def __or__(self, other: Any) -> "Filter":
        return or_f(self, other)

    def __invert__(self) -> "Filter":
        return invert_f(self)


async def run_filter(flt: Any, event: Any, data: Dict[str, Any]) -> FilterResult:
    """Evaluate any supported filter and normalise the result."""
    if isinstance(flt, MagicFilter):
        return flt.check(event)
    if isinstance(flt, bool):
        return flt
    result = call_with_data(flt, event, data)
    if inspect.isawaitable(result):
        result = await result
    if isinstance(result, dict):
        return result
    return bool(result)


def call_with_data(func: Callable[..., Any], event: Any, data: Dict[str, Any]) -> Any:
    """Call ``func(event, **subset_of_data)`` passing only the arguments it accepts."""
    params = _signature_params(func)
    if params is None:  # **kwargs present
        return func(event, **data)
    return func(event, **{k: v for k, v in data.items() if k in params})


_SIG_CACHE: Dict[Any, Optional[frozenset]] = {}


def _signature_params(func: Callable[..., Any]) -> Optional[frozenset]:
    # Callable *instances* share their class' signature, so the class is the cache
    # key. functools.partial objects and classes do not: each one has its own.
    if inspect.isroutine(func) or isinstance(func, (functools.partial, type)):
        key = func
    else:
        key = type(func)
    try:
        return _SIG_CACHE[key]
    except (KeyError, TypeError):
        pass
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        result: Optional[frozenset] = frozenset()
    else:
        params = list(sig.parameters.values())
        if any(p.kind is p.VAR_KEYWORD for p in params):
            result = None
        else:
            names = []
            skipped_event = False
            for p in params:
                if not skipped_event and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
                    skipped_event = True  # the first positional parameter receives the event
                    continue
                if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY):
                    names.append(p.name)
            result = frozenset(names)
    try:
        _SIG_CACHE[key] = result
    except TypeError:
        pass
    return result


# ---------------------------------------------------------------------------
# logic combinators
# ---------------------------------------------------------------------------


class _And(Filter):
    def __init__(self, *filters: Any) -> None:
        self.filters = filters

    async def __call__(self, event: Any, **data: Any) -> FilterResult:
        injected: Dict[str, Any] = {}
        for f in self.filters:
            res = await run_filter(f, event, {**data, **injected})
            if not res:
                return False
            if isinstance(res, dict):
                injected.update(res)
        return injected or True


class _Or(Filter):
    def __init__(self, *filters: Any) -> None:
        self.filters = filters

    async def __call__(self, event: Any, **data: Any) -> FilterResult:
        for f in self.filters:
            res = await run_filter(f, event, data)
            if res:
                return res
        return False


class _Not(Filter):
    def __init__(self, flt: Any) -> None:
        self.flt = flt

    async def __call__(self, event: Any, **data: Any) -> FilterResult:
        return not await run_filter(self.flt, event, data)


def and_f(*filters: Any) -> Filter:
    return _And(*filters)


def or_f(*filters: Any) -> Filter:
    return _Or(*filters)


def invert_f(flt: Any) -> Filter:
    return _Not(flt)


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CommandObject:
    """Parsed command, injected into handlers as ``command``."""

    prefix: str = "/"
    command: str = ""
    mention: Optional[str] = None
    args: Optional[str] = None
    regexp_match: Optional[Any] = field(default=None, repr=False)

    @property
    def text(self) -> str:
        line = f"{self.prefix}{self.command}"
        if self.mention:
            line += f"@{self.mention}"
        if self.args:
            line += f" {self.args}"
        return line

    @property
    def args_list(self) -> list:
        return self.args.split() if self.args else []


class Command(Filter):
    """Match commands such as ``/start`` or ``/help@my_bot args``.

    >>> Command("start")
    >>> Command("help", "h", prefix="/!", ignore_case=True)
    >>> Command(re.compile(r"item_(\\d+)"))
    >>> Command("help", description="راهنما")   # published by setup_auto_commands()

    ``description`` (3-64 chars) is only metadata: :func:`chaapar.utils.collect_commands`
    and :func:`chaapar.utils.setup_auto_commands` publish the commands that have one
    with ``setMyCommands``.
    """

    def __init__(
        self,
        *commands: Union[str, Pattern[str], Iterable[str]],
        prefix: str = "/",
        ignore_case: bool = True,
        ignore_mention: bool = False,
        description: Optional[str] = None,
    ) -> None:
        flat: list = []
        for c in commands:
            if isinstance(c, (str, re.Pattern)):
                flat.append(c)
            else:
                flat.extend(c)
        if not flat:
            raise ValueError("Command filter needs at least one command")
        self.commands: Tuple[Union[str, Pattern[str]], ...] = tuple(
            (c.lstrip(prefix[0] if prefix else "/").lower() if ignore_case else c.lstrip(prefix[0] if prefix else "/"))
            if isinstance(c, str) else c
            for c in flat
        )
        self.prefix = prefix
        self.ignore_case = ignore_case
        self.ignore_mention = ignore_mention
        self.description = description

    def parse(self, text: str) -> Optional[CommandObject]:
        if not text or text[0] not in self.prefix:
            return None
        head, *rest = text.split(maxsplit=1)
        prefix, body = head[0], head[1:]
        command, _, mention = body.partition("@")
        if not command:
            return None
        return CommandObject(prefix=prefix, command=command, mention=mention or None, args=rest[0].strip() if rest else None)

    def __call__(self, event: Any, **data: Any) -> FilterResult:
        text = getattr(event, "text", None)
        if not isinstance(text, str):
            return False
        obj = self.parse(text)
        if obj is None:
            return False
        if obj.mention and not self.ignore_mention:
            me = data.get("bot_username")
            if me and obj.mention.lower() != str(me).lower():
                return False
        name = obj.command.lower() if self.ignore_case else obj.command
        for c in self.commands:
            if isinstance(c, str):
                if name == c:
                    return {"command": obj}
            else:
                m = c.fullmatch(obj.command)
                if m:
                    return {"command": replace(obj, regexp_match=m)}
        return False


class CommandStart(Command):
    """``/start`` with optional deep-link payload (``/start ref_123``)."""

    def __init__(self, deep_link: bool = False, deep_link_pattern: Optional[Union[str, Pattern[str]]] = None,
                 ignore_mention: bool = False, description: Optional[str] = None) -> None:
        super().__init__("start", ignore_mention=ignore_mention, description=description)
        self.deep_link = deep_link
        self.pattern = re.compile(deep_link_pattern) if isinstance(deep_link_pattern, str) else deep_link_pattern

    def __call__(self, event: Any, **data: Any) -> FilterResult:
        res = super().__call__(event, **data)
        if not res:
            return False
        cmd: CommandObject = res["command"]  # type: ignore[index]
        if self.deep_link and not cmd.args:
            return False
        if self.pattern is not None:
            if not cmd.args:
                return False
            m = self.pattern.fullmatch(cmd.args)
            if not m:
                return False
            return {"command": replace(cmd, regexp_match=m)}
        return res


# ---------------------------------------------------------------------------
# misc filters
# ---------------------------------------------------------------------------


class ChatTypeFilter(Filter):
    """``ChatTypeFilter("private")`` / ``ChatTypeFilter("group", "channel")``.

    On an inline query it checks ``chat_type`` (``"sender"``, ``"private"``,
    ``"group"`` or ``"channel"``); a ``via_inline`` button press never matches.
    """

    def __init__(self, *chat_types: str) -> None:
        self.chat_types = frozenset(chat_types)

    def __call__(self, event: Any, **data: Any) -> bool:
        if getattr(event, "via_inline", False):  # the chat of an inline message is never revealed
            return False
        chat = getattr(event, "chat", None)
        if chat is None:
            msg = getattr(event, "message", None)
            chat = getattr(msg, "chat", None)
        if chat is None and isinstance(getattr(event, "chat_type", None), str):
            return event.chat_type in self.chat_types  # InlineQuery: where the user is typing
        ctype = getattr(chat, "type", None)
        if ctype is None and chat is not None:
            # webhook payloads carry only chat.id; positive private ids can't be told apart
            return False
        return ctype in self.chat_types


class ContentTypeFilter(Filter):
    """``ContentTypeFilter("photo", "document")``."""

    def __init__(self, *content_types: str) -> None:
        self.content_types = frozenset(content_types)

    def __call__(self, event: Any, **data: Any) -> bool:
        return getattr(event, "content_type", None) in self.content_types


def _event_text(event: Any) -> Any:
    """Message ``text``, callback ``data`` or inline ``query``."""
    text = getattr(event, "text", None)
    if text is None:
        text = getattr(event, "data", None)
    if text is None:
        text = getattr(event, "query", None)
    return text


class Text(Filter):
    """Text matching helper (also checks callback ``data`` and inline ``query``).

    >>> Text("سلام")                 # equals
    >>> Text(["hi", "hello"], ignore_case=True)
    >>> Text(startswith="buy_")
    >>> Text(contains="help")
    """

    def __init__(
        self,
        equals: Union[str, Sequence[str], None] = None,
        *,
        contains: Union[str, Sequence[str], None] = None,
        startswith: Union[str, Sequence[str], None] = None,
        endswith: Union[str, Sequence[str], None] = None,
        ignore_case: bool = False,
    ) -> None:
        def norm(v: Union[str, Sequence[str], None]) -> Optional[Tuple[str, ...]]:
            if v is None:
                return None
            items = (v,) if isinstance(v, str) else tuple(v)
            return tuple(i.lower() for i in items) if ignore_case else items

        self.equals = norm(equals)
        self.contains = norm(contains)
        self.startswith = norm(startswith)
        self.endswith = norm(endswith)
        self.ignore_case = ignore_case

    def __call__(self, event: Any, **data: Any) -> bool:
        text = _event_text(event)
        if not isinstance(text, str):
            return False
        if self.ignore_case:
            text = text.lower()
        if self.equals is not None and text not in self.equals:
            return False
        if self.contains is not None and not any(c in text for c in self.contains):
            return False
        if self.startswith is not None and not text.startswith(self.startswith):
            return False
        if self.endswith is not None and not text.endswith(self.endswith):
            return False
        return True


class Regexp(Filter):
    """Regex on text / callback data / inline query; injects ``match``."""

    def __init__(self, pattern: Union[str, Pattern[str]], flags: int = 0) -> None:
        self.pattern = re.compile(pattern, flags) if isinstance(pattern, str) else pattern

    def __call__(self, event: Any, **data: Any) -> FilterResult:
        text = _event_text(event)
        if not isinstance(text, str):
            return False
        m = self.pattern.search(text)
        return {"match": m} if m else False


class ExceptionTypeFilter(Filter):
    """For error handlers: ``@router.errors(ExceptionTypeFilter(Forbidden))``."""

    def __init__(self, *exceptions: Type[BaseException]) -> None:
        self.exceptions = exceptions

    def __call__(self, event: Any, **data: Any) -> bool:
        return isinstance(getattr(event, "exception", None), self.exceptions)


class ExceptionMessageFilter(Filter):
    def __init__(self, pattern: Union[str, Pattern[str]]) -> None:
        self.pattern = re.compile(pattern) if isinstance(pattern, str) else pattern

    def __call__(self, event: Any, **data: Any) -> FilterResult:
        m = self.pattern.search(str(getattr(event, "exception", "")))
        return {"match_exception": m} if m else False
