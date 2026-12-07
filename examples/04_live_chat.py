# ==============================================================================
# || NAME     : examples/04_live_chat.py
# || FUNCTION : Long-running two-way chat bridge: every incoming message is
# ||            answered by a reply function (built-in demo or Claude).
# ==============================================================================
"""Example 04: a live chat between a phone and a program.

The bridge loop is fixed; only ``reply`` changes. Two brains are provided:

* ``demo``   (default): dependency-free commands, runs immediately.
* ``claude``: answers with Anthropic's Claude. Needs ``pip install anthropic``
  and credentials (``ant auth login``, or ``ANTHROPIC_API_KEY``).

Run::

    python examples/04_live_chat.py            # demo brain
    python examples/04_live_chat.py --claude   # Claude brain

Stop with Ctrl+C, or send ``/stop`` from the chat.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

from dear_ai_text_me import Messenger

STOP_COMMANDS = {"/stop", "stop", "quit", "exit"}


# ******************************************************************************
# * BRAINS
# * A brain maps the incoming text to the reply text.
# ******************************************************************************
def demo_brain(text: str) -> str:
    command = text.strip().lower()
    if command in {"/help", "help", "?"}:
        return "Demo assistant. Commands: /help, /ping, /stop. Anything else is echoed."
    if command in {"/ping", "ping"}:
        return "pong"
    return f"You said: {text}"


def claude_brain() -> Callable[[str], str]:
    """Build a brain backed by Claude that keeps the conversation history."""
    import anthropic  # optional dependency, imported only when requested

    client = anthropic.Anthropic()
    history: list[dict[str, Any]] = []

    def reply(text: str) -> str:
        history.append({"role": "user", "content": text})
        response = client.messages.create(
            model="claude-opus-5-5",
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system="You are chatting over a phone messenger. Answer concisely.",
            messages=history,
        )
        history.append({"role": "assistant", "content": response.content})
        # The content may start with thinking blocks: keep only the text blocks.
        return "".join(block.text for block in response.content if block.type == "text")

    return reply


# ******************************************************************************
# * BRIDGE LOOP
# ******************************************************************************
def main() -> None:
    brain = claude_brain() if "--claude" in sys.argv else demo_brain
    with Messenger.from_env() as bot:
        bot.send_text("Live chat started. Send /help, or /stop to end.")
        print("Listening... Ctrl+C to stop.")
        try:
            for incoming in bot.listen():  # no timeout: runs until stopped
                print(f"HUMAN > {incoming.text}")
                if incoming.text.strip().lower() in STOP_COMMANDS:
                    bot.send_text("Chat stopped.")
                    break
                answer = brain(incoming.text) or "(empty reply)"
                bot.send_text(answer)  # long answers are split automatically
                print(f"BOT   > {answer}")
        except KeyboardInterrupt:
            bot.send_text("Chat stopped (program shut down).")
            print("\nStopped.")


if __name__ == "__main__":
    main()
