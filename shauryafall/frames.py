"""Watches the screen once a second while a task runs. Only the newest frame is kept, in memory; nothing is written to disk."""
import threading
import time

import mss
from PIL import Image, ImageChops

EVERY = 1.0


def grab():
    with mss.mss() as s:
        shot = s.grab(s.monitors[1])
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").convert("L").resize((96, 54), Image.BOX)


def same(a, b):
    """No more than a blinking cursor changed."""
    return sum(ImageChops.difference(a, b).histogram()[16:]) < 4


class Frames:
    def __init__(self, busy, take=grab, every=EVERY):
        self.busy, self.take, self.every = busy, take, every
        self.latest = (0, None)                # (number, frame): each one replaces the last
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        n = 0
        while True:
            start = time.monotonic()
            try:
                if self.busy():
                    n += 1
                    self.latest = (n, self.take())
                else:
                    self.latest = (n, None)
            except Exception:                  # a locked screen cannot be captured
                self.latest = (n, None)
            time.sleep(max(0.01, self.every - (time.monotonic() - start)))

    def settled(self, most):
        """Block until two frames in a row look alike, or for `most` seconds."""
        end, (seen, last) = time.monotonic() + most, self.latest
        while time.monotonic() < end:
            time.sleep(0.05)
            n, frame = self.latest
            if n == seen or frame is None:
                continue
            if last is not None and same(last, frame):
                return
            seen, last = n, frame
