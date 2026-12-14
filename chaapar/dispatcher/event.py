"""Event observers, handlers and middlewares."""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from ..filters.base import call_with_data, run_filter

Middleware = Callable[[Callable[[Any, Dict[str, Any]], Awaitable[Any]], Any, Dict[str, Any]], Any]


class _Unhandled:
    def __repr__(self) -> str:
        return "UNHANDLED"

    def __bool__(self) -> bool:
        return False


UNHANDLED: Any = _Unhandled()


class SkipHandler(Exception):
    """Raise inside a handler to let the next matching handler run."""


class CancelHandler(Exception):
    """Raise inside a middleware/handler to stop processing the event."""


@dataclass
class HandlerObject:
    callback: Callable[..., Any]
    filters: Tuple[Any, ...] = ()
    flags: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_async(self) -> bool:
        cb = self.callback
        return inspect.iscoroutinefunction(cb) or inspect.iscoroutinefunction(getattr(cb, "__call__", None))

    async def check(self, event: Any, data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        injected: Dict[str, Any] = {}
        for flt in self.filters:
            res = await run_filter(flt, event, {**data, **injected})
            if not res:
                return False, {}
            if isinstance(res, dict):
                injected.update(res)
        return True, injected

    async def call(self, event: Any, data: Dict[str, Any]) -> Any:
        result = call_with_data(self.callback, event, data)
        if inspect.isawaitable(result):
            result = await result
        return result


async def _maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


class BaseMiddleware:
    """Class-based middleware.

    >>> class Logging(BaseMiddleware):
    ...     async def __call__(self, handler, event, data):
    ...         print("before")
    ...         result = await handler(event, data)
    ...         print("after")
    ...         return result

    Plain functions work too (sync or async) as long as they return
    ``handler(event, data)``.
    """

    async def __call__(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
                       event: Any, data: Dict[str, Any]) -> Any:  # pragma: no cover
        return await handler(event, data)


class _MiddlewareManager:
    def __init__(self) -> None:
        self._items: List[Middleware] = []

    def register(self, middleware: Middleware) -> Middleware:
        self._items.append(middleware)
        return middleware

    def __call__(self, middleware: Optional[Middleware] = None) -> Any:
        if middleware is None:
            return self.register
        return self.register(middleware)

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def wrap(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
             extra: Tuple[Middleware, ...] = ()) -> Callable[[Any, Dict[str, Any]], Awaitable[Any]]:
        chain = handler
        for mw in reversed(list(extra) + self._items):
            chain = _bind_middleware(mw, chain)
        return chain


def _bind_middleware(mw: Middleware, nxt: Callable[[Any, Dict[str, Any]], Awaitable[Any]]):  # type: ignore[no-untyped-def]
    async def wrapped(event: Any, data: Dict[str, Any]) -> Any:
        return await _maybe_await(mw(nxt, event, data))
    return wrapped


class EventObserver:
    """``router.message``, ``router.channel_post``, ``router.callback_query``,
    ``router.inline_query``, ``router.errors``.

    Use as a decorator: ``@router.message(F.text == "hi")``.
    """

    def __init__(self, router: Any, event_name: str) -> None:
        self.router = router
        self.event_name = event_name
        self.handlers: List[HandlerObject] = []
        self._filters: List[Any] = []
        self.middleware = _MiddlewareManager()
        self.outer_middleware = _MiddlewareManager()

    def filter(self, *filters: Any) -> None:
        """Filters applied to every handler of this observer in this router."""
        self._filters.extend(filters)

    def register(self, callback: Callable[..., Any], *filters: Any, flags: Optional[Dict[str, Any]] = None,
                 **kwargs: Any) -> Callable[..., Any]:
        from ..filters.base import Text  # local import to avoid cycles
        filters_list = list(filters)
        if kwargs:  # shortcuts: text="...", commands=[...]
            if "text" in kwargs:
                filters_list.append(Text(kwargs.pop("text")))
            if "commands" in kwargs:
                from ..filters.base import Command
                cmds = kwargs.pop("commands")
                filters_list.append(Command(*(cmds if isinstance(cmds, (list, tuple, set)) else [cmds])))
            if kwargs:
                raise TypeError(f"Unknown handler options: {', '.join(kwargs)}")
        self.handlers.append(HandlerObject(callback, tuple(filters_list), flags or {}))
        return callback

    def __call__(self, *filters: Any, flags: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Callable[..., Any]:
        def decorator(callback: Callable[..., Any]) -> Callable[..., Any]:
            return self.register(callback, *filters, flags=flags, **kwargs)
        return decorator

    async def check_root_filters(self, event: Any, data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        injected: Dict[str, Any] = {}
        for flt in self._filters:
            res = await run_filter(flt, event, {**data, **injected})
            if not res:
                return False, {}
            if isinstance(res, dict):
                injected.update(res)
        return True, injected

    def _parent_middlewares(self) -> Tuple[Middleware, ...]:
        """Inner middlewares of the parent routers (root first)."""
        items: List[Middleware] = []
        chain = getattr(self.router, "chain_head", None) or [self.router]
        for router in reversed(chain[1:]):
            observers = getattr(router, "observers", {})
            parent = observers.get(self.event_name)
            if parent is not None:
                items.extend(parent.middleware)
        return tuple(items)

    async def trigger(self, event: Any, data: Dict[str, Any]) -> Any:
        """Run the first handler whose filters pass (inner middlewares included).

        Inner middlewares registered on parent routers (e.g. ``dp.message.middleware``)
        also wrap the handlers of their sub-routers.
        """
        parent_mws: Optional[Tuple[Middleware, ...]] = None
        for handler in self.handlers:
            ok, injected = await handler.check(event, data)
            if not ok:
                continue
            handler_data = {**data, **injected, "handler": handler}

            async def call(ev: Any, d: Dict[str, Any], _h: HandlerObject = handler) -> Any:
                return await _h.call(ev, d)

            if parent_mws is None:
                parent_mws = self._parent_middlewares()
            try:
                return await self.middleware.wrap(call, parent_mws)(event, handler_data)
            except SkipHandler:
                continue
        return UNHANDLED


class SimpleEventObserver:
    """``dispatcher.startup`` / ``dispatcher.shutdown`` hooks."""

    def __init__(self) -> None:
        self.callbacks: List[Callable[..., Any]] = []

    def register(self, callback: Callable[..., Any]) -> Callable[..., Any]:
        self.callbacks.append(callback)
        return callback

    def __call__(self, callback: Optional[Callable[..., Any]] = None) -> Any:
        if callback is None:
            return self.register
        return self.register(callback)

    async def trigger(self, data: Dict[str, Any]) -> None:
        for cb in self.callbacks:
            params = inspect.signature(cb).parameters
            if any(p.kind is p.VAR_KEYWORD for p in params.values()):
                res = cb(**data)
            else:
                res = cb(**{k: v for k, v in data.items() if k in params})
            await _maybe_await(res)


@dataclass
class ErrorEvent:
    """Passed to error handlers (``@router.errors()``)."""

    update: Any
    exception: BaseException
