# ==============================================================================
# || NAME     : gui/tests/conftest.py
# || FUNCTION : Fixtures for the GUI tests: hermetic environment, an in-memory
# ||            messenger and a Starlette test client.
# ==============================================================================
"""GUI test fixtures (independent of ``tests/conftest.py``)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from starlette.testclient import TestClient

from dear_ai_text_me import AsyncMessenger, MemoryChannel, Settings
from gui.app import CSRF_HEADER, create_app
from gui.settings import GuiSettings


# ******************************************************************************
# * HERMETIC ENVIRONMENT
# ******************************************************************************
@pytest.fixture(autouse=True)
def hermetic_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    for name in list(os.environ):
        if name.startswith("DEAR_AI_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)


def gui_settings(**overrides: Any) -> GuiSettings:
    values: dict[str, Any] = {
        "allowed_hosts": ["testserver", "127.0.0.1", "localhost"],
        "sse_keepalive_s": 0.05,
        "max_upload_mb": 1,
    }
    values.update(overrides)
    return GuiSettings(_env_file=None, **values)


def memory_messenger(*, echo: bool = True) -> AsyncMessenger:
    settings = Settings(
        _env_file=None, channel="memory", memory_echo=echo, min_poll_delay=0.01, ask_timeout=2
    )
    return AsyncMessenger(MemoryChannel(echo=echo), settings)


# ******************************************************************************
# * CLIENTS
# ******************************************************************************
@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(gui_settings(), messenger_factory=memory_messenger)
    with TestClient(app, headers={CSRF_HEADER: "1"}) as test_client:
        yield test_client


@pytest.fixture
def unconfigured_client() -> Iterator[TestClient]:
    with TestClient(create_app(gui_settings()), headers={CSRF_HEADER: "1"}) as test_client:
        yield test_client
