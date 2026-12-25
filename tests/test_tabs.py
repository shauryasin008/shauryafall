import ctypes

from shauryafall import control


def test_a_tab_seen_before_is_reached_in_one_step(monkeypatch):
    names, keys = ["Mail", "Notes", "YouTube", "Instagram"], []
    c = control.Control.__new__(control.Control)
    now = [0]

    def press(k, times=1):
        keys.append(k)
        now[0] = min(int(k[-1]), len(names)) - 1

    c.exe, c._bring, c.check, c.press = lambda h: "dia.exe", lambda h: True, lambda: None, press
    c.title = lambda h: names[now[0]]
    monkeypatch.setattr(control, "default_browser", lambda: "dia.exe")
    monkeypatch.setattr(control.u32, "GetForegroundWindow", lambda: 7, raising=False)
    monkeypatch.setattr(control.time, "sleep", lambda s: None)
    assert c._step_tabs("Instagram", [(7, "x")]) == "Instagram" and len(keys) == 4
    keys.clear()
    assert c._step_tabs("YouTube", [(7, "x")]) == "YouTube" and keys == ["ctrl+3"]
