"""Example 04 — Two-way interaction: ask a single question and act on the reply.

This shows the feature that turns notifications into a conversation. A
long-running task pauses, asks the human for a decision, and branches on the
answer. It also demonstrates ``listen`` for command-style control.

    python examples/03_two_way_ask.py
"""

from __future__ import annotations

from dear_ai_text_me import Messenger


def main() -> None:
    with Messenger.from_env() as bot:
        # --- Blocking question -------------------------------------------- #
        bot.send_text("Phase 1 complete.")
        answer = bot.ask(
            "Run the expensive phase 2 now? (yes/no)",
            timeout=120,  # wait up to two minutes for a reply
        )

        if answer is None:
            print("No reply in time — defaulting to 'no'.")
            bot.send_text("No answer received; skipping phase 2. ⏭️")
            return

        if answer.strip().lower().startswith("y"):
            bot.send_text("Starting phase 2… 🚀")
            print("Human approved: running phase 2.")
        else:
            bot.send_text("Understood — stopping here. 🛑")
            print("Human declined: stopping.")

        # --- Streaming commands (optional) -------------------------------- #
        bot.send_text("Send 'status' any time in the next 30s, or wait to finish.")
        for message in bot.listen(timeout=30):
            print(f"Human said: {message.text!r}")
            if message.text.strip().lower() == "status":
                bot.send_text("Status: all systems nominal ✅")
            elif message.text.strip().lower() in {"stop", "quit"}:
                bot.send_text("Stopping the listener. 👋")
                break


if __name__ == "__main__":
    main()
