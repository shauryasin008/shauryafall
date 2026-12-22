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
    assert wrote[0][:3] == ("question", "2+2", "4")


def test_only_its_own_replies_are_labelled(monkeypatch):
    import threading

    from shauryafall import away, server
    from shauryafall.control import Control
    typed = []
    srv = server.Server(Control(threading.Event(), lambda: True), Mock(), {"mode": "do", "ask_less": True})
    monkeypatch.setattr(srv.c, "front", lambda: (1, "snapchat.exe", "Snapchat"))
    monkeypatch.setattr(srv.c, "focus_label", lambda: "Message")
    monkeypatch.setattr(srv.c, "type", typed.append)
    srv.chat = away.Chat("Asha", "snapchat.exe")          # answering for the user is on all the time
    for task, kw in (("[heard] आशा को message कर कि कल मिलते हैं", {}), (away.TASK.format(name="Asha"), {}),
                     ("[heard] उसको खुद reply कर दे", {"ai_reply": True})):
        srv.now = task
        try:
            asyncio.run(srv.mcp.call_tool("type", {"text": "कल मिलते हैं", **kw}))
        except Exception as e:
            assert "stop" not in str(e).lower(), e        # looking at the screen afterwards may fail on a test machine
    assert typed == ["कल मिलते हैं", "🤖 AI: कल मिलते हैं", "🤖 AI: कल मिलते हैं"]


def test_nothing_is_typed_or_sent_when_another_window_comes_up(monkeypatch):
    import threading

    from shauryafall import server
    from shauryafall.control import Control
    front, did = [1], []
    srv = server.Server(Control(threading.Event(), lambda: True), Mock(), {"mode": "do", "ask_less": True})
    monkeypatch.setattr(srv.c, "front", lambda: (front[0], "x.exe", "Some app"))
    monkeypatch.setattr(srv.c, "focus_label", lambda: "Name")
    monkeypatch.setattr(srv.c, "type", lambda t: (did.append(t), front.__setitem__(0, 2)))
    monkeypatch.setattr(srv.c, "press", lambda *a: did.append(a))

    def call(name, **kw):
        with pytest.raises(Exception, match="Another window"):
            asyncio.run(srv.mcp.call_tool(name, kw))
    srv.at = 1
    call("type", text="hello", enter=True)            # the other window came up while typing: Enter is not pressed
    assert did == ["hello"]
    call("type", text="again")
    call("press", keys="enter")
    assert did == ["hello"]


def test_people_window_saves_and_is_used(home, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QCheckBox
    QApplication.instance() or QApplication([])
    from shauryafall.people_ui import People
    (home / "people.txt").unlink()
    saved = []
    w = People(lambda: saved.append(1))
    assert w.table.rowCount() == 5 and w.table.item(4, 0).text() == "Girlfriend"
    w.table.item(0, 1).setText("Mummy ❤️")
    w.table.item(4, 2).setText("Asha Rao")
    w.table.item(4, 3).setText("Ashu")
    w.table.item(4, 5).setText("आशु")
    w._save()
    assert saved and b"Ashu" not in (home / "people.bin").read_bytes()
    told = private.people()
    assert 'Mummy: WhatsApp "Mummy ❤️"' in told and 'Girlfriend (private; also called आशु): Instagram "Asha Rao", Snapchat "Ashu"' in told
    assert "Papa" not in told                                # nobody filled in, nothing said
    for t in ("ashu ko message kar", "आशु को बोल", "Asha ke liye shayari"):
        assert private.is_private(t), t
    assert not private.is_private("mummy ko bol khana bana do")
    again = People()
    assert again.table.rowCount() == 5 and again.table.cellWidget(4, 6).findChild(QCheckBox).isChecked()


def test_old_notes_still_count(home):
    assert private.is_private("tell asha hi") and "Snapchat" in private.people()


def test_what_is_open_is_not_opened_again(monkeypatch):
    import threading

    from shauryafall import control
    assert control.site_name("https://www.snapchat.com") == control.site_name("web.snapchat.com/web") == "snapchat"
    assert not control.site_name("https://youtube.com/watch?v=1")
    assert control.shows("(2) Instagram • Chats", "instagram") and control.shows("Song - YouTube - Dia", "youtube")
    assert not control.shows("fix the snapchat bug - Visual Studio Code", "snapchat") and not control.shows("snapchat.py - x", "snapchat")
    c = control.Control(threading.Event(), lambda: True)
    started = []
    monkeypatch.setattr(control.os, "startfile", started.append, raising=False)
    monkeypatch.setattr(c, "windows", lambda: [(5, "Snapchat")])
    monkeypatch.setattr(c, "_bring", lambda h: True)
    assert "already open" in c.open("https://www.snapchat.com") and not started
    monkeypatch.setattr(c, "windows", lambda: [])
    c.open("https://www.snapchat.com")
    assert started == ["https://www.snapchat.com"]
