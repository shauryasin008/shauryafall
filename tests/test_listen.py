"""The open microphone is cut into sentences, in order, and quiet or noise gives none."""
import queue
import subprocess
import threading
import wave

import numpy as np
import pytest

from shauryafall.voice import Voice


@pytest.fixture(scope="module")
def speech(tmp_path_factory):
    f = tmp_path_factory.mktemp("s") / "a.wav"
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$s.SetOutputToWaveFile('%s',(New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,'Sixteen','Mono')));"
          "$s.Speak('Open the calculator please'); $s.Dispose()" % f)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    with wave.open(str(f)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), "int16").astype("float32") / 32768
    loud = np.flatnonzero(np.abs(a) > 0.01)
    return a[loud[0]:loud[-1]]


def split(audio):
    v, blocks, out = Voice({}, lambda _: None), queue.Queue(), []
    v.hearing = True
    for i in range(0, len(audio), 640):
        blocks.put(audio[i:i + 640])
    t = threading.Thread(target=v._split, args=(blocks, out.append))
    t.start()
    while not blocks.empty():
        t.join(0.05)
    t.join(0.8)
    v.hearing = False
    t.join(5)
    assert out[-1] is None
    return out[:-1]


def test_two_sentences(speech):
    hush = np.random.default_rng(0).normal(0, 0.001, 32000).astype("float32")
    got = split(np.concatenate([hush, speech, hush, speech, hush]))
    assert len(got) == 2
    assert all(len(speech) <= len(g) < len(speech) + 3.5 * 16000 for g in got)


def test_noise_is_not_speech():
    assert split(np.random.default_rng(1).normal(0, 0.03, 80000).astype("float32")) == []


def test_nonstop_talk_is_still_cut(speech):
    """Two or three people talking without a pause must not hold a request back."""
    from shauryafall.voice import Voice as V
    got = split(np.concatenate([speech] * 14))
    assert len(got) >= 2 and all(len(g) <= (V.LONGEST + 1) * 16000 for g in got)
