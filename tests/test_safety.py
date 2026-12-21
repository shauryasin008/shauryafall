import pytest

from shauryafall.safety import needs_yes, norm_keys


@pytest.mark.parametrize("kw", [
    dict(action="click", label="Send"), dict(action="click", what="Delete the file"),
    dict(action="click", label="Buy now"), dict(action="click", exe="claude.exe", label="ok"),
    dict(action="type", exe="WindowsTerminal.exe", text="dir"),
    dict(action="type", title="WhatsApp", text="hi", enter=True),
    dict(action="type", title="Inbox - Gmail - Chrome", text="hi\nthere"),
    dict(action="press", title="WhatsApp", keys="Enter"), dict(action="press", keys="Win+R"),
    dict(action="press", keys="Return+Control"), dict(action="type", exe="explorer.exe", title="Run", text="x"),
])
def test_asks(kw):
    assert needs_yes(**kw)


@pytest.mark.parametrize("kw", [
    dict(action="click", label="Search"), dict(action="type", title="Google - Chrome", text="cats", enter=True),
    dict(action="press", keys="ctrl+l"), dict(action="click", label="Next tab"),
    dict(action="type", title="WhatsApp", text="draft only"),
])
def test_does_not_ask(kw):
    assert needs_yes(**kw) is None


def test_keys():
    assert norm_keys("Shift + Control + Del") == "ctrl+shift+delete"
