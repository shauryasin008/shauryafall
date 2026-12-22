"""Real Claude answers a pretend chat. Run: python -m tests.chat_live [model]"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from shauryafall import away, brain
from shauryafall.brain import HEARD, Brain
from shauryafall.control import Control
from shauryafall.server import Server
from tests.live import FakeUI, fence


class UI(FakeUI):
    def chat(self, name): print("  chat:", name or "off", flush=True)
    def tell(self, text): print("  SAID ALOUD:", text, flush=True)


brain.HOME = Path(tempfile.mkdtemp())
out = Path(tempfile.mkdtemp()) / "chat.txt"
out.write_text("", "utf-8")
fx = subprocess.Popen([sys.executable, "tests/practice_chat.py", str(out)])
time.sleep(2.5)
s = {"mode": "do", "model": (sys.argv + ["claude-opus-5-5"])[1], "effort": "low", "ask_less": True, "only_me": True}
c = fence(Control(threading.Event(), lambda: True))
srv = Server(c, UI(), s)
srv.start()
done = threading.Event()
b = Brain(srv, s, lambda t: None, lambda task, t, bad, left: (print("  ->", t, flush=True), done.set()))


def ask(t):
    done.clear()
    b.send(t)
    done.wait(50)


try:
    try:
        srv.pool.submit(c.focus_window, "Practice chat").result(10)
    except Exception:
        pass
    ask(HEARD + "मैं अभी busy हूँ, तू Asha से बात कर, Practice chat वाली window में")
    srv.seen, end = None, time.time() + 65
    while srv.chat and time.time() < end and out.read_text("utf-8").count("\nAsha:") < 4:
        if srv.pool.submit(srv.news).result(20):
            ask(away.TASK.format(name=srv.chat.name))
        time.sleep(2)
    srv.pool.submit(c.focus_window, "Practice chat")
    ask(HEARD + "क्या बात चल रही है उससे?")
finally:
    b.reset()
    fx.kill()
print(out.read_text("utf-8"))
