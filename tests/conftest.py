# ==============================================================================
# || NAME     : tests/conftest.py
# || FUNCTION : Shared fixtures: hermetic environment, fast settings, the fake
# ||            Telegram API and ready-made channels and messengers.
# ==============================================================================
"""Pytest fixtures shared by unit and integration tests."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

import pytest

from dear_ai_text_me import AsyncMessenger, MemoryChannel, Settings, TelegramChannel
from tests.fakes.telegram_api import CHAT_ID, TOKEN, FakeTelegramAPI


# ******************************************************************************
# * HERMETIC ENVIRONMENT
# * No real .env, no DEAR_AI_* variable from the developer's shell.
# ******************************************************************************
@pytest.fixture(autouse=True)
def hermetic_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    for name in list(os.environ):
        if name.startswith("DEAR_AI_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)


# ******************************************************************************
# * SETTINGS FACTORY
# * Zero backoff and tiny poll delays keep the suite fast and deterministic.
# ******************************************************************************
def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "telegram_token": TOKEN,
        "telegram_chat_id": str(CHAT_ID),
        "retry_backoff_base": 0.0,
        "retry_backoff_max": 0.0,
        "min_poll_delay": 0.01,
        "long_poll_timeout": 0,
        "ask_timeout": 2.0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


# ******************************************************************************
# * BACKENDS AND MESSENGERS
# ******************************************************************************
@pytest.fixture
def fake_api() -> FakeTelegramAPI:
    return FakeTelegramAPI()


@pytest.fixture
async def telegram(settings: Settings, fake_api: FakeTelegramAPI) -> AsyncIterator[TelegramChannel]:
    channel = TelegramChannel(settings, client=fake_api.client())
    yield channel
    await channel.aclose()


@pytest.fixture
def memory() -> MemoryChannel:
    return MemoryChannel()


@pytest.fixture
async def memory_messenger(memory: MemoryChannel) -> AsyncIterator[AsyncMessenger]:
    messenger = AsyncMessenger(memory, make_settings(channel="memory"))
    yield messenger
    await messenger.aclose()


@pytest.fixture
async def telegram_messenger(
    telegram: TelegramChannel, settings: Settings
) -> AsyncIterator[AsyncMessenger]:
    messenger = AsyncMessenger(telegram, settings)
    yield messenger
    await messenger.aclose()
