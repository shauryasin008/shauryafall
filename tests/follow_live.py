"""Two spoken requests in a row, the second a short follow-up in the chat that is already open."""
import subprocess, sys, tempfile, threading, time
from pathlib import Path
from shauryafall.brain import HEARD, Brain
from shauryafall.control import Control
from shauryafall.server import Server
from tests.live import FakeUI
out = Path(tempfile.mkdtemp()) / "out.txt"
fx = subprocess.Popen([sys.executable, "tests/fixture.py", str(out)]); time.sleep(2.5)
s = {"mode": "do", "model": sys.argv[1], "effort": "low", "ask_less": True}
c = Control(threading.Event(), lambda: True); srv = Server(c, FakeUI(), s); srv.start()
done, log = threading.Event(), []
b = Brain(srv, s, lambda t: None, lambda task, t, bad, left: (log.append(t), done.set()))
asks = [HEARD + "Fall Fixture के अंदर जाके name box में",                      # a request that comes in pieces
        HEARD + "Hi Rahul लिखो और Send दबाओ",
        HEARD + "अरे तूने खाना खाया क्या, चल बाहर चलते हैं",                     # people talking to each other
        HEARD + "photosynthesis क्या होता है, short में बताओ"]                    # a question: Notepad
try:
    for a in asks:
        out.unlink(missing_ok=True)
        try:
            srv.pool.submit(c.focus_window, "Fall Fixture").result(10)
        except Exception:
            pass                        # the user's own window is in front; Claude switches by itself
        done.clear(); t0 = time.time(); b.send(a); done.wait(60)
        print(f"{time.time()-t0:4.1f}s {a[8:50]!r} -> {log[-1] if log else None!r} | sent={out.exists() and out.read_text()!r}", flush=True)
finally:
    b.reset(); fx.kill()
