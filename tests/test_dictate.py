from shauryafall.dictate import Dictation
from shauryafall.voice import clean


def test_one_sentence_word_by_word():
    d = Dictation()
    assert d.feed("लिखो कल मिलते", False) == ("", "")
    assert d.feed("लिखो कल मिलते हैं", False) == ("कल मिलते ", "")
    assert d.feed("लिखो कल मिलते हैं।", True) == ("हैं। ", "")
    assert d.feed("open notepad", True) is None


def test_mode_until_stopped():
    d = Dictation()
    assert d.feed("start typing", True)[0] == ""
    assert d.feed("hello there stop", False)[0] == ""
    assert d.feed("hello there stop typing", False)[0] == "hello there "
    assert d.feed("hello there stop typing.", True) == ("", "Typing stopped.")
    assert d.feed("hello", True) is None


def test_orders_are_not_dictation():
    for t in ("उसको type कर दे कि मैं आ रहा हूँ", "write a poem", "Notepad खोलो"):
        assert Dictation().feed(t, True) is None
    assert Dictation().feed("type hello", True, may_start=False) is None


def test_junk_is_cleaned():
    assert clean("जे जे जे जे जे जे") == ""
    assert clean("then just hhhhhat ggggg") == "then just hat g"
    assert clean("no no I am fine") == "no no I am fine"
    assert clean("call 100000 now") == "call 100000 now"
