"""Unit tests for the Telegram backend, using a fake HTTP session (no network)."""

from __future__ import annotations

import pytest

from dear_ai_text_me import MessageDeliveryError, TelegramConfig
from dear_ai_text_me.channels.telegram import (
    TelegramChannel,
    _extract_text_message,
    _split_text,
)


# =============================================================================
# Test doubles
# =============================================================================
class FakeResponse:
    """A minimal stand-in for ``requests.Response``."""

    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class FakeSession:
    """Records POSTs and returns queued responses instead of hitting the network."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def post(self, url, data=None, files=None, timeout=None):
        self.calls.append({"url": url, "data": data, "files": files})
        return self._responses.pop(0)

    def close(self):
        pass


def make_channel(session):
    config = TelegramConfig(token="123:abc", chat_id="42", max_retries=0)
    return TelegramChannel(config, session=session)


# =============================================================================
# _split_text
# =============================================================================
def test_split_text_short_stays_single():
    assert _split_text("hello", 4096) == ["hello"]


def test_split_text_splits_long_input():
    text = "a" * 5000
    chunks = _split_text(text, 4096)
    assert all(len(chunk) <= 4096 for chunk in chunks)
    assert "".join(chunks) == text


# =============================================================================
# _extract_text_message
# =============================================================================
def test_extract_accepts_message_from_expected_chat():
    update = {
        "update_id": 1,
        "message": {
            "message_id": 7,
            "text": "hi",
            "chat": {"id": 42},
            "from": {"username": "alice"},
            "date": 1700000000,
        },
    }
    message = _extract_text_message(update, "42")
    assert message is not None
    assert message.text == "hi"
    assert message.sender == "alice"


def test_extract_rejects_message_from_other_chat():
    update = {
        "update_id": 1,
        "message": {"message_id": 7, "text": "hi", "chat": {"id": 999}},
    }
    assert _extract_text_message(update, "42") is None


# =============================================================================
# send_text
# =============================================================================
def test_send_text_posts_to_send_message():
    session = FakeSession([FakeResponse({"ok": True, "result": {"message_id": 5}})])
    channel = make_channel(session)

    message_id = channel.send_text("hello")

    assert message_id == 5
    assert session.calls[0]["url"].endswith("/sendMessage")
    assert session.calls[0]["data"]["text"] == "hello"


def test_send_text_rejected_raises_delivery_error():
    session = FakeSession(
        [FakeResponse({"ok": False, "error_code": 401, "description": "Unauthorized"})]
    )
    channel = make_channel(session)

    with pytest.raises(MessageDeliveryError) as excinfo:
        channel.send_text("hello")
    assert "Unauthorized" in str(excinfo.value)


# =============================================================================
# poll_updates cursor management
# =============================================================================
def test_poll_updates_advances_offset():
    first = FakeResponse(
        {
            "ok": True,
            "result": [
                {
                    "update_id": 10,
                    "message": {
                        "message_id": 1,
                        "text": "yes",
                        "chat": {"id": 42},
                    },
                }
            ],
        }
    )
    second = FakeResponse({"ok": True, "result": []})
    session = FakeSession([first, second])
    channel = make_channel(session)

    messages = channel.poll_updates()
    assert [m.text for m in messages] == ["yes"]

    # The next poll must request offset = last_update_id + 1 = 11.
    channel.poll_updates()
    assert session.calls[1]["data"]["offset"] == 11
