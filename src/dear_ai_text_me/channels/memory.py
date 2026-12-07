# ==============================================================================
# || NAME     : channels/memory.py
# || FUNCTION : In-process loopback backend for tests, demos and offline GUI
# ||            previews. No network, same contract as a real backend.
# ==============================================================================
"""In-memory channel.

Sent messages are recorded in :attr:`MemoryChannel.sent`; human replies are
simulated with :meth:`MemoryChannel.inject`. With ``echo=True`` every sent text
is answered with ``"echo: <text>"``, which makes the full two-way flow
observable without credentials.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from ..core.models import Attachment, IncomingMessage
from ..core.settings import Settings
from ..text.splitting import require_text
from .base import Channel

__all__ = ["MemoryChannel"]


# ******************************************************************************
# * MEMORY CHANNEL
# * A shared message-id counter mimics a real chat, where ids only increase.
# ******************************************************************************
class MemoryChannel(Channel):
    """A loopback :class:`~dear_ai_text_me.channels.base.Channel`."""

    name = "memory"

    def __init__(self, *, echo: bool = False, chat_id: str = "memory") -> None:
        """Create an empty in-memory chat.

        Args:
            echo: Reply ``"echo: <text>"`` to every sent text.
            chat_id: Identifier reported for the simulated chat.
        """
        self.echo = echo
        self.chat_id = chat_id
        self.sent: list[dict[str, Any]] = []
        self._pending: list[IncomingMessage] = []
        self._arrived = asyncio.Event()
        self._next_id = 1

    @classmethod
    def from_settings(cls, settings: Settings) -> MemoryChannel:
        """Build a channel from settings (registry factory hook)."""
        return cls(echo=settings.memory_echo)

    # --- Simulation helpers --------------------------------------------------
    def inject(self, text: str, *, sender: str = "human") -> IncomingMessage:
        """Simulate a message written by the human.

        Call it from the event loop that uses the channel (it is not
        thread-safe, like every asyncio primitive).

        Args:
            text: Message body.
            sender: Author label.

        Returns:
            The queued message.
        """
        message = IncomingMessage(
            message_id=self._take_id(),
            chat_id=self.chat_id,
            text=text,
            sender=sender,
            timestamp=int(time.time()),
        )
        self._pending.append(message)
        self._arrived.set()
        return message

    # --- Outbound ------------------------------------------------------------
    async def send_text(self, text: str) -> int:
        """Record a text (see base class)."""
        message_id = self._record("text", text=require_text(text))
        if self.echo:
            self.inject(f"echo: {text}", sender="echo")
        return message_id

    async def send_image(self, attachment: Attachment, caption: str | None = None) -> int:
        """Record an image (see base class)."""
        return self._record(
            "image", filename=attachment.filename, size=attachment.size, caption=caption
        )

    async def send_document(self, attachment: Attachment, caption: str | None = None) -> int:
        """Record a document (see base class)."""
        return self._record(
            "document", filename=attachment.filename, size=attachment.size, caption=caption
        )

    # --- Inbound -------------------------------------------------------------
    async def poll_updates(self, timeout: float) -> list[IncomingMessage]:
        """Wait up to ``timeout`` seconds for injected messages (see base class)."""
        if not self._pending and timeout > 0:
            try:
                await asyncio.wait_for(self._arrived.wait(), timeout)
            except TimeoutError:
                return []
        batch, self._pending = self._pending, []
        self._arrived.clear()
        return batch

    async def flush_pending(self) -> None:
        """Drop queued messages (see base class)."""
        self._pending.clear()
        self._arrived.clear()

    async def describe(self) -> dict[str, Any]:
        """Describe the simulated chat (see base class)."""
        return {
            "backend": self.name,
            "chat_id": self.chat_id,
            "echo": self.echo,
            "sent": len(self.sent),
        }

    # --- Internals -----------------------------------------------------------
    def _take_id(self) -> int:
        message_id, self._next_id = self._next_id, self._next_id + 1
        return message_id

    def _record(self, kind: str, **fields: Any) -> int:
        message_id = self._take_id()
        self.sent.append({"kind": kind, "message_id": message_id, **fields})
        return message_id
