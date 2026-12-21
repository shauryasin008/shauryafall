import threading

from shauryafall import brain, config
from shauryafall.models import EFFORTS, MODELS, OLD, effort_for


def test_effort_fits_the_model():
    assert effort_for("claude-opus-5-6", "xhigh") == "xhigh"
    assert effort_for("claude-opus-4-6", "xhigh") == "high"
    assert effort_for("claude-haiku-4-5", "max") is None
    assert effort_for("claude-sonnet-5-5", "nonsense") == "low"
    assert set(OLD.values()) <= {m[0] for m in MODELS}
    assert all(effort_for(m[0], e) in (e, "high", None) for m in MODELS for e, _ in EFFORTS)


def test_old_setting_becomes_an_exact_version(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FILE", tmp_path / "s.json")
    config.FILE.write_text('{"model": "sonnet"}', "utf-8")
    assert config.Settings()["model"] == "claude-sonnet-5-5"


class P:
    def __init__(self): self.dead = False
    def kill(self): self.dead = True
    def poll(self): return None


def test_a_new_choice_waits_for_the_running_task(monkeypatch):
    s = {"model": "claude-sonnet-5-5", "effort": "low"}

    class S:
        class c: stop = threading.Event()
    b = brain.Brain(S, s, None, None)
    monkeypatch.setattr(b, "_start", lambda: (setattr(b, "p", P()), setattr(b, "runs", b._want())))
    monkeypatch.setattr(b, "_write", lambda o: None)
    b.send("one")
    first = b.p
    s["effort"] = "high"
    b.warm()
    assert b.p is first and not first.dead
    b.busy = False
    b.send("two")
    assert first.dead and b.p is not first and b.runs == ("claude-sonnet-5-5", "high")


def test_done_is_never_shown():
    from shauryafall.__main__ import without_done as w
    assert w("DONE") == w("Done.") == w(" done! ") == w("") == ""
    assert w("6 times 7 is 42. DONE") == "6 times 7 is 42."
    assert w("Done \u2014 the answer is 42.") == "the answer is 42."
    assert w("It could not be done.") == "It could not be done."
