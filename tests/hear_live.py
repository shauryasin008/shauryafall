"""Play recordings into the microphone path at real speed. Run: python -m tests.hear_live request.mp3 chatter.mp3 [my_voice.mp3]"""
import queue
import sys
import threading
import time

import av
import numpy as np

from shauryafall.quick import Cutter, to_open
from shauryafall.voice import Voice


def load(f):
    with av.open(f) as c:
        r = av.AudioResampler(format="s16", layout="mono", rate=16000)
        return np.concatenate([b.to_ndarray().reshape(-1) for x in c.decode(audio=0) for b in r.resample(x)]).astype("float32") / 32768


def play(v, audio, name):
    print("==", name, f"{len(audio) / 16000:.1f}s of speech")
    blocks, said, seen = queue.Queue(), queue.Queue(), []
    cut = Cutter()
    v.hearing, t0 = True, time.time()

    def part(t):
        new = [n for n in to_open(t) if n not in seen]
        seen.extend(new)
        got = cut.part(t)
        print(f"  {time.time() - t0:4.1f}s  ...{t[-60:]}" + (f"   OPENS {new}" if new else "") + (f"   TO CLAUDE: {got}" if got else ""), flush=True)
    a = threading.Thread(target=v._split, args=(blocks, said.put, lambda x: said.put((x, part))))
    b = threading.Thread(target=v._write_down, args=(said, lambda t: print(f"  {time.time() - t0:4.1f}s  PAUSE, TO CLAUDE: {cut.final(t)}", flush=True), print))
    a.start(), b.start()
    for i in range(0, len(audio), 640):
        blocks.put(audio[i:i + 640])
        time.sleep(max(0, t0 + i / 16000 - time.time()))
    time.sleep(1)
    v.hearing = False
    a.join(), b.join()


v = Voice({"whisper": "small", "language": None, "only_me": len(sys.argv) > 3}, lambda _: None)
if v.s["only_me"]:                      # a third recording teaches it whose voice to follow; the real voiceprint is not touched
    v.who.load()
    v.who.me = v.who.vector(load(sys.argv[3]))
t = time.time()
v.load()
print("graphics card" if v.fast else "processor", f"ready in {time.time() - t:.1f}s")
ask, chat = load(sys.argv[1]), load(sys.argv[2])
quiet = np.random.default_rng(0).normal(0, 0.001, 24000).astype("float32")
play(v, np.concatenate([quiet, ask, quiet]), "alone")
mix = chat.copy() * 0.3                 # two people further from the microphone, talking all the time
mix[24000:24000 + len(ask)] += ask[:len(mix) - 24000]
play(v, np.concatenate([quiet, mix, quiet]), "with someone else talking")
