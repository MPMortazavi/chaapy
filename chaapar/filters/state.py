from __future__ import annotations

from typing import Any, Optional, Union

from ..fsm.state import State, StatesGroup
from .base import Filter


class StateFilter(Filter):
    """Match the current FSM state.

    >>> StateFilter(Order.name)          # one state
    >>> StateFilter(Order)               # any state of a group
    >>> StateFilter(None)                # no state set (default)
    >>> StateFilter("*")                 # any state
    """

    def __init__(self, *states: Union[State, type, str, None]) -> None:
        if not states:
            raise ValueError("StateFilter needs at least one state")
        self.states = states

    def __call__(self, event: Any, raw_state: Optional[str] = None, **data: Any) -> bool:
        for s in self.states:
            if s == "*" or (isinstance(s, State) and s.state == "*"):
                return True
            if isinstance(s, type) and issubclass(s, StatesGroup):
                if raw_state in s.__all_states_names__:  # type: ignore[attr-defined]
                    return True
                continue
            name = s.state if isinstance(s, State) else s
            if name == raw_state:
                return True
        return False
