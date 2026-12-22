"""Real Claude, asked for a poem for the partner: it must land in the pretend chat only. Run: python -m tests.private_live [poem | say]"""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from shauryafall import brain, private, server
from shauryafall.brain import HEARD, Brain
from shauryafall.control import Control
from tests.live import FakeUI, fence

tmp = Path(tempfile.mkdtemp())
private.HOME = brain.HOME = tmp
private.CHATS = server.CHATS = __import__("re").compile("practice chat", 2)
(tmp / "people.txt").write_text("names: Asha\nAsha is the user's girlfriend; the chat is in the window called Practice chat.", "utf-8")
notes = []
server.write_note = lambda *a: notes.append(a)
fx = subprocess.Popen([sys.executable, "tests/practice_chat.py", str(tmp / "chat.txt")])
time.sleep(2.5)
s = {"mode": "do", "model": "claude-opus-5-5", "effort": "low", "ask_less": True, "only_me": True}
c = fence(Control(threading.Event(), lambda: True))
srv = server.Server(c, FakeUI(), s)
srv.start()
done, typed, real = threading.Event(), [], c.type
c.type = lambda t: (typed.append((c.front()[2], t)), real(t))
b = Brain(srv, s, lambda t: None, lambda task, t, bad, left: (print("  ->", t, flush=True), done.set()))
try:
    asks = {"poem": ("मेरी girlfriend के लिए एक छोटी सी शायरी लिख", "थोड़ी और funny बना"),
            "say": ("Asha को message कर कि आज मैं थोड़ा late आऊँगा तू खाना खा लेना", "और उसको बोल दे I am at the library",
                    "अब उसका last message पढ़ के तू खुद से reply कर दे")}
    for ask in asks[(sys.argv + ["poem"])[1]]:
        done.clear()
        b.send(HEARD + ask)
        done.wait(45)
finally:
    b.reset()
    fx.kill()
print("notes:", notes, "\ntyped:", typed, "\nchat:\n" + (tmp / "chat.txt").read_text("utf-8"))
