import pytest

from shauryafall import learned, private


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(private, "HOME", tmp_path)
    monkeypatch.setattr(learned, "HOME", tmp_path)
    monkeypatch.setattr(learned, "FOLDER", tmp_path / "Training")
    return tmp_path


def test_lessons_are_kept_in_the_folder_and_corrected(home):
    assert learned.add("Paste a screenshot with ctrl+v; do not open its folder")
    assert "screenshot" in (home / "Training" / "Rules.txt").read_text("utf-8")
    learned.add("Use Edge for mail")
    learned.add("Use Dia for mail", replaces="Use Edge for mail")
    assert learned.lessons() == ["Paste a screenshot with ctrl+v; do not open its folder", "Use Dia for mail"]
    assert "screenshot" in learned.told()


def test_nothing_about_a_partner_is_stored():
    assert not learned.add("my girlfriend likes long replies") and not learned.lessons() and not learned.told()


def test_old_encrypted_rules_move_to_the_folder(home):
    (home / "learned.bin").write_bytes(private._crypt("Use Dia for mail\nmy pin is 4821".encode()))
    assert learned.lessons() == ["Use Dia for mail"] and not (home / "learned.bin").exists()


def test_secrets_are_not_stored():
    for x in ("my password is blue", "OTP 482913", "card 4111 1111 1111 1111", "पासवर्ड याद रख"):
        assert not learned.add(x)
    assert not learned.lessons()


def test_misheard_words_and_edits_by_hand(home):
    assert learned.add("rabi = Ravi", kind="word") and not learned.add("no meaning", kind="word")
    assert learned.meant() == ["Ravi"] and "rabi = Ravi" in learned.told()
    before = learned.stamp()
    (learned.folder() / "Rules.txt").write_text("# note\nAlways reply short\n", "utf-8")
    assert learned.lessons() == ["Always reply short"] and learned.stamp() != before
