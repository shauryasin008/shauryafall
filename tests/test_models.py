import threading

from shauryafall import brain, config
from shauryafall.models import DEFAULT, MODELS, known


def test_old_setting_becomes_an_exact_version(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FILE", tmp_path / "s.json")
    for old in ("sonnet", "claude-haiku-5-5"):          # a short name, and a model that was dropped
        config.FILE.write_text(f'{{"model": "{old}", "effort": "?"}}', "utf-8")
        s = config.Settings()
        assert (s["model"], s["effort"]) == (DEFAULT, "low")
    assert all(known(m[0]) == m[0] for m in MODELS)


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
