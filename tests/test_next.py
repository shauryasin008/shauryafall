from shauryafall import quick


def test_usual_next_steps_need_the_site_in_front():
    assert quick.next_step("reels चलाओ", "(2) Instagram") == ("Instagram", "instagram.com/reels/")
    assert quick.next_step("open messages", "Instagram • Chats")[1].endswith("inbox/")
    assert quick.next_step("shorts", "A video - YouTube")
    assert not quick.next_step("reels", "Untitled - Notepad")
    assert not quick.next_step("message Asha I am late", "Instagram")


def test_spoken_yes_and_no_must_be_the_whole_sentence():
    assert quick.YES.fullmatch("हाँ कर दो") and quick.YES.fullmatch("Yes, allow it.")
    assert quick.NO.fullmatch("नहीं") and not quick.YES.fullmatch("yes we are going")
    assert not quick.YES.fullmatch("ok")


def test_opening_an_app_and_searching_need_no_model():
    apps = ["Logitech G HUB", "Microsoft Edge", "Settings"]
    assert quick.open_app("open G Hub", apps) == "Logitech G HUB"
    assert quick.open_app("Settings खोलो", apps) == "Settings"
    assert not quick.open_app("open settings and turn on wifi", apps)
    assert quick.search("search for lofi songs", "YouTube") == ("YouTube", "youtube.com/results?search_query=lofi+songs")
    assert not quick.search("search lofi and play it", "YouTube") and not quick.search("search lofi", "Notepad")
