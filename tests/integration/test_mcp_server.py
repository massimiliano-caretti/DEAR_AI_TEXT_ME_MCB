# ==============================================================================
# || NAME     : tests/integration/test_mcp_server.py
# || FUNCTION : Integration tests driving the real MCP server through an
# ||            in-memory MCP client: every tool, resource and prompt, error
# ||            envelopes and feature switching.
# ==============================================================================
"""MCP server integration tests."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from dear_ai_text_me import AsyncMessenger, MemoryChannel
from dear_ai_text_me.features import Runtime
from dear_ai_text_me.mcp_server import build_server
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


# ******************************************************************************
# * FIXTURES
# * A server backed by an inspectable MemoryChannel.
# ******************************************************************************
@pytest.fixture
def channel() -> MemoryChannel:
    return MemoryChannel()


@contextlib.asynccontextmanager
async def connect(channel: MemoryChannel) -> AsyncIterator[Client]:
    """Open an in-memory MCP session (opened inside each test: anyio cancel
    scopes must be entered and exited by the same task)."""
    settings = make_settings(channel="memory")
    runtime = Runtime(settings, lambda s: AsyncMessenger(channel, s))
    async with Client(build_server(runtime=runtime)) as connected:
        yield connected


def _error(result: Any) -> dict[str, Any]:
    assert result.is_error
    return json.loads(result.content[0].text)["error"]


# ******************************************************************************
# * DISCOVERY
# ******************************************************************************
async def test_lists_every_tool_with_schema_and_description(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert set(tools) == {
            "send_text",
            "send_image",
            "send_file",
            "ask_human",
            "read_inbox",
            "check_connection",
        }
        for tool in tools.values():
            assert tool.description and tool.input_schema["type"] == "object"
        assert tools["send_text"].input_schema["required"] == ["text"]
        assert "description" in tools["send_text"].input_schema["properties"]["text"]
        assert tools["check_connection"].annotations.read_only_hint is True


async def test_lists_resources_and_prompts(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        uris = {str(r.uri) for r in (await client.list_resources()).resources}
        assert uris == {"dear-ai://status", "dear-ai://config", "dear-ai://features"}
        prompts = {p.name for p in (await client.list_prompts()).prompts}
        assert prompts == {"progress_update", "request_approval", "check_for_instructions"}


# ******************************************************************************
# * TOOLS
# ******************************************************************************
async def test_send_text_tool(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        result = await client.call_tool("send_text", {"text": "Epoch 3/10 done"})
        assert not result.is_error
        assert result.structured_content["sent"] is True
        assert channel.sent[-1]["text"] == "Epoch 3/10 done"


async def test_send_image_and_file_from_path_and_base64(
    channel: MemoryChannel, tmp_path: Path
) -> None:
    async with connect(channel) as client:
        (tmp_path / "plot.png").write_bytes(b"PNG")
        assert not (
            await client.call_tool("send_image", {"path": str(tmp_path / "plot.png")})
        ).is_error
        payload = base64.b64encode(b"a,b").decode()
        result = await client.call_tool("send_file", {"base64_data": payload, "filename": "r.csv"})
        assert not result.is_error
        assert [(s["kind"], s["filename"]) for s in channel.sent] == [
            ("image", "plot.png"),
            ("document", "r.csv"),
        ]


async def test_ask_human_answered(channel: MemoryChannel) -> None:
    async with connect(channel) as client:

        async def human() -> None:
            await asyncio.sleep(0.1)
            channel.inject("yes")

        task = asyncio.create_task(human())
        result = await client.call_tool(
            "ask_human", {"question": "Deploy? (yes/no)", "timeout_seconds": 3}
        )
        await task
        assert result.structured_content["answered"] is True
        assert result.structured_content["answer"] == "yes"


async def test_ask_human_timeout_is_not_an_error(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        result = await client.call_tool("ask_human", {"question": "Q?", "timeout_seconds": 0.1})
        assert not result.is_error and result.structured_content["answered"] is False


async def test_read_inbox_returns_unread_messages(channel: MemoryChannel) -> None:
    async with connect(channel) as client:

        async def human() -> None:
            await asyncio.sleep(0.1)
            channel.inject("stop")

        task = asyncio.create_task(human())
        result = await client.call_tool("read_inbox", {"wait_seconds": 2})
        await task
        assert result.structured_content["count"] == 1
        assert result.structured_content["messages"][0]["text"] == "stop"


async def test_check_connection(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        result = await client.call_tool("check_connection", {})
        assert result.structured_content["channel"]["backend"] == "memory"


# ******************************************************************************
# * ERRORS NEVER CRASH THE SERVER
# ******************************************************************************
async def test_library_errors_become_structured_tool_errors(
    channel: MemoryChannel, tmp_path: Path
) -> None:
    async with connect(channel) as client:
        assert (
            _error(await client.call_tool("send_text", {"text": "   "}))["code"] == "INVALID_INPUT"
        )
        missing = await client.call_tool("send_file", {"path": str(tmp_path / "nope.pdf")})
        assert _error(missing)["code"] == "ATTACHMENT_NOT_FOUND"
        both = await client.call_tool("send_image", {"path": "a", "base64_data": "aGk="})
        assert _error(both)["code"] == "INVALID_INPUT"
        # The server is still alive and serving.
        assert not (await client.call_tool("send_text", {"text": "still here"})).is_error


async def test_schema_violations_are_rejected(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        result = await client.call_tool("read_inbox", {"wait_seconds": -1})
        assert result.is_error


async def test_missing_credentials_reported_without_crashing() -> None:
    async with Client(build_server(make_settings(telegram_token=None))) as client:
        assert _error(await client.call_tool("send_text", {"text": "x"}))["code"] == "CONFIGURATION"
        status = json.loads((await client.read_resource("dear-ai://status")).contents[0].text)
        assert status["ok"] is False and status["error"]["code"] == "CONFIGURATION"


# ******************************************************************************
# * RESOURCES, PROMPTS AND FEATURE SWITCHES
# ******************************************************************************
async def test_resources(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        status = json.loads((await client.read_resource("dear-ai://status")).contents[0].text)
        assert status["ok"] is True
        config = json.loads((await client.read_resource("dear-ai://config")).contents[0].text)
        assert "TEST-SECRET" not in json.dumps(config) and config["channel"] == "memory"
        features = json.loads((await client.read_resource("dear-ai://features")).contents[0].text)
        assert all(f["enabled"] for f in features)


async def test_prompts_render(channel: MemoryChannel) -> None:
    async with connect(channel) as client:
        prompt = await client.get_prompt("request_approval", {"action": "drop the table"})
        assert "ask_human" in prompt.messages[0].content.text
        prompt = await client.get_prompt("progress_update", {"task": "train", "status": "50%"})
        assert "send_text" in prompt.messages[0].content.text
        prompt = await client.get_prompt("check_for_instructions", {})
        assert "read_inbox" in prompt.messages[0].content.text


async def test_disabled_features_are_absent() -> None:
    settings = make_settings(channel="memory", features="send_text,status")
    async with Client(build_server(settings)) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == {"send_text", "check_connection"}
        features = json.loads((await client.read_resource("dear-ai://features")).contents[0].text)
        enabled = {f["name"] for f in features if f["enabled"]}
        assert enabled == {"send_text", "status"}


# ******************************************************************************
# * ENTRY POINTS
# * ``run`` picks the transport from settings; ``main`` maps bad config to exit 2.
# ******************************************************************************
@pytest.mark.parametrize(
    ("transport", "expected"),
    [
        ("stdio", ("stdio", {})),
        ("streamable-http", ("streamable-http", {"host": "0.0.0.0", "port": 9000})),
    ],
)
def test_run_selects_transport(
    monkeypatch: pytest.MonkeyPatch, transport: str, expected: tuple[str, dict[str, Any]]
) -> None:
    from mcp.server.mcpserver import MCPServer

    from dear_ai_text_me.mcp_server import server as server_module

    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(MCPServer, "run", lambda self, t, **kw: calls.append((t, kw)))
    server_module.run(
        make_settings(channel="memory", mcp_transport=transport, mcp_host="0.0.0.0", mcp_port=9000)
    )
    assert calls == [expected]


def test_main_exit_codes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from dear_ai_text_me.mcp_server import server as server_module

    monkeypatch.setenv("DEAR_AI_MAX_RETRIES", "not-a-number")
    assert server_module.main() == 2
    assert "invalid configuration" in capsys.readouterr().err

    monkeypatch.delenv("DEAR_AI_MAX_RETRIES")
    monkeypatch.setattr(server_module, "run", lambda settings: None)
    assert server_module.main() == 0

    def interrupted(settings: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(server_module, "run", interrupted)
    assert server_module.main() == 0
