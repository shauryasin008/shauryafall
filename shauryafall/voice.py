"""Hold-to-talk speech, turned into text on this PC by Whisper."""
import os
import queue
import re
import threading
import time

import numpy as np
import sounddevice as sd

from . import learned, private
from .config import HOME
from .who import Who


# Shows the model how mixed speech is written: Hindi words in Devanagari, English words in English letters.
# On noise the model may repeat this, so it must not hold anything that could be taken as a command to open something.
MIXED = ("Hinglish: computer पर video अच्छा था, screen में tabs थे, search history और photo, किसी का message आया। "
         "The window was minimized.")


def clean(text):
    """The model sometimes loops on noise ("जे जे जे जे", "hhhhh"). Such repeats are not speech."""
    text = re.sub(r"([^\W\d_])\1{3,}", r"\1", text)
    words = text.split()
    if len(words) >= 4 and len({w.lower().strip(".,!?।") for w in words}) == 1:
        return ""
    return re.sub(r"(?<!\S)([^\s\d]+)(?:\s+\1(?!\S)){3,}", r"\1", " ".join(words))


def quietest(a, start):
    """The quietest 0.1 s after start, which is most likely between two words."""
    n = (len(a) - start) // 1600
    e = (a[start:start + n * 1600].reshape(n, 1600) ** 2).mean(1)
    return start + int(e.argmin()) * 1600 + 800


def cuda_ready():
    """NVIDIA's speech libraries, if they were put in ~/.shauryafall/cuda. They are too big to ship."""
    dirs = sorted({str(p.parent) for p in (HOME / "cuda").rglob("*.dll")})
    if dirs:
        os.environ["PATH"] = os.pathsep.join(dirs + [os.environ["PATH"]])
        for d in dirs:
            os.add_dll_directory(d)
    return bool(dirs)


def apps_to_hint():
    """Installed apps whose names are otherwise written as a better known word: "G Hub" came out as "GitHub"."""
    return ["G Hub"] if os.path.isdir(os.path.join(os.environ.get("ProgramFiles", ""), "LGHUB")) else []


class Voice:
    PAUSE, LONGEST = 11200, 8      # samples of quiet (0.7 s) that end a piece; seconds

    def __init__(self, settings, on_level):
        self.s, self.on_level = settings, on_level
        self.model, self.stream, self.chunks, self.fast = None, None, [], False
        self.who = Who()
        self.lock, self.one = threading.Lock(), threading.Lock()
        self.hearing, self.paused, self.ear = False, False, None
        self.names, self.names_at = "", 0.0

    def load(self):
        with self.lock:
            if not self.model:
                from faster_whisper import WhisperModel
                root = str(HOME / "models")
                try:            # the graphics card runs the big, accurate model many times faster than speech
                    if cuda_ready():
                        m = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16", download_root=root)
                        list(m.transcribe(np.zeros(16000, "float32"), language="en")[0])
                        self.model, self.fast = m, True
                except Exception as e:
                    print("speech: no graphics card,", e, flush=True)
                if not self.model:
                    self.model = WhisperModel(self.s["whisper"], device="cpu", compute_type="int8",
                                              cpu_threads=8, download_root=root)
                print("speech:", "graphics card" if self.fast else "processor", flush=True)

    def start(self):
        self.chunks = []

        def cb(data, *_):
            self.chunks.append(data[:, 0].copy())
            self.on_level(float(np.sqrt(np.mean(data ** 2))))
        self.stream = sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=640, callback=cb)
        self.stream.start()

    def stop(self):
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        return np.concatenate(self.chunks) if self.chunks else np.zeros(0, "float32")

    def _language(self, audio):
        """Hindi or English. Left to itself the model takes short or noisy Hinglish for Portuguese or Indonesian."""
        if self.s["language"]:
            return self.s["language"]
        p = dict(self.model.detect_language(audio)[2])
        return "hi" if p.get("hi", 0) + p.get("ur", 0) >= p.get("en", 0) else "en"

    def _names(self):
        """Names and words the user uses, so they are written down right."""
        if time.time() - self.names_at > 60:
            self.names_at = time.time()
            try:
                self.names = ", ".join(dict.fromkeys(private.everyone() + learned.meant() + apps_to_hint()))[:300]
            except Exception:
                self.names = ""
        return self.names or None

    def text(self, audio, part=False):
        if len(audio) < 5000 or np.abs(audio).max() < 0.005:
            return ""
        self.load()
        with self.one:
            segs, _ = self.model.transcribe(audio, language=self._language(audio), beam_size=2, vad_filter=True,
                                            condition_on_previous_text=False, initial_prompt=MIXED, hotwords=self._names(),
                                            temperature=0 if part else [0, 0.4],
                                            # half a word can send the model into a loop
                                            no_repeat_ngram_size=3 if part else 0, max_new_tokens=110 if part else None)
            return clean(" ".join(s.text.strip() for s in segs))

    # ---- always listening ------------------------------------------------
    def listen(self, on_text, on_error, on_part=None):
        blocks = queue.Queue()

        def cb(data, *_):
            blocks.put(data[:, 0].copy())
            self.on_level(float(np.sqrt(np.mean(data ** 2))))
        self.ear = sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=640, callback=cb)
        self.ear.start()
        self.hearing = True
        said = queue.Queue()
        threading.Thread(target=self._split, args=(blocks, said.put, on_part and (lambda a: said.put((a, on_part)))), daemon=True).start()
        threading.Thread(target=self._write_down, args=(said, on_text, on_error), daemon=True).start()

    def unlisten(self):
        self.hearing = False
        if self.ear:
            self.ear.stop()
            self.ear.close()
            self.ear = None

    def _write_down(self, said, on_text, on_error):
        """One worker, so sentences keep the order they were said in."""
        while (audio := said.get()) is not None:
            tell = on_text
            if isinstance(audio, tuple):     # half a sentence: only worth it if nothing newer is waiting
                audio, tell = audio
                if not self.fast or not said.empty():
                    continue
            try:
                if self.s.get("only_me"):
                    audio = self.who.mine(audio)
                    if not len(audio) and tell is on_text:
                        print("SKIP, another voice", flush=True)
                if t := self.text(audio, tell is not on_text):
                    tell(t)
            except Exception as e:
                on_error(f"Could not hear that: {e}")

    def _split(self, blocks, emit, part=None):
        """Cut the microphone into pieces: at every short pause, and after LONGEST seconds even if
        people keep talking. part gets the unfinished piece about every 0.75 s."""
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        opt = VadOptions(threshold=0.5, min_speech_duration_ms=160)
        buf, talking, ear, sent = np.zeros(0, "float32"), False, self.ear, 0
        while self.hearing and self.ear is ear:      # a new session has its own thread
            new = []
            try:
                while sum(map(len, new)) < 4000:
                    new.append(blocks.get(timeout=0.5))
            except queue.Empty:
                pass
            if self.paused:
                buf, talking = buf[:0], False
                continue
            if not new:
                continue
            buf = np.concatenate([buf, *new])
            speech = bool(get_speech_timestamps(buf[-self.PAUSE:], opt))
            if not talking:
                talking, sent = speech, 0
                if not speech:
                    buf = buf[-16000:]
            elif not speech:
                emit(buf)
                buf, talking = buf[:0], False
            elif len(buf) > self.LONGEST * 16000:
                cut = quietest(buf, len(buf) - 3 * 16000)
                emit(buf[:cut])
                buf, sent = buf[cut:], 0
            elif part and len(buf) - sent >= 12000:
                sent = len(buf)
                part(buf)
        emit(None)
