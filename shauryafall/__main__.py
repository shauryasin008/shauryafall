import ctypes
import sys
import threading
import time
from concurrent.futures import Future
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QLockFile, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from .brain import Brain
from .chat import Chat
from .config import HOME, Settings
from .control import Control
from .server import Server
from .ui import Arrow, Pill, paint_logo
from .voice import Voice

u32 = ctypes.windll.user32
CONSENT = ("While it works on a request, Shaurya Fall sends pictures of your main screen, the names of the "
           "buttons on it and your request to Claude (Anthropic), using your own Claude sign-in. That can "
           "include anything visible, so close private windows first.\n\nYour voice is turned into text on "
           "this PC. The recording is not sent.\n\nPress Esc twice at any time to stop.\n\nIs that OK?")


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, fn):
        super().__init__()
        self.fn, self.name = fn, None
        for mods, name in ((2, "Ctrl+Space"), (6, "Ctrl+Shift+Space")):
            if u32.RegisterHotKey(None, 1, mods | 0x4000, 0x20):
                self.name = name
                break

    def nativeEventFilter(self, kind, msg):
        if kind == b"windows_generic_MSG" and wintypes.MSG.from_address(int(msg)).message == 0x0312:
            self.fn()
        return False, 0


class App(QObject):
    # Signals carry calls from worker threads to the window thread.
    s_state = Signal(str, str)
    s_fly = Signal(int, int, str)
    s_ping = Signal()
    s_ask = Signal(object, str, str)
    s_level = Signal(float)
    s_heard = Signal(str)
    s_done = Signal(str, bool)

    def __init__(self, qt):
        super().__init__()
        self.qt, self.s = qt, Settings()
        self.pill, self.arrow, self.box = Pill(), Arrow(), Chat()
        self.stop_flag = threading.Event()
        self.control = Control(self.stop_flag, lambda: self.s["front_window_only"])
        self.server = Server(self.control, self, self.s)
        self.server.start()
        self.brain = Brain(self.server, self.s, lambda t: self.s_state.emit("working", t), self.s_done.emit)
        self.voice = Voice(self.s, self.s_level.emit)
        self.asking, self.talking, self.escs, self.tts, self.t0 = None, False, [], None, 0.0

        self.s_state.connect(self._state)
        self.s_fly.connect(self._fly)
        self.s_ping.connect(self.arrow.ping)
        self.s_ask.connect(self._ask)
        self.s_level.connect(self.pill.level)
        self.s_heard.connect(self._heard)
        self.s_done.connect(self._done)
        self.pill.clicked.connect(lambda: self.box.toggle(self.pill))
        self.pill.menu.connect(self._popup)
        self.pill.answered.connect(self._answer)
        self.box.sent.connect(self.run)
        self.rest = self._timer(lambda: self.pill.set("idle"), once=True)
        self.ask_timer = self._timer(lambda: self._answer(False), once=True)
        self.hot = Hotkey(self._down)
        qt.installNativeEventFilter(self.hot)
        self._timer(self._poll).start(25)

        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        paint_logo(p, 9, 4, 54)
        p.end()
        qt.setWindowIcon(QIcon(pm))
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._fill_menu)
        self._fill_menu()
        self.tray = QSystemTrayIcon(QIcon(pm), self)
        self.tray.setToolTip("Shaurya Fall")
        self.tray.setContextMenu(self.menu)
        self.tray.show()
        threading.Thread(target=self._warm, daemon=True).start()
        QTimer.singleShot(300, self._hello)

    def _timer(self, fn, once=False):
        t = QTimer(self)
        t.setSingleShot(once)
        t.timeout.connect(fn)
        return t

    def _warm(self):
        try:
            self.voice.load()
        except Exception as e:
            self.s_state.emit("error", f"Speech model did not load: {e}")

    def _hello(self):
        if not self.s["consent"]:
            if QMessageBox.question(None, "Shaurya Fall", CONSENT) != QMessageBox.Yes:
                return self.quit()
            self.s.put("consent", True)
        k = self.hot.name
        self.pill.set("done", f"Hold {k} and talk. Click me to chat." if k else "Click me to chat.")
        self.rest.start(6000)
        threading.Thread(target=self._warm_brain, daemon=True).start()

    def _warm_brain(self):
        try:
            self.brain.warm()
        except Exception as e:
            self.s_state.emit("error", str(e))

    # ---- called from the tool server's threads ---------------------------
    def state(self, name, text):
        self.s_state.emit(name, text)

    def fly(self, x, y, label):
        self.s_fly.emit(x, y, label)
        self.s_state.emit("working", label)

    def ping(self):
        self.s_ping.emit()

    def ask(self, what, why, title) -> Future:
        f = Future()
        f.set_running_or_notify_cancel()
        self.s_ask.emit(f, what, f"Needs your OK: {why}" + (f" in {title}" if title else ""))
        return f

    # ---- window thread ---------------------------------------------------
    def _state(self, name, text):
        if not self.asking and not self.talking:
            self.rest.stop()
            self.pill.set(name, text)
            if name == "error":
                self.rest.start(8000)

    def _fly(self, x, y, label):
        self.arrow.fly(x, y, label, self.pill.geometry().center())

    def _ask(self, fut, what, why):
        self._answer(False)
        if self.stop_flag.is_set():
            return fut.set_result(False)
        self.asking = fut
        self.rest.stop()
        self.pill.set("confirm", what, why)
        self.ask_timer.start(60000)

    def _answer(self, yes):
        f, self.asking = self.asking, None
        self.ask_timer.stop()
        if f:
            f.set_result(yes)
            self.pill.set("working", "OK" if yes else "Cancelled")

    def _down(self):
        if self.talking or not self.s["consent"]:
            return
        self._answer(False)
        if self.tts:
            self.tts.stop()
        try:
            self.voice.start()
        except Exception as e:
            return self._state("error", f"Microphone: {e}")
        self.talking, self.t0 = True, time.time()
        self.rest.stop()
        self.pill.set("listening")

    def _poll(self):
        if self.talking and not u32.GetAsyncKeyState(0x20) & 0x8000:
            self.talking = False
            audio = self.voice.stop()
            if time.time() - self.t0 < 0.3:       # a tap opens the type box
                self.pill.set("idle")
                self.box.open_at(self.pill)
            else:
                self.pill.set("thinking", "Got it")
                threading.Thread(target=self._transcribe, args=(audio,), daemon=True).start()
        if u32.GetAsyncKeyState(0x1B) & 1 and time.time() - self.control.last_esc > 0.4:
            now = time.time()
            self.escs = [t for t in self.escs if now - t < 1] + [now]
            if len(self.escs) >= 2:
                self.escs = []
                self.halt()

    def _transcribe(self, audio):
        try:
            self.s_heard.emit(self.voice.text(audio))
        except Exception as e:
            self.s_state.emit("error", f"Could not hear that: {e}")

    def _heard(self, text):
        if text:
            self.run(text)
        else:
            self._state("error", "I didn't catch that. Try again.")

    def run(self, text):
        if text.lower().strip(" .!।") in ("stop", "cancel", "ruko", "बंद करो", "रुको"):
            return self.halt()
        self.box.close_()
        self.box.add(text, "you")
        self._state("thinking", text)
        self.arrow.begin(self.pill.geometry().center())
        threading.Thread(target=self._send, args=(text,), daemon=True).start()

    def _send(self, text):
        try:
            self.brain.send(text)
        except Exception as e:
            self.s_state.emit("error", str(e))

    def halt(self):
        self.stop_flag.set()
        self._answer(False)
        if self.tts:
            self.tts.stop()
        threading.Thread(target=self.brain.interrupt, daemon=True).start()
        self.arrow.rest(0)
        self.pill.set("done", "Stopped")
        self.rest.start(1800)

    def _done(self, text, bad):
        if self.stop_flag.is_set() or self.talking:
            return
        text = text or "Done."
        self.arrow.rest()
        self.box.add(text, "bad" if bad else "it")
        self.pill.set("error" if bad else "done", "That didn't work" if bad else "Done")
        self.rest.start(2500)
        self.box.peek(self.pill, max(6000, min(20000, len(text) * 90)))
        if self.s["speak"] and not bad:
            if not self.tts:
                from PySide6.QtTextToSpeech import QTextToSpeech
                self.tts = QTextToSpeech(self)
            self.tts.say(text)

    def _popup(self, at):
        self.menu.popup(at)

    def _fill_menu(self):
        m = self.menu
        m.clear()

        def toggle(menu, label, on, fn):
            a = menu.addAction(label)
            a.setCheckable(True)
            a.setChecked(on)
            a.triggered.connect(fn)
        toggle(m, "Only show me, never click", self.s["mode"] == "show",
               lambda on: self.s.put("mode", "show" if on else "do"))
        toggle(m, "Share only the window in front", self.s["front_window_only"],
               lambda on: self.s.put("front_window_only", on))
        toggle(m, "Speak replies", self.s["speak"], lambda on: self.s.put("speak", on))
        sub = m.addMenu("Claude model")
        for name, label in (("haiku", "Haiku: fastest"), ("sonnet", "Sonnet: balanced"), ("opus", "Opus: smartest")):
            toggle(sub, label, self.s["model"] == name, lambda _=0, n=name: self._model(n))
        m.addSeparator()
        m.addAction("Forget this conversation", self._forget)
        m.addAction("Quit", self.quit)

    def _model(self, name):
        self.s.put("model", name)
        self._forget()

    def _forget(self):
        self.stop_flag.set()
        self._answer(False)
        self.brain.reset()
        self.box.clear()
        self.pill.set("done", "Fresh start")
        self.rest.start(1500)

    def quit(self):
        self.stop_flag.set()
        self._answer(False)
        self.brain.reset()
        self.qt.quit()


