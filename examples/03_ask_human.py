# ==============================================================================
# || NAME     : examples/03_ask_human.py
# || FUNCTION : Human-in-the-loop: pause a job, ask a question, branch on the
# ||            answer, then accept free-form commands for a while.
# ==============================================================================
"""Example 03: ask and listen.

``ask`` sends a question and returns the first reply written after it (or
``None`` on timeout). ``listen`` yields every incoming message until it has been
idle for ``timeout`` seconds.

Offline, with an echo bot standing in for the human::

    DEAR_AI_CHANNEL=memory DEAR_AI_MEMORY_ECHO=true python examples/03_ask_human.py
"""

from __future__ import annotations

from dear_ai_text_me import Messenger


# ******************************************************************************
# * DECISION POINT
# * A missing answer is a normal outcome: pick a safe default.
# ******************************************************************************
def approve_phase_two(bot: Messenger) -> bool:
    answer = bot.ask("Yes or no: run the expensive phase 2?", timeout=120)
    if answer is None:
        bot.send_text("No answer within 2 minutes: skipping phase 2.")
        return False
    # The offline echo bot repeats the question, which starts with "Yes".
    return answer.strip().lower().removeprefix("echo: ").startswith("y")


# ******************************************************************************
# * COMMAND LOOP
# ******************************************************************************
def accept_commands(bot: Messenger, idle_seconds: float = 30) -> None:
    bot.send_text(f"Send 'status' or 'stop'. I listen until {idle_seconds:.0f} s of silence.")
    for message in bot.listen(timeout=idle_seconds):
        command = message.text.strip().lower()
        print(f"{message.sender}: {message.text!r}")
        if command == "status":
            bot.send_text("Status: phase 2 at 40 %.")
        elif command in {"stop", "quit"}:
            bot.send_text("Stopping the listener.")
            break


def main() -> None:
    with Messenger.from_env() as bot:
        if approve_phase_two(bot):
            bot.send_text("Starting phase 2.")
            accept_commands(bot, idle_seconds=5 if bot.channel.name == "memory" else 30)
        print("Done.")


if __name__ == "__main__":
    main()
