from shauryafall import server


def test_one_file_per_list_and_entries_pile_up(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(server, "HOME", tmp_path)
    monkeypatch.setattr(server.subprocess, "Popen", opened.append)
    a = server.write_note("question", "2+2?", "4")
    b = server.write_note("question", "रंग?", "नीला")
    c = server.write_note("task", "Call Papa", "")
    assert a == b != c and len(list((tmp_path / "notes").iterdir())) == 2
    text = a.read_text("utf-8-sig")
    assert text.startswith("QUESTIONS\n") and text.index("2+2?") < text.index("रंग?") and "\ufeff" not in text
    assert "• Call Papa" in c.read_text("utf-8-sig")
    assert len(opened) == 2                                # important things are kept quietly
    server.show_note("task")
    assert len(opened) == 3
