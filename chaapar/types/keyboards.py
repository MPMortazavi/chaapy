"""reply_markup objects: inline keyboards, reply keyboards and keyboard removal."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import ChaaparObject


@dataclass
class InlineKeyboardButton(ChaaparObject):
    """A button under a message. Exactly one of ``url``, ``callback_data`` or ``copy``."""

    text: str
    url: Optional[str] = None
    callback_data: Optional[str] = None
    copy: Optional[str] = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.text, str):  # lazy translated texts and the like
            self.text = str(self.text)
        actions = [a for a in (self.url, self.callback_data, self.copy) if a is not None]
        if len(actions) != 1:
            raise ValueError("InlineKeyboardButton needs exactly one of url, callback_data or copy")


@dataclass
class InlineKeyboardMarkup(ChaaparObject):
    inline_keyboard: List[List[InlineKeyboardButton]] = field(default_factory=list)

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        rows = data.get("inline_keyboard") or []
        data["inline_keyboard"] = [
            [b if isinstance(b, InlineKeyboardButton) else InlineKeyboardButton.from_dict(b) for b in row]
            for row in rows
        ]
        return data


@dataclass
class KeyboardButton(ChaaparObject):
    """A reply-keyboard button. Pressing it sends ``text`` as a normal message."""

    text: str
    request_contact: Optional[bool] = None
    request_location: Optional[bool] = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.text, str):
            self.text = str(self.text)
        if self.request_contact and self.request_location:
            raise ValueError("KeyboardButton cannot request both contact and location")


@dataclass
class ReplyKeyboardMarkup(ChaaparObject):
    keyboard: List[List[KeyboardButton]] = field(default_factory=list)
    resize_keyboard: Optional[bool] = None
    one_time_keyboard: Optional[bool] = None
    is_persistent: Optional[bool] = None
    selective: Optional[bool] = None
    input_field_placeholder: Optional[str] = None

    def __post_init__(self) -> None:
        super().__post_init__()
        # ``keyboard=[["Yes", "No"]]`` must still be sent as {"text": ...} objects
        self.keyboard = self._convert({"keyboard": self.keyboard})["keyboard"]

    @classmethod
    def _convert(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        rows = data.get("keyboard") or []
        data["keyboard"] = [
            [
                b if isinstance(b, KeyboardButton)
                else KeyboardButton.from_dict(b) if isinstance(b, dict)
                else KeyboardButton(text=b)
                for b in row
            ]
            for row in rows
        ]
        return data


@dataclass
class ReplyKeyboardRemove(ChaaparObject):
    remove_keyboard: bool = True
    selective: Optional[bool] = None


__all__ = [
    "InlineKeyboardButton",
    "InlineKeyboardMarkup",
    "KeyboardButton",
    "ReplyKeyboardMarkup",
    "ReplyKeyboardRemove",
]
