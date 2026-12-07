<p align="center">
  <img src="docs/img/mark.svg" width="96" alt="Two speech bubbles linked by a two-way arrow">
</p>

<h1 align="center">Dear AI, Text Me</h1>

<p align="center">
  A two-way messaging bridge between a running program (or an AI agent) and a human's phone.<br>
  Python library · MCP server · optional web GUI
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-informational"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-informational">
  <img alt="MCP 2.x" src="https://img.shields.io/badge/MCP-2.x-informational">
  <img alt="Tests: 181 offline" src="https://img.shields.io/badge/tests-181%20offline-success">
  <img alt="mypy strict" src="https://img.shields.io/badge/mypy-strict-success">
  <img alt="Status: alpha" src="https://img.shields.io/badge/status-alpha%200.2.0-orange">
</p>

---

## What it does

A long-running job (a training run, a simulation, an AI coding agent) can tell
you what is happening and ask you what to do, on your phone, through Telegram:

| Capability | Python (`Messenger`) | MCP tool (for AI agents) | Web GUI |
|---|---|---|---|
| Send a text (long text is split automatically) | `send_text(text)` | `send_text` | Message |
| Send an image shown inline | `send_image(png_or_path, caption)` | `send_image` | Image |
| Send any file as a download | `send_file(path_or_bytes, caption)` | `send_file` | File |
| Ask a question and **wait for the reply** | `ask(question, timeout=...)` | `ask_human` | Ask |
| Read what the human wrote on their own | `listen()`, `receive()` | `read_inbox` | live timeline |
| Check credentials and connectivity | `status()` | `check_connection` | Status panel |

```python
from dear_ai_text_me import Messenger

with Messenger.from_env() as bot:                    # credentials come from .env
    bot.send_text("Epoch 50/50 done. val_loss = 0.27")
    bot.send_image("loss.png", caption="Loss curve")
    if bot.ask("Deploy the model? (yes/no)", timeout=600) == "yes":
        deploy()
```

**Three independent ways to use it.** Each layer depends only on the one below it.

| Layer | You need it if... | Install | Required? |
|---|---|---|---|
| **Library** `dear_ai_text_me` | you write Python | `pip install .` | yes (the core) |
| **MCP server** `dear-ai-mcp` | an AI agent (Claude Code, Claude Desktop, any MCP client) should text you | `pip install ".[mcp]"` | no |
| **Web GUI** `gui/` | you want a local console in the browser | `pip install ".[gui]"` | no: delete `gui/` and nothing else changes |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/gui-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/img/gui-light.png">
  <img alt="The optional web GUI: a conversation with a sent message, its echo reply, a loss-curve image, a question and its highlighted answer; side panels show status, measured latency and configuration." src="docs/img/gui-light.png">
</picture>
<p align="center"><sub>The optional GUI, running offline on the in-memory backend with an echo bot (<code>DEAR_AI_CHANNEL=memory DEAR_AI_MEMORY_ECHO=true python -m gui</code>). The plot is synthetic.</sub></p>

<details>
<summary><b>Contents</b></summary>

