# ==============================================================================
# || NAME     : tests/unit/test_core.py
# || FUNCTION : Unit tests for the core layer: errors, settings, models.
# ==============================================================================
"""Core layer tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dear_ai_text_me import (
    ConfigurationError,
    DearAIError,
    ErrorCode,
    IncomingMessage,
    MessageDeliveryError,
    Settings,
    redact,
)
from dear_ai_text_me.core import Attachment


# ******************************************************************************
# * ERRORS
# ******************************************************************************
def test_error_envelope_is_json_serialisable() -> None:
    error = MessageDeliveryError("nope", code=ErrorCode.CHAT_NOT_FOUND, details={"hint": "x"})
    envelope = error.to_dict()
    assert json.loads(json.dumps(envelope)) == {
        "code": "CHAT_NOT_FOUND",
        "message": "nope",
        "retryable": False,
        "details": {"hint": "x"},
    }


def test_subclasses_have_default_codes() -> None:
    assert ConfigurationError("x").code is ErrorCode.CONFIGURATION
    assert DearAIError("x").code is ErrorCode.INTERNAL
    assert "CONFIGURATION" in repr(ConfigurationError("x"))


# ******************************************************************************
# * SETTINGS
# ******************************************************************************
def test_redact_masks_all_but_last_four() -> None:
    assert redact("123456789") == "*****6789"
    assert redact("short") == "*****"
    assert redact("") == "" and redact(None) == ""


def test_settings_read_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEAR_AI_TELEGRAM_TOKEN", " 1:abc ")
    monkeypatch.setenv("DEAR_AI_TELEGRAM_CHAT_ID", "99")
    monkeypatch.setenv("DEAR_AI_MAX_RETRIES", "4")
    monkeypatch.setenv("DEAR_AI_FEATURES", "send_text, ask")
    settings = Settings()
    assert settings.token_value == "1:abc"
    assert settings.telegram_chat_id == "99"
    assert settings.max_retries == 4
    assert settings.features == ["send_text", "ask"]


def test_settings_read_dotenv_file(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("DEAR_AI_TELEGRAM_CHAT_ID=@mychannel\n")
    assert Settings().telegram_chat_id == "@mychannel"


def test_settings_custom_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYBOT_TELEGRAM_CHAT_ID", "7")
    assert Settings(_env_prefix="MYBOT_", _env_file=None).telegram_chat_id == "7"


def test_settings_blank_credentials_become_none() -> None:
    settings = Settings(_env_file=None, telegram_token="  ", telegram_chat_id=" ")
    assert settings.telegram_token is None and settings.telegram_chat_id is None
    assert settings.token_value == "" and settings.secrets() == []


def test_settings_accept_integer_chat_id() -> None:
    assert Settings(_env_file=None, telegram_chat_id=42).telegram_chat_id == "42"


@pytest.mark.parametrize(
    ("field", "value"),
    [("request_timeout", 0), ("max_retries", -1), ("telegram_api_url", "ftp://x"), ("mcp_port", 0)],
)
def test_settings_reject_invalid_values(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


def test_public_view_never_contains_the_token() -> None:
    settings = Settings(_env_file=None, telegram_token="123456:SUPERSECRET")
    view = json.dumps(settings.public_view())
    assert "SUPERSECRET" not in view and "CRET" in view
    assert "SUPERSECRET" not in repr(settings)
    assert Settings(_env_file=None).public_view()["telegram_token"] is None


def test_settings_resolve_attachment_dirs(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, allowed_attachment_dirs=f"{tmp_path}, ~")
    assert settings.allowed_attachment_dirs[0] == tmp_path.resolve()
    assert settings.allowed_attachment_dirs[1] == Path.home().resolve()


def test_api_url_trailing_slash_removed() -> None:
    assert Settings(_env_file=None, telegram_api_url="http://x/").telegram_api_url == "http://x"


# ******************************************************************************
# * MODELS
# ******************************************************************************
def test_incoming_message_to_dict_has_iso_timestamp() -> None:
    message = IncomingMessage(message_id=1, chat_id="42", text="hi", timestamp=0)
    assert message.to_dict()["sent_at"] == "1970-01-01T00:00:00+00:00"
    assert IncomingMessage(message_id=1, chat_id="1", text="x").to_dict()["sent_at"] is None


def test_attachment_size_and_repr_hide_payload() -> None:
    attachment = Attachment(filename="a.bin", data=b"\x00" * 10)
    assert attachment.size == 10
    assert "x00" not in repr(attachment)
