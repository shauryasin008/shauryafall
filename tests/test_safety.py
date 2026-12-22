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


@pytest.mark.parametrize("kw", [
    dict(action="click", label="Subscribe"), dict(action="click", label="Send"), dict(action="click", label="Like"),
    dict(action="type", title="WhatsApp", text="hi", enter=True), dict(action="press", keys="alt+f4"),
    dict(action="click", label="Accept all", title="YouTube"), dict(action="click", exe="claude.exe", label="New chat"),
    dict(action="press", keys="delete", exe="winword.exe"), dict(action="type", text="call me at 9876543210"),
    dict(action="click", label="Close"), dict(action="click", label="End task", exe="Taskmgr.exe", title="Task Manager"),
    dict(action="click", label="Delete"), dict(action="click", label="Install"), dict(action="press", keys="win+x"),
    dict(action="type", exe="claude.exe", text="hi", enter=True), dict(action="click", label="Run", exe="Code.exe"),
    dict(action="press", keys="delete", exe="explorer.exe"), dict(action="click", label="Sort order"),
    dict(action="click", label="Allow", exe="chrome.exe"), dict(action="click", label="Restart"),
])
def test_ask_less_just_does_it(kw):
    assert needs_yes(**kw, less=True) is None


@pytest.mark.parametrize("kw", [
    dict(action="click", label="Buy now"), dict(action="click", label="Empty Recycle Bin"),
    dict(action="click", label="Join for ₹59/month"), dict(action="click", label="Continue", title="Payment - Chrome"),
    dict(action="press", keys="enter", title="Checkout"), dict(action="click", exe="claude.exe", label="Allow once"),
    dict(action="type", exe="powershell.exe", text="dir", enter=True), dict(action="press", exe="cmd.exe", keys="enter"),
    dict(action="press", keys="shift+delete", exe="explorer.exe"), dict(action="click", label="Delete forever"),
])
def test_ask_less_still_asks_for_serious_things(kw):
    assert needs_yes(**kw, less=True)


@pytest.mark.parametrize("less", [True, False])
def test_private_details_always_ask_and_window_buttons_never(less):
    for kw in (dict(label="Password"), dict(label="Enter OTP"), dict(text="4111 1111 1111 1111"),
               dict(text="1234 5678 9012"), dict(text="ABCDE1234F")):
        assert needs_yes("type", less=less, **kw) == "type private details"
    assert needs_yes("click", label="Minimize", what="Minimise the window", exe="claude.exe", less=less) is None
    assert needs_yes("press", keys="win+down", exe="powershell.exe", less=less) is None
    assert needs_yes("click", label="Minimize and pay", less=less)
