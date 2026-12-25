"""Watches the screen once a second while a task runs and says when it has stopped changing.
Only the newest frame is kept, in memory; nothing is written to disk and nothing is sent to the model."""
import math
import threading
import time
from collections import deque

import mss
import numpy as np
from PIL import Image

EVERY = 1.0
SIZE = (160, 90)
DIFFERENT = 24         # grey levels before a cell counts as changed
CELLS = 6              # fewer changed cells than this is a blinking cursor or the pointer
BUSY_IN = 3            # a cell that changed in this many of the last 4 looks is an animation


def grab():
    with mss.mss() as s:
        shot = s.grab(s.monitors[1])
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").convert("L").resize(SIZE, Image.BOX)


class Frames:
    def __init__(self, busy, take=grab, every=EVERY, window=lambda: 1.0):
        self.busy, self.take, self.every, self.window = busy, take, every, window
        self.latest = (0, None)                       # (number, frame): each one replaces the last
        self.changes, self.quiet = 0, 0               # meaningful changes so far; looks in a row without one
        self.history = deque(maxlen=4)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        n, last = 0, None
        while True:
            start = time.monotonic()
            try:
                frame = np.asarray(self.take(), np.int16) if self.busy() else None
            except Exception:                         # a locked screen cannot be captured
                frame = None
            n += 1
            if frame is None:
                self.history.clear()
                self.quiet = 0
            elif last is not None:
                self._compare(last, frame)
            last, self.latest = frame, (n, frame)
            time.sleep(max(0.01, self.every - (time.monotonic() - start)))

    def _compare(self, a, b):
        moved = np.abs(a - b) > DIFFERENT
        animated = sum(self.history, np.zeros(moved.shape, int)) >= BUSY_IN
        self.history.append(moved)
        cells = int((moved & ~animated).sum())
        if cells >= CELLS:
            self.changes, self.quiet = self.changes + 1, 0
            print(f"{time.strftime('%X')} SCREEN changed, {cells} cells", flush=True)
        else:
            self.quiet += 1

    def settled(self, most):
        """Block until nothing meaningful changed for the whole window, or for `most` seconds.
        Returns (stable, changes seen while waiting). Stable does not mean the task is done."""
        start, before = time.monotonic(), self.changes
        need = max(1, math.ceil(self.window() / self.every))
        first, seen = self.latest[0], 0
        while time.monotonic() - start < most:
            time.sleep(0.05)
            n, frame = self.latest
            if frame is None or n == first:
                continue
            seen = n - first
            if seen >= need and self.quiet >= need:   # only looks made since the wait began count
                print(f"{time.strftime('%X')} SCREEN stable after {time.monotonic() - start:.1f} s", flush=True)
                return True, self.changes - before
        print(f"{time.strftime('%X')} SCREEN still changing after {most:.1f} s", flush=True)
        return False, self.changes - before
