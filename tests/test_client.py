"""Unit tests for the Messenger facade, using an in-memory fake channel."""

from __future__ import annotations

from dear_ai_text_me import Messenger
from dear_ai_text_me.channels.base import Channel, IncomingMessage


# =============================================================================
# Fake channel
# =============================================================================
class FakeChannel(Channel):
    """An in-memory channel that records sends and replays scripted replies."""

    def __init__(self, scripted_replies=None):
        self.sent_texts = []
        self.sent_images = []
        self.flushed = False
        # Each poll returns the next batch from this queue.
        self._reply_batches = list(scripted_replies or [])

    def send_text(self, text):
        self.sent_texts.append(text)
        return len(self.sent_texts)

    def send_image(self, image, caption=None, *, filename=None):
        self.sent_images.append((image, caption))
        return 1

    def send_document(self, document, caption=None, *, filename=None):
        return 1

    def poll_updates(self, long_poll_timeout=0.0):
        if self._reply_batches:
            return self._reply_batches.pop(0)
        return []

    def flush_pending(self):
        self.flushed = True


def make_reply(text):
    return IncomingMessage(message_id=1, chat_id="42", text=text)


# =============================================================================
# Outbound
# =============================================================================
def test_send_text_delegates_to_channel():
    channel = FakeChannel()
    bot = Messenger(channel)
    bot.send_text("hi")
    assert channel.sent_texts == ["hi"]


def test_notify_is_alias_for_send_text():
    channel = FakeChannel()
    bot = Messenger(channel)
    bot.notify("done")
    assert channel.sent_texts == ["done"]


# =============================================================================
# ask()
# =============================================================================
def test_ask_flushes_then_sends_then_returns_reply():
    channel = FakeChannel(scripted_replies=[[make_reply("yes")]])
    bot = Messenger(channel)

    answer = bot.ask("Continue?", timeout=5, poll_interval=0.01)

    assert channel.flushed is True
    assert channel.sent_texts == ["Continue?"]
    assert answer == "yes"


def test_ask_returns_none_on_timeout():
    channel = FakeChannel(scripted_replies=[])  # never replies
    bot = Messenger(channel)

    answer = bot.ask("Continue?", timeout=0.05, poll_interval=0.01)

    assert answer is None
