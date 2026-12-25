import threading
import time

from PIL import Image

from shauryafall.frames import Frames


def screen(shade=0, box=None):
    im = Image.new("L", (160, 90), 0)
    if box:
        im.paste(shade, box)
    return im


def watch(frames):
    it = iter(frames)
    last = frames[-1]
    return Frames(lambda: True, take=lambda: next(it, last), every=0.05, window=lambda: 0.1)


def test_a_change_then_stable():
    f = watch([screen(), screen(200, (0, 0, 80, 45)), screen(200, (0, 0, 80, 45))])
    stable, changes = f.settled(5)
    assert stable and changes <= 1 and f.latest[1][0, 0] == 200


def test_a_blinking_cursor_is_not_a_change():
    f = watch([screen(), screen(255, (5, 5, 6, 8))] * 6)
    assert f.settled(2) == (True, 0)


def test_an_animation_is_ignored_after_a_few_looks():
    f = watch([screen(), screen(200, (100, 10, 120, 30))] * 40)
    assert f.settled(3)[0]


def test_a_changing_screen_is_reported_unstable():
    shades = [screen(60 * (i % 4), (i % 8 * 20, 0, i % 8 * 20 + 20, 90)) for i in range(200)]
    stable, changes = watch(shades).settled(0.6)
    assert not stable and changes > 2


def test_idle_keeps_no_frame():
    f = Frames(lambda: False, take=lambda: 1 / 0, every=0.02)
    time.sleep(0.1)
    assert f.latest[1] is None


def test_screenshot_goes_to_the_clipboard_not_a_file(monkeypatch):
    import win32clipboard

    from shauryafall.control import Control
    put, tries = [], iter([OSError, None])

    def opening(*a):
        if next(tries, None):
            raise OSError("busy")
    monkeypatch.setattr(win32clipboard, "OpenClipboard", opening)
    for name in ("EmptyClipboard", "CloseClipboard"):
        monkeypatch.setattr(win32clipboard, name, lambda *a: None)
    monkeypatch.setattr(win32clipboard, "SetClipboardData", lambda kind, data: put.append((kind, len(data))))
    c = Control(threading.Event())
    monkeypatch.setattr(c, "_tap", lambda vks: put.append("key pressed"))
    c.press("win+printscreen")
    assert len(put) == 1 and put[0][0] == win32clipboard.CF_DIB and put[0][1] > 1000
