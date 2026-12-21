"""One real task in a real app; only the front window is shared.
Run: python -m tests.real_task ["task"] [nvidia]"""
import sys
import threading
import time

from shauryafall.brain import Brain
from shauryafall.control import Control
from shauryafall.nvidia import NvidiaBrain
from shauryafall.server import Server
from tests.live import FakeUI

nv = "nvidia" in sys.argv
args = [a for a in sys.argv[1:] if a != "nvidia"]
task = args[0] if args else "Calculator kholo aur 47 times 12 karke batao"
s = {"mode": "do", "model": "sonnet"}
c = Control(threading.Event(), lambda: True)
srv = Server(c, FakeUI(), s)
srv.start()
done = threading.Event()
t0 = time.time()
b = (NvidiaBrain if nv else Brain)(srv, s, lambda t: print("  claude:", t, flush=True), lambda _, reply, *a: (print("  answer:", reply, flush=True), done.set()))
try:
    b.send(task)
    print("finished:", done.wait(55), f"{time.time() - t0:.1f}s")
finally:
    b.reset()
