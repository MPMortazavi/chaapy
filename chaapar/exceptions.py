"""Exceptions raised by chaapy.

Every error returned by the Bot API (``{"ok": false, ...}``) is mapped to a
subclass of :class:`ChaaparAPIError` based on its ``error_code``.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional, Type


class ChaaparError(Exception):
    """Base class for every exception of this library."""


class ChaaparNetworkError(ChaaparError):
    """The request could not reach the server (timeout, DNS, connection...)."""


class InlineMessageError(ChaaparError, RuntimeError):
    """A shortcut needs the chat of a message sent via inline mode.

    The message of a ``via_inline`` button press has ``chat.id == 0``: the bot is not
    told the chat, so it cannot answer in it, edit or delete that message. Raised
    locally, before any request is made.
    """


class ChaaparAPIError(ChaaparError):
    """The Bot API answered with ``ok: false``."""

    def __init__(
        self,
        method: str,
        error_code: int,
        description: str,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.method = method
        self.error_code = error_code
        self.description = description
        self.parameters: Dict[str, Any] = parameters if isinstance(parameters, dict) else {}
        super().__init__(f"[{error_code}] {method}: {description}")


class BadRequest(ChaaparAPIError):
    """400: missing or out-of-range parameter."""


class Unauthorized(ChaaparAPIError):
    """401: missing or invalid bot token."""


class Forbidden(ChaaparAPIError):
    """403: no access (not a member, user didn't start the bot, missing admin right,
    bot banned or disabled)."""

    @property
    def bot_banned(self) -> bool:
        return bool(self.parameters.get("banned"))

    @property
    def bot_disabled(self) -> bool:
        return bool(self.parameters.get("disabled"))


class NotFound(ChaaparAPIError):
    """404: unknown method or user/chat/message not found."""


class EncryptedChatError(ChaaparAPIError):
    """409: end-to-end encryption of the chat is not ready yet (no member has set it
    up), or the message is older than the chat's encryption and cannot be edited."""


class EncryptedMessageError(ChaaparAPIError):
    """422: this kind of end-to-end encrypted message cannot be edited or forwarded
    (e.g. an album, a checklist, or a non-text message for editing)."""


class TooManyRequests(ChaaparAPIError):
    """429: rate limit reached."""

    @property
    def retry_after(self) -> int:
        try:  # "14", 14 or 14.5 -> wait at least that long (rounded up)
            return max(0, math.ceil(float(self.parameters.get("retry_after", 1))))
        except (TypeError, ValueError, OverflowError):
            return 1

    @property
    def limit(self) -> Optional[str]:
        """``"per_minute"`` or ``"daily"``."""
        return self.parameters.get("limit")


class ServerError(ChaaparAPIError):
    """500: internal server error."""


class ServiceUnavailable(ChaaparAPIError):
    """503: Bot API is disabled."""


_ERRORS: Dict[int, Type[ChaaparAPIError]] = {
    400: BadRequest,
    401: Unauthorized,
    403: Forbidden,
    404: NotFound,
    409: EncryptedChatError,
    422: EncryptedMessageError,
    429: TooManyRequests,
    500: ServerError,
    503: ServiceUnavailable,
}


def error_from_response(method: str, payload: Dict[str, Any], status: int = 0) -> ChaaparAPIError:
    try:
        code = int(payload.get("error_code") or status or 0)
    except (TypeError, ValueError):
        code = int(status or 0)
    cls = _ERRORS.get(code, ChaaparAPIError)
    return cls(
        method=method,
        error_code=code,
        description=str(payload.get("description") or "Unknown error"),
        parameters=payload.get("parameters") or {},
    )


__all__ = [
    "ChaaparError",
    "ChaaparNetworkError",
    "InlineMessageError",
    "ChaaparAPIError",
    "BadRequest",
    "Unauthorized",
    "Forbidden",
    "NotFound",
    "EncryptedChatError",
    "EncryptedMessageError",
    "TooManyRequests",
    "ServerError",
    "ServiceUnavailable",
    "error_from_response",
]
