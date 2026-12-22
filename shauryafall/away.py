"""Chatting for the user while they are busy, openly as their AI assistant. The code, not the model, makes sure of that:
every message it sends starts with a label that says an AI wrote it."""
import io
import time

from PIL import Image, ImageChops

WATCH = "[watch] "          # marks the app's own "something changed in the chat" tasks
MARK = "🤖 AI: "
EVERY, LONGEST = 7000, 3600      # ms between looks; seconds until it stops by itself
KEYS = {"enter", "backspace", "end", "ctrl+a", "ctrl+end"}
TASK = (WATCH + "The chat with {name} is open and something on the screen changed. If the open chat is not the one with {name}, or "
        "there is no new message from them, use no tools but look and reply DONE. Otherwise answer their new messages as the assistant.")


class Chat:
    def __init__(self, name, exe):
        self.name, self.exe, self.since = name, exe, time.time()


def label(text):
    """What is really typed."""
    return text if text.startswith(MARK) else MARK + text.removeprefix("🤖").lstrip()


def changed(a, b):
    """Did more than a blinking cursor change between two screenshots?"""
    if not a or not b:
        return True
    a, b = (Image.open(io.BytesIO(x)).convert("L").resize((96, 54), Image.BOX) for x in (a, b))
    return sum(ImageChops.difference(a, b).histogram()[16:]) >= 4
