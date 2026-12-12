from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Dict, Optional, Type, TypeVar

if TYPE_CHECKING:  # pragma: no cover
    from ..client.base import BaseBot

T = TypeVar("T", bound="ChaaparObject")


@dataclasses.dataclass
class ChaaparObject:
    """Base class of every API object.

    * ``from_dict`` builds the object from an API payload. Unknown keys are kept
      in :attr:`extra`, so new server fields never break old library versions.
    * ``to_dict`` serialises it back (``None`` values are dropped).
    * Objects received from a bot are *bound* to it, which enables shortcuts such
      as ``message.answer(...)``. With a sync bot shortcuts return the result,
      with an async bot they return an awaitable.
    """

    # ``extra`` and ``_bot`` are plain attributes (not dataclass fields) so that
    # subclasses can freely declare required fields.
    def __post_init__(self) -> None:
        object.__setattr__(self, "_bot", None)
        if not hasattr(self, "extra"):
            object.__setattr__(self, "extra", {})

    @property
    def bot(self) -> "BaseBot":
        bot = getattr(self, "_bot", None)
        if bot is None:
            raise RuntimeError(
                f"{type(self).__name__} is not bound to a bot instance; "
                "use bot methods directly or call obj.as_(bot)"
            )
        return bot

    def as_(self: T, bot: Optional["BaseBot"]) -> T:
        """Bind this object (and its nested objects) to ``bot``."""
        object.__setattr__(self, "_bot", bot)
        for f in dataclasses.fields(self):
            value = getattr(self, f.name)
            if isinstance(value, ChaaparObject):
                value.as_(bot)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ChaaparObject):
                        item.as_(bot)
                    elif isinstance(item, list):
                        for sub in item:
                            if isinstance(sub, ChaaparObject):
                                sub.as_(bot)
        return self

    # ---- (de)serialisation --------------------------------------------
    @classmethod
    def _known_fields(cls) -> Dict[str, dataclasses.Field]:
        return {f.name: f for f in dataclasses.fields(cls)}

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """Hook for subclasses: convert nested payloads into objects."""
        return data

    @classmethod
    def from_dict(cls: Type[T], data: Optional[Dict[str, Any]], bot: Optional["BaseBot"] = None) -> T:
        if data is None:
            data = {}
        if isinstance(data, cls):
            return data.as_(bot) if bot is not None else data
        data = dict(data)
        # "from" is a Python keyword
        if "from" in data and "from_user" in cls._known_fields():
            data["from_user"] = data.pop("from")
        data = cls._convert(data)
        known = cls._known_fields()
        kwargs = {k: v for k, v in data.items() if k in known}
        extra = {k: v for k, v in data.items() if k not in known}
        obj = cls(**kwargs)
        obj.extra = extra
        if bot is not None:
            obj.as_(bot)
        return obj

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for name in self._known_fields():
            value = getattr(self, name)
            if value is None:
                continue
            key = "from" if name == "from_user" else name
            out[key] = _dump(value)
        out.update(self.extra)
        return out


def _dump(value: Any) -> Any:
    if isinstance(value, ChaaparObject):
        return value.to_dict()
    if isinstance(value, list):
        return [_dump(v) for v in value]
    if isinstance(value, dict):
        return {k: _dump(v) for k, v in value.items()}
    return value
