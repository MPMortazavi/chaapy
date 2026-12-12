import json
from typing import Any, Callable, Dict, List
from urllib.parse import parse_qs

import httpx
import pytest

TOKEN = "123456:" + "a" * 32


class FakeServer:
    """Records requests and answers like the Chaapar Bot API."""

    def __init__(self) -> None:
        self.requests: List[Dict[str, Any]] = []
        self.responses: Dict[str, List[Any]] = {}

    def queue(self, method: str, *responses: Any) -> None:
        self.responses.setdefault(method, []).extend(responses)

    def handler(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        ctype = request.headers.get("content-type", "")
        body = request.read()
        if ctype.startswith("multipart/"):
            params = {"_multipart": body}
        else:
            params = {k: v[0] for k, v in parse_qs(body.decode()).items()}
        self.requests.append({"method": method, "params": params, "headers": dict(request.headers),
                              "path": request.url.path})
        queued = self.responses.get(method)
        if queued:
            item = queued.pop(0)
            if isinstance(item, httpx.Response):
                return item
            if callable(item):
                return item(request)
            status = item.get("error_code", 200) if isinstance(item, dict) and item.get("ok") is False else 200
            return httpx.Response(status, json=item)
        return httpx.Response(200, json={"ok": True, "result": default_result(method, params)})

    def last(self, method: str = None) -> Dict[str, Any]:
        reqs = [r for r in self.requests if method is None or r["method"] == method]
        return reqs[-1]


def default_result(method: str, params: Dict[str, Any]) -> Any:
    chat_id = int(params.get("chat_id") or params.get("user_id") or 1)
    if method in ("sendMessage", "forwardMessage", "editMessage"):
        return {"message_id": 1000, "chat_id": chat_id}
    if method == "getUpdates":
        return []
    return True


@pytest.fixture
def server() -> FakeServer:
    return FakeServer()


@pytest.fixture
def bot(server):
    from chaapar import Bot
    b = Bot(TOKEN, client=httpx.Client(transport=httpx.MockTransport(server.handler)))
    yield b
    b.close()


@pytest.fixture
async def abot(server):
    from chaapar import AsyncBot
    b = AsyncBot(TOKEN, client=httpx.AsyncClient(transport=httpx.MockTransport(server.handler)))
    yield b
    await b.close()


def make_message(update_id=1, text="hi", user_id=5, chat_id=1, chat_type="private", **extra):
    msg = {"message_id": update_id, "from": {"id": user_id, "username": "u", "name": "U"},
           "chat": {"id": chat_id, "type": chat_type}, "date": 1771000000, "text": text}
    msg.update(extra)
    return {"update_id": update_id, "message": msg}


def make_callback(update_id=1, data="x", user_id=5, chat_id=1, message_id=10):
    return {"update_id": update_id, "callback_query": {
        "id": str(update_id), "from": {"id": user_id}, "data": data,
        "message": {"message_id": message_id, "chat": {"id": chat_id, "type": "private"}}}}
