# ==============================================================================
# || NAME     : tests/unit/test_inbound_hub.py
# || FUNCTION : Unit tests for the inbound pub/sub hub: broadcast, lifecycle,
# ||            backlog skipping, overflow, resilience and fatal errors.
# ==============================================================================
"""Inbound hub tests."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from dear_ai_text_me import ChannelError, ErrorCode, MemoryChannel, MessageDeliveryError
from dear_ai_text_me.core.models import IncomingMessage
from dear_ai_text_me.inbound import InboundHub
from tests.conftest import make_settings


class ScriptedChannel(MemoryChannel):
    """Memory channel whose polls can be scripted to fail."""

    def __init__(self, failures: list[Exception]) -> None:
        super().__init__()
        self.failures = failures
        self.polls = 0

    async def poll_updates(self, timeout: float) -> list[IncomingMessage]:
        self.polls += 1
        if self.failures:
            raise self.failures.pop(0)
        return await super().poll_updates(timeout)


async def test_every_subscriber_receives_every_message(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings())
    async with hub.subscribe() as first, hub.subscribe() as second:
        memory.inject("hello")
        assert (await first.get(1)).text == "hello"  # type: ignore[union-attr]
        assert (await second.get(1)).text == "hello"  # type: ignore[union-attr]
    assert hub.stats()["running"] is False


async def test_poller_stops_without_subscribers(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings())
    async with hub.subscribe():
        assert hub.stats() == {"running": True, "subscribers": 1, "delivered": 0, "unread": 0}
    assert hub.stats()["running"] is False


async def test_backlog_skipped_only_on_first_start(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings())
    memory.inject("stale")
    async with hub.subscribe() as sub:
        assert await sub.get(0.05) is None
    memory.inject("written while nobody listened")
    async with hub.subscribe() as sub:
        assert (await sub.get(1)).text == "written while nobody listened"  # type: ignore[union-attr]


async def test_backlog_kept_when_configured(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings(skip_backlog=False))
    memory.inject("kept")
    async with hub.subscribe() as sub:
        assert (await sub.get(1)).text == "kept"  # type: ignore[union-attr]


async def test_overflow_drops_oldest(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings(inbox_queue_size=2))
    async with hub.subscribe() as sub:
        for text in ("1", "2", "3"):
            memory.inject(text)
        await asyncio.sleep(0.05)
        assert [m.text for m in (await sub.get(1), await sub.get(1))] == ["2", "3"]  # type: ignore[union-attr]
        assert sub.dropped == 1


async def test_transient_failures_are_retried() -> None:
    channel = ScriptedChannel([ChannelError("blip", retryable=True)])
    hub = InboundHub(channel, make_settings())
    async with hub.subscribe() as sub:
        channel.inject("after blip")
        assert (await sub.get(1)).text == "after blip"  # type: ignore[union-attr]
    assert channel.polls >= 2


async def test_fatal_error_reaches_subscribers_and_poller_restarts() -> None:
    fatal = MessageDeliveryError("bad token", code=ErrorCode.AUTH_FAILED)
    channel = ScriptedChannel([fatal])
    hub = InboundHub(channel, make_settings())
    async with hub.subscribe() as sub:
        with pytest.raises(MessageDeliveryError):
            await sub.get(1)
    async with hub.subscribe() as sub:  # a new subscription restarts the poller
        channel.inject("recovered")
        assert (await sub.get(1)).text == "recovered"  # type: ignore[union-attr]


async def test_too_many_transient_failures_become_fatal() -> None:
    channel = ScriptedChannel([ChannelError("x", retryable=True)] * 3)
    hub = InboundHub(channel, make_settings(max_consecutive_poll_failures=3))
    async with hub.subscribe() as sub:
        with pytest.raises(ChannelError):
            await sub.get(1)


async def test_unexpected_exceptions_are_normalised() -> None:
    channel = ScriptedChannel([RuntimeError("bug")] * 5)
    hub = InboundHub(channel, make_settings(max_consecutive_poll_failures=1))
    async with hub.subscribe() as sub:
        with pytest.raises(ChannelError) as excinfo:
            await sub.get(1)
    assert excinfo.value.code is ErrorCode.INTERNAL


async def test_startup_failure_is_raised_to_subscriber() -> None:
    class FailingFlush(MemoryChannel):
        async def flush_pending(self) -> None:
            raise MessageDeliveryError("conflict", code=ErrorCode.POLLING_CONFLICT)

    hub = InboundHub(FailingFlush(), make_settings())
    with pytest.raises(MessageDeliveryError):
        async with hub.subscribe():
            pass
    assert hub.stats()["running"] is False


async def test_get_nowait(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings())
    async with hub.subscribe() as sub:
        assert sub.get_nowait() is None
        memory.inject("x")
        await asyncio.sleep(0.05)
        message: Any = sub.get_nowait()
        assert message.text == "x"


async def test_unread_inbox_claim_and_take(memory: MemoryChannel) -> None:
    hub = InboundHub(memory, make_settings())
    async with hub.subscribe() as sub:
        memory.inject("a")
        memory.inject("b")
        first = await sub.get(1)
        await sub.get(1)
        assert first is not None
        hub.claim(first)
        hub.claim(first)  # claiming twice is harmless
        assert hub.has_unread()
        assert [m.text for m in hub.take_unread(10)] == ["b"]
        assert not hub.has_unread()
