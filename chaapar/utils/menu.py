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

The route to the current submenu is kept in the button's callback data
(``mn:<menu>:<id>/<id>/...``), so "back" returns to where the user came from even
when a submenu is linked from several places, survives restarts and needs no
FSM. Callback data is limited to 64 bytes: keep ids short.
"""
from __future__ import annotations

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
    path: str


def _text(value: TextLike) -> str:
    if callable(value) and not isinstance(value, str) and not hasattr(value, "__html__"):
        value = value()
    return str(value)


class MenuNode:
    """A submenu (has children) or a leaf/action button. Create with :meth:`submenu`/:meth:`button`."""

    def __init__(self, menu: "Menu", node_id: str, text: TextLike, *, title: Optional[TextLike] = None,
                 columns: Optional[int] = None, is_submenu: bool = False, url: Optional[str] = None) -> None:
        self.menu = menu
        self.id = node_id
        self.text = text
        self.title = title if title is not None else text
        self.columns = columns
        self.is_submenu = is_submenu
        self.url = url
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
        node = MenuNode(self.menu, "", text, url=url)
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
        self.url = None


@dataclass
class MenuAction:
    """Injected as ``menu_action`` for a pressed action button."""

    id: str
    path: Tuple[str, ...]
    node: MenuNode


class _MenuFilter(Filter):
    def __init__(self, menu: "Menu", ids: Optional[frozenset], navigation: bool) -> None:
        self.menu = menu
        self.ids = ids
        self.navigation = navigation

    def __call__(self, event: Any, **data: Any) -> Any:
        found = self.menu.resolve(getattr(event, "data", None))
        if found is None:
            return False
        path, node = found
        if self.navigation:
            return {"menu_path": path} if node.is_submenu else False
        if node.is_submenu or (self.ids is not None and node.id not in self.ids):
            return False
        return {"menu_action": MenuAction(id=node.id, path=path, node=node), "callback_data": None}


class Menu(Router):
    """A menu tree that is also a :class:`Router` (include it to get navigation).

    :param name: menu id in callback data (short, ``[A-Za-z0-9_-]``).
    :param title: text shown above the root buttons (str, lazy text or a callable).
    :param columns: buttons per row (default 1; a submenu can override).
    :param back_text: text of the back button (``None`` hides it).
    :param home_text: optional button that jumps back to the root from depth >= 2.
    """

    def __init__(self, name: str, title: TextLike, *, columns: int = 1, back_text: Optional[str] = "« بازگشت",
                 home_text: Optional[str] = None) -> None:
        if not _ID_RE.match(name):
            raise ValueError("menu name must be 1-32 chars of A-Z, a-z, 0-9, _ and -")
        super().__init__(name=f"menu:{name}")
        self.menu_name = name
        self.columns = columns
        self.back_text = back_text
        self.home_text = home_text
        self._nodes: Dict[str, MenuNode] = {}
        self.root = MenuNode(self, "", title, title=title, columns=columns, is_submenu=True)
        self.callback_query.register(self._navigate, _MenuFilter(self, None, navigation=True))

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

    def node(self, node_id: str) -> MenuNode:
        return self.root if node_id == "" else self._nodes[node_id]

    # -- paths -----------------------------------------------------------------
    def resolve(self, data: Any) -> Optional[Tuple[Tuple[str, ...], MenuNode]]:
        """``(path, node)`` for callback data of this menu, else ``None`` (also for forged routes)."""
        if not isinstance(data, str) or not data.startswith(f"{MenuCallback.__prefix__}:{self.menu_name}:"):
            return None
        try:
            cb = MenuCallback.unpack(data)
        except (ValueError, TypeError):
            return None
        if cb.menu != self.menu_name:
            return None
        path = tuple(p for p in cb.path.split("/") if p) if cb.path else ()
        node = self.root
        for node_id in path:
            nxt = next((c for c in node.children if c.id == node_id and not getattr(c, "url", None)), None)
            if nxt is None:
                return None
            node = nxt.target if isinstance(nxt, _Link) else nxt
        return path, node

    def callback(self, path: Tuple[str, ...]) -> str:
        """Packed callback data for a route (raises ``ValueError`` over 64 bytes)."""
        try:
            return MenuCallback(menu=self.menu_name, path="/".join(path)).pack()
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
            if child.url:
                buttons.append(InlineKeyboardButton(text=text, url=child.url))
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

    async def _navigate(self, query: Any, menu_path: Tuple[str, ...]) -> Any:
        message = getattr(query, "message", None)
        if message is not None:
            await maybe_await(message.edit_text(self.text(menu_path), reply_markup=self.markup(menu_path)))
        return await maybe_await(query.answer())


__all__ = ["Menu", "MenuNode", "MenuAction", "MenuCallback"]
