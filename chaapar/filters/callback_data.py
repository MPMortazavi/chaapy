"""Typed callback data (aiogram-style ``CallbackData`` factory).

>>> class Product(CallbackData, prefix="prod"):
...     id: int
...     action: str
>>> Product(id=12, action="buy").pack()
'prod:12:buy'
>>> @router.callback_query(Product.filter(action="buy"))
... async def buy(query, callback_data: Product): ...
"""
from __future__ import annotations

import dataclasses
import enum
import types as _types
import typing
from typing import Any, ClassVar, Dict, Optional, Type, TypeVar

from .base import Filter

T = TypeVar("T", bound="CallbackData")

MAX_BYTES = 64


class CallbackData:
    __prefix__: ClassVar[str]
    __separator__: ClassVar[str]

    def __init_subclass__(cls, prefix: Optional[str] = None, sep: str = ":", **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if prefix is None:
            raise TypeError(f"{cls.__name__} needs a prefix: class {cls.__name__}(CallbackData, prefix='...')")
        if sep in prefix:
            raise ValueError("prefix must not contain the separator")
        cls.__prefix__ = prefix
        cls.__separator__ = sep
        dataclasses.dataclass(cls)

    def pack(self) -> str:
        parts = [self.__prefix__]
        for f in dataclasses.fields(self):  # type: ignore[arg-type]
            value = getattr(self, f.name)
            if value is None:
                text = ""
            elif isinstance(value, bool):
                text = "1" if value else "0"
            elif isinstance(value, enum.Enum):
                text = str(value.value)
            else:
                text = str(value)
            if self.__separator__ in text:
                raise ValueError(f"Field {f.name!r} must not contain {self.__separator__!r}")
            parts.append(text)
        packed = self.__separator__.join(parts)
        if len(packed.encode()) > MAX_BYTES:
            raise ValueError(f"callback_data too long ({len(packed.encode())} > {MAX_BYTES} bytes): {packed!r}")
        return packed

    @classmethod
    def unpack(cls: Type[T], value: str) -> T:
        parts = value.split(cls.__separator__)
        if not parts or parts[0] != cls.__prefix__:
            raise ValueError(f"Bad prefix for {cls.__name__}: {value!r}")
        fields = dataclasses.fields(cls)  # type: ignore[arg-type]
        if len(parts) - 1 != len(fields):
            raise ValueError(f"Wrong number of parts for {cls.__name__}: {value!r}")
        hints = typing.get_type_hints(cls)
        kwargs: Dict[str, Any] = {}
        for f, raw in zip(fields, parts[1:]):
            kwargs[f.name] = _cast(raw, hints.get(f.name, str))
        return cls(**kwargs)  # type: ignore[call-arg]

    @classmethod
    def filter(cls, **conditions: Any) -> "CallbackDataFilter":
        return CallbackDataFilter(cls, conditions)


def _cast(raw: str, tp: Any) -> Any:
    origin = typing.get_origin(tp)
    if origin is typing.Union or (hasattr(_types, "UnionType") and isinstance(tp, getattr(_types, "UnionType"))):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        if raw == "":
            return None
        tp = args[0] if args else str
    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        for member in tp:
            if str(member.value) == raw:
                return member
        raise ValueError(f"{raw!r} is not a valid {tp.__name__}")
    if tp is bool:
        return raw in ("1", "true", "True")
    if tp is int:
        return int(raw)
    if tp is float:
        return float(raw)
    return raw


class CallbackDataFilter(Filter):
    """Matches callback queries whose data unpacks into ``cls`` (and meets conditions).

    Injects ``callback_data`` into the handler.
    """

    def __init__(self, cls: Type[CallbackData], conditions: Dict[str, Any]) -> None:
        self.cls = cls
        self.conditions = conditions

    def __call__(self, event: Any, **data: Any) -> Any:  # type: ignore[override]
        data = getattr(event, "data", None)
        if not isinstance(data, str):
            return False
        try:
            obj = self.cls.unpack(data)
        except (ValueError, TypeError):
            return False
        for key, expected in self.conditions.items():
            value = getattr(obj, key)
            if isinstance(expected, (set, frozenset, list, tuple)):
                if value not in expected:
                    return False
            elif callable(expected) and not isinstance(expected, type):
                if not expected(value):
                    return False
            elif value != expected:
                return False
        return {"callback_data": obj}
