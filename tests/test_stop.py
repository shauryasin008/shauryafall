import pytest

from shauryafall.__main__ import STOP_NOW, is_stop


@pytest.mark.parametrize("t", ["stop", "Stop.", "Stop, stop, stop!", "स्टॉप", "स्टॉप स्टॉप", "रुक जाओ", "रुक जा, stop", "अरे रुक जा भाई",
                               "बस करो", "please stop it", "ruk jao", "चुप"])
def test_stop(t):
    assert is_stop(t)


@pytest.mark.parametrize("t", ["stop the video", "बस एक चीज़ और", "YouTube बंद करो", "उसको बोल कि रुक जा", "open Chrome", ""])
def test_not_stop(t):
    assert not is_stop(t)


def test_half_a_sentence_needs_a_clear_stop():
    assert is_stop("रुक जाओ", STOP_NOW) and not is_stop("बस", STOP_NOW)
