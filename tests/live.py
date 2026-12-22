"""Real test: real Claude, real mouse, on the fixture window only (the rest of the screen is blacked out).
Run: python -m tests.live [picture.jpg | less]   Uses your Claude plan."""
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import Future
from pathlib import Path

from shauryafall.brain import Brain
from shauryafall.control import Control, ControlError
from shauryafall.server import Server


class FakeUI:
    asked = []

    def state(self, *a): pass
    def ping(self): pass
    def fly(self, x, y, label): print("  arrow:", x, y, label, flush=True)

    def ask(self, what, why, title):
        self.asked.append((what, why))
        print("  asked:", what, "|", why, "-> no", flush=True)
        f = Future()
        f.set_result(False)
        return f


def fence(c):
    """In a live test, hands and keys work on the pretend chat only; the rest of the PC is the user's."""
    for name in ("click", "type", "press", "scroll", "drag", "open"):
        def only(*a, real=getattr(c, name), **k):
            if c.front()[2] != "Practice chat":
                raise ControlError("Only the Practice chat window may be used. Stop now.")
            return real(*a, **k)
        setattr(c, name, only)
    return c


def main():
    out = Path(tempfile.mkdtemp()) / "out.txt"
    fx = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fixture.py")), str(out)])
    time.sleep(2.5)
    less = "less" in sys.argv        # with "Ask less" on, Send must go through without a question
    s = {"mode": "do", "model": "sonnet", "ask_less": less}
    c = Control(threading.Event(), lambda: True)
    srv = Server(c, FakeUI(), s)
    srv.start()
    done, res = threading.Event(), {}
    b = Brain(srv, s, lambda t: print("  claude:", t, flush=True),
              lambda _, t, bad, left: (res.update(t=t, bad=bad), done.set()))
    try:
        srv.pool.submit(c.focus_window, "Fall Fixture").result(10)
        jpg, text = srv.pool.submit(c.look).result(20)
        print(text, flush=True)
        assert "hunter2" not in text and "off limits" in text
        if len(sys.argv) > 1 and not less:
            Path(sys.argv[1]).write_bytes(jpg)
        for ask in ("In the Fall Fixture window, type Shaurya in the name box and press Greet.",
                    "Now press the Send button."):
            done.clear()
            t0 = time.time()
            b.send(ask)
            ok = done.wait(100)
            got = out.read_text() if out.exists() else None
            print(f"{ask}\n  -> finished={ok} {time.time() - t0:.1f}s {res} file={got!r}", flush=True)
        print("key source:", b.info.get("apiKeySource"), "| tools:", b.info.get("tools"), b.info.get("mcp_servers"))
        if less:
            assert not FakeUI.asked and out.read_text() != "Hello Shaurya", "Send was not pressed"
        else:
            assert out.read_text() == "Hello Shaurya" and FakeUI.asked
        print("PASS")
    finally:
        b.reset()
        fx.kill()


if __name__ == "__main__":
    main()
