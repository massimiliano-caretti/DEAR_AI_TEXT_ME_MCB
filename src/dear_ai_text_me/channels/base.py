# ==============================================================================
# || NAME     : channels/base.py
# || FUNCTION : Asynchronous contract every messaging backend implements.
# ==============================================================================
"""The backend-agnostic channel contract.

A :class:`Channel` moves messages between the program and one human-facing
service. It knows nothing about questions, subscriptions or MCP: those live in
higher layers. Adding Slack, Discord or e-mail means writing one subclass and
registering it in :mod:`dear_ai_text_me.channels.registry`.

Contract rules:

* ``send_*`` return the backend message id of the **last** message sent.
* ``poll_updates`` advances an internal cursor: a message is returned once.
* ``flush_pending`` discards everything queued before the call.
* Errors are always :class:`~dear_ai_text_me.core.errors.DearAIError`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from types import TracebackType
from typing import Any, ClassVar

from ..core.models import Attachment, IncomingMessage

__all__ = ["Channel"]


# ******************************************************************************
# * CHANNEL CONTRACT
# * Outbound, inbound, introspection and lifecycle hooks.
# ******************************************************************************
class Channel(ABC):
    """Abstract base class for messaging backends."""

    name: ClassVar[str] = "abstract"

    # --- Outbound ------------------------------------------------------------
    @abstractmethod
    async def send_text(self, text: str) -> int:
        """Send a text message, splitting it when it exceeds the backend limit.

        Args:
            text: Non-blank message body.

        Returns:
            The id of the last message sent.
        """

    @abstractmethod
    async def send_image(self, attachment: Attachment, caption: str | None = None) -> int:
        """Send an image rendered inline by the backend.

        Args:
            attachment: The loaded image.
            caption: Optional caption.

        Returns:
            The id of the message sent.
        """

    @abstractmethod
    async def send_document(self, attachment: Attachment, caption: str | None = None) -> int:
        """Send a file delivered as a download.

        Args:
            attachment: The loaded file.
            caption: Optional caption.

        Returns:
            The id of the message sent.
        """

    # --- Inbound -------------------------------------------------------------
    @abstractmethod
    async def poll_updates(self, timeout: float) -> list[IncomingMessage]:
        """Return messages received since the previous call.

        Args:
            timeout: Seconds the backend may wait for a message (long poll).

        Returns:
            New messages from the configured chat, oldest first.
        """

    @abstractmethod
    async def flush_pending(self) -> None:
        """Discard every message queued before this call."""

    # --- Introspection -------------------------------------------------------
    @abstractmethod
    async def describe(self) -> dict[str, Any]:
        """Check connectivity and describe the backend identity.

        Returns:
            JSON-serialisable facts (backend name, bot identity, target chat).
        """

    # --- Lifecycle -----------------------------------------------------------
    async def aclose(self) -> None:  # noqa: B027 - optional hook
        """Release network sessions or other resources (default: nothing)."""

    async def __aenter__(self) -> Channel:
        """Enter an ``async with`` block."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the channel when leaving an ``async with`` block."""
        await self.aclose()
