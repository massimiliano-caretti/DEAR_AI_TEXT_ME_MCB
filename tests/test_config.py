"""Unit tests for the configuration layer."""

from __future__ import annotations

import pytest

from dear_ai_text_me import ConfigurationError, TelegramConfig
from dear_ai_text_me.config import redact


# =============================================================================
# redact()
# =============================================================================
def test_redact_masks_all_but_last_characters():
    assert redact("123456789") == "*****6789"


def test_redact_short_secret_is_fully_masked():
    assert redact("abc") == "***"


def test_redact_empty_is_unchanged():
    assert redact("") == ""


# =============================================================================
# TelegramConfig validation
# =============================================================================
def test_valid_config_is_accepted():
    config = TelegramConfig(token="123:abc", chat_id="42")
    assert config.token == "123:abc"
    assert config.chat_id == "42"


def test_missing_token_raises():
    with pytest.raises(ConfigurationError):
        TelegramConfig(token="", chat_id="42")


def test_missing_chat_id_raises():
    with pytest.raises(ConfigurationError):
        TelegramConfig(token="123:abc", chat_id="")


def test_repr_never_leaks_token():
    config = TelegramConfig(token="supersecrettoken", chat_id="42")
    assert "supersecrettoken" not in repr(config)


# =============================================================================
# TelegramConfig.from_env
# =============================================================================
def test_from_env_reads_prefixed_variables(monkeypatch):
    monkeypatch.setenv("DEAR_AI_TELEGRAM_TOKEN", "123:abc")
    monkeypatch.setenv("DEAR_AI_TELEGRAM_CHAT_ID", "99")
    config = TelegramConfig.from_env(load_dotenv=False)
    assert config.token == "123:abc"
    assert config.chat_id == "99"


def test_from_env_missing_variables_raises(monkeypatch):
    monkeypatch.delenv("DEAR_AI_TELEGRAM_TOKEN", raising=False)
    monkeypatch.delenv("DEAR_AI_TELEGRAM_CHAT_ID", raising=False)
    with pytest.raises(ConfigurationError):
        TelegramConfig.from_env(load_dotenv=False)
