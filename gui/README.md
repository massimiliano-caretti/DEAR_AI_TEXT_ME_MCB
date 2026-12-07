# Optional web GUI

A local, single-page console for `dear_ai_text_me`. Use it to send messages,
questions, images and files to the configured chat and to watch replies arrive
live. **It is optional**: the library and the MCP server never import this
folder, and deleting `gui/` changes nothing else.

![GUI, dark theme](../docs/img/gui-dark.png)

## Run

```bash
pip install -e ".[gui]"          # starlette, uvicorn, python-multipart
python -m gui                    # http://127.0.0.1:8780
```

Offline, with an echo bot standing in for the human:

```bash
DEAR_AI_CHANNEL=memory DEAR_AI_MEMORY_ECHO=true python -m gui
```

The GUI reads the same `.env` as the library: `DEAR_AI_*` for the backend and
`DEAR_AI_GUI_*` for itself (host, port, upload limit... see `../.env.example`).
If the backend is not configured, the GUI still starts and shows what is missing.

## What it shows

| Panel | Content |
|---|---|
| Conversation | Sent items and incoming replies in message-id order, updated live over server-sent events. An **answer** to an *Ask* is highlighted. |
| Composer | Four operations: **Message**, **Ask** (with a wait countdown), **Image** and **File** (drag and drop). |
| Status | Backend, bot, chat, inbound poller state, delivered/unread counters. |
| Activity | Latency of every operation as measured in the browser, in ms. Failed calls are shown in red. |
| Configuration | Active library settings, with the token redacted. |

Keyboard: <kbd>Ctrl</kbd>+<kbd>Enter</kbd> sends, <kbd>1</kbd>–<kbd>4</kbd>
switch operation, <kbd>/</kbd> focuses the composer. Dark and light themes
follow the system setting and can be toggled.

## HTTP API

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/api/status` | — | `{version, ok, channel, inbound, config}` or `{ok: false, error}` |
| POST | `/api/send/text` | `{"text": "..."}` | `{sent, message_id}` |
| POST | `/api/send/image` | multipart `file`, `caption` | `{sent, message_id}` |
| POST | `/api/send/file` | multipart `file`, `caption` | `{sent, message_id}` |
| POST | `/api/ask` | `{"question": "...", "timeout": 300}` | `{answered, reply}` |
| GET | `/api/events` | — | SSE: `ready`, `message`, `failure` |

Errors use the library's envelope `{"error": {code, message, retryable, details}}`
with a matching HTTP status (400, 403, 404, 408, 429, 500, 502, 503).

## Security

The GUI has **no authentication**. It binds to `127.0.0.1` and rejects requests
whose `Host` header is not allowed (DNS-rebinding protection). Every POST must
carry the header `x-dear-ai-gui` (CSRF protection), and replies are inserted as
text, never parsed as HTML. Do not expose it on a network.

## Structure

```
gui/
├── __main__.py    python -m gui (uvicorn)
├── app.py         application factory, Host and CSRF middleware
├── api.py         JSON and SSE endpoints (delegate to AsyncMessenger)
├── settings.py    DEAR_AI_GUI_* settings
├── static/        index.html, css/styles.css, js/app.js, img/mark.svg (no CDN, no build step)
└── tests/         22 tests (Starlette TestClient + in-memory backend)
```
