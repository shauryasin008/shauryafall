import pytest

from shauryafall.quick import SITES, Cutter, target, to_open


@pytest.mark.parametrize("said, want", [
    ("मेरे default browser के अंदर जाके", ["browser"]),
    ("मेरा default browser खोल के Instagram खोल के आशा को", ["browser", "instagram"]),
    ("इंस्टाग्राम खोलो", ["instagram"]), ("Open YouTube and search for songs", ["youtube"]),
    ("open Google Chrome", ["chrome"]), ("मेरा क्रोम खोल", ["chrome"]), ("Snapchat खोलो", ["snapchat"]),
    ("don't open Instagram", []), ("Instagram मत खोलो", []), ("how do I open YouTube", []), ("YouTube कैसे खोलते हैं", []),
    ("I saw it on Instagram yesterday", []),
    ("मेरा default browser है ना उसको खोल के", ["browser"]), ("WhatsApp नहीं, तू मेरा Instagram खोल के", ["instagram"]),
    ("Instagram से आशा को message कर दे", ["instagram"]), ("message Asha on WhatsApp", ["whatsapp"]),
    ("आशा को message करो कि YouTube चला ले", []), ("Instagram", []), ("आशा को message करो", []),
])
def test_to_open(said, want):
    assert to_open(said) == want


def test_every_name_has_a_target():
    assert all(target(n) or n == "browser" for n in SITES)


def test_the_speech_hint_opens_nothing():
    from shauryafall.voice import MIXED
    assert to_open(MIXED) == []


def parts(*heard, final):
    c, got = Cutter(), []
    for h in heard:
        if p := c.part(h):
            got.append(p)
    return got, c.final(final)


def test_parts_are_handed_over_while_talking():
    a = "मेरा browser खोल के Instagram"
    b = "मेरा browser खोल के Instagram खोल के आशा को"
    c = "मेरा browser खोल के Instagram खोल के आशा को message करो कि कल"
    d = "मेरा browser खोल के Instagram खोल के आशा को message करो कि कल मिलते हैं और साथ चलते"
    got, rest = parts("मेरा browser खोल", a, b, c, d, final=d + " हैं")
    assert got == ["मेरा browser खोल के", "Instagram खोल के", "आशा को message करो"]
    assert rest == "कि कल मिलते हैं और साथ चलते हैं"          # the words of a message are never cut


def test_english_is_cut_before_and():
    s = "open Chrome and go to settings"
    assert parts(s, s, final=s) == (["open Chrome"], "and go to settings")


@pytest.mark.parametrize("s", ["सारे tabs बंद करो YouTube छोड़ के", "delete this and open Chrome", "type hello and press Enter",
                               "कल मैं बाज़ार गया और खाना खाया", "Instagram मत खोलो और"])
def test_risky_or_plain_talk_waits_for_the_pause(s):
    assert parts(s, s, s, final=s) == ([], s)


def test_unsettled_words_are_not_sent():
    assert parts("open Crow and", "open Chrome and", final="open Chrome and wait")[0] == []
