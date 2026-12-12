"""States and state groups (aiogram-style).

>>> class Order(StatesGroup):
...     name = State()
...     phone = State()
>>> Order.name.state
'Order:name'
"""
from __future__ import annotations

from typing import Any, Dict, Iterator, Optional, Tuple


class State:
    def __init__(self, state: Optional[str] = None, group_name: Optional[str] = None) -> None:
        self._state = state
        self._group_name = group_name
        self._group: Optional[type] = None

    @property
    def state(self) -> Optional[str]:
        if self._state is None or self._state == "*":
            return self._state
        if self._group_name:
            return f"{self._group_name}:{self._state}"
        return self._state

    @property
    def group(self) -> Optional[type]:
        return self._group

    def __set_name__(self, owner: type, name: str) -> None:
        if self._state is None:
            self._state = name

    def _bind(self, group: type, group_name: str) -> None:
        self._group = group
        self._group_name = group_name

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, State):
            return self.state == other.state
        if other is None or isinstance(other, str):
            return self.state == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.state)

    def __repr__(self) -> str:
        return f"<State {self.state!r}>"

    def __call__(self, event: Any, raw_state: Optional[str] = None, **data: Any) -> bool:
        """A State can be used directly as a filter."""
        if self.state == "*":
            return True
        return raw_state == self.state


class _StatesGroupMeta(type):
    __states__: Tuple[State, ...]
    __children__: Tuple[type, ...]

    def __new__(mcs, name: str, bases: Tuple[type, ...], namespace: Dict[str, Any], **kwargs: Any) -> type:
        cls = super().__new__(mcs, name, bases, namespace)
        states = []
        children = []
        prefix = namespace.get("__group_name__", name)
        for attr, value in namespace.items():
            if isinstance(value, State):
                value._bind(cls, prefix)
                states.append(value)
            elif isinstance(value, type) and isinstance(value, _StatesGroupMeta):
                children.append(value)
        cls.__states__ = tuple(states)
        cls.__children__ = tuple(children)
        cls.__group_name__ = prefix
        cls.__explicit_group_name__ = "__group_name__" in namespace
        # nested groups are named after their parent ("Parent.Child:state", as in
        # aiogram), so two parents can each have a child group with the same name
        for child in children:
            if not getattr(child, "__explicit_group_name__", False):
                _rename_group(child, f"{prefix}.{child.__name__}")
        return cls

    @property
    def __all_states__(cls) -> Tuple[State, ...]:
        result = list(cls.__states__)
        for child in cls.__children__:
            result.extend(child.__all_states__)
        return tuple(result)

    @property
    def __all_states_names__(cls) -> Tuple[Optional[str], ...]:
        return tuple(s.state for s in cls.__all_states__)

    def __contains__(cls, item: Any) -> bool:
        if isinstance(item, State):
            item = item.state
        return item in cls.__all_states_names__

    def __iter__(cls) -> Iterator[State]:
        return iter(cls.__all_states__)

    def __call__(cls, event: Any, raw_state: Optional[str] = None, **data: Any) -> bool:  # type: ignore[override]
        """A StatesGroup can be used as a filter: matches any of its states."""
        return raw_state in cls.__all_states_names__


def _rename_group(group: type, name: str) -> None:
    group.__group_name__ = name  # type: ignore[attr-defined]
    for state in group.__states__:  # type: ignore[attr-defined]
        state._bind(group, name)
    for child in group.__children__:  # type: ignore[attr-defined]
        if not getattr(child, "__explicit_group_name__", False):
            _rename_group(child, f"{name}.{child.__name__}")


class StatesGroup(metaclass=_StatesGroupMeta):
    """Group of states. Navigate with :meth:`next` / :meth:`previous` on FSMContext."""


default_state = State()  # "no state" (None)
any_state = State("*")

__all__ = ["State", "StatesGroup", "default_state", "any_state"]
