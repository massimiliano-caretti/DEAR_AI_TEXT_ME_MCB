# ==============================================================================
# || NAME     : messenger/async_messenger.py
# || FUNCTION : Native asyncio facade: send text, images and files, ask a
# ||            question and wait for the reply, stream or drain the inbox.
# ==============================================================================
"""The asynchronous messenger.

>>> async with AsyncMessenger.from_env() as bot:            # doctest: +SKIP
...     await bot.send_text("Training started")
...     answer = await bot.ask("Continue to phase 2? (yes/no)", timeout=120)
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from types import TracebackType
from typing import Any

from ..attachments.loader import AttachmentSource, load_attachment
from ..channels.base import Channel
from ..channels.registry import build_channel
from ..core.errors import InvalidInputError, ReplyTimeoutError
from ..core.models import IncomingMessage
from ..core.settings import ENV_PREFIX, Settings
from ..inbound.hub import InboundHub, Subscription
from ..observability.tracing import traced
from ..text.splitting import require_text

__all__ = ["AsyncMessenger"]


# ******************************************************************************
# * ASYNC MESSENGER
# * Thin orchestration over a Channel (outbound) and an InboundHub (inbound).
# ******************************************************************************
class AsyncMessenger:
    """Backend-agnostic asynchronous messaging facade."""

    def __init__(self, channel: Channel, settings: Settings | None = None) -> None:
        """Wrap an existing channel.

        Args:
            channel: The messaging backend.
            settings: Runtime configuration; defaults to ``Settings()``.
        """
        self.channel = channel
        self.settings = settings or Settings()
        self._hub = InboundHub(channel, self.settings)
        self._closed = False

    # --- Constructors --------------------------------------------------------
    @classmethod
    def from_settings(cls, settings: Settings | None = None, **overrides: Any) -> AsyncMessenger:
        """Build a messenger and its backend from settings.

        Args:
            settings: Pre-built settings; when omitted they are loaded from the
                environment / ``.env``, with ``overrides`` applied.
            **overrides: Field values overriding the environment.

        Returns:
            A ready-to-use messenger.
        """
        resolved = settings or Settings(**overrides)
        return cls(build_channel(resolved), resolved)

    @classmethod
    def from_env(cls, prefix: str = ENV_PREFIX) -> AsyncMessenger:
        """Build a messenger from ``<prefix>*`` environment variables / ``.env``."""
        return cls.from_settings(Settings(_env_prefix=prefix))

    @classmethod
    def from_telegram(cls, token: str, chat_id: str | int, **overrides: Any) -> AsyncMessenger:
        """Build a Telegram-backed messenger from explicit credentials."""
        return cls.from_settings(
            channel="telegram", telegram_token=token, telegram_chat_id=chat_id, **overrides
        )

    # --- Outbound ------------------------------------------------------------
    @traced("messenger.send_text")
    async def send_text(self, text: str) -> int:
        """Send a text message (split automatically when too long).

        Args:
            text: Non-blank message body.

        Returns:
            The backend id of the last message sent.
        """
        return await self.channel.send_text(require_text(text))

    notify = send_text

    @traced("messenger.send_image")
    async def send_image(
        self, image: AttachmentSource, caption: str | None = None, *, filename: str | None = None
    ) -> int:
        """Send an image shown inline (e.g. a rendered plot).

        Args:
            image: Path, bytes or binary file object.
            caption: Optional caption.
            filename: Name shown to the recipient.

        Returns:
            The backend message id.
        """
        attachment = await load_attachment(
            image, filename, allowed_dirs=self.settings.allowed_attachment_dirs
        )
        return await self.channel.send_image(attachment, caption)

    @traced("messenger.send_file")
    async def send_file(
        self, document: AttachmentSource, caption: str | None = None, *, filename: str | None = None
    ) -> int:
        """Send any file as a downloadable document.

        Args:
            document: Path, bytes or binary file object.
            caption: Optional caption.
            filename: Name shown to the recipient.

        Returns:
            The backend message id.
        """
        attachment = await load_attachment(
            document, filename, allowed_dirs=self.settings.allowed_attachment_dirs
        )
        return await self.channel.send_document(attachment, caption)

    # --- Two-way -------------------------------------------------------------
    @traced("messenger.ask")
    async def ask_message(
        self, question: str, *, timeout: float | None = None, raise_on_timeout: bool = False
    ) -> IncomingMessage | None:
        """Send ``question`` and wait for the first reply written after it.

        Only messages newer than the question count as the answer, so stale
        messages can never be mistaken for it. Other subscribers (``listen``,
        the GUI) still receive every message.

        Args:
            question: Non-blank question text.
            timeout: Seconds to wait; defaults to ``settings.ask_timeout``.
            raise_on_timeout: Raise instead of returning ``None`` on timeout.

        Returns:
            The reply message, or ``None`` on timeout.

        Raises:
            ReplyTimeoutError: No reply in time and ``raise_on_timeout`` is set.
        """
        require_text(question, field="question")
        limit = _positive(self.settings.ask_timeout if timeout is None else timeout, "timeout")
        loop = asyncio.get_running_loop()
        async with self._hub.subscribe() as subscription:
            question_id = await self.channel.send_text(question)
            deadline = loop.time() + limit
            while (remaining := deadline - loop.time()) > 0:
                message = await subscription.get(remaining)
                if message is None:
                    break
                if message.message_id > question_id and message.text.strip():
                    self._hub.claim(message)
                    return message
        if raise_on_timeout:
            raise ReplyTimeoutError(
                f"No reply received within {limit:g} seconds.", details={"timeout_s": limit}
            )
        return None

    async def ask(
        self, question: str, *, timeout: float | None = None, raise_on_timeout: bool = False
    ) -> str | None:
        """Like :meth:`ask_message` but return only the reply text."""
        message = await self.ask_message(
            question, timeout=timeout, raise_on_timeout=raise_on_timeout
        )
        return message.text if message else None

    async def listen(
        self, *, timeout: float | None = None
    ) -> AsyncGenerator[IncomingMessage, None]:
        """Yield inbound messages as they arrive.

        Iteration stops after ``timeout`` idle seconds (``None``: never). Use
        ``contextlib.aclosing`` (or ``break``) to stop early.

        Args:
            timeout: Idle timeout in seconds, reset by every message.

        Yields:
            Each new message, oldest first.
        """
        idle = None if timeout is None else _positive(timeout, "timeout")
        async with self._hub.subscribe() as subscription:
            while (message := await subscription.get(idle)) is not None:
                self._hub.claim(message)
                yield message

    @traced("messenger.receive")
    async def receive(
        self, *, timeout: float = 5.0, max_messages: int = 100
    ) -> list[IncomingMessage]:
        """Return unread messages, waiting up to ``timeout`` for the first one.

        "Unread" means not yet consumed by :meth:`ask` (its answer),
        :meth:`listen` or a previous :meth:`receive`. Messages written while
        nobody was listening are still queued in the backend and are fetched.

        Args:
            timeout: Seconds to wait for at least one message.
            max_messages: Upper bound on the number of messages returned.

        Returns:
            Zero or more messages, oldest first.
        """
        if max_messages < 1:
            raise InvalidInputError("max_messages must be at least 1.")
        wait = _positive(timeout, "timeout")
        async with self._hub.subscribe() as subscription:
            if not self._hub.has_unread():
                await subscription.get(wait)
            return self._hub.take_unread(max_messages)

    def subscribe(self) -> contextlib.AbstractAsyncContextManager[Subscription]:
        """Open a raw subscription to the inbound stream.

        Lower-level than :meth:`listen`: ``await sub.get(timeout)`` returns
        ``None`` on timeout instead of ending, which suits heartbeats (e.g. a
        server-sent-events endpoint). Messages are not marked as read.

        Returns:
            An async context manager yielding a
            :class:`~dear_ai_text_me.inbound.hub.Subscription`.
        """
        return self._hub.subscribe()

    async def flush_pending(self) -> None:
        """Discard messages queued in the backend before now."""
        await self.channel.flush_pending()

    # --- Introspection and lifecycle -----------------------------------------
    @traced("messenger.status")
    async def status(self) -> dict[str, Any]:
        """Check connectivity and report backend identity and inbound stats."""
        return {"channel": await self.channel.describe(), "inbound": self._hub.stats()}

    async def aclose(self) -> None:
        """Stop the inbound poller and close the backend (idempotent)."""
        if not self._closed:
            self._closed = True
            await self._hub.stop()
            await self.channel.aclose()

    async def __aenter__(self) -> AsyncMessenger:
        """Enter an ``async with`` block."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the messenger when leaving the block."""
        await self.aclose()


def _positive(value: float, name: str) -> float:
    """Validate a strictly positive number of seconds."""
    if value <= 0:
        raise InvalidInputError(f"{name} must be a positive number of seconds.")
    return float(value)
