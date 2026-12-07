# ==============================================================================
# || NAME     : tests/unit/test_telegram.py
# || FUNCTION : Unit tests for the Telegram backend: parsing, transport retry
# ||            policy, error mapping, token safety and channel behaviour.
# ==============================================================================
"""Telegram backend tests (offline, against the fake Bot API)."""

from __future__ import annotations

import traceback

import httpx2
import pytest

from dear_ai_text_me import (
    Attachment,
    ChannelError,
    ConfigurationError,
    ErrorCode,
    InvalidInputError,
    MessageDeliveryError,
    TelegramChannel,
)
from dear_ai_text_me.channels.telegram.channel import CAPTION_LIMIT, PHOTO_MAX_BYTES
from dear_ai_text_me.channels.telegram.parsing import ChatTarget, parse_update, update_id_of
from tests.conftest import make_settings
from tests.fakes.telegram_api import TOKEN, FakeTelegramAPI, api_error


def _update(
    chat: dict[str, object], text: object = "hi", kind: str = "message"
) -> dict[str, object]:
    return {"update_id": 5, kind: {"message_id": 7, "text": text, "chat": chat, "date": 1}}


# ******************************************************************************
# * PARSING
# ******************************************************************************
def test_numeric_chat_target_matches_id_only() -> None:
    target = ChatTarget.parse("42")
    assert parse_update(_update({"id": 42}), target) is not None
    assert parse_update(_update({"id": 999}), target) is None


def test_username_chat_target_ignores_at_and_case() -> None:
    target = ChatTarget.parse("@MyChannel")
    message = parse_update(
        _update({"id": -100, "username": "mychannel"}, kind="channel_post"), target
    )
    assert message is not None and message.chat_id == "-100"


@pytest.mark.parametrize(
    "update",
    [
        None,
        [],
        {"update_id": 1},
        _update({"id": 42}, text=None),
        {"message": {"text": "x"}},
        _update({"id": 42}, text=5),
    ],
)
def test_malformed_updates_are_skipped(update: object) -> None:
    assert parse_update(update, ChatTarget.parse("42")) is None


def test_update_id_ignores_non_integers() -> None:
    assert update_id_of({"update_id": 3}) == 3
    assert update_id_of({"update_id": "3"}) is None
    assert update_id_of({"update_id": True}) is None


def test_sender_falls_back_to_sender_chat_title() -> None:
    update = _update({"id": 42})
    update["message"]["sender_chat"] = {"title": "News"}  # type: ignore[index]
    message = parse_update(update, ChatTarget.parse("42"))
    assert message is not None and message.sender == "News"


# ******************************************************************************
# * CONFIGURATION
# ******************************************************************************
def test_missing_token_or_chat_raises_configuration_error() -> None:
    with pytest.raises(ConfigurationError, match="TOKEN"):
        TelegramChannel(make_settings(telegram_token=None))
    with pytest.raises(ConfigurationError, match="CHAT_ID"):
        TelegramChannel(make_settings(telegram_chat_id=None))


# ******************************************************************************
# * OUTBOUND
# ******************************************************************************
async def test_send_text_posts_json(telegram: TelegramChannel, fake_api: FakeTelegramAPI) -> None:
    message_id = await telegram.send_text("hello")
    call = fake_api.calls_to("sendMessage")[0]
    assert call["params"] == {"chat_id": "42", "text": "hello"}
    assert message_id == fake_api.sent[-1]["message_id"]


