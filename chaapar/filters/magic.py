"""A small, dependency-free "magic filter" (``F``) in the spirit of aiogram.

>>> F.text == "سلام"
>>> F.text.startswith("/")
>>> F.chat.type.in_({"group", "channel"})
>>> F.data.regexp(r"^buy_(\\d+)$").as_("match")
>>> (F.text.len() > 10) & ~F.is_forwarded
>>> F.from_user.id == 42
>>> F.photo                       # truthy check
>>> F.text.lower().contains("hi")

Evaluation never raises: a missing attribute or ``None`` in the middle of a chain
simply makes the filter false.
"""
from __future__ import annotations

import operator
import re
from typing import Any, Callable, Iterable, Optional, Pattern, Tuple, Union

_MISSING = object()


class _Op:
    __slots__ = ()

    def apply(self, value: Any, event: Any) -> Any:  # pragma: no cover - abstract
        raise NotImplementedError


class _Attr(_Op):
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def apply(self, value: Any, event: Any) -> Any:
        if isinstance(value, dict):
            return value.get(self.name, _MISSING)
        return getattr(value, self.name, _MISSING)


class _Item(_Op):
    __slots__ = ("key",)

    def __init__(self, key: Any) -> None:
        self.key = key

    def apply(self, value: Any, event: Any) -> Any:
        try:
            return value[self.key]
        except (KeyError, IndexError, TypeError):
            return _MISSING


class _Call(_Op):
    __slots__ = ("args", "kwargs")

    def __init__(self, args: Tuple[Any, ...], kwargs: dict) -> None:
        self.args = args
        self.kwargs = kwargs

    def apply(self, value: Any, event: Any) -> Any:
        if not callable(value):
            return _MISSING
        try:
            return value(*self.args, **self.kwargs)
        except Exception:
            return _MISSING


class _Func(_Op):
    __slots__ = ("func", "args")

    def __init__(self, func: Callable[..., Any], *args: Any) -> None:
        self.func = func
        self.args = args

    def apply(self, value: Any, event: Any) -> Any:
        try:
            return self.func(value, *self.args)
        except Exception:
            return _MISSING


class _Combine(_Op):
    __slots__ = ("op", "other")

    def __init__(self, op: str, other: Any) -> None:
        self.op = op
        self.other = other

    def apply(self, value: Any, event: Any) -> Any:
        left = _truthy(value)
        if self.op == "and":
            if not left:
                return False
            return _truthy(_resolve_other(self.other, event))
        # or
        if left:
            return value
        return _resolve_other(self.other, event)


class _Invert(_Op):
    __slots__ = ()

    def apply(self, value: Any, event: Any) -> Any:
        return not _truthy(value)


def _truthy(value: Any) -> bool:
    return value is not _MISSING and value is not None and bool(value)


def _resolve_other(other: Any, event: Any) -> Any:
    if isinstance(other, MagicFilter):
        return other.resolve(event)
    if callable(other):
        try:
            return other(event)
        except Exception:
            return False
    return other


def _compare(fn: Callable[[Any, Any], bool]) -> Callable[[Any, Any], Any]:
    def inner(value: Any, other: Any) -> Any:
        if value is _MISSING:
            return False
        return fn(value, other)
    return inner


