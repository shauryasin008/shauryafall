"""Does Stop really stop Claude, and does the next request still work? Sends no screen pictures.
Run: python -m tests.stop_live"""
import io
import threading
import time

from PIL import Image

from shauryafall.brain import Brain
from shauryafall.control import Control
from shauryafall.server import Server


class UI:
    def state(self, *a): pass
    def fly(self, *a): pass
    def ping(self): pass


buf = io.BytesIO()
Image.new("RGB", (64, 40)).save(buf, "JPEG")
calls = []
c = Control(threading.Event())
c.look = lambda: (c.check(), calls.append(time.time()), (buf.getvalue(), "Still loading."))[-1]
s = {"mode": "do", "model": "sonnet"}
srv = Server(c, UI(), s)
srv.start()
done, res = threading.Event(), {}
b = Brain(srv, s, lambda t: None, lambda _, t, bad, left: (res.update(t=t, bad=bad), done.set()))
try:
    b.send("Call wait with 2 seconds, ten times in a row, one after another.")
    while len(calls) < 2:
        time.sleep(0.1)
    n, t0, p = len(calls), time.time(), b.p
    b.interrupt()
    assert done.wait(10), "never stopped"
    print(f"stopped in {time.time() - t0:.1f}s, actions after stop: {len(calls) - n}, same process: {p.poll() is None}")
    time.sleep(2)
    assert len(calls) == n
    done.clear()
    b.send("Reply with the single word ready. Use no tools.")
    assert done.wait(30)
    print("next request:", res)
    assert "ready" in res["t"].lower() and not res["bad"]
    print("PASS")
finally:
    b.reset()
