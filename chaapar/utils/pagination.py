"""Paginated inline keyboards: items -> pages with prev/next buttons.

>>> products = Pagination("prod", per_page=5)
>>> kb = products.keyboard(items, page=0, button=lambda p: (p.title, Product(id=p.id)))
>>> await message.answer("محصولات", reply_markup=kb.as_markup())
>>> @router.callback_query(products.filter())
... async def turn(query, page: int):
...     kb = products.keyboard(items, page, button=...)
...     await query.message.edit_text("محصولات", reply_markup=kb.as_markup())
...     await query.answer()

Pages are 0-based in code and callback data, and shown 1-based to the user.
"""
from __future__ import annotations

import math
from typing import Any, Callable, List, Optional, Sequence, Tuple, Union

from ..filters.base import Filter
from ..filters.callback_data import CallbackData
from ..types.keyboards import InlineKeyboardButton
from .keyboard import InlineKeyboardBuilder

ButtonSpec = Union[InlineKeyboardButton, Tuple[Any, Any]]


class PageCallback(CallbackData, prefix="pg"):
    """``pg:<name>:<page>``: the callback data of navigation buttons."""

    name: str
    page: int


def make_button(spec: ButtonSpec) -> InlineKeyboardButton:
    """``InlineKeyboardButton`` or ``(text, action)``: action is a ``CallbackData``,
    a callback string, or an ``http(s)://`` url."""
    if isinstance(spec, InlineKeyboardButton):
        return spec
    text, action = spec
    if isinstance(action, str) and action.startswith(("http://", "https://")):
        return InlineKeyboardButton(text=str(text), url=action)
    if not isinstance(action, str):
        pack = getattr(action, "pack", None)
        action = pack() if callable(pack) else str(action)
    return InlineKeyboardButton(text=str(text), callback_data=action)


class _PageFilter(Filter):
    def __init__(self, name: str) -> None:
        self.name = name

    def __call__(self, event: Any, **data: Any) -> Any:
        raw = getattr(event, "data", None)
        if not isinstance(raw, str) or not raw.startswith(PageCallback.__prefix__ + ":"):
            return False
        try:
            cb = PageCallback.unpack(raw)
        except (ValueError, TypeError):
            return False
        if cb.name != self.name:
            return False
        return {"callback_data": cb, "page": cb.page}


class Pagination:
    """Split items into pages and build their keyboard.

    :param name: identifies this pagination in callback data (short; no ``:``).
    :param per_page: items per page.
    :param columns: item buttons per row (1-8).
    :param prev_text / next_text: navigation button texts.
    :param first_text / last_text: optional "jump to first/last page" buttons.
    :param counter: page counter text (``{page}`` and ``{pages}``, 1-based) or ``None``
        to hide it. Pressing it re-opens the current page.
    :param wrap: "previous" on the first page goes to the last one and vice versa.

    The keyboard always fits the inline limits (8 rows of up to 8 buttons):
    ``ceil(per_page / columns)`` item rows plus one navigation row.
    """

    def __init__(self, name: str, *, per_page: int = 5, columns: int = 1,
                 prev_text: str = "«", next_text: str = "»",
                 first_text: Optional[str] = None, last_text: Optional[str] = None,
                 counter: Optional[str] = "{page}/{pages}", wrap: bool = False) -> None:
        if per_page < 1:
            raise ValueError("per_page must be >= 1")
        if not 1 <= columns <= InlineKeyboardBuilder.max_width:
            raise ValueError(f"columns must be 1..{InlineKeyboardBuilder.max_width}")
        rows = math.ceil(per_page / columns) + 1
        if rows > InlineKeyboardBuilder.max_rows:
            raise ValueError(f"per_page={per_page} with columns={columns} needs {rows} rows "
                             f"(max {InlineKeyboardBuilder.max_rows} including the navigation row)")
        PageCallback(name=name, page=10 ** 9).pack()  # name has no ':' and fits 64 bytes
        self.name = name
        self.per_page = per_page
        self.columns = columns
        self.prev_text = prev_text
        self.next_text = next_text
        self.first_text = first_text
        self.last_text = last_text
        self.counter = counter
        self.wrap = wrap

    # -- numbers ---------------------------------------------------------------
    def page_count(self, total: int) -> int:
        """Number of pages for ``total`` items (at least 1)."""
        return max(1, math.ceil(max(0, total) / self.per_page))

    def clamp(self, page: int, total: int) -> int:
        """``page`` limited to ``0..page_count-1`` (stale buttons after items changed)."""
        return min(max(0, int(page)), self.page_count(total) - 1)

    def slice(self, items: Sequence[Any], page: int) -> List[Any]:
        """The items shown on ``page`` (clamped)."""
        page = self.clamp(page, len(items))
        start = page * self.per_page
        return list(items[start:start + self.per_page])

    def callback(self, page: int) -> str:
        """Packed callback data that opens ``page``."""
        return PageCallback(name=self.name, page=int(page)).pack()

    def filter(self) -> Filter:
        """Matches presses on this pagination's buttons; injects ``page`` and ``callback_data``."""
        return _PageFilter(self.name)

    # -- buttons ---------------------------------------------------------------
    def nav_buttons(self, page: int, total: int) -> List[InlineKeyboardButton]:
        """The navigation row (empty when everything fits on one page)."""
        pages = self.page_count(total)
        page = self.clamp(page, total)
        if pages <= 1:
            return []
        row: List[InlineKeyboardButton] = []

        def btn(text: str, target: int) -> InlineKeyboardButton:
            return InlineKeyboardButton(text=str(text), callback_data=self.callback(target))

        if self.first_text is not None and page > 0:
            row.append(btn(self.first_text, 0))
        if page > 0:
            row.append(btn(self.prev_text, page - 1))
        elif self.wrap:
            row.append(btn(self.prev_text, pages - 1))
        if self.counter is not None:
            row.append(btn(str(self.counter).format(page=page + 1, pages=pages), page))
        if page < pages - 1:
            row.append(btn(self.next_text, page + 1))
        elif self.wrap:
            row.append(btn(self.next_text, 0))
        if self.last_text is not None and page < pages - 1:
            row.append(btn(self.last_text, pages - 1))
        return row

    def keyboard(self, items: Sequence[Any], page: int = 0, *,
                 button: Callable[[Any], ButtonSpec], total: Optional[int] = None,
                 builder: Optional[InlineKeyboardBuilder] = None) -> InlineKeyboardBuilder:
        """Item buttons of ``page`` plus the navigation row, appended to ``builder``.

        * ``button(item)`` returns an ``InlineKeyboardButton`` or ``(text, action)``.
        * ``total``: when given, ``items`` are already just this page's items (e.g. a
          database query with LIMIT/OFFSET) and ``total`` is the count of all items.

        Returns the builder, so more rows can be added before ``as_markup()``. Don't call
        ``adjust()`` on it afterwards: that re-flows the navigation row too.
        """
        kb = builder if builder is not None else InlineKeyboardBuilder()
        if total is None:
            total = len(items)
            shown = self.slice(items, page)
        else:
            shown = list(items)[: self.per_page]
        page = self.clamp(page, total)
        buttons = [make_button(button(item)) for item in shown]
        for i in range(0, len(buttons), self.columns):
            kb.row(*buttons[i:i + self.columns])
        nav = self.nav_buttons(page, total)
        if nav:
            kb.row(*nav)
        return kb


__all__ = ["Pagination", "PageCallback", "make_button"]
