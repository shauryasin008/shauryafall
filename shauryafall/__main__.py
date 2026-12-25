import ctypes
import os
import re
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QLockFile, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import away, dictate, learned, quick
from .brain import HEARD, Brain
from .chat import Chat
from .codex import CodexBrain
from .config import HOME, Settings
from .control import Control, shows
from .models import EFFORTS, MODELS, effort_name, model_name
from .nvidia import NvidiaBrain
from .safety import needs_yes
from .private import is_private
from .server import Server, write_note
from .setup import Setup, choose
from .ui import Arrow, Pill, paint_logo
from .voice import Voice

u32 = ctypes.windll.user32
# "रुक जा, stop stop भाई" is a stop; "stop the video" is a request.
_STOP = r"stop|cancel|ruko|ruk ja(?:o|iye)?|ruk|स्टॉप|स्टाप|रुको|रुक जाओ|रुक जा(?:इए)?|रुक"
_SLOW = r"bas|बस|band karo|बंद करो|chup|चुप(?: हो जा(?:ओ)?)?"          # these also begin ordinary sentences
_FILL = r"अरे|ओए|भाई|यार|प्लीज़?|अब|ना|hey|bro|please|it|now|karo|करो|kar|कर|दो|do"


def _stops(words):
    return re.compile(rf"(?:(?:{_FILL}) )*(?:{words})(?: (?:{words}|{_FILL}))*", re.I)


STOP, STOP_NOW = _stops(f"{_STOP}|{_SLOW}"), _stops(_STOP)      # STOP_NOW is safe on half a sentence


def is_stop(text, pattern=STOP):
    return bool(pattern.fullmatch(" ".join(re.sub(r"[.,!?।\"'…-]+", " ", text.lower()).split())))
# What Whisper tends to write down for noise and music.
NOISE = {"you", "thank you", "thanks", "thanks for watching", "thank you for watching", "bye", "music", "okay", "hmm", "um"}
MINE = "(own voice) "          # after HEARD: the voice was checked and is the user's
NUDGE = ("You did nothing with that last part, but it was the user's own voice and sounds like a request to you. If it is, do it now, or ask "
         "in one short sentence for what is missing. If it was said to another person, reply IGNORE.")
CONSENT = ("While it works on a request, Shaurya Fall sends pictures of your main screen, the names of the "
           "buttons on it and your request to Claude (Anthropic), using your own Claude sign-in. That can "
           "include anything visible, so close private windows first.\n\nYour voice is turned into text on "
           "this PC. The recording is not sent.\n\nPress Esc twice at any time to stop.\n\nIs that OK?")


