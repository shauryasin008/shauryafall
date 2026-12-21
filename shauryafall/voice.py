"""Hold-to-talk speech, turned into text on this PC by Whisper."""
import threading

import numpy as np
import sounddevice as sd

from .config import HOME


class Voice:
    def __init__(self, settings, on_level):
        self.s, self.on_level = settings, on_level
        self.model, self.stream, self.chunks = None, None, []
        self.lock = threading.Lock()

    def load(self):
        with self.lock:
            if not self.model:
                from faster_whisper import WhisperModel
                self.model = WhisperModel(self.s["whisper"], device="cpu", compute_type="int8",
                                          cpu_threads=8, download_root=str(HOME / "models"))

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

    def text(self, audio):
        if len(audio) < 5000 or np.abs(audio).max() < 0.005:
            return ""
        self.load()
        segs, _ = self.model.transcribe(audio, language=self.s["language"], beam_size=2, vad_filter=True,
                                        condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segs).strip()
