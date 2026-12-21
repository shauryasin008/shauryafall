"""Every Claude model in the menu does the same real job at low effort: two spoken-style tasks on the test window.
Run: python -m tests.models_live [model ...]   Uses your Claude plan and the screen, about 15 s a model."""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from shauryafall.brain import HEARD, Brain
from shauryafall.control import Control
from shauryafall.models import MODELS
from shauryafall.server import Server
from tests.live import FakeUI

TASKS = [(HEARD + "In the Fall Fixture window type Shaurya in the name box and press Greet", "Hello Shaurya"),
         (HEARD + "Ab name box khaali karke usme Rahul likho aur Greet dabao", "Hello Rahul")]


def once(srv, c, model, out):
    out.unlink(missing_ok=True)
    done, res, said = threading.Event(), [], []
    FakeUI.asked.clear()
    s = {"mode": "do", "model": model, "effort": "low"}
    srv.s = s
    b = Brain(srv, s, said.append, lambda _, t, bad, left: (res.append((t, bad)), done.set()))
    got, times = [], []
    try:
        for ask, _ in TASKS:
            srv.pool.submit(c.focus_window, "Fall Fixture").result(10)
            done.clear()
            t0 = time.time()
            b.send(ask)
            done.wait(45)
            times.append(round(time.time() - t0, 1))
            got.append(out.read_text() if out.exists() else None)
    finally:
        b.reset()
    covered = any("claude.exe" in why for _, why in FakeUI.asked)
    return [g == want for g, (_, want) in zip(got, TASKS)], times, covered, res


def main():
    out = Path(tempfile.mkdtemp()) / "out.txt"
    fx = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fixture.py")), str(out)])
    time.sleep(2.5)
    c = Control(threading.Event(), lambda: True)
    srv = Server(c, FakeUI(), {})
    srv.start()
    try:
        for model in sys.argv[1:] or [m[0] for m in MODELS]:
            for _ in range(2):          # a second go, in case the user's own window got in the way
                try:
                    ok, times, covered, res = once(srv, c, model, out)
                except Exception as e:
                    ok, times, covered, res = [False], [], True, repr(e)
                print("RESULT", model, "OK" if all(ok) else "FAIL", ok, times, "window got covered" if covered else "",
                      res if not all(ok) else "", flush=True)
                if all(ok):
                    break
    finally:
        fx.kill()


if __name__ == "__main__":
    main()
