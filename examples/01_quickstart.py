# ==============================================================================
# || NAME     : examples/01_quickstart.py
# || FUNCTION : Smallest useful program: send one status message to the chat.
# ==============================================================================
"""Example 01: send a one-way notification.

Configuration comes from the environment or a ``.env`` file (see
``.env.example``). To try it without Telegram::

    DEAR_AI_CHANNEL=memory python examples/01_quickstart.py

With Telegram (``DEAR_AI_TELEGRAM_TOKEN`` and ``DEAR_AI_TELEGRAM_CHAT_ID`` set)::

    python examples/01_quickstart.py
"""

from __future__ import annotations

from dear_ai_text_me import DearAIError, Messenger


# ******************************************************************************
# * MAIN
# * One message; a structured error is printed instead of a traceback.
# ******************************************************************************
def main() -> int:
    try:
        with Messenger.from_env() as bot:
            message_id = bot.send_text("Hello from dear_ai_text_me: the bridge works.")
    except DearAIError as error:
        print(f"Failed [{error.code}]: {error.message}  {error.details}")
        return 1
    print(f"Sent message #{message_id}. Check the chat.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