def without_done(text):
    """Drop the word "done" around a reply. What is left is worth showing; nothing left means it just worked."""
    text = re.sub(r"\s*\bDONE\b[.!]*\s*$", "", text.strip())
    return re.sub(r"^done\b[\s.!:,\u2013\u2014-]*", "", text, flags=re.I).strip()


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
    s_done = Signal(str, str, bool, int)
    s_over = Signal(str)
    s_part = Signal(str)
    s_learned = Signal(str)
    s_chat = Signal(str)
    s_tell = Signal(str)

    def __init__(self, qt, settings=None, engine="claude"):
        super().__init__()
        self.qt, self.s, self.engine = qt, settings or Settings(), engine
        self.who = {"nvidia": "NVIDIA", "chatgpt": "ChatGPT"}.get(engine, "Claude")
        self.pill, self.arrow, self.box = Pill(), Arrow(), Chat()
        self.stop_flag = threading.Event()
        self.control = Control(self.stop_flag, lambda: self.s["front_window_only"])
        self.server = Server(self.control, self, self.s)
        self.server.start()
        self.brain = {"nvidia": NvidiaBrain, "chatgpt": CodexBrain}.get(engine, Brain)(self.server, self.s, self._says, self._finished)
        self.voice = Voice(self.s, self.s_level.emit)
        self.sender = ThreadPoolExecutor(1)
        self.asking, self.talking, self.chat_looking, self.escs, self.tts, self.t0 = None, False, False, [], None, 0.0

        self.s_state.connect(self._state)
        self.s_fly.connect(self._fly)
        self.s_ping.connect(self.arrow.ping)
        self.s_ask.connect(self._ask)
        self.s_level.connect(self.pill.level)
        self.s_heard.connect(self._heard)
        self.s_done.connect(self._done)
        self.pill.clicked.connect(lambda: self.s["show_chat"] and self.box.toggle(self.pill))
        self.pill.menu.connect(self._popup)
        self.pill.answered.connect(self._answer)
        self.pill.mic.connect(self._toggle_mic)
        self.s_over.connect(self._over)
        self.s_part.connect(self._part)
        self.s_learned.connect(self._learned)
        self.learning = 0
        self.s_chat.connect(self._chat)
        self.s_tell.connect(self._tell)
        self.chat_timer = self._timer(self._chat_tick)
        self.opened, self.opened_at, self.cutter = [], {}, quick.Cutter()
        self.dictation = dictate.Dictation()
        self.aside, self.asked_at, self.nudged = [], 0.0, True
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
        first = not (HOME / "models").exists()
        try:
            if first:
                time.sleep(0.8)
                self.s_state.emit("thinking", "Setting up speech, one time (500 MB). You can already type.")
            self.voice.load()
            self.control.load_apps()             # so "open X" needs no model
            if first and not self.brain.busy:
                self.s_state.emit("ready", "")
        except Exception as e:
            self.s_state.emit("error", f"Speech model did not load: {e}")

    def _hello(self):
        if not self.s["consent"]:
            if QMessageBox.question(None, "Shaurya Fall", CONSENT) != QMessageBox.Yes:
                return self.quit()
            self.s.put("consent", True)
        self._welcome()
        threading.Thread(target=self._warm_brain, daemon=True).start()

    def _welcome(self):
        k = self.hot.name
        self.pill.set("done", f"Turn on the mic, or hold {k}." if k else "Turn on the mic to start.")
        self.rest.start(6000)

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

    def chat(self, name):
        self.s_chat.emit(name)

    def tell(self, text):
        self.s_tell.emit(text)

    # ---- window thread ---------------------------------------------------
    def _state(self, name, text):
        if name == "ready":
            return self._welcome()
        if self.voice.hearing and name in ("thinking", "working"):
            return                    # with the mic on the pill only shows that it hears you; the work stays out of sight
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
            self.pill.set("idle") if self.voice.hearing else self.pill.set("working", "OK" if yes else "Cancelled")

    def _down(self):
        if self.talking or self.learning or not self.s["consent"]:
            return
        self._answer(False)
        if self.tts:
            self.tts.stop()
        self.voice.paused = True
        try:
            self.voice.start()
        except Exception as e:
            self.voice.paused = False
            return self._state("error", f"Microphone: {e}")
        self.talking, self.t0 = True, time.time()
        self.rest.stop()
        self.pill.set("listening")

    def _poll(self):
        if self.talking and not u32.GetAsyncKeyState(0x20) & 0x8000:
            self.talking = False
            audio = self.voice.stop()
            self.voice.paused = False
            if time.time() - self.t0 < 0.3:       # a tap opens the type box
                self.pill.set("idle")
                if self.s["show_chat"]:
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

    # ---- answering a chat while the user is busy
    def _chat(self, name):
        if name:
            self.server.seen = None              # look at once: a message may be waiting
            self.chat_timer.start(away.EVERY)
            self.pill.set("done", f"Your AI assistant is answering {name}. Esc twice stops it.")
        else:
            self._chat_end()
            self.pill.set("done", "I stopped answering the chat.")
        self.rest.start(5000)

    def _chat_end(self):
        self.chat_timer.stop()
        self.server.chat = None

    def _chat_tick(self):
        c = self.server.chat
        if not c:
            return self.chat_timer.stop()
        if time.time() - c.since > away.LONGEST:
            self._chat_end()
            return self._tell("Ek ghanta ho gaya. Maine chat ka reply karna band kar diya.")
        if self.brain.busy or self.talking or self.asking or self.chat_looking:
            return
        self.chat_looking = True

        def work():
            try:
                if self.server.pool.submit(self.server.news).result(20) and self.server.chat is c and not self.brain.busy:
                    self.sender.submit(self._send, away.TASK.format(name=c.name)).result(30)
            except Exception as e:
                print("chat:", type(e).__name__, flush=True)
            finally:
                self.chat_looking = False
        threading.Thread(target=work, daemon=True).start()

    def _tell(self, text):
        """Out loud only while the mic is on. Otherwise it waits in the Important list, never anything about a private person."""
        if self.s["speak"]:
            self._say(text)
        elif not is_private(text, self.server.chat.name if self.server.chat else ""):
            self.server.pool.submit(write_note, "task", text, "", self.control, False)
        self.pill.set("done", text)
        self.rest.start(max(5000, min(20000, len(text) * 90)))

    def _say(self, text):
        if not self.tts:
            from PySide6.QtTextToSpeech import QTextToSpeech
            self.tts = QTextToSpeech(self)
        self.tts.say(text)

    # ---- knowing the user's voice
    def _learn(self):
        if self.learning or self.talking:
            return
        self.voice.paused = True
        try:
            self.voice.start()
        except Exception as e:
            self.voice.paused = False
            return self._state("error", f"Microphone: {e}")
        self.rest.stop()
        self.learning = 15
        self._learn_tick()

    def _learn_tick(self):
        if self.learning:
            self.pill.set("working", f"Keep talking, about anything: {self.learning}")
            self.learning -= 1
            return QTimer.singleShot(1000, self._learn_tick)
        audio = self.voice.stop()
        self.voice.paused = False
        self.pill.set("thinking", "Learning your voice")

        def work():
            try:
                self.voice.who.learn(audio)
                self.s_learned.emit("")
            except ValueError as e:
                self.s_learned.emit(str(e))
            except Exception as e:
                self.s_learned.emit(f"Could not learn your voice: {e}")
        threading.Thread(target=work, daemon=True).start()

    def _learned(self, problem):
        if not problem:
            self.s.put("only_me", True)
        self.pill.set("error" if problem else "done", problem or "Got it. I listen only to you now.")
        self.rest.start(5000)

    def _forget_voice(self):
        self.voice.who.forget()
        self.s.put("only_me", False)

    # ---- always listening
    def _toggle_mic(self):
        if self.voice.hearing:
            self.voice.unlisten()
            self.pill.on = False
            self.arrow.stay = False
            self.arrow.rest(0)
            note = "Mic off"
        else:
            try:
                self.voice.listen(self.s_over.emit, lambda m: self.s_state.emit("error", m), self.s_part.emit)
            except Exception as e:
                return self._state("error", f"Microphone: {e}")
            self.pill.on = True
            self.arrow.stay = True
            self.arrow.begin(self.pill.geometry().center())
            note = "Listening. Just talk."
            if not self.s.get("mic_note"):
                self.s.put("mic_note", True)
                self.box.add("The mic is on until you turn it off. Everything I hear is turned into text on this PC, "
                             f"and the text goes to {self.who}, videos and other people included. Each one uses a little "
                             "of your plan.", "it")
                if self.s["show_chat"]:
                    self.box.peek(self.pill, 14000)
                else:
                    note = f"Mic on. All speech near it goes to {self.who} as text."
        if not self.brain.busy:
            self.pill.set("done", note)
            self.rest.start(max(1600, len(note) * 80))

    def _part(self, text, more=True):
        """Half a sentence: open what it already names, and give Claude each part that is settled."""
        if self.voice.hearing and is_stop(text, STOP_NOW):       # do not wait for the pause
            if self.brain.busy:
                self.halt()
            return
        if not self.voice.hearing or self.s["mode"] == "show" or (self.tts and self.tts.state() == self.tts.State.Speaking):
            return
        if more and self._dictate(text, False):
            return
        names = quick.to_open(text)
        for n in names:
            if n == "browser" and len(names) > 1:
                continue                         # the site brings the browser with it
            if n in self.opened or time.time() - self.opened_at.get(n, 0) < 20:
                continue
            self.opened.append(n)
            self.opened_at[n] = time.time()
            print(f"{time.strftime('%X')} QUICK {n}", flush=True)
            threading.Thread(target=self._open_now, args=(n,), daemon=True).start()     # not behind Claude's own steps
        if more and (got := self.cutter.part(text)) and not self._direct(got):
            self._hand_over(got)

    def _dictate(self, text, final):
        """Words to be typed exactly go straight to the cursor. True when this speech was taken."""
        if final and self.dictation.on and is_stop(text):
            self.dictation.off()
            self.pill.set("done", "Typing stopped.")
            self.rest.start(1500)
            return True
        got = self.dictation.feed(text, final, may_start=not (self.brain.busy or self.server.chat))
        if got is None:
            return False
        words, note = got
        if words and not self.brain.busy:
            self.stop_flag.clear()
            self.server.pool.submit(self._type_said, words)     # the hands thread keeps the order
        if note:
            self.pill.set("done", note)
            self.rest.start(4000)
        return True

    def _press_said(self, keys, times):
        try:
            _, exe, title = self.control.front()
            if why := needs_yes("press", exe=exe, title=title, keys=keys, label=self.control.focus_label()):
                return self.s_state.emit("error", f"I do not press that by voice here ({why}).")
            self.control.press(keys, times)
        except Exception as e:
            self.s_state.emit("error", str(e))

    def _type_said(self, words):
        try:
            _, exe, title = self.control.front()
            why = needs_yes("type", exe=exe, title=title, label=self.control.focus_label(), text=words)
            if why:
                return self.s_state.emit("error", f"I do not type by voice here ({why}).")
            self.control.type(words)
        except Exception as e:
            self.s_state.emit("error", str(e))

    def _hand_over(self, text):
        """Requests go to Claude at once. Other talk waits and goes in one piece, so it costs one request and not twenty."""
        now = time.time()
        if quick.order(text):
            self.asked_at, self.nudged = now, len(text.split()) < 3
        elif not (self.opened or self.brain.busy or self.server.chat or now - self.asked_at < 45):
            self.aside = [x for x in self.aside if now - x[0] < 600] + [(now, text)]
            print(f"{time.strftime('%X')} HELD, {len(text.split())} words", flush=True)
            if sum(len(x[1].split()) for x in self.aside) < 80:
                return
            text, self.aside, self.nudged = " ".join(x[1] for x in self.aside), [], True
        if self.opened:
            text += f" (already opened: {', '.join(self.opened)})"
            self.opened = []
        print(f"{time.strftime('%X')} PART, {len(text.split())} words", flush=True)
        self.run(text, heard=True)

    def _direct(self, text):
        """An order clear enough to need no model: open an app, search, or a usual next step. True when done here."""
        if self.brain.busy or self.server.chat or self.s["mode"] == "show":
            return False
        if app := quick.open_app(text, self.control.apps):
            self.opened.append(app)
            job, what = (self.control.open, app), "open"
        else:
            title = self.control.front_title()
            if not (step := quick.next_step(text, title) or quick.search(text, title)):
                return False
            job, what = (self._go, *step), "next"
        print(f"{time.strftime('%X')} DIRECT {what}", flush=True)       # never what was searched for
        self.stop_flag.clear()
        self.server.pool.submit(*job)
        return True

    def _go(self, site, url):
        """Take the tab in front to another page of the same site. No new tab."""
        try:
            if not shows(self.control.front()[2], site):
                return
            self.control.press("ctrl+l")
            time.sleep(0.15)
            self.control.type(url + "\n")
        except Exception as e:
            print("next step:", type(e).__name__, flush=True)

    def _open_now(self, name):
        try:
            if name in self.control.front_title().lower():
                return                           # already looking at it
            # on the hands thread, which may search the browser's tabs
            self.server.pool.submit(self.control.open, quick.target(name) or "browser").result(30)
        except Exception as e:
            print("quick open:", type(e).__name__, flush=True)

    def _over(self, text):
        """Something the open microphone picked up."""
        plain = text.lower().strip(" .,!?।\"'")
        if self.asking and self.voice.hearing and self.s["only_me"] and self.voice.who.known():     # a yes by voice, the user's only
            if quick.YES.fullmatch(text.strip()) or quick.NO.fullmatch(text.strip()):
                self.cutter.final(text)
                return self._answer(bool(quick.YES.fullmatch(text.strip())))
        if not self.voice.hearing or len(plain) < 2 or plain in NOISE:
            return
        if self.s["mode"] != "show" and not (self.tts and self.tts.state() == self.tts.State.Speaking) and self._dictate(text, True):
            self.cutter.final(text)
            return
        if is_stop(text):                  # works even while it is talking
            self.cutter.final(text)
            if self.brain.busy or self.server.chat or (self.tts and self.tts.state() == self.tts.State.Speaking):
                self.halt()
            return
        if self.tts and self.tts.state() == self.tts.State.Speaking:
            return
        if not self.brain.busy and not self.server.chat and self.s["mode"] != "show" and (keys := quick.instant(text)):
            print(f"{time.strftime('%X')} INSTANT {keys}", flush=True)
            self.cutter.final(text)
            self.stop_flag.clear()
            times = 3 if keys.startswith("volume") else 1
            self.server.pool.submit(self._press_said, keys, times)
            return
        if self._direct(text):
            self.cutter.final(text)
            return
        self._part(text, more=False)
        if rest := self.cutter.final(text):
            self._hand_over(rest)

    def _says(self, text):
        if text.strip(" .!").upper() not in ("IGNORE", "DONE"):
            self.s_state.emit("working", text)

    def _finished(self, task, reply, bad, left):
        if reply is not None:
            self.s_done.emit(task, reply, bad, left)

    def run(self, text, heard=False):
        if is_stop(text):
            return self.halt()
        self.box.close_()
        if not heard and not is_private(text):                 # overheard speech shows up once Claude says it was for it
            self.box.add(text, "you")
        if self.brain.busy:
            self._state("working", f"Next: {text}")
        else:
            self._state("thinking", text)
            if not heard:
                self.arrow.begin(self.pill.geometry().center())
        # One sender thread, so tasks start in the order they were given.
        self.sender.submit(self._send, HEARD + (MINE if self.s["only_me"] else "") + text if heard else text)

    def _send(self, text):
        try:
            self.brain.send(text)
        except Exception as e:
            self.s_state.emit("error", str(e))

    def halt(self):
        self.stop_flag.set()
        self._chat_end()
        self._answer(False)
        if self.tts:
            self.tts.stop()
        self.sender.submit(self.brain.interrupt)
        self.arrow.rest(0)
        self.pill.set("done", "Stopped")
        self.rest.start(1800)

    def _done(self, task, text, bad, left):
        if task.startswith(away.WATCH):          # nothing of a private chat goes to the log or the chat panel
            if bad:
                self._chat_end()
                self._tell("Chat ka reply karte waqt problem aayi, isliye maine band kar diya.")
            elif not self.voice.hearing and not self.talking and self.pill.state in ("thinking", "working"):
                self.pill.set("idle")
            return
        print(f"{time.strftime('%X')} TASK {'failed' if bad else 'done'}", flush=True)      # what was said never goes to the log
        hush = is_private(task, text)
        heard = task.startswith(HEARD)
        if (heard and not bad and not left and not self.nudged and self.s["only_me"] and not getattr(self.brain, "steps", 1)
                and text.strip(" .").upper() in ("IGNORE", "DONE", "")):
            self.nudged = True                   # once for each request
            print(f"{time.strftime('%X')} NUDGE", flush=True)
            return self.run(NUDGE, heard=True)
        if heard and text.strip(" .").upper() == "IGNORE":
            if not left and not self.talking:
                self.arrow.rest()
                self.pill.set("idle")
            return
        text = without_done(text)
        quiet = not bad and not text
        text = "Done." if quiet else text
        if heard and not hush:
            self.box.add(task[len(HEARD):].replace(MINE, ""), "you")
        if not hush:
            self.box.add(text, "bad" if bad else "it")
        if self.s["speak"] and not bad and not quiet:
            self._say(text)
        if self.talking:
            return
        if left:                      # keep the chat out of the way of the next task
            self._state("working", "Next task" if quiet else text)
            return
        self.arrow.rest()
        if quiet:                     # it just worked: say nothing and be ready for the next request
            return self.pill.set("idle")
        self.pill.set("error" if bad else "done", " ".join(text.split()))
        self.rest.start(max(3000, min(9000, len(text) * 70)))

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
        toggle(m, "Always listen", self.voice.hearing, lambda _=0: self._toggle_mic())
        if self.voice.who.known():
            toggle(m, "Listen only to my voice", self.s["only_me"], lambda on: self.s.put("only_me", on))
            m.addAction("Learn my voice again (15 seconds)", self._learn)
            m.addAction("Forget my voice", self._forget_voice)
        else:
            m.addAction("Learn my voice (15 seconds)", self._learn)
        if self.server.chat:
            m.addAction(f"Stop answering {self.server.chat.name}", lambda: self._chat(""))
        toggle(m, "Only show me, never click", self.s["mode"] == "show",
               lambda on: self.s.put("mode", "show" if on else "do"))
        toggle(m, "Share only the window in front", self.s["front_window_only"],
               lambda on: self.s.put("front_window_only", on))
        toggle(m, "Ask only for private or risky things", self.s["ask_less"], lambda on: self.s.put("ask_less", on))
        m.addAction("Hide chat panel" if self.s["show_chat"] else "Show chat panel", self._chat_onoff)
        toggle(m, "Speak replies", self.s["speak"], lambda on: self.s.put("speak", on))
        if self.engine == "nvidia":
            m.addAction("Change NVIDIA key", lambda: Setup().exec())
        elif self.engine == "chatgpt":
            self._effort_menu(m, toggle)
        else:
            now = self.s["model"]
            sub, last = m.addMenu(f"Claude model: {model_name(now)}"), None
            for name, label, family in MODELS:
                if family != last:
                    sub.addSection(family)
                    head = sub.addAction(family)       # Windows does not draw section titles
                    head.setEnabled(False)
                    last = family
                toggle(sub, label, now == name, lambda _=0, n=name: self._choose("model", n))
            self._effort_menu(m, toggle)
        m.addAction("Switch AI: Claude, ChatGPT or NVIDIA…", self._switch_engine)
        m.addSeparator()
        m.addAction("People: names on each app…", self._people)
        m.addAction("What I have learned from you…", self._lessons)
        m.addAction("Open my training folder", lambda: os.startfile(learned.folder()))
        m.addAction("Forget this conversation", self._forget)
        m.addAction("Quit", self.quit)

    def _effort_menu(self, m, toggle):
        sub = m.addMenu("Effort: " + effort_name(self.s["effort"]))
        for name, label in EFFORTS:
            toggle(sub, label, self.s["effort"] == name, lambda _=0, n=name: self._choose("effort", n))

    def _switch_engine(self):
        """Ask again which AI to use, the next time the app starts."""
        self.s.put("engine", None)
        self.s.put("consent", False)
        self.pill.set("done", "Quit and open me again to choose")
        self.rest.start(5000)

    def _chat_onoff(self):
        self.s.put("show_chat", not self.s["show_chat"])
        self.box.close_()

    def _choose(self, key, value):
        """A new model or effort. A task that is running finishes first with the old one."""
        self.s.put(key, value)
        if self.brain.busy:
            return self._state("working", "From the next task on")
        self.pill.set("done", f"{model_name(self.s['model'])}, {effort_name(self.s['effort']).lower()} effort")
        self.rest.start(2500)
        threading.Thread(target=self._warm_brain, daemon=True).start()

    def _people(self):
        from .people_ui import People
        self.people = People(self._people_saved)       # kept, so it is not closed at once
        self.people.show()
        self.people.raise_()
        self.people.activateWindow()

    def _people_saved(self):
        self.brain.fresh = True                        # the next task carries the new names
        self.pill.set("done", "Saved. I will use these names.")
        self.rest.start(2500)

    def _lessons(self):
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getMultiLineText(None, "What I have learned - Shaurya Fall",
                                                 "One rule on each line. Edit or delete any of them.", "\n".join(learned.lessons()))
        if ok:
            learned.save(text.splitlines())
            self.brain.fresh = True

    def _forget(self):
        self.stop_flag.set()
        self._chat_end()
        self._answer(False)
        self.brain.reset()
        self.box.clear()
        self.pill.set("done", "Fresh start")
        self.rest.start(1500)

    def quit(self):
        self.stop_flag.set()
        self._answer(False)
        self.voice.unlisten()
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
    import kaldi_native_fbank  # noqa: F401  (packaged with the app, used to know the user's voice)
    if "--offline" in sys.argv:             # a build machine has no microphone and no key
        import win32crypt  # noqa: F401
        print("SELFTEST PASS (offline)", flush=True)
        return 0
    v.who.load()
    print("voice matching ready:", v.who.vector(np.random.default_rng(0).normal(0, 0.05, 32000).astype("float32")).shape)
    v.start()
    time.sleep(0.4)
    print("speech model ready, mic samples:", len(v.stop()))
    done, res = threading.Event(), []
    b = Brain(srv, s, lambda t: None, lambda _, t, bad, left: (res.extend((t, bad)), done.set()))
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
    settings = Settings()
    engine = choose(settings)
    if not engine:
        return 0
    app = App(qt, settings, engine)  # noqa: F841
    code = qt.exec()
    lock.unlock()
    # Leave at once: worker threads must not outlive the windows they talk to.
    if sys.stdout:
        sys.stdout.flush()
    os._exit(code)


if __name__ == "__main__":
    sys.exit(main())
