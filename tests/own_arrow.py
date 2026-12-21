"""Clicks, typing and scrolling must leave the user's pointer alone. No Claude, nothing is sent.
Run: python -m tests.own_arrow"""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shauryafall.control import Control, ControlError, u32

PAGE = """<title>Fall Page</title><style>body{font:20px sans-serif}</style>
<button onclick="document.title='Fall Page PRESSED'">Press me</button>
<a href="#x" onclick="document.title='Fall Page LINKED'"><b>A link</b></a>
<input aria-label="Search box" oninput="document.title='Fall Page typed '+this.value">
<div id=l></div><script>for(let i=0;i<200;i++)l.innerHTML+='<p>Line '+i+'</p>';
onscroll=()=>document.title='Fall Page SCROLLED'</script>"""
tmp = Path(tempfile.mkdtemp())
(tmp / "p.html").write_text(PAGE, "utf-8")
out = tmp / "out.txt"
moves, watching, current, bad = [], True, "", []


def spy():
    """SetCursorPos is the only way this app moves the pointer, so count calls to it."""
    real = u32.SetCursorPos

    class U:
        def __getattr__(self, n):
            return getattr(u32, n)

        @staticmethod
        def SetCursorPos(x, y):
            moves.append(current)
            return real(x, y)
    import shauryafall.control as m
    m.u32 = U()


pool = ThreadPoolExecutor(1)
c = Control(threading.Event(), lambda: True)
run = lambda f, *a: pool.submit(f, *a).result(30)
run(c.start)
spy()


def find(name):
    run(c.look)
    return next(i for i, e in c.els.items() if e.name == name)


def step(label, fn, check):
    global current
    current = label
    n = len(moves)
    fn()
    end = time.time() + 3
    while not check() and time.time() < end:
        time.sleep(0.1)
    ok = bool(check())
    print(f"{'ok  ' if ok else 'FAIL'} {label:34} pointer {'moved' if len(moves) > n else 'untouched'}", flush=True)
    if not ok or len(moves) > n:
        bad.append(label)


click = lambda name: run(c.click, run(c.resolve, find(name)))
title = lambda: next((t for _, t in c.windows() if t.startswith("Fall Page")), "")
fx = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fixture.py")), str(out)])
edge = None
try:
    time.sleep(2.5)
    run(c.focus_window, "Fall Fixture")
    step("app: focus a text box", lambda: click("Name"), lambda: run(c.focus_label) == "Name")
    run(c.type, "Shaurya")
    step("app: press a button", lambda: click("Greet"), lambda: out.exists() and out.read_text() == "Hello Shaurya")
    try:
        click("Password")
        bad.append("password was not refused")
    except ControlError:
        print("ok   app: password box refused")
    fx.kill()
    exe = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                           r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
    edge = subprocess.Popen([exe, f"--app={(tmp / 'p.html').as_uri()}", f"--user-data-dir={tmp / 'edge'}",
                             "--guest", "--no-first-run", "--window-size=900,700"])
    time.sleep(5)
    run(c.focus_window, "Fall Page")
    run(c.look)
    time.sleep(1.5)                      # the browser builds its control list on first request
    step("web: press a button", lambda: click("Press me"), lambda: "PRESSED" in title())

    def by_point():
        e = c.els[find("A link")]
        x, y = c._to_img(*c._mid(e.rect))
        run(c.click, run(c.resolve, None, x, y))
    step("web: click a link by its place", by_point, lambda: "LINKED" in title())
    step("web: focus a text box", lambda: click("Search box"), lambda: run(c.focus_label) == "Search box")
    step("web: type", lambda: run(c.type, "lofi"), lambda: "typed lofi" in title())

    def wheel():
        e = c.els[find("Search box")]
        x, y = c._to_img(e.rect[0], e.rect[3] + 200)
        run(c.scroll, run(c.resolve, None, x, y), "down", 5)
    step("web: scroll", wheel, lambda: "SCROLLED" in title())
finally:
    fx.kill()
    if edge:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(edge.pid)], capture_output=True)
    time.sleep(0.5)
    shutil.rmtree(tmp, ignore_errors=True)
print("PASS" if not bad else f"FAIL: {bad}")
