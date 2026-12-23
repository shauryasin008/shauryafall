"""Tells the user's voice from other people's, on this PC. The voiceprint is encrypted for this Windows user."""
import hashlib
import threading

import numpy as np

from .config import HOME

URL = "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/main/voxceleb_resnet34_LM.onnx"
SHA = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"
MODEL, PRINT = HOME / "models" / "speaker.onnx", HOME / "voice.print"
SAME = 0.40                    # other people score about 0 to 0.35, the same person 0.6 and up
WIN, HOP = 24000, 8000         # 1.5 s windows, every 0.5 s


class Who:
    def __init__(self):
        self.net, self.me, self.lock = None, None, threading.Lock()

    def load(self):
        with self.lock:
            if self.net:
                return
            if not MODEL.exists():
                import httpx
                data = httpx.get(URL, follow_redirects=True, timeout=60).raise_for_status().content
                if hashlib.sha256(data).hexdigest() != SHA:
                    raise RuntimeError("The voice model did not download correctly. Try again.")
                MODEL.parent.mkdir(parents=True, exist_ok=True)
                MODEL.write_bytes(data)
            import onnxruntime as ort
            o = ort.SessionOptions()
            o.intra_op_num_threads = 4
            self.net = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])

    def vector(self, a):
        import kaldi_native_fbank as knf
        o = knf.FbankOptions()
        o.frame_opts.samp_freq, o.frame_opts.dither, o.frame_opts.window_type = 16000, 0, "hamming"
        o.mel_opts.num_bins, o.energy_floor = 80, 0
        f = knf.OnlineFbank(o)
        f.accept_waveform(16000, (a * 32768).tolist())
        f.input_finished()
        x = np.stack([f.get_frame(i) for i in range(f.num_frames_ready)]).astype("float32")
        v = self.net.run(None, {"feats": (x - x.mean(0))[None]})[0][0]
        return v / np.linalg.norm(v)

    # ---- the voiceprint
    def known(self):
        if self.me is None and PRINT.exists():
            import win32crypt
            try:
                self.me = np.frombuffer(win32crypt.CryptUnprotectData(PRINT.read_bytes(), None, None, None, 0)[1], "float32")
            except Exception:
                return False
        return self.me is not None

    def learn(self, audio):
        """Remember this voice. Raises ValueError, in words for the user, if the recording is no good."""
        from faster_whisper.vad import get_speech_timestamps
        self.load()
        parts = [audio[t["start"]:t["end"]] for t in get_speech_timestamps(audio)]
        talk = np.concatenate(parts) if parts else audio[:0]
        if len(talk) < 8 * 16000:
            raise ValueError("I heard too little. Try again and keep talking.")
        me = self.vector(talk)
        each = np.stack([self.vector(talk[i:i + 48000]) for i in range(0, len(talk) - 47999, 32000)])
        if (each @ each.T).min() < 0.35:       # two moments that do not sound like the same person
            raise ValueError("That sounded like more than one person. Try again somewhere quiet.")
        import win32crypt
        PRINT.write_bytes(win32crypt.CryptProtectData(me.astype("float32").tobytes(), "Shaurya Fall", None, None, None, 0))
        self.me = me

    def forget(self):
        self.me = None
        PRINT.unlink(missing_ok=True)

    def mine(self, a):
        """Only the stretches of this sound where the user talks. Empty if they do not."""
        if not self.known():
            return a[:0]                   # asked to hear one voice only, so an unknown one is not let in
        self.load()
        starts = list(range(0, max(1, len(a) - WIN + 1), HOP))
        if len(a) - starts[-1] > WIN:
            starts.append(len(a) - WIN)
        total, n = np.zeros(len(a), "float32"), np.zeros(len(a), "float32")
        # background sound pulls single moments down; the whole piece is steadier
        whole = float(self.vector(a) @ self.me) if len(a) >= 6400 else -1.0
        best = whole
        for i in starts:
            w = a[i:i + WIN]
            s = float(self.vector(w) @ self.me) if len(w) >= 6400 and np.abs(w).max() > 0.005 else 0.0
            best = max(best, s)
            total[i:i + WIN] += s
            n[i:i + WIN] += 1
        if best < SAME:
            return a[:0]
        mine = np.flatnonzero(total / np.maximum(n, 1) >= SAME * 0.8)
        # one unbroken stretch: cutting out moments in between would cut words in half
        return a[mine[0]:mine[-1] + 1] if len(mine) else a
