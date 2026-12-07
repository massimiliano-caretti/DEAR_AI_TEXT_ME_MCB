# ==============================================================================
# || NAME     : inbound/hub.py
# || FUNCTION : One background poller per channel that fans inbound messages
# ||            out to every active subscriber (ask, listen, MCP, GUI).
# ==============================================================================
"""Publish/subscribe hub for inbound messages.

Why a hub: when several consumers poll the same backend cursor (for example
an ``ask`` running while the GUI streams the chat), whichever polls first
consumes the message and the others never see it. The hub owns the only poller
and **broadcasts** each message to every subscriber, each with its own bounded
queue.

Lifecycle: the poller starts with the first subscriber and stops when the last
one leaves, so an idle application generates no network traffic. Messages
written while nobody listens stay queued in the backend and are delivered at the
next subscription. The backlog that predates the *first* start is skipped when
``settings.skip_backlog`` is true.

Unread inbox: every message is also kept in a bounded *unread* buffer until a
consumer claims it (``ask`` claims its answer, ``listen`` claims what it
yields, ``receive`` takes what it returns). Nothing the human writes is lost
because a different consumer happened to be listening at that moment.

Resilience: transient failures are retried with exponential backoff; a
non-retryable error (bad token, polling conflict) or too many consecutive
failures is delivered to every subscriber as an exception and stops the poller
(the next subscription restarts it).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

from ..channels.base import Channel
from ..core.errors import ChannelError, DearAIError, ErrorCode
from ..core.models import IncomingMessage
from ..core.settings import Settings
from ..observability.logging import get_logger

__all__ = ["InboundHub", "Subscription"]

_logger = get_logger("inbound.hub")


# ******************************************************************************
# * SUBSCRIPTION
# * Bounded per-consumer queue; overflow drops the oldest message.
# ******************************************************************************
class Subscription:
    """A consumer's private view of the inbound stream."""

    def __init__(self, maxsize: int) -> None:
        """Create an empty subscription.

        Args:
            maxsize: Queue capacity before the oldest message is dropped.
        """
        self._queue: asyncio.Queue[IncomingMessage | DearAIError] = asyncio.Queue(maxsize)
        self.dropped = 0

    def deliver(self, item: IncomingMessage | DearAIError) -> None:
        """Enqueue ``item`` without ever blocking the poller."""
        if self._queue.full():
            self._queue.get_nowait()
            self.dropped += 1
            _logger.warning(
                "Subscriber queue full; dropped the oldest message", extra={"event": "inbound.drop"}
            )
        self._queue.put_nowait(item)

    async def get(self, timeout: float | None = None) -> IncomingMessage | None:
        """Wait for the next message.

        Args:
            timeout: Seconds to wait; ``None`` waits indefinitely.

        Returns:
            The next message, or ``None`` on timeout.

        Raises:
            DearAIError: The poller stopped because of a fatal error.
        """
        try:
            item = await asyncio.wait_for(self._queue.get(), timeout)
        except TimeoutError:
            return None
        if isinstance(item, DearAIError):
            raise item
        return item

    def get_nowait(self) -> IncomingMessage | None:
        """Return an already-queued message, or ``None`` if there is none.

        Raises:
            DearAIError: The poller stopped because of a fatal error.
        """
        try:
            item = self._queue.get_nowait()
        except asyncio.QueueEmpty:
            return None
        if isinstance(item, DearAIError):
            raise item
        return item


