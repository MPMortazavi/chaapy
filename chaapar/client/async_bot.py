from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Dict, Optional

import httpx

from ..exceptions import ChaaparNetworkError, TooManyRequests
from .base import BaseBot, FileValue, Parser, _DownloadSink

logger = logging.getLogger("chaapar.bot")


class AsyncBot(BaseBot):
    """Asynchronous Chaapar bot (every API method is a coroutine).

    >>> async with AsyncBot("123:...") as bot:
    ...     await bot.send_message(chat_id=1, text="سلام")
    """

    def __init__(self, token: str, *, client: Optional[httpx.AsyncClient] = None, **kwargs: Any) -> None:
        super().__init__(token, **kwargs)
        self._client = client
        self._own_client = client is None

    @property
    def is_async(self) -> bool:
        return True

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        if self._client is not None and self._own_client:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "AsyncBot":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    async def _call(  # type: ignore[override]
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
                response = await self.client.post(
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
                await asyncio.sleep(e.retry_after)
                continue
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as e:
                # the request never reached the server -> safe to retry
                if attempt > self.max_retries:
                    raise ChaaparNetworkError(f"Cannot connect while calling {method}: {e}") from e
                await asyncio.sleep(min(2 ** attempt, 10))
                continue
            except httpx.HTTPError as e:
                # the request may have been processed: never retry (no duplicate messages)
                raise ChaaparNetworkError(f"Network error calling {method}: {e}") from e
            return parser(result) if parser else result

    async def download(self, file: Any, destination: Any = None, *, timeout: Optional[float] = None) -> Any:
        """Download a file the bot can access.

        :param file: a ``file_id``, a :class:`~chaapar.types.File` (``message.photo_file``,
            a ``getFile`` result...) or a :class:`~chaapar.types.Message` with a file.
        :param destination: ``None`` returns the content as ``bytes``; a path writes the
            file there (a directory gets the file's own name) and returns the
            :class:`~pathlib.Path`; a writable binary stream is written to and returned.

        Calls ``getFile`` when needed, then ``GET /bot-api/file/<file_path>`` with the
        token in an ``Authorization: Bearer`` header.
        """
        file_id, file_path, file_name = self._download_target(file)
        if file_path is None:
            info = await self.get_file(file_id)
            file_path = getattr(info, "file_path", None)
            file_name = file_name or getattr(info, "file_name", None)
        if not file_path:
            raise ValueError("getFile returned no file_path")
        file_name = os.path.basename(file_name or "") or os.path.basename(str(file_path)) or "file"
        url = self.file_url(file_path)
        attempt = 0
        while True:
            attempt += 1
            try:
                async with self.client.stream(
                        "GET", url, headers=self.build_download_headers(), timeout=timeout or self.timeout,
                ) as response:
                    if response.status_code != 200:
                        body = await response.aread()
                        raise self._download_error(response.status_code, body, response.headers)
                    sink = _DownloadSink(destination, file_name)
                    try:
                        async for chunk in response.aiter_bytes():
                            sink.write(chunk)
                    except BaseException:
                        sink.abort()
                        raise
                    return sink.finish()
            except TooManyRequests as e:
                if not self.retry_on_rate_limit or attempt > self.max_retries or e.retry_after > self.max_retry_after:
                    raise
                logger.warning("Rate limited on downloadFile, sleeping %ss", e.retry_after)
                await asyncio.sleep(e.retry_after)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as e:
                if attempt > self.max_retries:
                    raise ChaaparNetworkError(f"Cannot connect while downloading a file: {e}") from e
                await asyncio.sleep(min(2 ** attempt, 10))
            except httpx.HTTPError as e:
                raise ChaaparNetworkError(f"Network error while downloading a file: {e}") from e

    download_file = download
