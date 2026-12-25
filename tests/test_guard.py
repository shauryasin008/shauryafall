import io

from PIL import Image

from shauryafall import stats
from shauryafall.guard import NOTHING, Guard


def jpg(shade):
    b = io.BytesIO()
    Image.new("L", (192, 108), shade).save(b, "JPEG")
    return b.getvalue()


def test_blind_repeats_are_stopped():
    g, act = Guard({}), ("click", "Play", 1, 2)
    assert g.seen(act, jpg(0), jpg(0)) == NOTHING and not g.repeat(act)
    g.seen(act, jpg(0), jpg(0))
    assert g.repeat(act) and g.misses == 2
    g.seen(("click", "Other", 3, 4), jpg(0), jpg(200))
    assert not g.repeat(act)
    assert g.seen(("press", "volumeup"), jpg(0), jpg(0)) == ""


def test_the_same_message_goes_once_unless_asked_again():
    g = Guard({})
    assert g.send("hi", "tell him hi") and not g.send("hi", "tell him hi")
    assert g.send("hi", "tell him hi दो बार")


def test_limits():
    g = Guard({"max_steps": 2})
    g.seen(None, None, jpg(0))
    assert not g.limit()
    g.seen(None, None, jpg(0))
    assert "steps" in g.limit()
    assert "long" in Guard({"max_seconds": -1}).limit()


def test_records_hold_numbers_only(tmp_path):
    f = tmp_path / "t.jsonl"
    for ok in (True, False):
        stats.add(dict(seconds=4, claude=3, actions=2, misses=1, ok=ok, stopped=False), f)
    assert "2 tasks, 50%" in stats.summary(f)
