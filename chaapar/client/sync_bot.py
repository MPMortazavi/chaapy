from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional

import httpx

from ..exceptions import ChaaparNetworkError, TooManyRequests
from .base import BaseBot, FileValue, Parser

logger = logging.getLogger("chaapar.bot")


class Bot(BaseBot):
    """Blocking (synchronous) Chaapar bot.

    >>> bot = Bot("123:...")
    >>> bot.send_message(chat_id=1, text="سلام")
    """

    def __init__(self, token: str, *, client: Optional[httpx.Client] = None, **kwargs: Any) -> None:
        super().__init__(token, **kwargs)
        self._client = client
        self._own_client = client is None

    @property
    def is_async(self) -> bool:
        return False

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout)
        return self._client

    def close(self) -> None:
        if self._client is not None and self._own_client:
            self._client.close()
            self._client = None

    def __enter__(self) -> "Bot":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def _call(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, FileValue]] = None,
        parser: Parser = None,
        timeout: Optional[float] = None,
    ) -> Any:
        data = self.prepare_data(params or {})
        prepared_files = self._files(files)  # type: ignore[arg-type]
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self.client.post(
                    self.build_url(method),
                    data=data,
                    files=prepared_files,
                    headers=self.build_headers(),
                    timeout=timeout or self.timeout,
                )
                try:
                    payload = response.json()
                except ValueError:
                    payload = {"ok": False, "error_code": response.status_code, "description": response.text[:200]}
                result = self._process_response(method, response.status_code, payload, response.headers)
            except TooManyRequests as e:
                if not self.retry_on_rate_limit or attempt > self.max_retries or e.retry_after > self.max_retry_after:
                    raise
                logger.warning("Rate limited on %s, sleeping %ss", method, e.retry_after)
                time.sleep(e.retry_after)
                continue
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as e:
                # the request never reached the server -> safe to retry
                if attempt > self.max_retries:
                    raise ChaaparNetworkError(f"Cannot connect while calling {method}: {e}") from e
                time.sleep(min(2 ** attempt, 10))
                continue
            except httpx.HTTPError as e:
                # the request may have been processed: never retry (no duplicate messages)
                raise ChaaparNetworkError(f"Network error calling {method}: {e}") from e
            return parser(result) if parser else result
