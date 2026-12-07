# ==============================================================================
# || NAME     : channels/telegram/parsing.py
# || FUNCTION : Pure functions that recognise the configured chat and convert
# ||            raw Telegram updates into IncomingMessage objects.
# ==============================================================================
"""Telegram update parsing (no I/O, fully unit-testable)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...core.models import IncomingMessage

__all__ = ["ChatTarget", "parse_update", "update_id_of"]


# ******************************************************************************
# * CHAT TARGET
# * Accepts "123", "-100123" or "@name" and matches inbound chats safely.
# ******************************************************************************
@dataclass(frozen=True, slots=True)
class ChatTarget:
    """The configured destination chat.

    Attributes:
        raw: The value sent to Telegram as ``chat_id``.
        numeric_id: Normalised numeric id, when the value is numeric.
        username: Lower-case username without ``@``, when given as ``@name``.
    """

    raw: str
    numeric_id: str | None
    username: str | None

    @classmethod
    def parse(cls, value: str) -> ChatTarget:
        """Build a target from the configured chat id.

        Args:
            value: Numeric id (``"42"``, ``"-1001234"``) or ``"@username"``.

        Returns:
            The parsed target.
        """
        text = value.strip()
        if text.startswith("@"):
            return cls(raw=text, numeric_id=None, username=text[1:].lower())
        return cls(raw=text, numeric_id=text, username=None)

    def matches(self, chat: dict[str, Any]) -> bool:
        """Return ``True`` if ``chat`` (a Telegram Chat object) is this target.

        Args:
            chat: The ``chat`` field of a Telegram message.

        Returns:
            Whether the message comes from the configured chat.
        """
        if self.numeric_id is not None and str(chat.get("id")) == self.numeric_id:
            return True
        username = chat.get("username")
        return (
            self.username is not None
            and isinstance(username, str)
            and username.lower() == self.username
        )


# ******************************************************************************
# * UPDATE CONVERSION
# * Defensive type checks: malformed updates are skipped, never raised.
# ******************************************************************************
def update_id_of(update: Any) -> int | None:
    """Return the integer ``update_id`` of ``update``, or ``None``."""
    if isinstance(update, dict):
        value = update.get("update_id")
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def parse_update(update: Any, target: ChatTarget) -> IncomingMessage | None:
    """Convert a raw update into an :class:`IncomingMessage`.

    Args:
        update: One element of the ``getUpdates`` result.
        target: The configured chat; messages from other chats are ignored.

    Returns:
        The message, or ``None`` for non-text, foreign or malformed updates.
    """
    if not isinstance(update, dict):
        return None
    message = update.get("message") or update.get("channel_post")
    if not isinstance(message, dict):
        return None
    text = message.get("text")
    chat = message.get("chat")
    message_id = message.get("message_id")
    if not isinstance(text, str) or not isinstance(chat, dict) or not isinstance(message_id, int):
        return None
    if not target.matches(chat):
        return None

    date = message.get("date")
    return IncomingMessage(
        message_id=message_id,
        chat_id=str(chat.get("id", "")),
        text=text,
        sender=_sender_label(message),
        timestamp=date if isinstance(date, int) else None,
        raw=update,
    )


def _sender_label(message: dict[str, Any]) -> str | None:
    """Return the best human-readable author label available."""
    author = message.get("from")
    if isinstance(author, dict):
        label = author.get("username") or author.get("first_name")
        if isinstance(label, str):
            return label
    sender_chat = message.get("sender_chat")
    if isinstance(sender_chat, dict) and isinstance(sender_chat.get("title"), str):
        return str(sender_chat["title"])
    return None
