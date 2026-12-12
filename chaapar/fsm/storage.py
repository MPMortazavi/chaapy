"""FSM storages.

Storages expose **sync** methods (used by sync handlers) and **async** methods
(``aget_state``... used by async handlers). The async versions default to the
sync ones, so a simple storage only needs the sync API. A storage backed by an
async driver (e.g. redis.asyncio) can override the async methods only.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class StorageKey:
    bot_id: int
    chat_id: int
    user_id: int

    def __str__(self) -> str:
        return f"{self.bot_id}:{self.chat_id}:{self.user_id}"


class BaseStorage:
    # ---- sync API -------------------------------------------------------
    def get_state(self, key: StorageKey) -> Optional[str]:
        raise NotImplementedError

    def set_state(self, key: StorageKey, state: Optional[str]) -> None:
        raise NotImplementedError

    def get_data(self, key: StorageKey) -> Dict[str, Any]:
        raise NotImplementedError

    def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass

    # ---- async API (defaults to sync) -----------------------------------
    async def aget_state(self, key: StorageKey) -> Optional[str]:
        return self.get_state(key)

    async def aset_state(self, key: StorageKey, state: Optional[str]) -> None:
        self.set_state(key, state)

    async def aget_data(self, key: StorageKey) -> Dict[str, Any]:
        return self.get_data(key)

    async def aset_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        self.set_data(key, data)

    async def aclose(self) -> None:
        self.close()


class MemoryStorage(BaseStorage):
    """In-memory storage (lost on restart). Thread-safe."""

    def __init__(self) -> None:
        self._states: Dict[StorageKey, str] = {}
        self._data: Dict[StorageKey, Dict[str, Any]] = {}
        self._lock = threading.RLock()

    def get_state(self, key: StorageKey) -> Optional[str]:
        with self._lock:
            return self._states.get(key)

    def set_state(self, key: StorageKey, state: Optional[str]) -> None:
        with self._lock:
            if state is None:
                self._states.pop(key, None)
            else:
                self._states[key] = state

    def get_data(self, key: StorageKey) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data.get(key, {}))

    def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        with self._lock:
            if data:
                self._data[key] = copy.deepcopy(data)
            else:
                self._data.pop(key, None)


class JSONFileStorage(MemoryStorage):
    """Persists states and data to a JSON file (good for small bots).

    Data must be JSON-serialisable.
    """

    def __init__(self, path: str) -> None:
        super().__init__()
        self.path = path
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        with open(self.path, encoding="utf-8") as f:
            raw = json.load(f)
        for k, v in raw.get("states", {}).items():
            self._states[self._key(k)] = v
        for k, v in raw.get("data", {}).items():
            self._data[self._key(k)] = v

    @staticmethod
    def _key(text: str) -> StorageKey:
        b, c, u = text.split(":")
        return StorageKey(int(b), int(c), int(u))

    def _save(self) -> None:
        payload = {
            "states": {str(k): v for k, v in self._states.items()},
            "data": {str(k): v for k, v in self._data.items()},
        }
        text = json.dumps(payload, ensure_ascii=False)
        # unique temp file in the same directory: atomic replace, and two storages
        # (or processes) on the same path never write into each other's temp file
        directory = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(self.path) + ".", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def set_state(self, key: StorageKey, state: Optional[str]) -> None:
        with self._lock:
            super().set_state(key, state)
            self._save()

    def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        # Round-trip through JSON *before* touching the stored data: non-serialisable
        # values raise here instead of poisoning every later save, and the data in
        # memory is exactly what a restart will load (e.g. int keys become str).
        data = json.loads(json.dumps(data, ensure_ascii=False)) if data else data
        with self._lock:
            super().set_data(key, data)
            self._save()


__all__ = ["StorageKey", "BaseStorage", "MemoryStorage", "JSONFileStorage"]
