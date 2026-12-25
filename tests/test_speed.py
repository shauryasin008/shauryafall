from shauryafall import quick
from shauryafall.brain import HEARD, Brain


def test_one_key_commands():
    assert quick.instant("Scroll down.") == "pagedown" and quick.instant("नीचे scroll करो।") == "pagedown"
    assert quick.instant("copy करो") == "ctrl+c" and quick.instant("volume up") == "volumeup"
    for t in ("scroll down and open the first one", "copy this and send it to him", "send it", "press enter", "delete it"):
        assert quick.instant(t) is None


def test_speech_during_a_task_joins_it():
    srv = type("S", (), {"now": ""})()
    b = Brain(srv, {}, None, None)
    b.busy, b.now = True, "open Instagram"
    b.queue.extend([HEARD + "और reels खोलो", "typed later"])
    assert b.meanwhile() == "और reels खोलो" and list(b.queue) == ["typed later"]
    assert b.meanwhile() == "" and srv.now.endswith("reels खोलो")