# ******************************************************************************
# * HUB
# * Starts/stops the poller with its subscribers and broadcasts messages.
# ******************************************************************************
class InboundHub:
    """Single poller, many subscribers."""

    def __init__(self, channel: Channel, settings: Settings) -> None:
        """Create a hub (no task is started yet).

        Args:
            channel: The backend to poll.
            settings: Polling cadence, backlog and resilience parameters.
        """
        self._channel = channel
        self._settings = settings
        self._subscribers: set[Subscription] = set()
        self._task: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._startup_error: DearAIError | None = None
        self._started_once = False
        self._unread: deque[IncomingMessage] = deque(maxlen=settings.inbox_queue_size)
        self.delivered = 0

    @contextlib.asynccontextmanager
    async def subscribe(self) -> AsyncIterator[Subscription]:
        """Register a subscriber for the duration of the ``async with`` block.

        Yields:
            A :class:`Subscription` receiving every message from now on.

        Raises:
            DearAIError: If the poller cannot start (e.g. invalid token).
        """
        subscription = Subscription(self._settings.inbox_queue_size)
        self._subscribers.add(subscription)
        try:
            await self._ensure_running()
            yield subscription
        finally:
            self._subscribers.discard(subscription)
            if not self._subscribers:
                await self.stop()

    def stats(self) -> dict[str, Any]:
        """Return poller statistics for status reports."""
        return {
            "running": self._task is not None and not self._task.done(),
            "subscribers": len(self._subscribers),
            "delivered": self.delivered,
            "unread": len(self._unread),
        }

    # ******************************************************************************
    # * UNREAD INBOX
    # * Messages not yet consumed by ask, listen or receive.
    # ******************************************************************************
    def claim(self, message: IncomingMessage) -> None:
        """Mark ``message`` as consumed so ``take_unread`` will not return it."""
        with contextlib.suppress(ValueError):
            self._unread.remove(message)

    def take_unread(self, limit: int) -> list[IncomingMessage]:
        """Remove and return up to ``limit`` unread messages, oldest first."""
        taken: list[IncomingMessage] = []
        while self._unread and len(taken) < limit:
            taken.append(self._unread.popleft())
        return taken

    def has_unread(self) -> bool:
        """Return ``True`` when at least one message is unread."""
        return bool(self._unread)

    async def stop(self) -> None:
        """Cancel the poller task and wait for it to finish."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        # ``asyncio.wait`` never raises, so a cancellation of *this* coroutine
        # is not swallowed while waiting for the poller to unwind.
        await asyncio.wait({task})
        if not task.cancelled() and task.exception() is not None:
            _logger.error(
                "Inbound poller crashed",
                exc_info=task.exception(),
                extra={"event": "inbound.crash"},
            )

    # ******************************************************************************
    # * POLLER
    # * Startup (optional backlog skip), polling loop, backoff and broadcast.
    # ******************************************************************************
    async def _ensure_running(self) -> None:
        if self._task is None or self._task.done():
            self._ready = asyncio.Event()
            self._startup_error = None
            self._task = asyncio.create_task(self._run(), name="dear-ai-inbound-poller")
        await self._ready.wait()
        if self._startup_error is not None:
            raise self._startup_error

    async def _run(self) -> None:
        try:
            if self._settings.skip_backlog and not self._started_once:
                await self._channel.flush_pending()
            self._started_once = True
        except Exception as exc:
            self._startup_error = _as_error(exc)
            return
        finally:
            self._ready.set()
        await self._poll_forever()

    async def _poll_forever(self) -> None:
        loop = asyncio.get_running_loop()
        failures = 0
        while True:
            started = loop.time()
            try:
                messages = await self._channel.poll_updates(self._settings.long_poll_timeout)
            except Exception as exc:
                error = _as_error(exc)
                failures += 1
                if not error.retryable or failures >= self._settings.max_consecutive_poll_failures:
                    _logger.error(
                        "Inbound poller stopped: %s",
                        error.message,
                        extra={"event": "inbound.fatal", "error_code": error.code.value},
                    )
                    self._broadcast(error)
                    return
                delay = min(
                    self._settings.retry_backoff_base * 2**failures,
                    self._settings.retry_backoff_max,
                )
                _logger.warning(
                    "Inbound poll failed, retrying in %.2fs: %s",
                    delay,
                    error.message,
                    extra={"event": "inbound.retry", "error_code": error.code.value},
                )
                await asyncio.sleep(delay)
                continue
            failures = 0
            for message in messages:
                self._unread.append(message)
                self._broadcast(message)
                self.delivered += 1
            idle = self._settings.min_poll_delay - (loop.time() - started)
            if not messages and idle > 0:
                await asyncio.sleep(idle)

    def _broadcast(self, item: IncomingMessage | DearAIError) -> None:
        for subscription in list(self._subscribers):
            subscription.deliver(item)


def _as_error(exc: BaseException) -> DearAIError:
    """Normalise any exception into a :class:`DearAIError`."""
    if isinstance(exc, DearAIError):
        return exc
    return ChannelError(
        f"Unexpected inbound failure: {type(exc).__name__}.",
        code=ErrorCode.INTERNAL,
        retryable=True,
    )
