"""The agnostic messaging-channel contract.

A :class:`Channel` is the abstraction that decouples the high-level
:class:`~dear_ai_text_me.client.Messenger` from any specific messaging service.
Telegram is the reference implementation shipped with the library, but adding
Slack, Discord, e-mail, or a custom webhook only requires writing a new class
that fulfils this contract — nothing in the client changes.

Design notes
------------
* Each channel owns an internal *read cursor* so callers can simply call
  :meth:`poll_updates` repeatedly and receive only messages they have not seen
  yet. This keeps the two-way API ergonomic and stateless for the caller.
* Sending methods return an opaque, backend-defined message id (an ``int`` for
  Telegram). Callers should treat it as an opaque handle.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..attachments import AttachmentSource

__all__ = ["IncomingMessage", "Channel"]


# =============================================================================
# Value object: a message received from the human
# =============================================================================
@dataclass(frozen=True)
class IncomingMessage:
    """A single inbound text message, normalised across backends.

    Attributes
    ----------
    message_id:
        Backend-specific identifier of the message.
    chat_id:
        Identifier of the chat the message came from, as a string.
    text:
        The plain-text body of the message (empty for non-text messages).
    sender:
        A human-readable sender label (username or first name) when available.
    timestamp:
        Unix epoch seconds of when the message was sent, when available.
    raw:
        The untouched payload from the backend, for advanced use cases.
    """

    message_id: int
    chat_id: str
    text: str
    sender: str | None = None
    timestamp: int | None = None
    raw: dict = field(default_factory=dict, repr=False)


# =============================================================================
# The channel contract
# =============================================================================
class Channel(ABC):
    """Abstract base class every messaging backend must implement."""

    # ------------------------------------------------------------------ #
    # Outbound
    # ------------------------------------------------------------------ #
    @abstractmethod
    def send_text(self, text: str) -> int:
        """Send a plain-text message and return its backend message id."""

    @abstractmethod
    def send_image(
        self,
        image: AttachmentSource,
        caption: str | None = None,
        *,
        filename: str | None = None,
    ) -> int:
        """Send an image (rendered inline by the backend) with an optional caption."""

    @abstractmethod
    def send_document(
        self,
        document: AttachmentSource,
        caption: str | None = None,
        *,
        filename: str | None = None,
    ) -> int:
        """Send an arbitrary file as a downloadable document."""

    # ------------------------------------------------------------------ #
    # Inbound
    # ------------------------------------------------------------------ #
    @abstractmethod
    def poll_updates(self, long_poll_timeout: float = 0.0) -> list[IncomingMessage]:
        """Return new inbound messages since the last call.

        Implementations advance their internal read cursor so the same message
        is never returned twice.

        Parameters
        ----------
        long_poll_timeout:
            Seconds to wait for a message to arrive before returning an empty
            list. ``0`` means return immediately with whatever is pending.
        """

    @abstractmethod
    def flush_pending(self) -> None:
        """Discard any already-queued inbound messages and advance the cursor.

        Call this right before asking a question so that stale messages sent
        earlier are not mistaken for the answer.
        """

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def close(self) -> None:  # noqa: B027 - intentional optional hook
        """Release any resources held by the channel.

        The default implementation does nothing; override when the backend owns
        a network session or similar resource.
        """

    # Allow channels to be used as context managers.
    def __enter__(self) -> Channel:
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()
