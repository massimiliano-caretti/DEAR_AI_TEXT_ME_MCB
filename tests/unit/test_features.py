# ==============================================================================
# || NAME     : tests/unit/test_features.py
# || FUNCTION : Unit tests for the feature layer: registry selection, tool
# ||            guard, source resolution and the shared runtime.
# ==============================================================================
"""Feature layer tests."""

from __future__ import annotations

import base64
import json

import pytest

from dear_ai_text_me import AsyncMessenger, ConfigurationError, InvalidInputError, MemoryChannel
from dear_ai_text_me.features import ALL_FEATURES, Runtime, select_features
from dear_ai_text_me.features.common import resolve_source, tool_guard
from tests.conftest import make_settings


# ******************************************************************************
# * REGISTRY
# ******************************************************************************
def test_empty_selection_enables_everything() -> None:
    assert [f.name for f in select_features([])] == [f.name for f in ALL_FEATURES]


def test_selection_is_case_insensitive_and_ignores_unknown() -> None:
    selected = select_features(["ASK", "send_text", "typo"])
    assert [f.name for f in selected] == ["send_text", "ask"]


def test_every_feature_declares_what_it_registers() -> None:
    names = [f.name for f in ALL_FEATURES]
    assert len(names) == len(set(names))
    for feature in ALL_FEATURES:
        described = feature.describe()
        assert described["tools"] or described["resources"]
        assert feature.summary.endswith(".")


# ******************************************************************************
# * TOOL GUARD
# ******************************************************************************
async def test_guard_passes_results_through() -> None:
    @tool_guard("ok")
    async def ok() -> dict[str, int]:
        return {"x": 1}

    assert await ok() == {"x": 1}


async def test_guard_converts_library_errors() -> None:
    @tool_guard("bad")
    async def bad() -> None:
        raise InvalidInputError("nope", details={"field": "text"})

    result = await bad()
    assert result.is_error  # type: ignore[union-attr]
    envelope = json.loads(result.content[0].text)  # type: ignore[union-attr]
    assert envelope == {
        "error": {
            "code": "INVALID_INPUT",
            "message": "nope",
            "retryable": False,
            "details": {"field": "text"},
        }
    }
    assert result.structured_content == envelope  # type: ignore[union-attr]


async def test_guard_hides_unexpected_exception_details() -> None:
    @tool_guard("crash")
    async def crash() -> None:
        raise RuntimeError("secret internal state")

    result = await crash()
    text = result.content[0].text  # type: ignore[union-attr]
    assert "INTERNAL" in text and "secret internal state" not in text


# ******************************************************************************
# * SOURCE RESOLUTION
# ******************************************************************************
def test_resolve_source_requires_exactly_one() -> None:
    assert resolve_source("/tmp/a.png", None) == "/tmp/a.png"
    assert resolve_source(None, base64.b64encode(b"hi").decode()) == b"hi"
    with pytest.raises(InvalidInputError):
        resolve_source(None, None)
    with pytest.raises(InvalidInputError):
        resolve_source("/a", "aGk=")


# ******************************************************************************
# * RUNTIME
# ******************************************************************************
async def test_runtime_builds_lazily_and_rebuilds_after_close() -> None:
    built: list[AsyncMessenger] = []

    def factory(settings: object) -> AsyncMessenger:
        built.append(AsyncMessenger(MemoryChannel(), make_settings()))
        return built[-1]

    runtime = Runtime(make_settings(), factory)
    assert built == []
    first = await runtime.messenger()
    assert await runtime.messenger() is first
    await runtime.aclose()
    assert await runtime.messenger() is not first
    await runtime.aclose()


async def test_runtime_sessions_are_reference_counted() -> None:
    runtime = Runtime(make_settings(channel="memory"))
    async with runtime.session():
        async with runtime.session():
            messenger = await runtime.messenger()
        assert await runtime.messenger() is messenger  # still one session open
    assert await runtime.messenger() is not messenger  # closed after the last one
    await runtime.aclose()


async def test_runtime_surfaces_configuration_errors() -> None:
    runtime = Runtime(make_settings(telegram_token=None))
    with pytest.raises(ConfigurationError):
        await runtime.messenger()
