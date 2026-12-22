"""Whose voice it is. The vectors are made up, so no model or microphone is needed."""
import numpy as np
import pytest

from shauryafall import who


@pytest.fixture
def w(monkeypatch, tmp_path):
    monkeypatch.setattr(who, "PRINT", tmp_path / "voice.print")
    w = who.Who()
    w.load = lambda: None
    me, other = np.array([1, 0], "float32"), np.array([0, 1], "float32")
    w.vector = lambda a: (lambda v: v / np.linalg.norm(v))(me * (a > 0).mean() + other * (a < 0).mean())   # + is me, - is not
    return w


def test_unknown_voice_hears_nobody(w):
    assert not w.known() and len(w.mine(np.ones(48000, "float32"))) == 0


def test_only_my_part_is_kept(w):
    w.me = np.array([1, 0], "float32")
    both = np.concatenate([np.full(64000, -0.5), np.full(64000, 0.5), np.full(64000, -0.5)]).astype("float32")
    got = w.mine(both)
    assert (got > 0).sum() == 64000 and (got < 0).mean() < 0.35
    assert len(w.mine(both[:64000])) == 0


def test_learn_keeps_an_encrypted_print(w, monkeypatch):
    import faster_whisper.vad as vad
    monkeypatch.setattr(vad, "get_speech_timestamps", lambda a: [{"start": 0, "end": len(a)}])
    with pytest.raises(ValueError, match="too little"):
        w.learn(np.ones(16000, "float32"))
    with pytest.raises(ValueError, match="more than one"):
        w.learn(np.concatenate([np.ones(128000), -np.ones(128000)]).astype("float32"))
    w.learn(np.ones(160000, "float32"))
    assert w.me.astype("float32").tobytes() not in who.PRINT.read_bytes()
    w.me = None
    assert w.known() and w.me[0] == 1
    w.forget()
    assert not w.known() and not who.PRINT.exists()
