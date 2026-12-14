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
    >>> @router.channel_post(F.text)
    ... async def post(message): ...
    >>> @router.inline_query()
    ... async def inline(query): ...
    """

    EVENTS = ("message", "channel_post", "callback_query", "inline_query")

    def __init__(self, *, name: Optional[str] = None) -> None:
        self.name = name or hex(id(self))
        self.parent_router: Optional["Router"] = None
        self.sub_routers: List["Router"] = []

        self.message = EventObserver(self, "message")
        self.channel_post = EventObserver(self, "channel_post")
        self.callback_query = EventObserver(self, "callback_query")
        self.inline_query = EventObserver(self, "inline_query")
        self.errors = EventObserver(self, "errors")
        self.observers: Dict[str, EventObserver] = {
            "message": self.message,
            "channel_post": self.channel_post,
            "callback_query": self.callback_query,
            "inline_query": self.inline_query,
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

    @property
    def chain_head(self) -> List["Router"]:
        """This router and its parents, nearest first."""
        out: List[Router] = []
        router: Optional[Router] = self
        while router is not None:
            out.append(router)
            router = router.parent_router
        return out

    # propagation ------------------------------------------------------------
    async def propagate_event(self, event_type: str, event: Any, data: Dict[str, Any]) -> Any:
        """Run this router's handlers, then its sub-routers.

        Semantics: outer middlewares wrap the whole subtree (this router and
        its sub-routers), and when the router-level filters (``observer.filter``)
        reject the event, the sub-routers are skipped too.
        """
        observer = self.observers.get(event_type)

        async def process(ev: Any, d: Dict[str, Any]) -> Any:
            return await self._propagate_event(observer, event_type, ev, d)

        if observer is not None and len(observer.outer_middleware):
            return await observer.outer_middleware.wrap(process)(event, data)
        return await process(event, data)

    async def _propagate_event(self, observer: Optional[EventObserver], event_type: str,
                               event: Any, data: Dict[str, Any]) -> Any:
        if observer is not None:
            ok, injected = await observer.check_root_filters(event, data)
            if not ok:
                return UNHANDLED
            if injected:
                data = {**data, **injected}
            if observer.handlers:
                result = await observer.trigger(event, {**data, "event_router": self})
                if result is not UNHANDLED:
                    return result
        for sub in self.sub_routers:
            # each sub-router gets its own copy: values its middlewares write into
            # ``data`` must not leak into its sibling routers
            result = await sub.propagate_event(event_type, event, dict(data))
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
