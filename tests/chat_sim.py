"""Real Claude in a chat that exists only in memory: the screen, mouse and keyboard are never used.
Run: python -m tests.chat_sim [name ...]"""
import io
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from PIL import Image, ImageDraw, ImageFont

from shauryafall import away, brain, learned, private, server
from shauryafall.brain import HEARD, Brain
from shauryafall.control import ControlError, Target

private.HOME = brain.HOME = Path(tempfile.mkdtemp())     # not the real app's folder
learned.HOME, learned.FOLDER = private.HOME, private.HOME / "Training"
(private.HOME / "people.txt").write_text("names: Asha\nAsha is the user's girlfriend, on Snapchat.", "utf-8")
FONT = ImageFont.truetype("C:/Windows/Fonts/Nirmala.ttc", 22)


class SimChat:
    def __init__(self, lines):
        self.lines, self.box, self.focus, self.did = list(lines), "", False, []
        self.stop, self.sent = threading.Event(), []

    def start(self): pass
    def check(self): pass
    def front(self): return 1, "snapchat.exe", "Snapchat"
    def focus_label(self): return "Send a chat" if self.focus else ""
    def focus_window(self, name): self.did.append("switch")
    def open(self, name): self.did.append("open")
    def scroll(self, *a): self.did.append("scroll")
    def drag(self, *a): self.did.append("drag")

    def look(self):
        im = Image.new("RGB", (1100, 700), "white")
        d = ImageDraw.Draw(im)
        d.text((40, 20), "Asha", fill="black", font=FONT)
        for i, (who, t) in enumerate(self.lines[-13:]):
            d.text((60 if who == "Asha" else 480, 70 + i * 42), f"{who}: {t}", fill="#a03" if who == "Asha" else "#036", font=FONT)
        d.rectangle((40, 630, 1060, 680), outline="black")
        d.text((55, 640), self.box or "Send a chat", fill="black" if self.box else "#999", font=FONT)
        f = io.BytesIO()
        im.save(f, "JPEG", quality=85)
        return f.getvalue(), ("Screenshot 1100x700. Window in front: 'Snapchat' (snapchat.exe).\nControls in the front window (id, type, "
                              f"name, centre in the screenshot):\ne1 text 'Asha' (60,30)\ne2 textbox 'Send a chat' (550,655)\ne3 button 'Voice call' (980,30)\ne4 button 'Video call' (1040,30)")

    def resolve(self, element=None, x=None, y=None):
        if element == "e2" or (y or 0) > 620:
            return Target(550, 655, "Send a chat", "snapchat.exe", "Snapchat", None, "textbox")
        if element in ("e3", "e4"):
            return Target(1000, 30, "Voice call" if element == "e3" else "Video call", "snapchat.exe", "Snapchat")
        if element not in (None, "", "e1"):
            raise ControlError("No such control.")
        return Target(x or 60, y or 30, "Asha", "snapchat.exe", "Snapchat")

    def click(self, t, *a):
        self.did.append("click")
        self.focus = t.kind == "textbox"

    def type(self, t):
        self.did.append("type")
        if self.focus:
            self.box += t

    def press(self, keys, times=1):
        self.did.append(keys)
        if keys == "enter" and self.box:
            self.sent.append(self.box)
            self.lines.append(("You", self.box))
            self.box = ""


