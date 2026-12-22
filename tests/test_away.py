import io

from PIL import Image, ImageDraw

from shauryafall.away import changed, label


def test_every_message_says_an_ai_wrote_it():
    assert label("Kal milte hain") == "🤖 AI: Kal milte hain"
    assert label("🤖 ok") == label("ok") == label(label("ok")) == "🤖 AI: ok"


def shot(*boxes):
    im = Image.new("RGB", (1600, 900), "white")
    for b in boxes:
        ImageDraw.Draw(im).rectangle(b, fill="#335")
    f = io.BytesIO()
    im.save(f, "JPEG")
    return f.getvalue()


def test_changes():
    a = shot((100, 100, 500, 160))
    assert not changed(a, a) and changed(None, a)
    assert not changed(a, shot((100, 100, 500, 160), (700, 800, 702, 820)))      # a blinking cursor
    assert changed(a, shot((100, 100, 500, 160), (100, 300, 260, 340)))          # a short new message