async def test_long_text_is_sent_in_utf16_safe_chunks(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    await telegram.send_text("😀" * 3000)
    assert len(fake_api.calls_to("sendMessage")) == 2


async def test_blank_text_is_rejected_before_any_request(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    with pytest.raises(InvalidInputError):
        await telegram.send_text("  ")
    assert fake_api.calls == []


async def test_send_image_uses_multipart(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    await telegram.send_image(Attachment("p.png", b"PNGDATA", "image/png"), "Loss")
    call = fake_api.calls_to("sendPhoto")[0]
    assert call["params"]["caption"] == "Loss"
    assert call["params"]["_files"] == {"photo": "p.png"}
    assert b"PNGDATA" in call["params"]["_body"]


async def test_send_document(telegram: TelegramChannel, fake_api: FakeTelegramAPI) -> None:
    await telegram.send_document(Attachment("r.csv", b"a,b", "text/csv"))
    assert fake_api.calls_to("sendDocument")[0]["params"]["_files"] == {"document": "r.csv"}


async def test_oversized_caption_and_photo_are_rejected(telegram: TelegramChannel) -> None:
    with pytest.raises(InvalidInputError, match="Caption"):
        await telegram.send_image(Attachment("p.png", b"x"), "c" * (CAPTION_LIMIT + 1))
    with pytest.raises(InvalidInputError, match="MB"):
        await telegram.send_image(Attachment("p.png", b"x" * (PHOTO_MAX_BYTES + 1)))


# ******************************************************************************
# * ERROR MAPPING
# ******************************************************************************
@pytest.mark.parametrize(
    ("response", "code"),
    [
        (api_error(401, "Unauthorized"), ErrorCode.AUTH_FAILED),
        (api_error(400, "Bad Request: chat not found"), ErrorCode.CHAT_NOT_FOUND),
        (api_error(403, "Forbidden: bot was blocked by the user"), ErrorCode.FORBIDDEN),
        (api_error(400, "Bad Request: message is too long"), ErrorCode.BACKEND_REJECTED),
    ],
)
async def test_api_errors_are_mapped(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI, response: httpx2.Response, code: ErrorCode
) -> None:
    fake_api.fail_next("sendMessage", response)
    with pytest.raises(MessageDeliveryError) as excinfo:
        await telegram.send_text("x")
    assert excinfo.value.code is code
    assert len(fake_api.calls_to("sendMessage")) == 1  # never retried


async def test_hints_are_attached(telegram: TelegramChannel, fake_api: FakeTelegramAPI) -> None:
    fake_api.fail_next("sendMessage", api_error(401, "Unauthorized"))
    with pytest.raises(MessageDeliveryError) as excinfo:
        await telegram.send_text("x")
    assert "BotFather" in excinfo.value.details["hint"]


async def test_migrated_group_reports_new_chat_id(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next(
        "sendMessage", api_error(400, "Bad Request: group upgraded", migrate_to_chat_id=-100123)
    )
    with pytest.raises(MessageDeliveryError) as excinfo:
        await telegram.send_text("x")
    assert excinfo.value.details["migrate_to_chat_id"] == -100123


@pytest.mark.parametrize(
    "response",
    [httpx2.Response(200, text="<html>"), httpx2.Response(200, json=["list"])],
)
async def test_malformed_bodies_raise_protocol_error(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI, response: httpx2.Response
) -> None:
    fake_api.fail_next("sendMessage", response)
    with pytest.raises(ChannelError) as excinfo:
        await telegram.send_text("x")
    assert excinfo.value.code is ErrorCode.BACKEND_PROTOCOL


async def test_missing_message_id_is_a_protocol_error(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("sendMessage", httpx2.Response(200, json={"ok": True, "result": {}}))
    with pytest.raises(ChannelError) as excinfo:
        await telegram.send_text("x")
    assert excinfo.value.code is ErrorCode.BACKEND_PROTOCOL


# ******************************************************************************
# * RETRY POLICY
# ******************************************************************************
async def test_connect_errors_are_retried_for_sends(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("sendMessage", httpx2.ConnectError("refused"), times=2)
    await telegram.send_text("x")
    assert len(fake_api.calls_to("sendMessage")) == 3
    assert len(fake_api.sent) == 1


async def test_read_timeout_is_not_retried_for_sends(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("sendMessage", httpx2.ReadTimeout("slow"))
    with pytest.raises(ChannelError) as excinfo:
        await telegram.send_text("x")
    assert len(fake_api.calls_to("sendMessage")) == 1  # no duplicate delivery
    assert "may or may not have been delivered" in excinfo.value.message
    assert excinfo.value.retryable is False


async def test_read_timeout_is_retried_for_idempotent_calls(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("getUpdates", httpx2.ReadTimeout("slow"))
    assert await telegram.poll_updates(0) == []
    assert len(fake_api.calls_to("getUpdates")) == 2


async def test_rate_limit_waits_and_retries(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("sendMessage", api_error(429, "Too Many Requests", retry_after=0))
    await telegram.send_text("x")
    assert len(fake_api.calls_to("sendMessage")) == 2


async def test_rate_limit_beyond_cap_is_raised(fake_api: FakeTelegramAPI) -> None:
    channel = TelegramChannel(make_settings(max_retry_after=1), client=fake_api.client())
    fake_api.fail_next("sendMessage", api_error(429, "Too Many Requests", retry_after=60))
    with pytest.raises(MessageDeliveryError) as excinfo:
        await channel.send_text("x")
    assert excinfo.value.code is ErrorCode.RATE_LIMITED and excinfo.value.retryable
    await channel.aclose()


async def test_server_errors_retried_only_when_idempotent(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("getMe", api_error(502, "Bad Gateway"))
    assert (await telegram.describe())["bot_username"] == "test_bot"
    fake_api.fail_next("sendMessage", httpx2.Response(502, text="<html>bad gateway</html>"))
    with pytest.raises(ChannelError) as excinfo:
        await telegram.send_text("x")
    assert excinfo.value.code is ErrorCode.BACKEND_UNAVAILABLE
    assert len(fake_api.calls_to("sendMessage")) == 1


async def test_retries_are_bounded(telegram: TelegramChannel, fake_api: FakeTelegramAPI) -> None:
    fake_api.fail_next("sendMessage", httpx2.ConnectError("down"), times=10)
    with pytest.raises(ChannelError):
        await telegram.send_text("x")
    assert len(fake_api.calls_to("sendMessage")) == 3  # 1 + max_retries(2)


async def test_network_errors_never_leak_the_token(fake_api: FakeTelegramAPI) -> None:
    channel = TelegramChannel(make_settings(max_retries=0), client=fake_api.client())
    fake_api.fail_next("sendMessage", httpx2.ConnectError(f"cannot reach /bot{TOKEN}/sendMessage"))
    with pytest.raises(ChannelError) as excinfo:
        await channel.send_text("x")
    rendered = "".join(traceback.format_exception(excinfo.value))
    assert TOKEN not in rendered
    assert excinfo.value.__cause__ is None and excinfo.value.__suppress_context__
    await channel.aclose()


# ******************************************************************************
# * INBOUND CURSOR
# ******************************************************************************
async def test_poll_returns_new_messages_once(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.human_says("yes")
    fake_api.human_says("spam", chat_id=999)  # foreign chat: acknowledged, not returned
    last_update_id = fake_api.queue[-1]["update_id"]
    assert [m.text for m in await telegram.poll_updates(0)] == ["yes"]
    assert await telegram.poll_updates(0) == []
    assert fake_api.calls_to("getUpdates")[1]["params"]["offset"] == last_update_id + 1


async def test_flush_skips_entire_backlog(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    for i in range(150):  # more than one getUpdates page
        fake_api.human_says(f"old {i}")
    await telegram.flush_pending()
    assert fake_api.calls_to("getUpdates")[0]["params"]["offset"] == -1
    fake_api.human_says("new")
    assert [m.text for m in await telegram.poll_updates(0)] == ["new"]


async def test_long_poll_timeout_is_forwarded(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    await telegram.poll_updates(25.7)
    assert fake_api.calls_to("getUpdates")[0]["params"]["timeout"] == 25
    assert fake_api.calls_to("getUpdates")[0]["params"]["allowed_updates"] == [
        "message",
        "channel_post",
    ]


async def test_non_list_updates_are_a_protocol_error(
    telegram: TelegramChannel, fake_api: FakeTelegramAPI
) -> None:
    fake_api.fail_next("getUpdates", httpx2.Response(200, json={"ok": True, "result": {}}))
    with pytest.raises(ChannelError) as excinfo:
        await telegram.poll_updates(0)
    assert excinfo.value.code is ErrorCode.BACKEND_PROTOCOL


async def test_describe_reports_bot_identity(telegram: TelegramChannel) -> None:
    info = await telegram.describe()
    assert info == {
        "backend": "telegram",
        "bot_id": 1,
        "bot_username": "test_bot",
        "bot_name": "Test Bot",
        "chat_id": "42",
    }


async def test_injected_client_is_not_closed_by_channel(fake_api: FakeTelegramAPI) -> None:
    client = fake_api.client()
    channel = TelegramChannel(make_settings(), client=client)
    await channel.aclose()
    assert not client.is_closed
    await client.aclose()
