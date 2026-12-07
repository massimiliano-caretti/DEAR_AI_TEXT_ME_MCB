# ==============================================================================
# || NAME     : core/models.py
# || FUNCTION : Immutable value objects exchanged between modules: inbound
# ||            messages and fully-loaded attachments.
# ==============================================================================
"""Backend-agnostic value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

__all__ = ["Attachment", "IncomingMessage"]


# ******************************************************************************
# * INCOMING MESSAGE
# * One text message written by the human, normalised across backends.
# ******************************************************************************
@dataclass(frozen=True, slots=True)
class IncomingMessage:
    """A single inbound text message.

    Attributes:
        message_id: Backend identifier, monotonically increasing within a chat.
        chat_id: Identifier of the originating chat, as a string.
        text: Plain-text body.
        sender: Username or first name of the author, when known.
        timestamp: Unix epoch seconds when the message was sent, when known.
        raw: Untouched backend payload, for advanced use.
    """

    message_id: int
    chat_id: str
    text: str
    sender: str | None = None
    timestamp: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable view (``raw`` excluded).

        Returns:
            Message fields plus an ISO-8601 ``sent_at`` when a timestamp exists.
        """
        sent_at = (
            datetime.fromtimestamp(self.timestamp, tz=UTC).isoformat()
            if self.timestamp is not None
            else None
        )
        return {
            "message_id": self.message_id,
            "chat_id": self.chat_id,
            "text": self.text,
            "sender": self.sender,
            "timestamp": self.timestamp,
            "sent_at": sent_at,
        }


# ******************************************************************************
# * ATTACHMENT
# * Bytes already in memory: safe to re-send on retry, no open handles.
# ******************************************************************************
@dataclass(frozen=True, slots=True)
class Attachment:
    """A file ready for upload.

    Attributes:
        filename: Name shown to the recipient.
        data: Full file content.
        mime_type: Best-effort MIME type guessed from the filename.
    """

    filename: str
    data: bytes = field(repr=False)
    mime_type: str = "application/octet-stream"

    @property
    def size(self) -> int:
        """Return the payload size in bytes."""
        return len(self.data)
