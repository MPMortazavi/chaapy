"""FSM contexts injected into handlers as ``state``.

Async bots get :class:`FSMContext` (``await state.set_state(...)``), sync bots
get :class:`SyncFSMContext` (``state.set_state(...)``). Both share the same API.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Union

from .state import State, StatesGroup
from .storage import BaseStorage, StorageKey

StateType = Union[State, str, None]


def _state_name(state: StateType) -> Optional[str]:
    if isinstance(state, State):
        return state.state
    return state


def _step(current: Optional[str], group: Optional[type], delta: int) -> Optional[str]:
    if group is None:
        return None
    names = list(group.__all_states_names__)  # type: ignore[attr-defined]
    if not names:
        return None
    if current not in names:
        return names[0] if delta > 0 else None
    idx = names.index(current) + delta
    if idx < 0 or idx >= len(names):
        return None
    return names[idx]


def _group_of(current: Optional[str], group: Optional[type]) -> Optional[type]:
    return group


class FSMContext:
    def __init__(self, storage: BaseStorage, key: StorageKey) -> None:
        self.storage = storage
        self.key = key

    async def get_state(self) -> Optional[str]:
        return await self.storage.aget_state(self.key)

    async def set_state(self, state: StateType = None) -> None:
        await self.storage.aset_state(self.key, _state_name(state))

    async def get_data(self) -> Dict[str, Any]:
        return await self.storage.aget_data(self.key)

    async def set_data(self, data: Dict[str, Any]) -> None:
        await self.storage.aset_data(self.key, dict(data))

    async def update_data(self, data: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        current = await self.get_data()
        current.update(data or {}, **kwargs)
        await self.set_data(current)
        return current

    async def get_value(self, key: str, default: Any = None) -> Any:
        return (await self.get_data()).get(key, default)

    async def clear(self) -> None:
        await self.set_state(None)
        await self.set_data({})

    async def next(self, group: Optional[type] = None) -> Optional[str]:
        """Move to the next state of ``group`` (inferred from the current state)."""
        current = await self.get_state()
        new = _step(current, group or _find_group(current), +1)
        await self.set_state(new)
        return new

    async def previous(self, group: Optional[type] = None) -> Optional[str]:
        current = await self.get_state()
        new = _step(current, group or _find_group(current), -1)
        await self.set_state(new)
        return new


class SyncFSMContext:
    def __init__(self, storage: BaseStorage, key: StorageKey) -> None:
        self.storage = storage
        self.key = key

    def get_state(self) -> Optional[str]:
        return self.storage.get_state(self.key)

    def set_state(self, state: StateType = None) -> None:
        self.storage.set_state(self.key, _state_name(state))

    def get_data(self) -> Dict[str, Any]:
        return self.storage.get_data(self.key)

    def set_data(self, data: Dict[str, Any]) -> None:
        self.storage.set_data(self.key, dict(data))

    def update_data(self, data: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        current = self.get_data()
        current.update(data or {}, **kwargs)
        self.set_data(current)
        return current

    def get_value(self, key: str, default: Any = None) -> Any:
        return self.get_data().get(key, default)

    def clear(self) -> None:
        self.set_state(None)
        self.set_data({})

    def next(self, group: Optional[type] = None) -> Optional[str]:
        current = self.get_state()
        new = _step(current, group or _find_group(current), +1)
        self.set_state(new)
        return new

    def previous(self, group: Optional[type] = None) -> Optional[str]:
        current = self.get_state()
        new = _step(current, group or _find_group(current), -1)
        self.set_state(new)
        return new


def _find_group(state_name: Optional[str]) -> Optional[type]:
    """Find the StatesGroup that declares ``state_name``."""
    if not state_name:
        return None
    stack = list(StatesGroup.__subclasses__())
    while stack:
        group = stack.pop()
        for s in group.__states__:  # type: ignore[attr-defined]
            if s.state == state_name:
                return group
        stack.extend(group.__subclasses__())
        stack.extend(getattr(group, "__children__", ()))
    return None


__all__ = ["FSMContext", "SyncFSMContext"]
