from .context import FSMContext, SyncFSMContext
from .state import State, StatesGroup, any_state, default_state
from .storage import BaseStorage, JSONFileStorage, MemoryStorage, StorageKey


def __getattr__(name):  # lazy: RedisStorage only imports redis when used
    if name == "RedisStorage":
        from .redis import RedisStorage
        return RedisStorage
    raise AttributeError(name)

__all__ = [
    "State", "StatesGroup", "default_state", "any_state",
    "FSMContext", "SyncFSMContext",
    "BaseStorage", "MemoryStorage", "JSONFileStorage", "StorageKey", "RedisStorage",
]
