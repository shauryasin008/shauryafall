import asyncio
from unittest.mock import Mock

import pytest

from shauryafall import private


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(private, "HOME", tmp_path)
    (tmp_path / "people.txt").write_text("names: Asha, आशा\nAsha is on Snapchat", "utf-8")
    return tmp_path


def test_notes_are_encrypted_and_the_plain_file_goes(home):
    assert "Snapchat" in private.people() and not (home / "people.txt").exists()
    assert b"Asha" not in (home / "people.bin").read_bytes()
    assert "Snapchat" in private.people()


@pytest.mark.parametrize("t", ["मेरी girlfriend के लिए शायरी", "write a poem for my GF", "आशा को message", "tell asha hi", "गर्लफ्रेंड"])
def test_private(t):
    assert private.is_private(t)


@pytest.mark.parametrize("t", ["what is photosynthesis", "open Ashanti's page", "मेरा browser खोल", None])
def test_not_private(t):
    assert not private.is_private(t)


def test_note_refuses(monkeypatch):
    import threading

    from shauryafall import server
    from shauryafall.control import Control
    wrote = []
    monkeypatch.setattr(server, "write_note", lambda *a: wrote.append(a))
    srv = server.Server(Control(threading.Event(), lambda: True), Mock(), {"mode": "do"})
    monkeypatch.setattr(srv.c, "front", lambda: (1, "notepad.exe", "Untitled - Notepad"))
    monkeypatch.setattr(srv.c, "type", lambda t: wrote.append(t))

    def call(name, task="", **kw):
        srv.now = task
        return asyncio.run(srv.mcp.call_tool(name, kw))
    for task, flag, q in (("", True, "A poem"), ("मेरी gf के लिए शायरी", False, "A poem"), ("", False, "Poem for Asha")):
        with pytest.raises(Exception, match="only in the chat"):
            call("note", task, question=q, answer="x", about_partner=flag)
    with pytest.raises(Exception, match="only in the chat"):
        call("type", "poem for my girlfriend", text="Roses are red")
    assert not wrote
    call("note", "what is 2+2", question="2+2", answer="4", about_partner=False)
    assert wrote == [("2+2", "4")]
