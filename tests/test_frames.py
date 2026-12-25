import time

from PIL import Image

from shauryafall.frames import Frames


def test_wait_ends_when_the_screen_settles():
    shades = iter([0, 100, 200])
    f = Frames(lambda: True, take=lambda: Image.new("L", (96, 54), next(shades, 200)), every=0.05)
    start = time.monotonic()
    f.settled(5)
    assert time.monotonic() - start < 1 and f.latest[1].getpixel((0, 0)) == 200


def test_idle_keeps_no_frame():
    f = Frames(lambda: False, take=lambda: 1 / 0, every=0.02)
    time.sleep(0.1)
    assert f.latest == (0, None)


def test_screenshot_goes_to_the_clipboard_not_a_file(monkeypatch):
    import threading

    import win32clipboard

    from shauryafall.control import Control
    put = []
    for name in ("OpenClipboard", "EmptyClipboard", "CloseClipboard"):
        monkeypatch.setattr(win32clipboard, name, lambda *a: None)
    monkeypatch.setattr(win32clipboard, "SetClipboardData", lambda kind, data: put.append((kind, len(data))))
    c = Control(threading.Event())
    monkeypatch.setattr(c, "_tap", lambda vks: put.append("key pressed"))
    c.press("win+printscreen")
    assert len(put) == 1 and put[0][0] == win32clipboard.CF_DIB and put[0][1] > 1000
