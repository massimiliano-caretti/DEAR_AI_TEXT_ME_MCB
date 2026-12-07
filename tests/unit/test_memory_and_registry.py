# ==============================================================================
# || NAME     : tests/unit/test_memory_and_registry.py
# || FUNCTION : Unit tests for the in-memory backend and the channel registry.
# ==============================================================================
"""Memory channel and backend registry tests."""

from __future__ import annotations

import pytest

from dear_ai_text_me import (
    Attachment,
    ConfigurationError,
    MemoryChannel,
    TelegramChannel,
    available_channels,
    build_channel,
    register_channel,
)
from tests.conftest import make_settings


# ******************************************************************************
# * MEMORY CHANNEL
# ******************************************************************************
async def test_memory_records_sends_with_increasing_ids(memory: MemoryChannel) -> None:
    first = await memory.send_text("a")
    second = await memory.send_image(Attachment("p.png", b"x"), "cap")
    third = await memory.send_document(Attachment("d.csv", b"y"))
    assert first < second < third
    assert [s["kind"] for s in memory.sent] == ["text", "image", "document"]


async def test_memory_inject_and_poll(memory: MemoryChannel) -> None:
    memory.inject("hello")
    assert [m.text for m in await memory.poll_updates(0)] == ["hello"]
    assert await memory.poll_updates(0.01) == []


async def test_memory_echo_mode_replies() -> None:
    channel = MemoryChannel(echo=True)
    await channel.send_text("ping")
    assert [m.text for m in await channel.poll_updates(0)] == ["echo: ping"]


async def test_memory_flush_and_describe(memory: MemoryChannel) -> None:
    memory.inject("old")
    await memory.flush_pending()
    assert await memory.poll_updates(0) == []
    assert (await memory.describe())["backend"] == "memory"


async def test_channel_async_context_manager() -> None:
    async with MemoryChannel() as channel:
        assert isinstance(channel, MemoryChannel)


# ******************************************************************************
# * REGISTRY
# ******************************************************************************
def test_registry_builds_known_backends() -> None:
    assert isinstance(build_channel(make_settings(channel="memory")), MemoryChannel)
    assert isinstance(build_channel(make_settings(channel="Telegram")), TelegramChannel)


def test_registry_rejects_unknown_backend() -> None:
    with pytest.raises(ConfigurationError) as excinfo:
        build_channel(make_settings(channel="pigeon"))
    assert "memory" in excinfo.value.details["available"]


def test_registry_accepts_custom_backends() -> None:
    register_channel("custom", lambda settings: MemoryChannel(chat_id="custom"))
    assert "custom" in available_channels()
    channel = build_channel(make_settings(channel="custom"))
    assert isinstance(channel, MemoryChannel) and channel.chat_id == "custom"
