from __future__ import annotations

from typing import Any, Dict, List, Optional

from .event import UNHANDLED, CancelHandler, ErrorEvent, EventObserver, SimpleEventObserver


class Router:
    """Groups handlers. Routers can be nested with :meth:`include_router`.

    >>> router = Router(name="shop")
    >>> @router.message(Command("start"))
    ... async def start(message): ...
    >>> @router.callback_query(F.data == "buy")
    ... async def buy(query): ...
    """

    EVENTS = ("message", "callback_query")

    def __init__(self, *, name: Optional[str] = None) -> None:
        self.name = name or hex(id(self))
        self.parent_router: Optional["Router"] = None
        self.sub_routers: List["Router"] = []

        self.message = EventObserver(self, "message")
        self.callback_query = EventObserver(self, "callback_query")
        self.errors = EventObserver(self, "errors")
        self.observers: Dict[str, EventObserver] = {
            "message": self.message,
            "callback_query": self.callback_query,
            "errors": self.errors,
        }
        self.startup = SimpleEventObserver()
        self.shutdown = SimpleEventObserver()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name!r}>"

    # tree -------------------------------------------------------------------
    def include_router(self, router: "Router") -> "Router":
        if router is self:
            raise ValueError("A router cannot include itself")
        if router.parent_router is not None:
            raise RuntimeError(f"{router!r} is already attached to {router.parent_router!r}")
        parent: Optional[Router] = self
        while parent is not None:
            if parent is router:
                raise RuntimeError("Circular router inclusion")
            parent = parent.parent_router
        router.parent_router = self
        self.sub_routers.append(router)
        return router

    def include_routers(self, *routers: "Router") -> None:
        for r in routers:
            self.include_router(r)

    @property
    def chain_tail(self) -> List["Router"]:
        out = [self]
        for r in self.sub_routers:
            out.extend(r.chain_tail)
        return out

    # propagation ------------------------------------------------------------
    async def propagate_event(self, event_type: str, event: Any, data: Dict[str, Any]) -> Any:
        observer = self.observers.get(event_type)
        if observer is not None and (observer.handlers or len(observer.outer_middleware)):
            async def process(ev: Any, d: Dict[str, Any]) -> Any:
                ok, injected = await observer.check_root_filters(ev, d)
                if not ok:
                    return UNHANDLED
                return await observer.trigger(ev, {**d, **injected, "event_router": self})

            result = await observer.outer_middleware.wrap(process)(event, data)
            if result is not UNHANDLED:
                return result
        for sub in self.sub_routers:
            result = await sub.propagate_event(event_type, event, data)
            if result is not UNHANDLED:
                return result
        return UNHANDLED

    async def emit_startup(self, data: Dict[str, Any]) -> None:
        for r in self.chain_tail:
            await r.startup.trigger(data)

    async def emit_shutdown(self, data: Dict[str, Any]) -> None:
        for r in self.chain_tail:
            await r.shutdown.trigger(data)


__all__ = ["Router", "UNHANDLED", "CancelHandler", "ErrorEvent"]
