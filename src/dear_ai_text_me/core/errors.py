# ==============================================================================
# || NAME     : core/errors.py
# || FUNCTION : Structured, self-describing exception hierarchy shared by the
# ||            library, the MCP server and the optional GUI.
# ==============================================================================
"""Structured exceptions.

Every error raised by ``dear_ai_text_me`` derives from :class:`DearAIError` and
carries a machine-readable :class:`ErrorCode`, a human message, optional
details and a ``retryable`` flag. :meth:`DearAIError.to_dict` produces the JSON
envelope returned to MCP clients and to the GUI, so every consumer sees the same
shape::

    {"code": "CHAT_NOT_FOUND", "message": "...", "retryable": false,
     "details": {"hint": "..."}}
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

__all__ = [
    "AttachmentError",
    "ChannelError",
    "ConfigurationError",
    "DearAIError",
    "ErrorCode",
    "InvalidInputError",
    "MessageDeliveryError",
    "ReplyTimeoutError",
]


# ******************************************************************************
# * ERROR CODES
# * Stable identifiers that clients can branch on without parsing messages.
# ******************************************************************************
class ErrorCode(StrEnum):
    """Machine-readable error identifiers (stable across releases)."""

    CONFIGURATION = "CONFIGURATION"
    INVALID_INPUT = "INVALID_INPUT"
    ATTACHMENT_NOT_FOUND = "ATTACHMENT_NOT_FOUND"
    ATTACHMENT_UNREADABLE = "ATTACHMENT_UNREADABLE"
    ATTACHMENT_FORBIDDEN = "ATTACHMENT_FORBIDDEN"
    NETWORK = "NETWORK"
    AUTH_FAILED = "AUTH_FAILED"
    CHAT_NOT_FOUND = "CHAT_NOT_FOUND"
    FORBIDDEN = "FORBIDDEN"
    RATE_LIMITED = "RATE_LIMITED"
    POLLING_CONFLICT = "POLLING_CONFLICT"
    BACKEND_REJECTED = "BACKEND_REJECTED"
    BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
    BACKEND_PROTOCOL = "BACKEND_PROTOCOL"
    REPLY_TIMEOUT = "REPLY_TIMEOUT"
    FEATURE_DISABLED = "FEATURE_DISABLED"
    INTERNAL = "INTERNAL"


# ******************************************************************************
# * BASE ERROR
# * Common payload (code, message, details, retryable) and JSON serialisation.
# ******************************************************************************
class DearAIError(Exception):
    """Base class for every error raised by ``dear_ai_text_me``.

    Attributes:
        code: Machine-readable error identifier.
        message: Human-readable, actionable explanation.
        details: Extra structured context (never contains secrets).
        retryable: ``True`` when repeating the same operation later may succeed.
    """

    default_code: ErrorCode = ErrorCode.INTERNAL

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        details: dict[str, Any] | None = None,
        retryable: bool = False,
    ) -> None:
        """Create a structured error.

        Args:
            message: Human-readable, actionable explanation.
            code: Error identifier; defaults to the subclass ``default_code``.
            details: Extra structured context. Must not contain secrets.
            retryable: Whether retrying the same operation later may succeed.
        """
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.details = dict(details or {})
        self.retryable = retryable

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serialisable error envelope.

        Returns:
            A dict with ``code``, ``message``, ``retryable`` and ``details``.
        """
        return {
            "code": self.code.value,
            "message": self.message,
            "retryable": self.retryable,
            "details": self.details,
        }

    def __repr__(self) -> str:
        """Return a debug representation including the error code."""
        return f"{type(self).__name__}(code={self.code.value!r}, message={self.message!r})"


# ******************************************************************************
# * SPECIALISED ERRORS
# * One subclass per failure family so callers can ``except`` precisely.
# ******************************************************************************
class ConfigurationError(DearAIError):
    """Missing or invalid configuration (token, chat id, settings values)."""

    default_code = ErrorCode.CONFIGURATION


class InvalidInputError(DearAIError):
    """A caller-supplied value is invalid (empty text, oversized caption...)."""

    default_code = ErrorCode.INVALID_INPUT


class AttachmentError(DearAIError):
    """An attachment could not be found, read or is outside the allowed roots."""

    default_code = ErrorCode.ATTACHMENT_UNREADABLE


class ChannelError(DearAIError):
    """A messaging backend failed (network, protocol or remote error)."""

    default_code = ErrorCode.NETWORK


class MessageDeliveryError(ChannelError):
    """The backend was reached but explicitly refused the request."""

    default_code = ErrorCode.BACKEND_REJECTED


class ReplyTimeoutError(DearAIError):
    """No human reply arrived before the deadline."""

    default_code = ErrorCode.REPLY_TIMEOUT