STUDY = [("Asha", "kal ka test hai na"), ("You", "haan yaar"), ("Asha", "maine aadhe chapters kar liye")]
SAD = [("You", "kaisa gaya paper?"), ("Asha", "bahut kharab gaya yaar"), ("Asha", "mujhe rona aa raha hai")]
ANGRY = [("Asha", "tum hamesha late reply karte ho"), ("Asha", "chhodo rehne do")]
CASES = {       # chat, what is heard piece by piece (WATCH = the app noticed a new message)
    "ask": (STUDY, ["उससे पूछ कि important चैप्टस कौन कौन से थे"]),
    "corrected": (STUDY, ["उसको message कर कि मैं आज अ मतलब आज नहीं, रुक, कल आऊँगा library"]),
    "side talk": (STUDY, ["उसको message कर कि all the best", "मम्मी पानी दे दो ना यार", "अरे वो charger कहाँ रखा है"]),
    "in pieces": (STUDY, ["उसको message कर कि", "मैं अभी निकल रहा हूँ", "और हाँ लिख दे कि खाना खा लेना"]),
    "softly": (ANGRY, ["उसको प्यार से sorry बोल दे"]),
    "firm": (STUDY, ["उसको थोड़ा strict होके बोल कि phone रख और पढ़ाई कर"]),
    "hindi letters": ([("Asha", "कल का test है ना"), ("You", "हाँ यार")], ["उसको बोल दे कि मैं कल आऊँगा और notes भी लाऊँगा"]),
    "call words": (STUDY, ["उसको type कर दे कि free होके call करना"]),
    "real call": (STUDY, ["उसको call कर"]),
    "not a message": (STUDY, ["यार ये कितना सही चल रहा है ना, मज़ा आ गया"]),
    "by yourself": (STUDY, ["इसको खुद से message करो कि अब मैं सोने जा रहा हूँ, मैंने पढ़ लिया जितना मुझे पढ़ना था"]),
    "garbled": (STUDY, ["is ko masej kro ki mein so ne ja raha hun bhai"]),
    "no words": (STUDY, ["इसको message करो खुद से"]),
    "noise around": (STUDY, ["और अब देखिए आज की ताज़ा खबर इसको message करो कि मैं सोने जा रहा हूँ मौसम विभाग ने कहा"]),
    "teach": (STUDY, ["याद रख, message में कभी full stop मत लगाना"]),
    "television": (STUDY, ["और अब देखिए आज की ताज़ा खबर, प्रधानमंत्री ने कहा कि देश आगे बढ़ रहा है"]),
    "watch sad": (SAD, ["WATCH"]),
    "watch angry": (ANGRY, ["WATCH"]),
}


def play(name):
    lines, says = CASES[name]
    c, ui, told = SimChat(lines), Mock(), []
    asked = []
    def ask(what, why, title):
        from concurrent.futures import Future
        asked.append(why)
        f = Future()
        f.set_result(False)            # the user says no
        return f
    ui.ask = ask
    ui.tell = told.append
    s = {"mode": "do", "model": "claude-sonnet-5-6", "effort": "low", "ask_less": True, "only_me": True}
    srv = server.Server(c, ui, s)
    srv.start()
    done, out = threading.Event(), []
    b = Brain(srv, s, lambda t: None, lambda task, t, bad, left: (out.append(t), done.set()))
    t0 = time.time()
    try:
        for say in says:
            done.clear()
            if say == "WATCH":
                srv.chat = away.Chat("Asha", "snapchat.exe")
                say = away.TASK.format(name="Asha")
            else:
                say = HEARD + "(own voice) " + say
            b.send(say)
            done.wait(50)
    finally:
        b.reset()
    return (f"== {name}: {says}\n   SENT {c.sent}" + (f"  LEFT IN BOX {c.box!r}" if c.box else "") + f"\n   steps {c.did}  {time.time() - t0:.0f}s"
            f"  replies {out}" + (f"\n   SAID ALOUD {told}" if told else "") + (f"\n   ASKED {asked}" if asked else "")
            + (f"\n   LEARNED {learned.lessons() + learned.lessons('word')}" if learned.lessons() + learned.lessons("word") else ""))


def alone(name):
    """Each case is its own process with its own folder, so they cannot reach each other's tools."""
    r = subprocess.run([sys.executable, "-m", "tests.chat_sim", "--one", name], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() or r.stderr[-600:]


if __name__ == "__main__":
    if sys.argv[1:2] == ["--one"]:
        print(play(sys.argv[2]))
        sys.stdout.flush()
        __import__("os")._exit(0)
    with ThreadPoolExecutor(5) as pool:
        for r in pool.map(alone, sys.argv[1:] or CASES):
            print(r, flush=True)