1. [Quick start (offline, 60 seconds)](#1-quick-start-offline-60-seconds)
2. [Connect Telegram](#2-connect-telegram)
3. [Anatomy: how the framework is built](#3-anatomy-how-the-framework-is-built)
4. [Physiology: what happens at run time](#4-physiology-what-happens-at-run-time)
5. [Who uses it: humans and AI agents](#5-who-uses-it-humans-and-ai-agents)
6. [Manual](#6-manual)
7. [Modularity and scalability](#7-modularity-and-scalability)
8. [Quality and verification](#8-quality-and-verification)
9. [Security](#9-security)
10. [Disclaimer](#10-disclaimer)
11. [Licenses, dependencies and trademarks](#11-licenses-dependencies-and-trademarks)
12. [Not yet implemented](#12-not-yet-implemented)

</details>

---

## 1. Quick start (offline, 60 seconds)

The `memory` backend simulates the chat inside the process, so you can try
everything before creating a bot. Requires **Python ≥ 3.11**.

```console
$ git clone https://github.com/massimiliano-caretti/DEAR_AI_TEXT_ME_MCB.git
$ cd DEAR_AI_TEXT_ME_MCB
$ pip install ".[mcp,gui]"
$ export DEAR_AI_CHANNEL=memory DEAR_AI_MEMORY_ECHO=true
$ python examples/01_quickstart.py
Sent message #1. Check the chat.
$ python examples/05_async_pipeline.py
Reply: echo: Publish these results?
Status: {'channel': {'backend': 'memory', 'chat_id': 'memory', 'echo': True, 'sent': 5}, 'inbound': {...}}
$ python -m gui        # optional console on http://127.0.0.1:8780
```

| Example | Shows |
|---|---|
| [`01_quickstart.py`](examples/01_quickstart.py) | one notification; handling a structured error |
| [`02_send_plot_and_file.py`](examples/02_send_plot_and_file.py) | a Matplotlib figure as an inline image and a CSV file, both from memory (no file on disk) |
| [`03_ask_human.py`](examples/03_ask_human.py) | human-in-the-loop: ask, branch on the answer, then accept commands |
| [`04_live_chat.py`](examples/04_live_chat.py) | a continuous chat; `--claude` makes Claude answer (needs `pip install anthropic`) |
| [`05_async_pipeline.py`](examples/05_async_pipeline.py) | native asyncio: concurrent sends, a non-blocking question, the unread inbox |

## 2. Connect Telegram

You need a **bot token** and a **chat id**. This takes about 3 minutes and is done once.

<details>
<summary><b>Step-by-step guide</b> (BotFather, chat id, <code>.env</code>, common errors)</summary>

> A bot answers only while *your program* is running. A silent bot before that is normal.

**A. Create the bot and get the token**

1. In Telegram, search **BotFather** (the verified account with a blue check mark) and press **Start**.
2. Send `/newbot`. Choose a display name, then a unique username that ends in `bot` (for example `my_lab_notifier_bot`).
3. BotFather replies with a token such as `123456789:AAE...`. This is your **token**. Anyone who has it controls the bot.

**B. Get your chat id**

4. Open a chat with your new bot and press **Start** (or send any message). **This step is mandatory:** a bot cannot write to someone who has never written to it.
5. Search **userinfobot**, press **Start**: it replies with your numeric **Id**, for example `200000000`.
   For a group, add the bot to the group; group ids are negative. For a channel, make the bot an admin and use `@channelname`.

**C. Save the credentials in a git-ignored `.env`**

```bash
cp .env.example .env
# edit .env:
DEAR_AI_TELEGRAM_TOKEN=123456789:AAE...
DEAR_AI_TELEGRAM_CHAT_ID=200000000
```

Then verify the connection without sending anything:

```console
$ python -c "from dear_ai_text_me import Messenger
with Messenger.from_env() as bot: print(bot.status())"
{'channel': {'backend': 'telegram', 'bot_username': 'my_lab_notifier_bot', ...}, 'inbound': {...}}
```

| Symptom | Error code | Fix |
|---|---|---|
| Bot silent when you write to it | none | normal: no program is running |
| `401 Unauthorized` | `AUTH_FAILED` | wrong or revoked token: copy it again from BotFather (`/mybots` → API Token) |
| `400 chat not found` | `CHAT_NOT_FOUND` | wrong id, or step 4 skipped |
| `403 bot was blocked by the user` | `FORBIDDEN` | unblock the bot / press Start again |
| `409 Conflict` | `POLLING_CONFLICT` | another program (or a webhook) is reading the same bot: stop it, or use one bot per program |
| group "upgraded to a supergroup" | `BACKEND_REJECTED` | use the new id given in `details.migrate_to_chat_id` |

</details>

---

## 3. Anatomy: how the framework is built

The package is split into layers. Arrows point from a module to the modules it
uses, and no lower layer imports a higher one.

```mermaid
flowchart TB
  subgraph Interfaces["Interfaces (choose any)"]
    direction LR
    PY["Python API<br/><code>Messenger</code> · <code>AsyncMessenger</code>"]
    MCP["MCP server<br/><code>mcp_server/</code> + <code>features/</code>"]
    GUI["Web GUI<br/><code>gui/</code> (outside the package)"]
  end
  subgraph Engine["Engine"]
    HUB["Inbound hub<br/><code>inbound/</code><br/>one poller, broadcast, unread inbox"]
    ATT["Attachments<br/><code>attachments/</code>"]
    TXT["Text<br/><code>text/</code> UTF-16 splitting"]
  end
  subgraph Backends["Backends (pluggable)"]
    direction LR
    TG["Telegram<br/><code>channels/telegram/</code>"]
    MEM["Memory<br/><code>channels/memory.py</code>"]
    MORE["your backend<br/><code>register_channel()</code>"]
  end
  CORE["Core: <code>core/</code> settings · errors · models  |  Observability: <code>observability/</code> JSON logs · latency"]

  MCP --> PY
  GUI --> PY
  PY --> HUB & ATT
  HUB --> TG & MEM & MORE
  TG --> TXT
  Engine -.-> CORE
  Backends -.-> CORE
  Interfaces -.-> CORE
```

| Module | Responsibility | Key names |
|---|---|---|
| `core/` | configuration, the error model and data models, shared by everything | `Settings`, `DearAIError`, `ErrorCode`, `IncomingMessage`, `Attachment` |
| `observability/` | structured JSON logging (non-blocking queue), latency tracing, secret redaction | `configure_logging`, `get_logger`, `traced` |
| `text/` | input validation and splitting by Telegram's UTF-16 limits | `split_text`, `utf16_len` |
| `attachments/` | load a path / bytes / stream / base64 into memory once, with optional folder allow-list | `load_attachment` |
| `channels/` | the async `Channel` contract, its registry and two backends | `Channel`, `TelegramChannel`, `MemoryChannel`, `register_channel` |
| `inbound/` | one shared poller; broadcasts to subscribers; bounded unread inbox | `InboundHub`, `Subscription` |
| `messenger/` | the public API: async core and blocking wrapper | `AsyncMessenger`, `Messenger` |
| `features/` | one module per MCP capability (tools, resources, prompts), each switchable | `ALL_FEATURES`, `tool_guard` |
| `mcp_server/` | builds the MCP server from the enabled features; CLI `dear-ai-mcp` | `build_server`, `main` |
| `gui/` *(repo root)* | optional Starlette app + static front-end; imports only the public API | `create_app` |

<details>
<summary><b>File tree</b></summary>

```
src/dear_ai_text_me/
├── core/            settings.py · errors.py · models.py
├── observability/   logging.py · tracing.py
├── text/            splitting.py
├── attachments/     loader.py
├── channels/        base.py · registry.py · memory.py · telegram/{transport,parsing,channel}.py
├── inbound/         hub.py
├── messenger/       async_messenger.py · sync_messenger.py
├── features/        send_text · send_image · send_file · ask · inbox · status · registry · runtime · common
└── mcp_server/      server.py · __main__.py
gui/                 app.py · api.py · settings.py · static/ · tests/      (optional, deletable)
tests/               unit/ · integration/ · fakes/ (fake Telegram API)
examples/            01 … 05
```

</details>

## 4. Physiology: what happens at run time

### 4.1 Sending: retries without duplicates

```mermaid
sequenceDiagram
  autonumber
  participant P as Your code / agent
  participant M as AsyncMessenger
  participant T as Telegram transport
  participant API as Telegram Bot API
  P->>M: send_text("…5000 characters…")
  M->>M: validate, split into ≤ 4096 UTF-16 units
  loop each chunk
    M->>T: sendMessage
    T->>API: HTTPS POST
    alt connection failed (request never sent)
      T->>API: retry with exponential back-off
    else 429 Too Many Requests
      T->>API: wait retry_after s (if ≤ max_retry_after), retry
    else timeout after sending
      T-->>M: error NETWORK (no retry: the message may have arrived)
    end
    API-->>T: {"ok": true, "result": {"message_id": 42}}
  end
  M-->>P: 42 (id of the last chunk)
```

| Failure | Retried? | Reason |
|---|---|---|
| connection error (DNS, refused, TLS) | always | the request never reached Telegram |
| read timeout, 5xx | only for read-only calls (`getUpdates`, `getMe`) | the message may already be delivered: retrying could duplicate it |
| 429 with `retry_after ≤ DEAR_AI_MAX_RETRY_AFTER` | yes, after the requested wait | Telegram asked for it |
| 400 / 401 / 403 / 409 | never | permanent: raised as a structured error with a hint |

### 4.2 Asking: no reply is lost or answered twice

```mermaid
sequenceDiagram
  autonumber
  participant A as Agent (ask_human)
  participant H as Inbound hub
  participant C as Channel
  participant U as Human
  A->>H: subscribe (starts the poller if idle)
  A->>C: send "Deploy? (yes/no)"  → id 41
  U-->>C: "yes" (id 42)
  C-->>H: getUpdates (long poll)
  H-->>A: broadcast to all subscribers + unread inbox
  A->>A: accept first non-empty message with id > 41
  A->>H: claim(42): removed from the unread inbox
  A->>H: unsubscribe (poller stops when nobody listens)
  A-->>A: "yes"   (None after the timeout; not an error)
```

Subscribing *before* sending closes the race in which a fast reply arrives
before the program starts listening. Messages that no `ask` or `listen` claims
stay in the **unread inbox** (bounded, oldest dropped), where `receive()` and
the MCP tool `read_inbox` find them later.

### 4.3 One poller, many consumers

```mermaid
flowchart LR
  TG[(Telegram<br/>getUpdates)] -->|1 long-poll loop| HUB{{Inbound hub}}
  HUB --> S1[ask_human]
  HUB --> S2[listen]
  HUB --> S3[GUI live stream]
  HUB --> IN[(unread inbox<br/>≤ 1000)]
  IN --> R[receive · read_inbox]
```

Telegram allows **one** `getUpdates` reader per bot. The hub therefore runs a
single loop no matter how many consumers exist: it starts with the first
subscriber and stops with the last one. On the first start it skips the
backlog (`DEAR_AI_SKIP_BACKLOG`), so old messages are not taken as answers.
Transient errors are retried with back-off. A permanent error (wrong token,
409 conflict), or `DEAR_AI_MAX_CONSECUTIVE_POLL_FAILURES` failures in a row, is
delivered to every waiting consumer as a structured error, so no consumer hangs.

### 4.4 Errors: one envelope everywhere

Every failure is a `DearAIError` with a stable code. Python raises it. MCP tools
and the GUI return it as JSON, so the agent can decide whether to retry:

```json
{"error": {"code": "RATE_LIMITED",
           "message": "Telegram 'sendMessage' was rejected (429): Too Many Requests: retry after 12",
           "retryable": true,
           "details": {"method": "sendMessage", "telegram_error_code": 429, "retry_after": 12}}}
```

### 4.5 Observability: every operation is timed

Each public operation and each MCP tool writes one JSON line to **stderr**
(stdout is reserved for the MCP stdio protocol). Logging goes through a queue,
so I/O never blocks the event loop, and the token is redacted in messages and
tracebacks. Real output:

```json
{"ts": "2026-12-07T20:39:20.300426+00:00", "level": "INFO", "logger": "dear_ai_text_me.trace", "message": "messenger.send_text ok in 0.0 ms", "event": "messenger.send_text", "outcome": "ok", "duration_ms": 0.013}
{"ts": "2026-12-07T20:39:20.300534+00:00", "level": "WARNING", "logger": "dear_ai_text_me.trace", "message": "messenger.send_text error in 0.0 ms", "event": "messenger.send_text", "outcome": "error", "duration_ms": 0.031, "error_code": "INVALID_INPUT"}
```

## 5. Who uses it: humans and AI agents

| Actor | Interface | Typical use |
|---|---|---|
| Human on a phone | the Telegram chat | read progress, look at plots, answer questions, send commands (`status`, `stop`) |
| Developer | Python API | add `send_text` / `ask` to a script, notebook or service |
| AI agent with MCP (Claude Code, Claude Desktop, other MCP clients) | MCP tools | report progress, request approval before a risky step, check for new instructions |
| AI agent without MCP | Python API, called in code the agent writes | same as above, from generated scripts |
| Human at the desk | web GUI | test the setup, talk to the chat, inspect latency and configuration |

The MCP server ships **prompts** that encode good practice for agents:
`progress_update` (short factual updates), `request_approval` (ask before
irreversible actions, act only on an explicit yes) and `check_for_instructions`.

---

## 6. Manual

### 6.1 Installation

| Command | Adds |
|---|---|
| `pip install .` | the library: `httpx2`, `pydantic`, `pydantic-settings`, `anyio` |
| `pip install ".[mcp]"` | the MCP server (`mcp` ≥ 2.3) and the `dear-ai-mcp` command |
| `pip install ".[gui]"` | the web GUI (`starlette`, `uvicorn`, `python-multipart`) |
| `pip install ".[examples]"` | `matplotlib` for example 02 |
| `pip install -e ".[dev]"` | everything plus `pytest`, `ruff`, `mypy` |

The package is not yet on PyPI. From GitHub:
`pip install "dear-ai-text-me[mcp] @ git+https://github.com/massimiliano-caretti/DEAR_AI_TEXT_ME_MCB.git"`.

### 6.2 Python API

<details open>
<summary><b>Synchronous: <code>Messenger</code></b> (scripts, notebooks)</summary>

```python
from dear_ai_text_me import Messenger, DearAIError, ErrorCode

# Construction
bot = Messenger.from_env()                         # DEAR_AI_* variables / .env
bot = Messenger.from_env(prefix="LAB_")            # LAB_TELEGRAM_TOKEN, ...
bot = Messenger.from_telegram("123:ABC", 200000000, ask_timeout=60)
bot = Messenger.from_settings(channel="memory", memory_echo=True)

# Sending: each call returns the Telegram message id
bot.send_text("Run 42 finished")                   # alias: bot.notify(...)
bot.send_image("plots/loss.png", caption="Loss")   # path
bot.send_image(png_bytes, filename="loss.png")     # bytes / bytearray / memoryview
bot.send_file(open("report.pdf", "rb"))            # binary stream
bot.send_file(csv_bytes, "Raw data", filename="data.csv")

# Asking
answer = bot.ask("Continue? (yes/no)", timeout=300)          # str, or None on timeout
reply = bot.ask_message("Which seed?")                       # IncomingMessage | None
bot.ask("Approve?", timeout=60, raise_on_timeout=True)       # raises ReplyTimeoutError

# Reading
for msg in bot.listen(timeout=120):                # stops after 120 s of silence
    print(msg.sender, msg.text, msg.message_id)
unread = bot.receive(timeout=5, max_messages=100)  # messages nobody consumed yet

# Housekeeping
bot.status()          # {'channel': {...bot identity...}, 'inbound': {'running', 'subscribers', 'delivered', 'unread'}}
bot.flush_pending()   # discard everything sent to the bot so far
bot.close()           # or use `with Messenger.from_env() as bot:`

# Errors
try:
    bot.send_text("")
except DearAIError as e:
    assert e.code is ErrorCode.INVALID_INPUT and e.retryable is False
    print(e.to_dict())
```

</details>

<details>
<summary><b>Asynchronous: <code>AsyncMessenger</code></b> (asyncio applications, agents, web servers)</summary>

```python
import asyncio
from dear_ai_text_me import AsyncMessenger

async def main() -> None:
    async with AsyncMessenger.from_settings() as bot:
        await asyncio.gather(bot.send_text("a"), bot.send_text("b"))
        pending = asyncio.create_task(bot.ask_message("Proceed?", timeout=600))
        ...                                        # keep working meanwhile
        reply = await pending
        async for msg in bot.listen(timeout=30):   # claims what it yields
            ...
        async with bot.subscribe() as sub:         # raw stream, claims nothing
            msg = await sub.get(timeout=10)        # None on timeout

asyncio.run(main())
```

The methods are the same as in `Messenger`, as coroutines. `Messenger` runs
`AsyncMessenger` on a private event-loop thread, so it also works where a loop
is already running (Jupyter).

</details>

<details>
<summary><b>Custom backend</b></summary>

```python
from dear_ai_text_me import Attachment, IncomingMessage, Settings
from dear_ai_text_me.channels import Channel, register_channel

class SlackChannel(Channel):
    name = "slack"
    async def send_text(self, text: str) -> int: ...
    async def send_image(self, attachment: Attachment, caption: str | None = None) -> int: ...
    async def send_document(self, attachment: Attachment, caption: str | None = None) -> int: ...
    async def poll_updates(self, timeout: float) -> list[IncomingMessage]: ...
    async def flush_pending(self) -> None: ...
    async def describe(self) -> dict: ...

register_channel("slack", lambda settings: SlackChannel())
# DEAR_AI_CHANNEL=slack now selects it for the library, the MCP server and the GUI.
```

</details>

### 6.3 MCP server

```console
$ dear-ai-mcp                                     # stdio (default)
$ DEAR_AI_MCP_TRANSPORT=streamable-http dear-ai-mcp   # http://127.0.0.1:8765
```

<details open>
<summary><b>Register it in a client</b></summary>

Claude Code:

```bash
claude mcp add dear-ai-text-me \
  -e DEAR_AI_TELEGRAM_TOKEN=123456789:AAE... -e DEAR_AI_TELEGRAM_CHAT_ID=200000000 \
  -- dear-ai-mcp
```

Claude Desktop and other clients that use a JSON configuration:

```json
{
  "mcpServers": {
    "dear-ai-text-me": {
      "command": "dear-ai-mcp",
      "env": {
        "DEAR_AI_TELEGRAM_TOKEN": "123456789:AAE...",
        "DEAR_AI_TELEGRAM_CHAT_ID": "200000000",
        "DEAR_AI_ALLOWED_ATTACHMENT_DIRS": "/home/me/projects"
      }
    }
  }
}
```

If `dear-ai-mcp` is not on the client's `PATH`, use the absolute path of the
executable, or `"command": "python", "args": ["-m", "dear_ai_text_me.mcp_server"]`.

</details>

**Tools**

| Tool | Arguments | Result | Annotations |
|---|---|---|---|
| `send_text` | `text` | `{sent, message_id}` | open-world |
| `send_image` | `path` **or** `base64_data`, `caption?`, `filename?` | `{sent, message_id}` | open-world |
| `send_file` | `path` **or** `base64_data`, `caption?`, `filename?` | `{sent, message_id}` | open-world |
| `ask_human` | `question`, `timeout_seconds?` | `{answered, answer, sender, sent_at, waited_seconds}` | open-world |
| `read_inbox` | `wait_seconds` = 5 (≤ 300), `max_messages` = 20 (≤ 100) | `{count, messages[]}` | open-world |
| `check_connection` | — | `{channel, inbound}` | read-only, idempotent |

**Resources:** `dear-ai://status` (connectivity; errors are reported inline) ·
`dear-ai://config` (settings, token redacted) · `dear-ai://features` (enabled features).

**Prompts:** `progress_update(task, status, details?)` ·
`request_approval(action, consequences?)` · `check_for_instructions()`.

A real exchange, captured from the test client:

```text
call  ask_human {"question": "Deploy?", "timeout_seconds": 3}
→     {"answered": true, "answer": "echo: Deploy?", "sender": "echo", "sent_at": "2026-12-07T20:39:12+00:00", "waited_seconds": 0.001}
call  send_text {"text": "  "}
→     isError: true  {"error": {"code": "INVALID_INPUT", "message": "text must not be empty or whitespace only.", "retryable": false, "details": {}}}
```

A timeout of `ask_human` is **not** an error (`answered: false`): the agent
decides what a missing answer means. `DEAR_AI_FEATURES=send_text,status`
exposes only those features. Disabled tools do not appear in the tool list at all.

### 6.4 Configuration

All settings are environment variables (or `.env` lines) with the prefix
`DEAR_AI_`. Nothing is hard-coded. The annotated template is
[`.env.example`](.env.example).

| Variable | Default | Meaning |
|---|---|---|
| `CHANNEL` | `telegram` | backend: `telegram`, `memory`, or a registered name |
| `TELEGRAM_TOKEN` | — | bot token (required for Telegram) |
| `TELEGRAM_CHAT_ID` | — | numeric id or `@channelname` (required for Telegram) |
| `TELEGRAM_API_URL` | `https://api.telegram.org` | for self-hosted Bot API servers |
| `REQUEST_TIMEOUT` | `30` | seconds per HTTP request |
| `MAX_RETRIES` | `2` | extra attempts, 0–10 |
| `RETRY_BACKOFF_BASE` / `RETRY_BACKOFF_MAX` | `0.5` / `5` | exponential back-off, seconds |
| `MAX_RETRY_AFTER` | `30` | longest HTTP 429 wait honoured |
| `LONG_POLL_TIMEOUT` | `25` | 0–50 s per `getUpdates` |
| `MIN_POLL_DELAY` | `1.0` | minimum seconds between polls |
| `SKIP_BACKLOG` | `true` | ignore messages sent before the first poll |
| `INBOX_QUEUE_SIZE` | `1000` | unread messages kept |
| `MAX_CONSECUTIVE_POLL_FAILURES` | `5` | then the poller reports a fatal error |
| `ASK_TIMEOUT` | `300` | default `ask` wait, seconds |
| `ALLOWED_ATTACHMENT_DIRS` | *(any)* | comma-separated folders attachments may come from |
| `FEATURES` | *(all)* | comma-separated MCP features |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `json` | `json` or `text`, on stderr |
| `MCP_SERVER_NAME` | `dear-ai-text-me` | name announced to MCP clients |
| `MCP_TRANSPORT` | `stdio` | `stdio`, `streamable-http`, `sse` |
| `MCP_HOST` / `MCP_PORT` | `127.0.0.1` / `8765` | HTTP transports |
| `MEMORY_ECHO` | `false` | memory backend: reply `echo: <text>` |

The GUI reads its own `DEAR_AI_GUI_*` variables (host, port, upload limit, ...);
see [`gui/README.md`](gui/README.md).

### 6.5 Error codes

| Code | Retryable | Typical cause |
|---|---|---|
| `CONFIGURATION` | no | missing token or chat id, invalid setting |
| `INVALID_INPUT` | no | empty text, caption > 1024, file > 10 MB (image) / 50 MB (file) |
| `ATTACHMENT_NOT_FOUND` / `_UNREADABLE` / `_FORBIDDEN` | no | bad path, empty data, path outside the allow-list |
| `NETWORK` | yes | DNS, connection, timeout |
| `AUTH_FAILED` | no | 401: wrong or revoked token |
| `CHAT_NOT_FOUND` | no | wrong chat id, or the human never pressed Start |
| `FORBIDDEN` | no | 403: bot blocked, or not a member of the group or channel |
| `RATE_LIMITED` | yes | 429; `details.retry_after` in seconds |
| `POLLING_CONFLICT` | no | 409: another reader or a webhook on the same bot |
| `BACKEND_REJECTED` | no | other 4xx (`details.migrate_to_chat_id` for upgraded groups) |
| `BACKEND_UNAVAILABLE` | yes | 5xx |
| `BACKEND_PROTOCOL` | no | malformed response |
| `REPLY_TIMEOUT` | no | `ask(..., raise_on_timeout=True)` expired |
| `FEATURE_DISABLED` | no | feature switched off |
| `INTERNAL` | no | unexpected bug: reported, never crashes the server |

---

## 7. Modularity and scalability

This section separates what is implemented from what is not.

| Property | Status | Evidence |
|---|---|---|
| Swappable backends | implemented | `Channel` ABC + `register_channel`; the Telegram and memory backends pass the same messenger tests |
| Independently switchable MCP features | implemented | one module per feature; `DEAR_AI_FEATURES` |
| Optional interfaces | implemented | the MCP server is an extra; `gui/` is outside the package; the library's 159 tests pass with `gui/` deleted |
| Concurrency inside one process | implemented | fully `async`; concurrent sends and asks; one poller shared by any number of consumers (API calls do not grow with consumers) |
| Bounded memory | implemented | unread inbox and subscriber queues are bounded (oldest dropped) |
| Back-pressure from Telegram | implemented | honours 429 `retry_after`; Telegram's documented limits (about 1 message/s per chat, 20/min per group) still apply |
| Several processes or hosts on one bot | **not possible by design** | Telegram allows a single `getUpdates` reader per bot (409). Use one bot per process, or a future webhook mode |
| Persistence across restarts | not implemented | the unread inbox lives in memory |

## 8. Quality and verification

| Check | Result |
|---|---|
| Tests (`pytest`) | **181 passed**, offline: unit, integration (MCP in-memory client, full Telegram flow on a fake Bot API), GUI |
| Coverage | 98 % of `src/` and `gui/` lines |
| Types | `mypy --strict`: no issues in 46 files |
| Lint and format | `ruff check` (incl. security `S`, async `ASYNC`, docstrings `D`) and `ruff format`: clean |
| Isolation | the library test suite passes with `gui/` removed |

Every source file starts with a `NAME` / `FUNCTION` header and separates its
logical blocks with labelled `****` frames. Docstrings are Google style.

## 9. Security

The full threat model is in [`SECURITY.md`](SECURITY.md). In short:

- The token is never written in code and never logged: it is redacted in `repr`, logs, tracebacks, errors, the MCP config resource and the GUI.
- Only messages from the configured chat are accepted. In a group, every member counts as "the human".
- Set `DEAR_AI_ALLOWED_ATTACHMENT_DIRS` when an AI agent can choose which files to send.
- Bot chats are **not end-to-end encrypted**. Do not send secrets or personal data.
- Replies are untrusted input (prompt injection): the library never executes them, and your agent should not trust them blindly.
- The GUI and the MCP HTTP transports have **no authentication**. They bind to `127.0.0.1`: keep them there.

Report vulnerabilities privately (see [`SECURITY.md`](SECURITY.md)).

## 10. Disclaimer

- **No warranty.** The software is provided "as is", without warranty of any kind (see [LICENSE](LICENSE)). To the maximum extent permitted by law, the author is not liable for any damage, data loss, cost or other consequence of its use.
- **Not for critical alerts.** Delivery depends on networks and third-party services and is not guaranteed. Do not use it for safety-critical, medical, emergency or financial-trading notifications.
- **Agents act on your behalf.** When an AI agent uses these tools, you remain responsible for what it sends and for the actions it takes after reading a reply. Ask for approval with `request_approval` before irreversible steps.
- **Your data and your obligations.** Messages and files are transmitted to and stored by Telegram under Telegram's terms. You are responsible for compliance with the [Telegram Terms of Service](https://telegram.org/tos), the [Bot Developer Terms](https://telegram.org/tos/bot-developers), and the data-protection law that applies to you (for example the GDPR), especially when a chat includes other people.
- **Third-party costs.** Example 04 with `--claude` calls the Anthropic API, which is billed to your account.
- **Credentials.** Protecting your token and `.env` is your responsibility. Revoke a leaked token immediately in @BotFather.
- **Independent project.** Not affiliated with, endorsed by or sponsored by Telegram, Anthropic, Google, OpenAI or any other company named here.

## 11. Licenses, dependencies and trademarks

**License:** [MIT](LICENSE) © 2026 Massimiliano Caretti. The code, documentation,
logo and screenshots are original; no third-party code is vendored.

All dependencies use permissive licenses compatible with MIT. Verified from the
installed package metadata (full list, transitive dependencies included, in [`NOTICE`](NOTICE)):

| Package | Used by | License |
|---|---|---|
| httpx2 | library | BSD-3-Clause |
| pydantic, pydantic-settings | library | MIT |
| anyio | library | MIT |
| mcp, mcp-types | extra `mcp` | MIT |
| starlette, uvicorn | extras `mcp`, `gui` | BSD-3-Clause |
| python-multipart | extras `mcp`, `gui` | Apache-2.0 |
| matplotlib | extra `examples` | Matplotlib License (PSF-based) |
| pytest, pytest-cov, ruff, mypy / pytest-asyncio | extra `dev` | MIT / Apache-2.0 |

**Trademarks.** Telegram is a trademark of Telegram FZ-LLC and its affiliates.
Claude and Anthropic are trademarks of Anthropic, PBC. Gemini is a trademark of
Google LLC; ChatGPT of OpenAI; Python of the Python Software Foundation. These
names are used only to identify compatible software. See [`NOTICE`](NOTICE).

Contributions are welcome: see [`CONTRIBUTING.md`](CONTRIBUTING.md) and the
[`CHANGELOG`](CHANGELOG.md).

## 12. Not yet implemented

Known gaps, roughly in order of priority:

- [ ] Publication on PyPI (install from GitHub for now).
- [ ] Continuous integration on GitHub Actions (the checks of §8 are currently run locally).
- [ ] Inbound media: replies are read as text only; photos, files and voice notes from the human are ignored.
- [ ] Reply buttons (Telegram inline keyboards) for yes/no questions.
- [ ] Webhook mode as an alternative to long polling (needed for several processes on one bot).
- [ ] Persistence of the unread inbox across restarts.
- [ ] More backends: Slack, Discord, Matrix, e-mail (the `Channel` contract is ready; none is written).
- [ ] Authentication for the GUI and the MCP HTTP transports.
- [ ] Docker image (not requested for this release; nothing in the code prevents it).
- [ ] A documentation website with an API reference generated from the docstrings.
