"""Hold-to-talk speech, turned into text on this PC by Whisper."""
import queue
import threading

import numpy as np
import sounddevice as sd

from .config import HOME


class Voice:
    def __init__(self, settings, on_level):
        self.s, self.on_level = settings, on_level
        self.model, self.stream, self.chunks = None, None, []
        self.lock, self.one = threading.Lock(), threading.Lock()
        self.hearing, self.paused, self.ear = False, False, None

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
        with self.one:
            segs, _ = self.model.transcribe(audio, language=self.s["language"], beam_size=2, vad_filter=True,
                                            condition_on_previous_text=False)
            return " ".join(s.text.strip() for s in segs).strip()

    # ---- always listening ------------------------------------------------
    def listen(self, on_text, on_error):
        blocks = queue.Queue()

        def cb(data, *_):
            blocks.put(data[:, 0].copy())
            self.on_level(float(np.sqrt(np.mean(data ** 2))))
        self.ear = sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=640, callback=cb)
        self.ear.start()
        self.hearing = True
        said = queue.Queue()
        threading.Thread(target=self._split, args=(blocks, said.put), daemon=True).start()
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
            try:
                if t := self.text(audio):
                    on_text(t)
            except Exception as e:
                on_error(f"Could not hear that: {e}")

    def _split(self, blocks, emit):
        """Cut the microphone into sentences: from the first speech to about a second of quiet."""
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        opt = VadOptions(threshold=0.5, min_speech_duration_ms=160)
        buf, talking, ear = np.zeros(0, "float32"), False, self.ear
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
            speech = bool(get_speech_timestamps(buf[-17600:], opt))
            if not talking:
                talking = speech
                if not speech:
                    buf = buf[-24000:]
            elif not speech or len(buf) > 25 * 16000:
                emit(buf)
                buf, talking = buf[:0], False
        emit(None)
