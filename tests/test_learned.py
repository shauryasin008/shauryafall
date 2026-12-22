import pytest

from shauryafall import learned, private


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(private, "HOME", tmp_path)
    monkeypatch.setattr(learned, "HOME", tmp_path)
    return tmp_path


def test_lessons_are_kept_encrypted_and_corrected(home):
    assert learned.add("Paste a screenshot with ctrl+v; do not open its folder")
    assert b"screenshot" not in (home / "learned.bin").read_bytes()
    learned.add("Use Edge for mail")
    learned.add("Use Dia for mail", replaces="Use Edge for mail")
    assert learned.lessons() == ["Paste a screenshot with ctrl+v; do not open its folder", "Use Dia for mail"]
    assert "screenshot" in learned.told()


def test_nothing_about_a_partner_is_stored():
    assert not learned.add("my girlfriend likes long replies") and not learned.lessons() and not learned.told()
