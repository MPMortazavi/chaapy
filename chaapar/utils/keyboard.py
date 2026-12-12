"""aiogram-style keyboard builders with Chaapar's limits built in.

>>> kb = InlineKeyboardBuilder()
>>> kb.button(text="تأیید", callback_data="ok")
>>> kb.button(text="سایت", url="https://example.com")
>>> kb.adjust(2)
>>> await message.answer("...", reply_markup=kb.as_markup())
"""
from __future__ import annotations

from typing import Any, Generic, Iterable, List, Optional, TypeVar

from ..types.keyboards import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

B = TypeVar("B", InlineKeyboardButton, KeyboardButton)


class _Builder(Generic[B]):
    max_width: int
    max_rows: int
    button_type: type

    def __init__(self, markup: Optional[List[List[B]]] = None) -> None:
        self._rows: List[List[B]] = [list(r) for r in (markup or [])]

    # building ------------------------------------------------------------
    def add(self, *buttons: B) -> "_Builder[B]":
        """Append buttons, filling the last row up to ``max_width``."""
        for b in buttons:
            if not self._rows or len(self._rows[-1]) >= self.max_width:
                self._rows.append([])
            self._rows[-1].append(b)
        return self

    def row(self, *buttons: B, width: Optional[int] = None) -> "_Builder[B]":
        """Add buttons as new row(s) of ``width`` (default ``max_width``)."""
        width = min(width or self.max_width, self.max_width)
        items = list(buttons)
        for i in range(0, len(items), width):
            self._rows.append(items[i:i + width])
        return self

    def adjust(self, *sizes: int, repeat: bool = False) -> "_Builder[B]":
        """Re-flow all buttons into rows of the given sizes.

        ``adjust(2)`` -> rows of 2. ``adjust(1, 2)`` -> 1, then 2, 2, 2...
        (the last size repeats). With ``repeat=True`` the whole pattern repeats.
        """
        sizes = tuple(min(max(1, s), self.max_width) for s in (sizes or (self.max_width,)))
        buttons = [b for r in self._rows for b in r]
        rows: List[List[B]] = []
        i = 0
        idx = 0
        while i < len(buttons):
            if idx < len(sizes):
                size = sizes[idx]
            else:
                size = sizes[idx % len(sizes)] if repeat else sizes[-1]
            rows.append(buttons[i:i + size])
            i += size
            idx += 1
        self._rows = rows
        return self

    def attach(self, other: "_Builder[B]") -> "_Builder[B]":
        self._rows.extend([list(r) for r in other._rows])
        return self

    def copy(self) -> "_Builder[B]":
        return type(self)(self._rows)

    def export(self) -> List[List[B]]:
        return [list(r) for r in self._rows]

    def __len__(self) -> int:
        return sum(len(r) for r in self._rows)

    def _validate(self) -> None:
        if len(self._rows) > self.max_rows:
            raise ValueError(f"Too many rows: {len(self._rows)} > {self.max_rows}")
        for r in self._rows:
            if not 1 <= len(r) <= self.max_width:
                raise ValueError(f"Each row must have 1..{self.max_width} buttons")
            for b in r:
                if not 1 <= len(b.text) <= 64:
                    raise ValueError("Button text must be 1..64 characters")


class InlineKeyboardBuilder(_Builder[InlineKeyboardButton]):
    """Builder for buttons under a message: max 8 rows × 8 buttons."""

    max_width = 8
    max_rows = 8

    def button(
        self,
        text: str,
        *,
        callback_data: Any = None,
        url: Optional[str] = None,
        copy: Optional[str] = None,
    ) -> "InlineKeyboardBuilder":
        if callback_data is not None and not isinstance(callback_data, str):
            pack = getattr(callback_data, "pack", None)
            callback_data = pack() if callable(pack) else str(callback_data)
        self.add(InlineKeyboardButton(text=text, callback_data=callback_data, url=url, copy=copy))
        return self

    def _validate(self) -> None:
        super()._validate()
        for r in self._rows:
            for b in r:
                if b.callback_data is not None and len(b.callback_data.encode()) > 64:
                    raise ValueError(f"callback_data is longer than 64 bytes: {b.callback_data!r}")
                if b.url is not None and (len(b.url) > 255 or not b.url.startswith(("http://", "https://"))):
                    raise ValueError("url must be http(s):// and at most 255 characters")
                if b.copy is not None and len(b.copy) > 512:
                    raise ValueError("copy text must be at most 512 characters")

    def as_markup(self) -> InlineKeyboardMarkup:
        self._validate()
        return InlineKeyboardMarkup(inline_keyboard=self.export())


class ReplyKeyboardBuilder(_Builder[KeyboardButton]):
    """Builder for the keyboard under the input field: max 12 rows × 12 buttons."""

    max_width = 12
    max_rows = 12

    def button(
        self,
        text: str,
        *,
        request_contact: Optional[bool] = None,
        request_location: Optional[bool] = None,
    ) -> "ReplyKeyboardBuilder":
        self.add(KeyboardButton(text=text, request_contact=request_contact, request_location=request_location))
        return self

    def as_markup(
        self,
        *,
        resize_keyboard: Optional[bool] = True,
        one_time_keyboard: Optional[bool] = None,
        is_persistent: Optional[bool] = None,
        selective: Optional[bool] = None,
        input_field_placeholder: Optional[str] = None,
    ) -> ReplyKeyboardMarkup:
        self._validate()
        if input_field_placeholder is not None and len(input_field_placeholder) > 64:
            raise ValueError("input_field_placeholder must be at most 64 characters")
        return ReplyKeyboardMarkup(
            keyboard=self.export(),
            resize_keyboard=resize_keyboard,
            one_time_keyboard=one_time_keyboard,
            is_persistent=is_persistent,
            selective=selective,
            input_field_placeholder=input_field_placeholder,
        )


def remove_keyboard(selective: Optional[bool] = None) -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove(remove_keyboard=True, selective=selective)


def inline_keyboard(rows: Iterable[Iterable[tuple]]) -> InlineKeyboardMarkup:
    """Quick helper: ``inline_keyboard([[("Yes", "yes"), ("No", "no")]])``.

    Tuple second item: ``callback_data``; a string starting with http(s) becomes a url.
    """
    out: List[List[InlineKeyboardButton]] = []
    for row in rows:
        r = []
        for text, action in row:
            if isinstance(action, str) and action.startswith(("http://", "https://")):
                r.append(InlineKeyboardButton(text=text, url=action))
            else:
                r.append(InlineKeyboardButton(text=text, callback_data=str(action)))
        out.append(r)
    return InlineKeyboardMarkup(inline_keyboard=out)


__all__ = ["InlineKeyboardBuilder", "ReplyKeyboardBuilder", "remove_keyboard", "inline_keyboard"]
