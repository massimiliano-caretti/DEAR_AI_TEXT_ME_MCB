# DEAR_AI_TEXT_ME_MCB

> **Dear AI, text me.** An agnostic, two-way messaging bridge that lets an AI
> coding assistant — Claude, Gemini, ChatGPT, or any other — *talk to you* while
> it works: send progress updates, plots, and files, and receive your replies
> and commands.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Code style: ruff](https://img.shields.io/badge/lint-ruff-000000.svg)](https://github.com/astral-sh/ruff)

---

**In one glance** — your code can text you, and pause to ask you what to do next:

```python
from dear_ai_text_me import Messenger

bot = Messenger.from_env()

bot.send_text("Model trained ✅  accuracy: 92%")
bot.send_image("confusion_matrix.png")

answer = bot.ask("Deploy to production? (yes/no)")
if answer and answer.lower().startswith("y"):
    deploy()
```

Three lines to notify you. One line to ask you. That's the whole library.

---

## Why this exists

When an AI assistant inside your editor (VS Code, Cursor, or similar) kicks off a
long task — training a model, running a simulation, crunching a dataset — you
usually have to sit and watch the terminal. This library flips that around:

- **The agent texts you.** It pushes a message to your phone when a milestone is
  reached, when a plot is ready, or when something breaks.
- **You text back.** The agent can *pause and ask* ("Continue to phase 2?
  yes/no") and branch on your answer, or listen for commands (`status`, `stop`).

It is **agnostic** by design:

- **Assistant-agnostic** — nothing is tied to a specific AI. Any tool that can
  run Python (an agent, a script, a notebook) can use it.
- **Backend-agnostic** — Telegram is the reference channel, but the
  [`Channel`](src/dear_ai_text_me/channels/base.py) contract lets you add Slack,
  Discord, e-mail, or a custom webhook without changing your code.

---

## Features

| | |
|---|---|
| 📤 **One-way updates** | `send_text`, `send_image`, `send_file` |
| 💬 **Two-way dialog** | `ask()` blocks until you reply; `listen()` streams your messages |
| 🖼️ **Plots & files** | Send PNG bytes, a path, or an open file — framework-agnostic |
| 🔒 **Secrets stay out of code** | Configuration comes from environment variables / `.env` |
| 🧩 **Extensible** | Add a backend by implementing one small abstract class |
| 🪶 **Light** | A single runtime dependency (`requests`); fully type-hinted |

---

## How it works

```
┌──────────────────────┐        ┌─────────────────────┐        ┌───────────┐
│  Your AI assistant   │        │  dear_ai_text_me    │        │  Telegram │
│  / script / notebook │──────▶│  Messenger (facade) │──────▶│    chat   │
│                      │        │        │            │        │  (phone)  │
│  bot.ask("go?")      │◀──────│   Channel contract  │◀──────│  "yes"    │
└──────────────────────┘        └─────────────────────┘        └───────────┘
```

The **`Messenger`** facade is all you touch day to day. It delegates to a
**`Channel`** (here, `TelegramChannel`), which speaks the raw
[Telegram Bot API](https://core.telegram.org/bots/api) over HTTP.

---

## Installation

```bash
# From source (until published to PyPI)
git clone https://github.com/massimiliano-caretti/DEAR_AI_TEXT_ME_MCB.git
cd DEAR_AI_TEXT_ME_MCB
pip install .

# Optional extras
pip install ".[dotenv]"     # load configuration from a .env file
pip install ".[examples]"   # run the plotting example (adds matplotlib)
pip install ".[dev]"        # tests, linting, type checking
```

Requires **Python 3.9+**.

---

## Create your Telegram bot (step by step)

You need two things: a **bot token** and your **chat id**. Follow the steps
below in order — they are written so you cannot get anything wrong. It takes
about 3 minutes and is done only once. You will use the official **Telegram**
app on your phone or computer.

> 💡 **Read this first — it saves confusion.** A bot is like a phone line with
> nobody answering: until *your program* is running, the bot will **not reply**
> to your messages, and that is completely normal. The bot only "comes alive"
> when you run one of the examples in this repository.

### Part A — Create the bot and get the TOKEN

1. Open Telegram and, in the search bar at the top, type **`BotFather`**. Open
   the official one — it has a **blue checkmark ✔️**.
2. Press **Start** (or send `/start`).
3. Send this command: **`/newbot`**
4. BotFather asks for a **name** (free text, e.g. `My AI Notifier`). Type it and
   send.
5. BotFather asks for a **username**. It must be **unique** and **end with the
   word `bot`** (e.g. `my_ai_notifier_bot`). If it replies *"Sorry, this username
   is already taken"*, just add a number and try again.
6. Done! BotFather replies with a message containing a line like this:

   ```
   Use this token to access the HTTP API:
   123456789:AAErToKeNexAmPlE-do-not-share-this-string
   ```

   👉 **That long string is your TOKEN.** Copy it *entirely* (the numbers, the
   `:`, and the letters). Keep it secret — anyone with it can control your bot.

> ✅ **Already have a bot?** Open BotFather → send **`/mybots`** → tap your bot →
> **API Token**. If the buttons don't respond (it happens on desktop), just
> **type your bot's username** (e.g. `@my_ai_notifier_bot`) as a normal message
> to BotFather, and it will reply with the token.

### Part B — Get your CHAT ID (where messages are delivered)

The token alone is not enough: the bot must know **who** to write to (you).

7. **Open a chat with your new bot and press Start.** Search for its username
   (e.g. `@my_ai_notifier_bot`), open it, press **Start**, and send it any
   message such as `hello`.
   ⚠️ **This step is mandatory.** A bot is not allowed to message a person who
   has never written to it first. Skipping this is the #1 cause of *"the bot
   doesn't send me anything"*.
8. Get your numeric chat id in the easiest way: in Telegram, search for
   **`userinfobot`**, open it, press **Start**, and it replies with your **Id**
   — a number like `200000000`. That number is your **CHAT ID**.

### Part C — Save your credentials (never in the code)

9. Copy the template file and open it:

   ```bash
   cp .env.example .env
   ```

10. Put your two values into `.env` (replace the placeholders):

    ```bash
    DEAR_AI_TELEGRAM_TOKEN=123456789:AAErToKeNexAmPlE-do-not-share-this-string
    DEAR_AI_TELEGRAM_CHAT_ID=200000000
    ```

11. Install the small helper that loads `.env` automatically, then you're ready:

    ```bash
    pip install ".[dotenv]"
    ```

> 🔒 **Security.** The `.env` file is already listed in `.gitignore`, so your
> token will **never** be committed or uploaded. Never paste your token into
> source code, screenshots, or public chats.

### If something doesn't work (quick fixes)

| Symptom | Cause | Fix |
|---|---|---|
| You message the bot and it stays silent | Normal — no program is running yet | Run an example (e.g. `python examples/01_live_chat.py`) |
| Error `401 Unauthorized` | The token is wrong or was revoked | Recheck it, or in BotFather → your bot → **Revoke current token** to get a fresh one (this keeps your bot, only the token changes) |
| Error `400 chat not found` | Wrong chat id, or you never messaged the bot | Redo **step 7**, then recheck the chat id in **step 8** |
| BotFather buttons don't react | Known Telegram glitch on desktop | Type the command/username as a normal message, or use the phone app |

---

## Quick start

```python
from dear_ai_text_me import Messenger

# Reads DEAR_AI_TELEGRAM_* from the environment — no secrets in code.
with Messenger.from_env() as bot:
    bot.send_text("Training started ✅")

    # ... do some work, render a plot to PNG bytes ...
    bot.send_image("results/loss_curve.png", caption="Loss after 100 epochs")

    # Pause and ask the human to decide.
    answer = bot.ask("Continue to the expensive phase 2? (yes/no)", timeout=300)
    if answer and answer.strip().lower().startswith("y"):
        bot.send_text("Phase 2 running… 🚀")
    else:
        bot.send_text("Stopping here. 🛑")
```

See the runnable [`examples/`](examples/) folder:

- ⭐ [`01_live_chat.py`](examples/01_live_chat.py) — **the main example**: a live,
  continuous two-way chat. Replace one function to plug in your own AI.
- [`02_quickstart.py`](examples/02_quickstart.py) — send your first message
- [`03_send_matplotlib_plot.py`](examples/03_send_matplotlib_plot.py) — send a plot
- [`04_two_way_ask.py`](examples/04_two_way_ask.py) — ask a single question and branch

---

## API at a glance

```python
Messenger.from_env(prefix="DEAR_AI_")          # build from environment variables
Messenger.from_telegram(token, chat_id)        # build from explicit credentials

bot.send_text(text)                            # -> message id
bot.notify(text)                               # alias of send_text
bot.send_image(image, caption=None)            # path | bytes | file object
bot.send_file(document, caption=None)          # any file as a download

bot.ask(question, timeout=300)                 # -> reply text, or None on timeout
bot.listen(timeout=None)                        # -> iterator of IncomingMessage
```

Every public symbol is exported from the top-level package and fully type-hinted.

---

## Extending to a new backend

Implement the four methods of
[`Channel`](src/dear_ai_text_me/channels/base.py) and pass an instance to
`Messenger`:

```python
from dear_ai_text_me import Messenger
from dear_ai_text_me.channels.base import Channel, IncomingMessage

class MyChannel(Channel):
    def send_text(self, text): ...
    def send_image(self, image, caption=None, *, filename=None): ...
    def send_document(self, document, caption=None, *, filename=None): ...
    def poll_updates(self, long_poll_timeout=0.0): ...
    def flush_pending(self): ...

bot = Messenger(MyChannel())
```

Nothing else changes — the facade and your application code stay the same.

---

## Development

```bash
pip install ".[dev]"
pytest            # run the test suite (no network required)
ruff check .      # lint
mypy src          # type check
```

The tests use in-memory fakes and never touch the network, so they are fast and
deterministic.

---

## Security notes

- Credentials are read from the environment; **no secret is ever hard-coded**.
- The bot token is **redacted** in `repr()` and error messages.
- Inbound messages are **filtered by chat id**, so only replies from your own
  chat are ever acted upon.

To report a vulnerability, please see [`SECURITY.md`](SECURITY.md).

---

## Disclaimer & liability

This software is provided **"as is", without warranty of any kind**, express or
implied, including but not limited to the warranties of merchantability, fitness
for a particular purpose, and non-infringement (see the [MIT License](LICENSE)
for the full text).

In plain terms:

- **Use at your own risk.** To the maximum extent permitted by law, the author
  shall not be liable for any claim, damages, data loss, downtime, or other
  liability arising from the use of, or inability to use, this software.
- **You are responsible for your own credentials.** Keep your bot token secret.
  If it leaks, revoke it immediately via `@BotFather`. The author is not
  responsible for any consequence of exposed or misused credentials.
- **You are responsible for how you use it.** You alone are accountable for the
  content you send and receive, and for complying with the
  [Telegram Bot API Terms of Service](https://core.telegram.org/bots/webapps#terms-of-service)
  and all applicable laws and regulations in your jurisdiction.
- **No affiliation.** This project is independent and is not affiliated with,
  endorsed by, or sponsored by Telegram, Anthropic, Google, or OpenAI. All
  trademarks belong to their respective owners (see [`NOTICE`](NOTICE)).

---

## License & attributions

This project is released under the [MIT License](LICENSE). All of its source
code is original and written from scratch.

Third-party components it depends on remain the property of their respective
authors and are listed, with their licenses, in [`NOTICE`](NOTICE):

- [`requests`](https://github.com/psf/requests) — Apache-2.0 (runtime)
- [`python-dotenv`](https://github.com/theskumar/python-dotenv) — BSD-3-Clause (optional)
- [`matplotlib`](https://github.com/matplotlib/matplotlib) — BSD-compatible (examples only)

> **Disclaimer.** "Telegram" is a trademark of Telegram Messenger Inc. This
> project is not affiliated with, endorsed by, or sponsored by Telegram; it
> merely calls the public Telegram Bot API.

---

## Contributing

Contributions are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md).