def selftest():
    """Check every part of the packaged app without touching the screen. Writes app.log."""
    import numpy as np
    s = Settings()
    c = Control(threading.Event())
    srv = Server(c, None, s)
    srv.start()
    print("controls ready, windows:", len(c.windows()), "| controls read:", len(srv.pool.submit(c.look).result(20)[1]))
    v = Voice(s, lambda _: None)
    v.text(np.random.default_rng(0).normal(0, 0.05, 32000).astype("float32"))
    v.start()
    time.sleep(0.4)
    print("speech model ready, mic samples:", len(v.stop()))
    done, res = threading.Event(), []
    b = Brain(srv, s, lambda t: None, lambda t, bad: (res.extend((t, bad)), done.set()))
    b.send("Reply with the single word ready. Use no tools.")
    done.wait(40)
    print("claude:", res, b.info.get("mcp_servers"), "key:", b.info.get("apiKeySource"))
    b.reset()
    ok = bool(res) and "ready" in res[0].lower() and not res[1]
    print("SELFTEST", "PASS" if ok else "FAIL", flush=True)
    return 0 if ok else 1


def main():
    HOME.mkdir(parents=True, exist_ok=True)
    if sys.stderr is None or sys.stdout is None:      # a windowed app has no console
        sys.stdout = sys.stderr = open(HOME / "app.log", "w", encoding="utf-8", buffering=1)
    if "--selftest" in sys.argv:
        return selftest()
    qt = QApplication(sys.argv)
    qt.setQuitOnLastWindowClosed(False)
    lock = QLockFile(str(HOME / "app.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "Shaurya Fall", "Shaurya Fall is already running.")
        return 0
    app = App(qt)  # noqa: F841
    return qt.exec()


if __name__ == "__main__":
    sys.exit(main())
