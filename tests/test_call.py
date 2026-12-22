import pytest

from shauryafall.safety import needs_yes


@pytest.mark.parametrize("label,what", [("Voice call", ""), ("Video call", "Start video"), ("Call", ""), ("", "Call Asha"),
                                        ("Start a voice call", ""), ("कॉल", ""), ("Audio call", "")])
def test_calls_always_ask(label, what):
    assert needs_yes("click", exe="Dia.exe", title="Snapchat", label=label, what=what, less=True) == "call someone"


@pytest.mark.parametrize("label,what", [("Send a chat", "Click message box"), ("Recall", ""), ("Phone number", ""),
                                        ("Calls tab history", "Open chat")])
def test_other_clicks_do_not(label, what):
    assert needs_yes("click", exe="Dia.exe", title="Snapchat", label=label, what=what, less=True) is None


def test_typing_about_a_call_is_fine():
    assert needs_yes("type", exe="Dia.exe", title="Snapchat", label="Send a chat", text="free hoke call karna", less=True) is None
