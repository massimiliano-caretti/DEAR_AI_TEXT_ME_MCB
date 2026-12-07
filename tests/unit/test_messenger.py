# ==============================================================================
# || NAME     : tests/unit/test_messenger.py
# || FUNCTION : Unit tests for the async and sync facades (constructors,
# ||            outbound, ask, listen, receive, lifecycle).
# ==============================================================================
"""Messenger facade tests."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import pytest

from dear_ai_text_me import (
    AsyncMessenger,
    InvalidInputError,
    MemoryChannel,
    Messenger,
    ReplyTimeoutError,
    TelegramChannel,
)
from tests.conftest import make_settings


async def _reply_later(channel: MemoryChannel, text: str, delay: float = 0.05) -> None:
    await asyncio.sleep(delay)
    channel.inject(text)


# ******************************************************************************
# * CONSTRUCTORS
# ******************************************************************************
def test_from_telegram_builds_a_telegram_backend() -> None:
    messenger = AsyncMessenger.from_telegram("1:abc", 42)
    assert isinstance(messenger.channel, TelegramChannel)
    assert messenger.settings.telegram_chat_id == "42"


def test_from_env_reads_custom_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("X_CHANNEL", "memory")
    assert isinstance(AsyncMessenger.from_env("X_").channel, MemoryChannel)


# ******************************************************************************
# * OUTBOUND
# ******************************************************************************
async def test_send_text_and_notify_alias(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    await memory_messenger.send_text("a")
    await memory_messenger.notify("b")
    assert [s["text"] for s in memory.sent] == ["a", "b"]


async def test_send_image_and_file_load_attachments(
    memory_messenger: AsyncMessenger, memory: MemoryChannel, tmp_path: Path
) -> None:
    (tmp_path / "plot.png").write_bytes(b"PNG")
    await memory_messenger.send_image(tmp_path / "plot.png", "cap")
    await memory_messenger.send_file(b"a,b", filename="r.csv")
    assert [(s["kind"], s["filename"]) for s in memory.sent] == [
        ("image", "plot.png"),
        ("document", "r.csv"),
    ]


async def test_blank_text_rejected(memory_messenger: AsyncMessenger) -> None:
    with pytest.raises(InvalidInputError):
        await memory_messenger.send_text("")


# ******************************************************************************
# * ASK
# ******************************************************************************
async def test_ask_returns_first_reply_after_question(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    reply = asyncio.create_task(_reply_later(memory, "yes"))
    assert await memory_messenger.ask("Continue?", timeout=2) == "yes"
    await reply
    assert memory.sent[0]["text"] == "Continue?"


async def test_ask_ignores_stale_messages(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    memory.inject("stale answer")  # written before the question
    reply = asyncio.create_task(_reply_later(memory, "fresh answer"))
    assert await memory_messenger.ask("Q?", timeout=2) == "fresh answer"
    await reply


async def test_ask_timeout_returns_none_or_raises(memory_messenger: AsyncMessenger) -> None:
    assert await memory_messenger.ask("Q?", timeout=0.05) is None
    with pytest.raises(ReplyTimeoutError) as excinfo:
        await memory_messenger.ask("Q?", timeout=0.05, raise_on_timeout=True)
    assert excinfo.value.details["timeout_s"] == 0.05


async def test_ask_validates_arguments(memory_messenger: AsyncMessenger) -> None:
    with pytest.raises(InvalidInputError):
        await memory_messenger.ask(" ")
    with pytest.raises(InvalidInputError):
        await memory_messenger.ask("Q?", timeout=0)


async def test_ask_and_listen_both_see_the_reply(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    seen: list[str] = []

    async def listener() -> None:
        async with contextlib.aclosing(memory_messenger.listen(timeout=1)) as stream:
            async for message in stream:
                seen.append(message.text)
                return

    task = asyncio.create_task(listener())
    await asyncio.sleep(0.05)
    reply = asyncio.create_task(_reply_later(memory, "yes"))
    assert await memory_messenger.ask("Q?", timeout=2) == "yes"
    await asyncio.gather(task, reply)
    assert seen == ["yes"]


async def test_ask_message_exposes_metadata(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    reply = asyncio.create_task(_reply_later(memory, "ok"))
    message = await memory_messenger.ask_message("Q?", timeout=2)
    await reply
    assert message is not None and message.sender == "human"


# ******************************************************************************
# * LISTEN AND RECEIVE
# ******************************************************************************
async def test_listen_yields_until_idle_timeout(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    async def produce() -> None:
        await asyncio.sleep(0.05)
        memory.inject("a")
        memory.inject("b")

    producer = asyncio.create_task(produce())
    texts = [m.text async for m in memory_messenger.listen(timeout=0.3)]
    await producer
    assert texts == ["a", "b"]


async def test_receive_returns_batch(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    async def produce() -> None:
        await asyncio.sleep(0.05)
        for text in ("1", "2", "3"):
            memory.inject(text)

    producer = asyncio.create_task(produce())
    messages = await memory_messenger.receive(timeout=1, max_messages=2)
    await producer
    assert [m.text for m in messages] == ["1", "2"]
    assert [m.text for m in await memory_messenger.receive(timeout=0.05)] == ["3"]
    assert await memory_messenger.receive(timeout=0.05) == []


async def test_messages_around_an_ask_stay_readable(
    memory_messenger: AsyncMessenger, memory: MemoryChannel
) -> None:
    async def human() -> None:
        await asyncio.sleep(0.05)
        memory.inject("yes")
        memory.inject("also: stop after phase 2")

    task = asyncio.create_task(human())
    assert await memory_messenger.ask("Go?", timeout=2) == "yes"
    await task
    unread = await memory_messenger.receive(timeout=0.5)
    assert [m.text for m in unread] == ["also: stop after phase 2"]


async def test_receive_validates_arguments(memory_messenger: AsyncMessenger) -> None:
    with pytest.raises(InvalidInputError):
        await memory_messenger.receive(max_messages=0)
    with pytest.raises(InvalidInputError):
        await memory_messenger.receive(timeout=0)


async def test_status_and_flush(memory_messenger: AsyncMessenger, memory: MemoryChannel) -> None:
    memory.inject("old")
    await memory_messenger.flush_pending()
    status = await memory_messenger.status()
    assert status["channel"]["backend"] == "memory" and status["inbound"]["running"] is False
    assert status["inbound"]["unread"] == 0


async def test_aclose_is_idempotent(memory: MemoryChannel) -> None:
    async with AsyncMessenger(memory, make_settings()) as messenger:
        pass
    await messenger.aclose()


# ******************************************************************************
# * SYNC FACADE
# ******************************************************************************
def test_sync_messenger_round_trip() -> None:
    with Messenger.from_settings(make_settings(channel="memory", memory_echo=True)) as bot:
        assert bot.send_text("hello") >= 1
        assert bot.ask("ping?", timeout=2) == "echo: ping?"
        message = bot.ask_message("again?", timeout=2)
        assert message is not None and message.text == "echo: again?"
        assert bot.status()["channel"]["backend"] == "memory"
        assert isinstance(bot.channel, MemoryChannel)
        assert bot.settings.memory_echo is True
        assert bot.async_messenger.channel is bot.channel


def test_sync_messenger_listen_and_receive() -> None:
    channel = MemoryChannel()
    bot = Messenger(channel, make_settings(skip_backlog=False))
    try:
        bot.send_file(b"x", filename="a.bin")
        bot.send_image(b"x", filename="a.png")
        bot.flush_pending()
        channel.inject("hi")  # queued before listening; kept because skip_backlog=False
        stream = bot.listen(timeout=0.2)
        assert next(stream).text == "hi"
        stream.close()
        assert bot.receive(timeout=0.05) == []
    finally:
        bot.close()
        bot.close()  # idempotent


def test_sync_from_constructors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEAR_AI_CHANNEL", "memory")
    Messenger.from_env().close()
    Messenger.from_telegram("1:abc", 1).close()


def test_interrupt_waits_for_the_coroutine_to_be_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import concurrent.futures
    import threading

    from dear_ai_text_me.messenger.sync_messenger import _LoopThread

    runner = _LoopThread()
    started, cancelled = threading.Event(), threading.Event()

    async def forever() -> None:
        started.set()
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            await asyncio.sleep(0.05)  # slow cleanup widens the race window
            cancelled.set()
            raise

    def interrupted(self: object, timeout: float | None = None) -> None:
        started.wait(2)
        raise KeyboardInterrupt

    monkeypatch.setattr(concurrent.futures.Future, "result", interrupted)
    with pytest.raises(KeyboardInterrupt):
        runner.run(forever())
    monkeypatch.undo()
    assert cancelled.is_set()  # finished before run() re-raised
    runner.stop()
