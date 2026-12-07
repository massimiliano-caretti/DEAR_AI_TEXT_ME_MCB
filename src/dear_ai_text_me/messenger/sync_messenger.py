# ==============================================================================
# || NAME     : messenger/sync_messenger.py
# || FUNCTION : Blocking facade for scripts and notebooks. Runs the async
# ||            messenger on a private event-loop thread.
# ==============================================================================
"""The synchronous messenger.

Scripts, notebooks and AI coding agents often run plain synchronous Python.
:class:`Messenger` exposes the same operations as
:class:`~dear_ai_text_me.messenger.async_messenger.AsyncMessenger` as ordinary
blocking calls. The async implementation runs on a dedicated background loop,
which also works inside Jupyter, where a loop is already running.

>>> with Messenger.from_env() as bot:                     # doctest: +SKIP
...     bot.send_text("Done ✅")
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import threading
from collections.abc import Coroutine, Iterator
from types import TracebackType
from typing import Any, TypeVar

from ..attachments.loader import AttachmentSource
from ..channels.base import Channel
from ..core.models import IncomingMessage
from ..core.settings import ENV_PREFIX, Settings
from .async_messenger import AsyncMessenger

__all__ = ["Messenger"]

T = TypeVar("T")

#: Seconds to wait for an interrupted coroutine to finish cancelling.
_CANCEL_GRACE_S = 5.0


# ******************************************************************************
# * BACKGROUND LOOP
# * One daemon thread per Messenger runs every coroutine to completion.
# ******************************************************************************
class _LoopThread:
    """Own an event loop running on a daemon thread."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, name="dear-ai-text-me-loop", daemon=True
        )
        self._thread.start()

    def run(self, coro: Coroutine[Any, Any, T]) -> T:
        """Run ``coro`` on the loop and block until it finishes."""
        if threading.current_thread() is self._thread:
            coro.close()
            raise RuntimeError("Messenger cannot be called from its own event loop.")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        try:
            return future.result()
        except BaseException:
            # E.g. Ctrl+C: cancel the coroutine and let the cancellation finish,
            # so cleanup that follows (such as closing an async generator) does
            # not find it still running.
            future.cancel()
            with contextlib.suppress(KeyboardInterrupt):
                concurrent.futures.wait([future], timeout=_CANCEL_GRACE_S)
            raise

    def stop(self) -> None:
        """Stop the loop and join the thread."""
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join()
        self._loop.close()


# ******************************************************************************
# * SYNC MESSENGER
# * Mirrors AsyncMessenger one-to-one with blocking methods.
# ******************************************************************************
class Messenger:
    """Blocking messaging facade (see :class:`AsyncMessenger` for semantics)."""

    def __init__(self, channel: Channel | AsyncMessenger, settings: Settings | None = None) -> None:
        """Wrap a channel or an existing :class:`AsyncMessenger`.

        Args:
            channel: Backend channel, or an already-built async messenger.
            settings: Used only when ``channel`` is a raw channel.
        """
        self._async = (
            channel if isinstance(channel, AsyncMessenger) else AsyncMessenger(channel, settings)
        )
        self._runner = _LoopThread()
        self._closed = False

    # --- Constructors --------------------------------------------------------
    @classmethod
    def from_settings(cls, settings: Settings | None = None, **overrides: Any) -> Messenger:
        """Build from settings (see :meth:`AsyncMessenger.from_settings`)."""
        return cls(AsyncMessenger.from_settings(settings, **overrides))

    @classmethod
    def from_env(cls, prefix: str = ENV_PREFIX) -> Messenger:
        """Build from environment variables / ``.env``."""
        return cls(AsyncMessenger.from_env(prefix))

    @classmethod
    def from_telegram(cls, token: str, chat_id: str | int, **overrides: Any) -> Messenger:
        """Build a Telegram-backed messenger from explicit credentials."""
        return cls(AsyncMessenger.from_telegram(token, chat_id, **overrides))

    @property
    def settings(self) -> Settings:
        """Return the active settings."""
        return self._async.settings

    @property
    def channel(self) -> Channel:
        """Return the underlying backend channel."""
        return self._async.channel

    @property
    def async_messenger(self) -> AsyncMessenger:
        """Return the wrapped asynchronous messenger."""
        return self._async

    # --- Operations ----------------------------------------------------------
    def send_text(self, text: str) -> int:
        """Send a text message; see :meth:`AsyncMessenger.send_text`."""
        return self._runner.run(self._async.send_text(text))

    notify = send_text

    def send_image(
        self, image: AttachmentSource, caption: str | None = None, *, filename: str | None = None
    ) -> int:
        """Send an inline image; see :meth:`AsyncMessenger.send_image`."""
        return self._runner.run(self._async.send_image(image, caption, filename=filename))

    def send_file(
        self, document: AttachmentSource, caption: str | None = None, *, filename: str | None = None
    ) -> int:
        """Send a document; see :meth:`AsyncMessenger.send_file`."""
        return self._runner.run(self._async.send_file(document, caption, filename=filename))

    def ask(
        self, question: str, *, timeout: float | None = None, raise_on_timeout: bool = False
    ) -> str | None:
        """Ask and wait for the reply text; see :meth:`AsyncMessenger.ask`."""
        return self._runner.run(
            self._async.ask(question, timeout=timeout, raise_on_timeout=raise_on_timeout)
        )

    def ask_message(
        self, question: str, *, timeout: float | None = None, raise_on_timeout: bool = False
    ) -> IncomingMessage | None:
        """Ask and wait for the reply message; see :meth:`AsyncMessenger.ask_message`."""
        return self._runner.run(
            self._async.ask_message(question, timeout=timeout, raise_on_timeout=raise_on_timeout)
        )

    def listen(self, *, timeout: float | None = None) -> Iterator[IncomingMessage]:
        """Yield inbound messages; see :meth:`AsyncMessenger.listen`."""
        stream = self._async.listen(timeout=timeout)
        try:
            while True:
                try:
                    yield self._runner.run(stream.__anext__())
                except StopAsyncIteration:
                    return
        finally:
            if not self._closed:
                self._runner.run(stream.aclose())

    def receive(self, *, timeout: float = 5.0, max_messages: int = 100) -> list[IncomingMessage]:
        """Return pending messages; see :meth:`AsyncMessenger.receive`."""
        return self._runner.run(self._async.receive(timeout=timeout, max_messages=max_messages))

    def flush_pending(self) -> None:
        """Discard messages queued before now."""
        self._runner.run(self._async.flush_pending())

    def status(self) -> dict[str, Any]:
        """Check connectivity; see :meth:`AsyncMessenger.status`."""
        return self._runner.run(self._async.status())

    # --- Lifecycle -----------------------------------------------------------
    def close(self) -> None:
        """Close the backend and stop the background loop (idempotent)."""
        if not self._closed:
            try:
                self._runner.run(self._async.aclose())
            finally:
                self._closed = True
                self._runner.stop()

    def __enter__(self) -> Messenger:
        """Enter a ``with`` block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the messenger when leaving the block."""
        self.close()
