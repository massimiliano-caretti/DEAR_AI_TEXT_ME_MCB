"""Example 01 — Live two-way chat (the flagship example).

Turn your Telegram chat into a live conversation with your program. This script
runs forever, listening for the messages you send from your phone and replying
to each one. It is the clearest demonstration of what this library is for: a
human and an AI agent talking to each other, in both directions.

It works out of the box with a tiny built-in assistant, so you can try it in
seconds. To let a real AI talk to you, replace ONE function — `generate_reply`
— with a call to your model of choice (Claude, Gemini, ChatGPT, ...). Nothing
else needs to change.

--------------------------------------------------------------------------------
How to run
--------------------------------------------------------------------------------
1. Put your credentials in a .env file (never in the code):

       cp .env.example .env        # then fill in TOKEN and CHAT_ID
       pip install ".[dotenv]"     # so the .env file is loaded automatically

2. Start it, then message your bot on Telegram:

       python examples/01_live_chat.py

3. Stop it any time with Ctrl+C, or by sending "/stop" from Telegram.
"""

from __future__ import annotations

from dear_ai_text_me import Messenger


# =============================================================================
# ①  YOUR BRAIN — the only part you need to change
# =============================================================================
def generate_reply(message: str) -> str:
    """Return the reply to send back for a given incoming message.

    The default below is a minimal, dependency-free assistant so the example
    runs immediately. To have a real AI converse with you over Telegram,
    replace the body of this function with a call to your model. For example,
    with Anthropic's Claude::

        from anthropic import Anthropic

        client = Anthropic()  # reads ANTHROPIC_API_KEY from the environment

        def generate_reply(message: str) -> str:
            response = client.messages.create(
                model="claude-sonnet-5",
                max_tokens=1024,
                messages=[{"role": "user", "content": message}],
            )
            return response.content[0].text

    That is the entire integration — the loop below stays exactly the same.
    """
    text = message.strip().lower()

    if text in {"/help", "help", "?"}:
        return (
            "I'm a demo assistant. Try: /help, /ping, /stop — "
            "or just say anything and I'll echo it back.\n"
            "Swap generate_reply() for your own AI to make me smarter. 🤖"
        )
    if text in {"/ping", "ping"}:
        return "pong 🏓"

    # Default behaviour: echo, to prove the round-trip works.
    return f"You said: “{message}”"


# =============================================================================
# ②  THE BRIDGE LOOP — you rarely need to touch this
# =============================================================================
# Messages that cleanly end the conversation from the Telegram side.
STOP_COMMANDS = {"/stop", "stop", "quit", "exit"}


def main() -> None:
    # Credentials are read from the environment / .env — never hard-coded.
    with Messenger.from_env() as bot:
        # Ignore anything sent before we started, so old messages don't flood in.
        bot.channel.flush_pending()

        bot.send_text("🟢 Live chat started — send me a message! (/help, /stop)")
        print("Listening… press Ctrl+C to stop.")

        try:
            # `listen()` blocks and yields each incoming message as it arrives.
            for incoming in bot.listen(poll_interval=30):
                print(f"USER > {incoming.text}")

                # Let the human end the session gracefully.
                if incoming.text.strip().lower() in STOP_COMMANDS:
                    bot.send_text("🔴 Chat stopped. See you next time!")
                    break

                # Hand the message to the brain, then send the answer back.
                reply = generate_reply(incoming.text)
                bot.send_text(reply)
                print(f"BOT  > {reply}")

        except KeyboardInterrupt:
            # Ctrl+C on the server side: say goodbye before exiting.
            bot.send_text("🔴 Chat stopped (the program was shut down).")
            print("\nStopped.")


if __name__ == "__main__":
    main()