class MagicFilter:
    """Build filters by describing attributes of the event."""

    __slots__ = ("_ops", "_alias")

    def __init__(self, ops: Tuple[_Op, ...] = (), alias: Optional[str] = None) -> None:
        object.__setattr__(self, "_ops", ops)
        object.__setattr__(self, "_alias", alias)

    def _extend(self, op: _Op) -> "MagicFilter":
        return MagicFilter(self._ops + (op,), self._alias)

    # chain building --------------------------------------------------------
    def __getattr__(self, name: str) -> "MagicFilter":
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return self._extend(_Attr(name))

    def __getitem__(self, key: Any) -> "MagicFilter":
        return self._extend(_Item(key))

    def __call__(self, *args: Any, **kwargs: Any) -> "MagicFilter":
        """Call the value, e.g. ``F.text.lower()``."""
        return self._extend(_Call(args, kwargs))

    def __setattr__(self, key: str, value: Any) -> None:
        raise AttributeError("MagicFilter is immutable")

    # comparisons ------------------------------------------------------------
    def __eq__(self, other: Any) -> "MagicFilter":  # type: ignore[override]
        return self._extend(_Func(_compare(operator.eq), other))

    def __ne__(self, other: Any) -> "MagicFilter":  # type: ignore[override]
        return self._extend(_Func(lambda v, o: v is _MISSING or v != o, other))

    def __lt__(self, other: Any) -> "MagicFilter":
        return self._extend(_Func(_compare(operator.lt), other))

    def __le__(self, other: Any) -> "MagicFilter":
        return self._extend(_Func(_compare(operator.le), other))

    def __gt__(self, other: Any) -> "MagicFilter":
        return self._extend(_Func(_compare(operator.gt), other))

    def __ge__(self, other: Any) -> "MagicFilter":
        return self._extend(_Func(_compare(operator.ge), other))

    __hash__ = object.__hash__

    # logic -------------------------------------------------------------------
    def _needs_combinator(self, other: Any) -> bool:
        # class-based / async filters, or an ``.as_()`` alias on either side: the
        # value-level combination would lose the injected value (``match=True``)
        if isinstance(other, MagicFilter):
            return bool(self._alias or other._alias)
        return callable(other)

    def __and__(self, other: Any) -> Any:
        if self._needs_combinator(other):
            from .base import and_f  # class-based / async filters
            return and_f(self, other)
        return self._extend(_Combine("and", other))

    def __or__(self, other: Any) -> Any:
        if self._needs_combinator(other):
            from .base import or_f
            return or_f(self, other)
        return self._extend(_Combine("or", other))

    def __invert__(self) -> "MagicFilter":
        return self._extend(_Invert())

    # helpers -----------------------------------------------------------------
    def in_(self, items: Iterable[Any]) -> "MagicFilter":
        items = items if isinstance(items, (set, frozenset, dict)) else list(items)
        return self._extend(_Func(_compare(lambda v, o: v in o), items))

    def not_in(self, items: Iterable[Any]) -> "MagicFilter":
        return ~self.in_(items)

    def contains(self, item: Any) -> "MagicFilter":
        return self._extend(_Func(_compare(lambda v, o: o in v), item))

    def startswith(self, prefix: Union[str, Tuple[str, ...]]) -> "MagicFilter":
        return self._extend(_Func(_compare(lambda v, o: isinstance(v, str) and v.startswith(o)), prefix))

    def endswith(self, suffix: Union[str, Tuple[str, ...]]) -> "MagicFilter":
        return self._extend(_Func(_compare(lambda v, o: isinstance(v, str) and v.endswith(o)), suffix))

    def regexp(self, pattern: Union[str, Pattern[str]], mode: str = "search") -> "MagicFilter":
        """Returns the ``re.Match`` (truthy) – combine with ``.as_("match")``."""
        compiled = re.compile(pattern) if isinstance(pattern, str) else pattern

        def match(v: Any, _: Any) -> Any:
            if not isinstance(v, str):
                return _MISSING
            res = getattr(compiled, mode)(v)
            return res if res else _MISSING
        return self._extend(_Func(match, None))

    def len(self) -> "MagicFilter":
        return self._extend(_Func(lambda v, _: len(v) if v is not _MISSING and v is not None else _MISSING, None))

    def func(self, fn: Callable[[Any], Any], *args: Any) -> "MagicFilter":
        """Apply any function: ``F.text.func(str.isdigit)``."""
        return self._extend(_Func(lambda v, _: _MISSING if v is _MISSING else fn(v, *args), None))

    def is_(self, other: Any) -> "MagicFilter":
        return self._extend(_Func(lambda v, o: v is o, other))

    def is_not(self, other: Any) -> "MagicFilter":
        return self._extend(_Func(lambda v, o: v is not o, other))

    def as_(self, name: str) -> "MagicFilter":
        """Inject the resolved value into the handler as ``name`` when truthy."""
        return MagicFilter(self._ops, name)

    # evaluation --------------------------------------------------------------
    def resolve(self, event: Any) -> Any:
        value: Any = event
        for op in self._ops:
            if value is _MISSING and not isinstance(op, (_Combine, _Invert, _Func)):
                return _MISSING
            if value is None and isinstance(op, (_Attr, _Item, _Call)):
                return _MISSING
            value = op.apply(value, event)
        return value

    def check(self, event: Any) -> Union[bool, dict]:
        value = self.resolve(event)
        if not _truthy(value):
            return False
        if self._alias:
            return {self._alias: value}
        return True

    def __bool__(self) -> bool:
        raise TypeError(
            "MagicFilter can't be used as a bool; did you write `x in F...`? Use F.attr.in_(...) instead"
        )

    def __repr__(self) -> str:
        return f"<MagicFilter ops={len(self._ops)}>"


F = MagicFilter()

__all__ = ["F", "MagicFilter"]
