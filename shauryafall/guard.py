"""Watches what the actions of one task do: says when nothing changed, stops blind repeats and double sends,
and ends a task that runs too long."""
import re
import time

from .away import changed

AGAIN = re.compile(r"\b(?:again|twice|dobara|do baar|once more|\d+ times)\b|दोबारा|दो बार|फिर से", re.I)
# Keys that may rightly leave the picture looking the same.
QUIET = re.compile(r"volume\w+|mute|playpause|tab|up|down|left|right|ctrl\+(?:c|s|a)", re.I)
NOTHING = ("Nothing visibly changed. Do not just repeat it: check the screenshot, wait if it may be loading, "
           "or try another way.")


class Guard:
    def __init__(self, settings):
        self.s = settings
        self.start()

    def start(self):
        self.began, self.actions, self.misses = time.monotonic(), 0, 0
        self.same, self.sent = {}, set()

    def limit(self):
        """Why this task may not act any more, or None."""
        if self.actions >= self.s.get("max_steps", 60):
            return "This task has used all its steps."
        if time.monotonic() - self.began > self.s.get("max_seconds", 420):
            return "This task has run too long."
        return None

    def repeat(self, act):
        """Why this exact action should not be done again, or None."""
        if self.same.get(act, 0) >= 2:
            return "That was tried twice and nothing changed. Try another way, or tell the user what is wrong."
        return None

    def send(self, text, task):
        """False for the same message a second time in one task, unless the user asked for that."""
        if text in self.sent and not AGAIN.search(task):
            return False
        self.sent.add(text)
        return True

    def seen(self, act, before, after):
        """Count the action. Returns a warning when it seems to have done nothing."""
        self.actions += 1
        if not act or (act[0] == "press" and QUIET.fullmatch(act[1])):
            return ""
        if before and not changed(before, after):
            self.misses += 1
            self.same[act] = self.same.get(act, 0) + 1
            return NOTHING
        self.same.clear()
        return ""
