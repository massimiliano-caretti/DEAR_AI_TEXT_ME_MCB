"""The high-level, ergonomic entry point: :class:`Messenger`.

``Messenger`` is a thin facade over a :class:`~dear_ai_text_me.channels.base.Channel`.
It is the only object most users need. Its job is to make the two most common
intentions effortless and hard to misuse:

* **Tell me something** — ``send_text``, ``send_image``, ``send_file``.
* **Ask me something and wait** — ``ask`` (blocking) and ``listen`` (streaming).

The facade is backend-agnostic: swapping Telegram for another channel changes
only how a ``Messenger`` is constructed, never how it is used.
"""

from __future__ import annotations

import time
from collections.abc import Iterator

from .attachments import AttachmentSource
from .channels.base import Channel, IncomingMessage
from .channels.telegram import TelegramChannel
from .config import DEFAULT_ENV_PREFIX, TelegramConfig
from .exceptions import ReplyTimeoutError

__all__ = ["Messenger"]

# Default cadence for polling the backend while waiting for a human reply.
_DEFAULT_POLL_INTERVAL = 3.0


# =============================================================================
# Messenger facade
# =============================================================================
class Messenger:
    """A friendly, backend-agnostic messaging facade.

    Construct it from an explicit channel, or use one of the classmethod
    shortcuts (:meth:`from_env`, :meth:`from_telegram`) for the common case.
    """

    def __init__(self, channel: Channel) -> None:
        """Wrap an already-built :class:`Channel`.

        Prefer :meth:`from_env` or :meth:`from_telegram` unless you are wiring a
        custom backend.
        """
        self.channel = channel

    # ------------------------------------------------------------------ #
    # Constructors
    # ------------------------------------------------------------------ #
    @classmethod
    def from_env(cls, prefix: str = DEFAULT_ENV_PREFIX) -> Messenger:
        """Build a Telegram-backed messenger from environment variables.

        See :meth:`TelegramConfig.from_env` for the variables that are read.
        This is the recommended way to configure the library, because no secret
        ever appears in source code.
        """
        config = TelegramConfig.from_env(prefix)
        return cls(TelegramChannel(config))

    @classmethod
    def from_telegram(cls, token: str, chat_id: str, **config_kwargs) -> Messenger:
        """Build a Telegram-backed messenger from an explicit token and chat id.

        Useful in notebooks or tests. In production, prefer :meth:`from_env` so
        credentials stay out of your code.
        """
        config = TelegramConfig(token=token, chat_id=chat_id, **config_kwargs)
        return cls(TelegramChannel(config))

    # ------------------------------------------------------------------ #
    # Outbound (one-way) API
    # ------------------------------------------------------------------ #
    def send_text(self, text: str) -> int:
        """Send a plain-text message. Returns the backend message id."""
        return self.channel.send_text(text)

    # ``notify`` reads naturally for status updates ("notify me when done").
    notify = send_text

    def send_image(
        self,
        image: AttachmentSource,
        caption: str | None = None,
        *,
        filename: str | None = None,
    ) -> int:
        """Send an image (e.g. a rendered plot) shown inline in the chat."""
        return self.channel.send_image(image, caption, filename=filename)

    def send_file(
        self,
        document: AttachmentSource,
        caption: str | None = None,
        *,
        filename: str | None = None,
    ) -> int:
        """Send any file as a downloadable document (CSV, PDF, logs, ...)."""
        return self.channel.send_document(document, caption, filename=filename)

    # ------------------------------------------------------------------ #
    # Inbound / two-way API
    # ------------------------------------------------------------------ #
    def ask(
        self,
        question: str,
        *,
        timeout: float = 300.0,
        poll_interval: float = _DEFAULT_POLL_INTERVAL,
        raise_on_timeout: bool = False,
    ) -> str | None:
        """Send ``question`` and block until the human replies (or times out).

        This is the primitive that turns a monologue into a conversation: an AI
        agent can pause a long run and ask *"Continue to phase 2? (yes/no)"*,
        then branch on the answer.

        Parameters
        ----------
        question:
            The text to send before waiting.
        timeout:
            Maximum number of seconds to wait for a reply.
        poll_interval:
            Upper bound on how long each poll waits; also the granularity at
            which the deadline is checked.
        raise_on_timeout:
            When ``True``, raise :class:`ReplyTimeoutError` if no reply arrives.
            When ``False`` (default), return ``None`` instead.

        Returns
        -------
        Optional[str]
            The text of the first reply, or ``None`` on timeout (unless
            ``raise_on_timeout`` is set).
        """
        # Discard anything sent before the question so we only capture the answer.
        self.channel.flush_pending()
        self.send_text(question)

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            wait = max(0.0, min(poll_interval, remaining))
            for message in self.channel.poll_updates(long_poll_timeout=wait):
                if message.text:
                    return message.text

        if raise_on_timeout:
            raise ReplyTimeoutError(
                f"No reply received within {timeout:.0f} seconds."
            )
        return None

    def listen(
        self,
        *,
        timeout: float | None = None,
        poll_interval: float = _DEFAULT_POLL_INTERVAL,
    ) -> Iterator[IncomingMessage]:
        """Yield inbound messages as they arrive.

        Use this to let the human drive the agent with commands
        (``run``, ``stop``, ``status``, ...). Iteration ends when ``timeout``
        seconds elapse with no message; pass ``timeout=None`` to listen forever
        (stop by breaking out of the loop).

        Yields
        ------
        IncomingMessage
            Each new message, in arrival order.
        """
        deadline = None if timeout is None else time.monotonic() + timeout
        while deadline is None or time.monotonic() < deadline:
            if deadline is None:
                wait = poll_interval
            else:
                wait = max(0.0, min(poll_interval, deadline - time.monotonic()))

            messages = self.channel.poll_updates(long_poll_timeout=wait)
            for message in messages:
                yield message
                # A message resets the idle deadline: activity keeps us alive.
                if deadline is not None:
                    deadline = time.monotonic() + timeout

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def close(self) -> None:
        """Release the underlying channel's resources."""
        self.channel.close()

    def __enter__(self) -> Messenger:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
