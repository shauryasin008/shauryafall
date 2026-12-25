"""Settings, kept in ~/.shauryafall/settings.json."""
import json
from pathlib import Path

from .models import DEFAULT, EFFORTS, known

HOME = Path.home() / ".shauryafall"
FILE = HOME / "settings.json"
DEFAULTS = {
    "consent": False,          # the user agreed that the screen goes to the engine below
    "engine": None,            # "claude" or "nvidia"; None = ask on the first start
    "settle_seconds": 1.0,     # the screen must be unchanged this long to count as settled
    "mode": "do",              # "do" acts, "show" only points
    "front_window_only": False,  # black out everything but the window in front
    "ask_less": False,         # True: ask only for private details, money and what cannot be undone
    "speak": False,          # replies are text; the menu can turn a voice on
    "model": DEFAULT,
    "effort": "low",           # how hard Claude thinks; low saves the most tokens
    "show_chat": True,         # False: the chat window never appears, not even on a click
    "only_me": False,          # the open microphone listens to the voice it learned and nobody else
    "whisper": "small",
    "language": None,          # None = detect; or "en", "hi" ...
}


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            self.update(json.loads(FILE.read_text("utf-8")))
        except (OSError, ValueError):
            pass
        self["model"] = known(self["model"])
        if self["effort"] not in dict(EFFORTS):
            self["effort"] = "low"

    def put(self, key, value):
        self[key] = value
        HOME.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(self, indent=2), "utf-8")
