# ==============================================================================
# || NAME     : gui/tests/test_api.py
# || FUNCTION : End-to-end tests of the GUI HTTP API against the in-memory
# ||            backend: status, sends, ask, uploads, event stream, security.
# ==============================================================================
"""GUI API tests."""

from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient

from dear_ai_text_me import ConfigurationError, ErrorCode, InvalidInputError
from gui.api import MessengerHolder, _event_stream, error_response
from gui.app import create_app

from .conftest import gui_settings, memory_messenger

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


# ******************************************************************************
# * STATIC FRONT-END
# ******************************************************************************
def test_index_and_assets_are_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "Dear AI, Text Me" in page.text
    for asset in ("/css/styles.css", "/js/app.js", "/img/mark.svg"):
        assert client.get(asset).status_code == 200


# ******************************************************************************
# * STATUS
# ******************************************************************************
def test_status_reports_backend_and_redacted_config(client: TestClient) -> None:
    body = client.get("/api/status").json()
    assert body["ok"] is True
    assert body["channel"]["backend"] == "memory"
    assert body["inbound"]["running"] is False
    assert body["config"]["channel"] == "memory"


def test_status_reports_configuration_error_without_crashing(
    unconfigured_client: TestClient,
) -> None:
    body = unconfigured_client.get("/api/status").json()
    assert body["ok"] is False
    assert body["error"]["code"] == ErrorCode.CONFIGURATION


# ******************************************************************************
# * SEND OPERATIONS
# ******************************************************************************
def test_send_text(client: TestClient) -> None:
    response = client.post("/api/send/text", json={"text": "hello"})
    assert response.status_code == 200
    assert response.json() == {"sent": True, "message_id": 1}


@pytest.mark.parametrize("payload", [{"text": "   "}, {}, {"text": 5}])
def test_send_text_rejects_invalid_text(client: TestClient, payload: dict[str, object]) -> None:
    response = client.post("/api/send/text", json=payload)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == ErrorCode.INVALID_INPUT


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]"])
def test_malformed_json_is_a_structured_400(client: TestClient, body: bytes) -> None:
    response = client.post(
        "/api/send/text", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == ErrorCode.INVALID_INPUT


@pytest.mark.parametrize("kind", ["image", "file"])
def test_upload(client: TestClient, kind: str) -> None:
    response = client.post(
        f"/api/send/{kind}",
        files={"file": ("plot.png", PNG, "image/png")},
        data={"caption": "loss curve"},
    )
    assert response.status_code == 200
    assert response.json()["sent"] is True


def test_upload_requires_a_file(client: TestClient) -> None:
    response = client.post("/api/send/image", data={"caption": "x"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == ErrorCode.INVALID_INPUT


def test_upload_size_limit(client: TestClient) -> None:
    big = b"x" * (1024 * 1024 + 10)
    response = client.post("/api/send/file", files={"file": ("big.bin", big)})
    assert response.status_code in {400, 413}


# ******************************************************************************
# * ASK
# ******************************************************************************
def test_ask_returns_the_reply(client: TestClient) -> None:
    body = client.post("/api/ask", json={"question": "deploy?", "timeout": 2}).json()
    assert body["answered"] is True
    assert body["reply"]["text"] == "echo: deploy?"


def test_ask_timeout_is_not_an_error() -> None:
    app = create_app(gui_settings(), messenger_factory=lambda: memory_messenger(echo=False))
    with TestClient(app, headers={"x-dear-ai-gui": "1"}) as client:
        body = client.post("/api/ask", json={"question": "anyone?", "timeout": 0.1}).json()
    assert body == {"answered": False, "reply": None}


def test_ask_rejects_bad_timeout(client: TestClient) -> None:
    response = client.post("/api/ask", json={"question": "q", "timeout": "soon"})
    assert response.status_code == 400


# ******************************************************************************
# * SECURITY
# ******************************************************************************
def test_post_without_csrf_header_is_forbidden() -> None:
    app = create_app(gui_settings(), messenger_factory=memory_messenger)
    with TestClient(app) as client:
        response = client.post("/api/send/text", json={"text": "hi"})
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"
        assert client.get("/api/status").status_code == 200


def test_unexpected_host_is_rejected() -> None:
    app = create_app(gui_settings(allowed_hosts=["127.0.0.1"]), messenger_factory=memory_messenger)
    with TestClient(app) as client:
        assert client.get("/api/status").status_code == 400


def test_unhandled_exception_becomes_internal_error() -> None:
    def broken() -> object:
        raise RuntimeError("boom")

    app = create_app(gui_settings(), messenger_factory=broken)  # type: ignore[arg-type]
    with TestClient(app, headers={"x-dear-ai-gui": "1"}, raise_server_exceptions=False) as client:
        response = client.post("/api/send/text", json={"text": "hi"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"


def test_error_response_status_mapping() -> None:
    assert error_response(InvalidInputError("x")).status_code == 400
    assert error_response(ConfigurationError("x")).status_code == 503


# ******************************************************************************
# * EVENT STREAM
# * Exercised directly: an infinite SSE response cannot be read to the end.
# ******************************************************************************
async def test_event_stream_emits_ready_messages_and_keepalives() -> None:
    messenger = memory_messenger(echo=False)
    holder = MessengerHolder(lambda: messenger)
    stream = _event_stream(holder, keepalive=0.05)
    try:
        assert (await anext(stream)).startswith("event: ready")
        assert await anext(stream) == ": keep-alive\n\n"
        messenger.channel.inject("from the phone")  # type: ignore[attr-defined]
        frame = await anext(stream)
        while frame.startswith(":"):
            frame = await anext(stream)
        event, data = frame.strip().split("\n")
        assert event == "event: message"
        assert json.loads(data.removeprefix("data: "))["text"] == "from the phone"
    finally:
        await stream.aclose()
        await holder.aclose()


async def test_event_stream_reports_configuration_failure() -> None:
    def unconfigured() -> object:
        raise ConfigurationError("no token")

    stream = _event_stream(MessengerHolder(unconfigured), keepalive=0.05)  # type: ignore[arg-type]
    frame = await anext(stream)
    assert frame.startswith("event: failure")
    assert json.loads(frame.split("data: ", 1)[1])["code"] == ErrorCode.CONFIGURATION
