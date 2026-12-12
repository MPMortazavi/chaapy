"""Redis FSM storage. Install with ``pip install "chaapar-bot[redis]"``.

Works for both sync and async bots: sync handlers use ``redis.Redis``, async
handlers use ``redis.asyncio.Redis``. Clients are created lazily, so only the one
you use is ever opened.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, Optional

from .storage import BaseStorage, StorageKey

try:  # pragma: no cover - import guard
    import redis as _redis
    import redis.asyncio as _aredis
except ImportError:  # pragma: no cover
    _redis = None
    _aredis = None


class RedisStorage(BaseStorage):
    """FSM storage in Redis.

    >>> storage = RedisStorage.from_url("redis://localhost:6379/0", state_ttl=86400)
    >>> dp = Dispatcher(storage=storage)

    * ``prefix``: key prefix (default ``"fsm"``), keys look like ``fsm:<bot>:<chat>:<user>:state``.
    * ``state_ttl`` / ``data_ttl``: seconds before an idle state/data expires (``None`` = never).
    * ``json_dumps`` / ``json_loads``: custom (de)serialisers for data.
    """

    def __init__(self, redis: Any = None, *, aredis: Any = None, url: Optional[str] = None,
                 prefix: str = "fsm", state_ttl: Optional[int] = None, data_ttl: Optional[int] = None,
                 json_dumps: Callable[[Any], str] = lambda o: json.dumps(o, ensure_ascii=False),
                 json_loads: Callable[[str], Any] = json.loads,
                 connection_kwargs: Optional[Dict[str, Any]] = None) -> None:
        if redis is None and aredis is None and url is None:
            raise ValueError("pass a redis client or url")
        self._redis = redis
        self._aredis = aredis
        self.url = url
        self.prefix = prefix
        self.state_ttl = state_ttl
        self.data_ttl = data_ttl
        self._dumps = json_dumps
        self._loads = json_loads
        self._conn_kwargs = connection_kwargs or {}

    @classmethod
    def from_url(cls, url: str, **kwargs: Any) -> "RedisStorage":
        return cls(url=url, **kwargs)

    # -- clients ---------------------------------------------------------------
    @staticmethod
    def _require() -> None:
        if _redis is None:
            raise ImportError('RedisStorage needs redis: pip install "chaapar-bot[redis]"')

    @property
    def redis(self) -> Any:
        if self._redis is None:
            self._require()
            self._redis = _redis.Redis.from_url(self.url, **self._conn_kwargs)
        return self._redis

    @property
    def aredis(self) -> Any:
        if self._aredis is None:
            self._require()
            self._aredis = _aredis.Redis.from_url(self.url, **self._conn_kwargs)
        return self._aredis

    def _k(self, key: StorageKey, part: str) -> str:
        return f"{self.prefix}:{key}:{part}"

    @staticmethod
    def _str(value: Any) -> Optional[str]:
        if value is None:
            return None
        return value.decode() if isinstance(value, bytes) else str(value)

    # -- sync ------------------------------------------------------------------
    def get_state(self, key: StorageKey) -> Optional[str]:
        return self._str(self.redis.get(self._k(key, "state")))

    def set_state(self, key: StorageKey, state: Optional[str]) -> None:
        if state is None:
            self.redis.delete(self._k(key, "state"))
        else:
            self.redis.set(self._k(key, "state"), state, ex=self.state_ttl)

    def get_data(self, key: StorageKey) -> Dict[str, Any]:
        raw = self._str(self.redis.get(self._k(key, "data")))
        return self._loads(raw) if raw else {}

    def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        if not data:
            self.redis.delete(self._k(key, "data"))
        else:
            self.redis.set(self._k(key, "data"), self._dumps(data), ex=self.data_ttl)

    def close(self) -> None:
        if self._redis is not None and self.url is not None:
            self._redis.close()

    # -- async -----------------------------------------------------------------
    async def aget_state(self, key: StorageKey) -> Optional[str]:
        return self._str(await self.aredis.get(self._k(key, "state")))

    async def aset_state(self, key: StorageKey, state: Optional[str]) -> None:
        if state is None:
            await self.aredis.delete(self._k(key, "state"))
        else:
            await self.aredis.set(self._k(key, "state"), state, ex=self.state_ttl)

    async def aget_data(self, key: StorageKey) -> Dict[str, Any]:
        raw = self._str(await self.aredis.get(self._k(key, "data")))
        return self._loads(raw) if raw else {}

    async def aset_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        if not data:
            await self.aredis.delete(self._k(key, "data"))
        else:
            await self.aredis.set(self._k(key, "data"), self._dumps(data), ex=self.data_ttl)

    async def aclose(self) -> None:
        if self._aredis is not None and self.url is not None:
            await self._aredis.aclose() if hasattr(self._aredis, "aclose") else await self._aredis.close()
        self.close()


__all__ = ["RedisStorage"]
