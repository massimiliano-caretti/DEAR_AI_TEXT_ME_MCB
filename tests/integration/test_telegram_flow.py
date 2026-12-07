# ==============================================================================
# || NAME     : tests/integration/test_telegram_flow.py
# || FUNCTION : End-to-end flows through every layer (facade, hub, Telegram
# ||            channel, transport) against the offline fake Bot API.
# ==============================================================================
"""Telegram end-to-end integration tests."""

from __future__ import annotations

import asyncio

import pytest

from dear_ai_text_me import AsyncMessenger, ErrorCode, MessageDeliveryError, TelegramChannel
from tests.conftest import make_settings
from tests.fakes.telegram_api import FakeTelegramAPI, api_error

pytestmark = pytest.mark.integration


async def test_ask_round_trip_skips_backlog(
    telegram_messenger: AsyncMessenger, fake_api: FakeTelegramAPI
) -> None:
    fake_api.human_says("old message from yesterday")

    async def human() -> None:
        await fake_api.delivered.wait()  # the question has been sent
        fake_api.human_says("yes")

    task = asyncio.create_task(human())
    assert await telegram_messenger.ask("Continue? (yes/no)", timeout=2) == "yes"
    await task
    assert fake_api.sent[0]["text"] == "Continue? (yes/no)"


async def test_username_chat_id_receives_channel_posts(fake_api: FakeTelegramAPI) -> None:
    settings = make_settings(telegram_chat_id="@MyChannel")
    async with AsyncMessenger(TelegramChannel(settings, client=fake_api.client()), settings) as bot:

        async def admin() -> None:
            await fake_api.delivered.wait()
            fake_api.human_says("approved", chat_id=-100, username="mychannel", kind="channel_post")

        task = asyncio.create_task(admin())
        assert await bot.ask("Publish?", timeout=2) == "approved"
        await task


async def test_fatal_inbound_error_surfaces_in_ask(
    telegram_messenger: AsyncMessenger, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next(
        "getUpdates", api_error(409, "Conflict: terminated by other getUpdates"), times=1
    )
    fake_api.fail_next("getUpdates", api_error(409, "Conflict"), times=1)
    with pytest.raises(MessageDeliveryError) as excinfo:
        await telegram_messenger.ask("Q?", timeout=2)
    assert excinfo.value.code is ErrorCode.POLLING_CONFLICT
    assert "webhook" in excinfo.value.details["hint"]


async def test_status_reports_bot_identity(telegram_messenger: AsyncMessenger) -> None:
    status = await telegram_messenger.status()
    assert status["channel"]["bot_username"] == "test_bot"


async def test_polling_is_not_a_busy_loop(fake_api: FakeTelegramAPI) -> None:
    settings = make_settings(min_poll_delay=0.1, long_poll_timeout=0)
    async with AsyncMessenger(TelegramChannel(settings, client=fake_api.client()), settings) as bot:
        assert await bot.ask("Q?", timeout=0.5) is None
    # ~0.5 s / 0.1 s minimum delay -> about 5 polls, never thousands.
    assert len(fake_api.calls_to("getUpdates")) <= 8
