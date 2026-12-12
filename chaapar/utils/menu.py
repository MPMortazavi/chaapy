"""Multi-level inline menus defined in code, with a back stack.

>>> menu = Menu("main", "منوی اصلی")
>>> settings = menu.submenu("set", "⚙️ تنظیمات", title="تنظیمات")
>>> settings.button("lang", "🌐 زبان")
>>> menu.button("about", "ℹ️ درباره ما")
>>> dp.include_router(menu)                    # navigation (open submenu / back) is built in
>>> @dp.message(Command("menu"))
... async def open_menu(message):
...     await menu.answer(message)
>>> @dp.callback_query(menu.action("lang"))     # your code for the leaf buttons
... async def lang(query, menu_action):
...     await query.answer("زبان")

Nothing is stored: each press re-renders the menu from code. The route to the
current submenu is kept in the button's callback data
(``mn:<menu>:<fingerprint>:<id>/<id>/...``), so "back" returns to where the user
came from even when a submenu is linked from several places, survives restarts
and needs no FSM. The short fingerprint of the menu's structure detects buttons of
an outdated menu (e.g. after a deploy changed it): such a press is answered with
``stale_text`` and the message shows the current root menu. Navigation presses
are answered automatically, and so are action presses handled by handlers
registered on the menu itself (``@menu.on_action(...)``) that did not answer.
Callback data is limited to 64 bytes: keep ids short.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from ..dispatcher.router import Router
from ..filters.base import Filter
from ..filters.callback_data import CallbackData
from ..types.keyboards import InlineKeyboardButton, InlineKeyboardMarkup
from ._maybe import maybe_await
from .keyboard import InlineKeyboardBuilder

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
TextLike = Union[str, Any, Callable[[], Any]]


class MenuCallback(CallbackData, prefix="mn"):
    menu: str
    fp: str
    path: str


def _text(value: TextLike) -> str:
    if callable(value) and not isinstance(value, str):
        value = value()
    return str(value)


class MenuNode:
    """A submenu (has children) or a leaf/action button. Create with :meth:`submenu`/:meth:`button`."""

    def __init__(self, menu: "Menu", node_id: str, text: TextLike, *, title: Optional[TextLike] = None,
                 columns: Optional[int] = None, is_submenu: bool = False, link_url: Optional[str] = None) -> None:
        self.menu = menu
        self.id = node_id
        self.text = text
        self.title = title if title is not None else text
        self.columns = columns
        self.is_submenu = is_submenu
        self.link_url = link_url
        self.children: List[MenuNode] = []
        self.parent: Optional[MenuNode] = None

    def __repr__(self) -> str:
        return f"<MenuNode {self.id!r} {'submenu' if self.is_submenu else 'button'}>"

    def _require_submenu(self) -> None:
        if not self.is_submenu:
            raise TypeError(f"{self!r} is a button; only submenus have children")

    def submenu(self, node_id: str, text: TextLike, *, title: Optional[TextLike] = None,
                columns: Optional[int] = None) -> "MenuNode":
        """Add a child submenu (pressing it opens its own buttons)."""
        self._require_submenu()
        return self._add(MenuNode(self.menu, node_id, text, title=title, columns=columns, is_submenu=True))

    def button(self, node_id: str, text: TextLike) -> "MenuNode":
        """Add an action button; handle it with ``menu.action(node_id)``."""
        self._require_submenu()
        return self._add(MenuNode(self.menu, node_id, text))

    def url(self, text: TextLike, url: str) -> "MenuNode":
        """Add a link button (no callback, no id needed)."""
        self._require_submenu()
        node = MenuNode(self.menu, "", text, link_url=url)
        node.parent = self
        self.children.append(node)
        return node

    def link(self, node: "MenuNode", text: Optional[TextLike] = None) -> "MenuNode":
        """Show an existing submenu here too; "back" from it returns here."""
        self._require_submenu()
        if node.menu is not self.menu or not node.is_submenu:
            raise ValueError("link() needs a submenu of the same menu")
        alias = _Link(node, text)
        self.children.append(alias)  # type: ignore[arg-type]
        return node

    def _add(self, node: "MenuNode") -> "MenuNode":
        self.menu._register(node)
        node.parent = self
        self.children.append(node)
        return node


class _Link:
    """A child entry that points at a submenu defined elsewhere."""

    def __init__(self, target: MenuNode, text: Optional[TextLike]) -> None:
        self.target = target
        self.text = text if text is not None else target.text
        self.id = target.id
        self.link_url = None


@dataclass
class MenuAction:
    """Injected as ``menu_action`` for a pressed action button."""

    id: str
    path: Tuple[str, ...]
    node: MenuNode


class _MenuFilter(Filter):
    def __init__(self, menu: "Menu", ids: Optional[frozenset], navigation: bool, stale: bool = False) -> None:
        self.menu = menu
        self.ids = ids
        self.navigation = navigation
        self.stale = stale

    def __call__(self, event: Any, **data: Any) -> Any:
        raw = getattr(event, "data", None)
        found = self.menu.resolve(raw)
        if self.stale:  # this menu's prefix, but an old fingerprint or a route that no longer exists
            return found is None and self.menu.owns(raw)
        if found is None:
            return False
        path, node = found
        if self.navigation:
            return {"menu_path": path} if node.is_submenu else False
        if node.is_submenu or (self.ids is not None and node.id not in self.ids):
            return False
        return {"menu_action": MenuAction(id=node.id, path=path, node=node)}


class Menu(Router):
    """A menu tree that is also a :class:`Router` (include it to get navigation).

    :param name: menu id in callback data (short, ``[A-Za-z0-9_-]``).
    :param title: text shown above the root buttons (str, lazy text or a callable).
    :param columns: buttons per row (default 1; a submenu can override).
    :param back_text: text of the back button (``None`` hides it).
    :param home_text: optional button that jumps back to the root from depth >= 2.
    """

    def __init__(self, name: str, title: TextLike, *, columns: int = 1, back_text: Optional[str] = "« بازگشت",
                 home_text: Optional[str] = None,
                 stale_text: Optional[str] = "این منو قدیمی بود؛ منوی تازه را ببینید.") -> None:
        if not _ID_RE.match(name):
            raise ValueError("menu name must be 1-32 chars of A-Z, a-z, 0-9, _ and -")
        super().__init__(name=f"menu:{name}")
        self.menu_name = name
        self.columns = columns
        self.back_text = back_text
        self.home_text = home_text
        self.stale_text = stale_text
        self._nodes: Dict[str, MenuNode] = {}
        self._fp: Optional[str] = None
        self.root = MenuNode(self, "", title, title=title, columns=columns, is_submenu=True)
        self.callback_query.register(self._navigate, _MenuFilter(self, None, navigation=True))
        self.callback_query.register(self._stale, _MenuFilter(self, None, navigation=False, stale=True))
        self.callback_query.middleware(_auto_answer)

    # -- building (delegates to the root) -------------------------------------
    def submenu(self, node_id: str, text: TextLike, *, title: Optional[TextLike] = None,
                columns: Optional[int] = None) -> MenuNode:
        return self.root.submenu(node_id, text, title=title, columns=columns)

    def button(self, node_id: str, text: TextLike) -> MenuNode:  # type: ignore[override]
        return self.root.button(node_id, text)

    def url(self, text: TextLike, url: str) -> MenuNode:
        return self.root.url(text, url)

    def link(self, node: MenuNode, text: Optional[TextLike] = None) -> MenuNode:
        return self.root.link(node, text)

    def _register(self, node: MenuNode) -> None:
        if not _ID_RE.match(node.id):
            raise ValueError(f"menu id {node.id!r} must be 1-32 chars of A-Z, a-z, 0-9, _ and -")
        if node.id in self._nodes:
            raise ValueError(f"duplicate menu id {node.id!r} in menu {self.menu_name!r}")
        self._nodes[node.id] = node
        self._fp = None

    def node(self, node_id: str) -> MenuNode:
        return self.root if node_id == "" else self._nodes[node_id]

    # -- paths -----------------------------------------------------------------
    @property
    def fingerprint(self) -> str:
        """4 hex chars that change when the menu's structure (ids and nesting) changes."""
        if self._fp is None:
            def shape(node: Any) -> str:
                if isinstance(node, _Link):
                    return f"@{node.id}"
                if not node.is_submenu:
                    return node.id if not node.link_url else "~"
                return node.id + "(" + ",".join(shape(c) for c in node.children) + ")"
            self._fp = hashlib.sha1(shape(self.root).encode()).hexdigest()[:4]
        return self._fp

    def owns(self, data: Any) -> bool:
        """``True`` for callback data that starts like this menu's buttons."""
        return isinstance(data, str) and data.startswith(f"{MenuCallback.__prefix__}:{self.menu_name}:")

    def resolve(self, data: Any) -> Optional[Tuple[Tuple[str, ...], MenuNode]]:
        """``(path, node)`` for current callback data of this menu, else ``None``
        (other data, an outdated fingerprint or a route that does not exist)."""
        if not self.owns(data):
            return None
        try:
            cb = MenuCallback.unpack(data)
        except (ValueError, TypeError):
            return None
        if cb.menu != self.menu_name or cb.fp != self.fingerprint:
            return None
        path = tuple(p for p in cb.path.split("/") if p) if cb.path else ()
        node = self.root
        for node_id in path:
            nxt = next((c for c in node.children if c.id == node_id and not c.link_url), None)
            if nxt is None:
                return None
            node = nxt.target if isinstance(nxt, _Link) else nxt
        return path, node

    def callback(self, path: Tuple[str, ...]) -> str:
        """Packed callback data for a route (raises ``ValueError`` over 64 bytes)."""
        try:
            return MenuCallback(menu=self.menu_name, fp=self.fingerprint, path="/".join(path)).pack()
        except ValueError as exc:
            raise ValueError(f"menu route {'/'.join(path)!r} does not fit in 64 bytes of callback "
                             "data; use shorter ids or a shallower menu") from exc

    @staticmethod
    def _child_path(path: Tuple[str, ...], child_id: str) -> Tuple[str, ...]:
        if child_id in path:  # a link back to a submenu on the route: go up instead of growing
            return path[: path.index(child_id) + 1]
        return (*path, child_id)

    # -- rendering ---------------------------------------------------------------
    def _node_at(self, path: Union[str, Tuple[str, ...]]) -> Tuple[Tuple[str, ...], MenuNode]:
        if isinstance(path, str):
            path = tuple(p for p in path.split("/") if p)
        found = self.resolve(self.callback(tuple(path)))
        if found is None:
            raise KeyError(f"no submenu at route {'/'.join(path)!r}")
        return found

    def text(self, path: Union[str, Tuple[str, ...]] = ()) -> str:
        """Title of the submenu at ``path`` (``"set/lang"`` or ``("set", "lang")``)."""
        _, node = self._node_at(path)
        return _text(node.title)

    def keyboard(self, path: Union[str, Tuple[str, ...]] = ()) -> InlineKeyboardBuilder:
        """Buttons of the submenu at ``path`` plus back/home; returns a builder you can extend."""
        path, node = self._node_at(path)
        if not node.is_submenu:
            raise KeyError(f"{node!r} is a button, not a submenu")
        kb = InlineKeyboardBuilder()
        buttons: List[InlineKeyboardButton] = []
        for child in node.children:
            text = _text(child.text)
            if child.link_url:
                buttons.append(InlineKeyboardButton(text=text, url=child.link_url))
            else:
                buttons.append(InlineKeyboardButton(text=text, callback_data=self.callback(self._child_path(path, child.id))))
        width = node.columns or self.columns
        for i in range(0, len(buttons), width):
            kb.row(*buttons[i:i + width])
        nav: List[InlineKeyboardButton] = []
        if path and self.back_text is not None:
            nav.append(InlineKeyboardButton(text=_text(self.back_text), callback_data=self.callback(path[:-1])))
        if len(path) >= 2 and self.home_text is not None:
            nav.append(InlineKeyboardButton(text=_text(self.home_text), callback_data=self.callback(())))
        if nav:
            kb.row(*nav)
        return kb

    def markup(self, path: Union[str, Tuple[str, ...]] = ()) -> InlineKeyboardMarkup:
        return self.keyboard(path).as_markup()

    def answer(self, message: Any, path: Union[str, Tuple[str, ...]] = ()) -> Any:
        """Send the submenu at ``path`` (root by default) to the message's chat.

        Returns the sent message (an awaitable for ``AsyncBot``), like ``message.answer``.
        """
        return message.answer(self.text(path), reply_markup=self.markup(path))

    def action(self, *ids: str) -> Filter:
        """Matches presses on these action buttons (any action button when no id is given).

        Injects ``menu_action`` (:class:`MenuAction` with ``id``, ``path`` and ``node``).
        """
        for i in ids:
            node = self._nodes.get(i)
            if node is None or node.is_submenu:
                raise KeyError(f"{i!r} is not an action button of menu {self.menu_name!r}")
        return _MenuFilter(self, frozenset(ids) if ids else None, navigation=False)

    def on_action(self, *ids: str, **kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: handle these action buttons on the menu router itself.

        Same as ``@menu.callback_query(menu.action(*ids))``; the press is answered
        automatically after the handler unless the handler answered it.
        """
        return self.callback_query(self.action(*ids), **kwargs)

    async def _navigate(self, query: Any, menu_path: Tuple[str, ...]) -> Any:
        message = getattr(query, "message", None)
        if message is not None:
            await maybe_await(message.edit_text(self.text(menu_path), reply_markup=self.markup(menu_path)))
        return await maybe_await(query.answer())

    async def _stale(self, query: Any) -> Any:
        message = getattr(query, "message", None)
        if message is not None:
            await maybe_await(message.edit_text(self.text(), reply_markup=self.markup()))
        return await maybe_await(query.answer(self.stale_text))


async def _auto_answer(handler: Callable[..., Any], event: Any, data: Dict[str, Any]) -> Any:
    """Answer a callback press the handler left unanswered (so the button stops spinning)."""
    result = await handler(event, data)
    if not getattr(event, "_answered", False) and hasattr(event, "answer"):
        await maybe_await(event.answer())
    return result


__all__ = ["Menu", "MenuNode", "MenuAction", "MenuCallback"]
