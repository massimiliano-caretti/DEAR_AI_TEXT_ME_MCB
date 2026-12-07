# ==============================================================================
# || NAME     : tests/fakes/telegram_api.py
# || FUNCTION : Stateful, offline imitation of the Telegram Bot API served
# ||            through httpx2.MockTransport (no network is ever touched).
# ==============================================================================
"""Fake Telegram Bot API.

Implements the subset used by the library with the real semantics that
matter: per-chat increasing message ids, ``getUpdates`` offsets (including
``offset=-1``), token checking, and injectable failures per method.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import defaultdict
from typing import Any

import httpx2

TOKEN = "123456:TEST-SECRET-TOKEN-abcdef"
CHAT_ID = 42


class FakeTelegramAPI:
    """In-memory Bot API with failure injection."""

    def __init__(self, token: str = TOKEN, chat_id: int = CHAT_ID) -> None:
        self.token = token
        self.chat_id = chat_id
        self.calls: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self.queue: list[dict[str, Any]] = []
        self.failures: dict[str, list[Any]] = defaultdict(list)
        self.delivered = asyncio.Event()
        self._next_update_id = 1000
        self._next_message_id = 1

    # --- Test helpers --------------------------------------------------------
    def human_says(
        self,
        text: str,
        *,
        chat_id: int | None = None,
        username: str | None = None,
        kind: str = "message",
    ) -> int:
        """Queue a message written by the human; return its message_id."""
        message_id = self._take_message_id()
        chat: dict[str, Any] = {"id": chat_id if chat_id is not None else self.chat_id}
        if username:
            chat["username"] = username
        self.queue.append(
            {
                "update_id": self._take_update_id(),
                kind: {
                    "message_id": message_id,
                    "text": text,
                    "chat": chat,
                    "from": {"username": "alice"},
                    "date": 1_700_000_000,
                },
            }
        )
        return message_id

    def fail_next(self, method: str, outcome: Any, times: int = 1) -> None:
        """Make the next ``times`` calls to ``method`` return/raise ``outcome``."""
        self.failures[method].extend([outcome] * times)

    def calls_to(self, method: str) -> list[dict[str, Any]]:
        """Return the recorded calls to ``method``."""
        return [call for call in self.calls if call["method"] == method]

    def client(self) -> httpx2.AsyncClient:
        """Return an AsyncClient wired to this fake."""
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle))

    # --- Request handling ----------------------------------------------------
    def handle(self, request: httpx2.Request) -> httpx2.Response:
        match = re.search(r"/bot(?P<token>[^/]+)/(?P<method>\w+)$", request.url.path)
        assert match, request.url
        method = match["method"]
        params = self._params(request)
        self.calls.append({"method": method, "params": params, "url": str(request.url)})

        if self.failures[method]:
            outcome = self.failures[method].pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        if match["token"] != self.token:
            return _error(401, "Unauthorized")
        handler = getattr(self, f"_{method}", None)
        if handler is None:
            return _error(404, "Not Found")
        return handler(params)

    def _sendMessage(self, params: dict[str, Any]) -> httpx2.Response:
        return self._deliver("text", params)

    def _sendPhoto(self, params: dict[str, Any]) -> httpx2.Response:
        return self._deliver("photo", params)

    def _sendDocument(self, params: dict[str, Any]) -> httpx2.Response:
        return self._deliver("document", params)

    def _getMe(self, params: dict[str, Any]) -> httpx2.Response:
        return _ok({"id": 1, "is_bot": True, "first_name": "Test Bot", "username": "test_bot"})

    def _getUpdates(self, params: dict[str, Any]) -> httpx2.Response:
        offset = params.get("offset")
        if offset is not None:
            offset = int(offset)
            if offset < 0:
                self.queue = self.queue[offset:]
            else:
                self.queue = [u for u in self.queue if u["update_id"] >= offset]
        return _ok(list(self.queue))

    def _deliver(self, kind: str, params: dict[str, Any]) -> httpx2.Response:
        if str(params.get("chat_id")).lower() not in {str(self.chat_id), "@mychannel"}:
            return _error(400, "Bad Request: chat not found")
        message_id = self._take_message_id()
        self.sent.append({"kind": kind, "message_id": message_id, **params})
        self.delivered.set()
        return _ok({"message_id": message_id, "chat": {"id": self.chat_id}})

    # --- Internals -----------------------------------------------------------
    @staticmethod
    def _params(request: httpx2.Request) -> dict[str, Any]:
        body = request.read()
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type:
            return json.loads(body or b"{}")
        if "multipart/form-data" in content_type:
            text = body.decode("latin-1")
            fields = dict(re.findall(r'name="([^"]+)"\r\n\r\n(.*?)\r\n--', text, re.S))
            files = re.findall(r'name="([^"]+)"; filename="([^"]*)"', text)
            fields["_files"] = dict(files)
            fields["_body"] = body
            return fields
        return {}

    def _take_message_id(self) -> int:
        self._next_message_id += 1
        return self._next_message_id - 1

    def _take_update_id(self) -> int:
        self._next_update_id += 1
        return self._next_update_id - 1


def _ok(result: Any) -> httpx2.Response:
    return httpx2.Response(200, json={"ok": True, "result": result})


def _error(code: int, description: str, **parameters: Any) -> httpx2.Response:
    body: dict[str, Any] = {"ok": False, "error_code": code, "description": description}
    if parameters:
        body["parameters"] = parameters
    return httpx2.Response(code, json=body)


def api_error(code: int, description: str, **parameters: Any) -> httpx2.Response:
    """Public helper for tests that inject Bot API errors."""
    return _error(code, description, **parameters)
