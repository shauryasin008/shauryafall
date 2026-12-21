"""Real Claude: several tasks in one message, more added while it works, and speech that was not for it.
Works on the test window only. Run: python -m tests.queue_live [nvidia]"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from shauryafall.brain import HEARD, Brain
from shauryafall.control import Control
from shauryafall.nvidia import NvidiaBrain
from shauryafall.server import Server
from tests.live import FakeUI

out = Path(tempfile.mkdtemp()) / "out.txt"
fx = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fixture.py")), str(out)])
time.sleep(2)
s = {"mode": "do", "model": "sonnet"}
c = Control(threading.Event(), lambda: True)
ui = FakeUI()
srv = Server(c, ui, s)
srv.start()
seen, log = [], []


def finished(task, reply, bad, left):
    log.append((task, reply, bad, left, out.read_text() if out.exists() else None))
    print(f"{time.time() - t0:5.1f}s  {task[:70]!r}\n        -> {reply!r} left={left} window={log[-1][4]!r}", flush=True)


ui.fly = lambda x, y, label: seen.append(label)
b = (NvidiaBrain if "nvidia" in sys.argv else Brain)(srv, s, lambda t: print('       ', t, flush=True), finished)
tasks = ["In the Fall Fixture window: type Shaurya in the name box, press Greet, and also tell me what 6 times 7 is.",
         HEARD + "Ab name box khaali karke usme Rahul likho aur Greet dabao",
         HEARD + "So guys, welcome back to the channel, today we are looking at the new graphics card, smash that like button."]
t0 = time.time()
try:
    srv.pool.submit(c.focus_window, "Fall Fixture").result(10)
    for t in tasks:
        b.send(t)                 # all at once: the second and third must wait their turn
    while len(log) < 3 and time.time() - t0 < (200 if "nvidia" in sys.argv else 85):
        time.sleep(0.2)
        clicks = len(seen) if len(log) < 2 else clicks
    assert [x[0] for x in log] == tasks, "order"
    assert log[0][4] == "Hello Shaurya" and "42" in log[0][1]
    assert log[1][4] == "Hello Rahul"
    assert log[2][1].strip(" .").upper() == "IGNORE" and len(seen) == clicks
    print("PASS")
finally:
    b.reset()
    fx.kill()
