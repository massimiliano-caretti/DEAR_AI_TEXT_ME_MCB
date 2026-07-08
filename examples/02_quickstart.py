"""Example 02 — Quick start: send a one-way status update.

Run it after exporting your credentials (see ``.env.example``)::

    export DEAR_AI_TELEGRAM_TOKEN="123456:abcdef..."
    export DEAR_AI_TELEGRAM_CHAT_ID="200000000"
    python examples/01_quickstart.py

This is the "notify me when it's done" use case in its simplest form.
"""

from __future__ import annotations

from dear_ai_text_me import Messenger


def main() -> None:
    # Build the messenger from environment variables (no secrets in code).
    with Messenger.from_env() as bot:
        bot.send_text("👋 Hello from dear_ai_text_me — the bridge is working!")
        print("Message sent. Check your chat.")


if __name__ == "__main__":
    main()
