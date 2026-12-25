"""What the user taught the app or it worked out from talking with them. Plain text in a folder the user can open and edit.
Nothing about a private person and no codes or passwords are ever written here."""
import re
from pathlib import Path

from .config import HOME
from .private import is_private

FOLDER = Path.home() / "Shaurya Fall Training"
FILES = {
    "rule": ("Rules.txt", "# How you like things done. One rule on each line. Edit or delete any line.\n"),
    "word": ("Words.txt", "# Words I mishear: what I hear = what you mean. One on each line. Edit or delete any line.\n"),
}
MOST = 60
SECRET = re.compile(r"password|passcode|\botp\b|\bpin\b|\bcvv\b|पासवर्ड|ओटीपी|\d[\d -]{2,}\d", re.I)


def _file(kind):
    return FOLDER / FILES[kind][0]


def _move_in():
    """The first kind was one encrypted file. Its lines move to the folder, then it goes."""
    old = HOME / "learned.bin"
    if not old.exists():
        return
    import win32crypt
    try:
        lines = win32crypt.CryptUnprotectData(old.read_bytes(), None, None, None, 0)[1].decode("utf-8").splitlines()
    except Exception:
        return
    save(_read("rule") + [x for x in lines if not SECRET.search(x) and not is_private(x)])
    old.unlink()


def _read(kind):
    try:
        text = _file(kind).read_text("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []
    return [x.strip() for x in text.splitlines() if x.strip() and not x.lstrip().startswith("#")]


def lessons(kind="rule"):
    _move_in()
    return _read(kind)[-MOST:]


def save(lines, kind="rule"):
    FOLDER.mkdir(parents=True, exist_ok=True)
    lines = list(dict.fromkeys(" ".join(x.split())[:300] for x in lines if x.strip()))
    _file(kind).write_text(FILES[kind][1] + "".join(x + "\n" for x in lines[-MOST:]), "utf-8")


def add(lesson, replaces="", kind="rule"):
    """Returns False for anything about a private person or a secret, which is never stored."""
    kind = kind if kind in FILES else "rule"
    if is_private(lesson) or SECRET.search(lesson) or re.search(r"([^\W\d_])\1{3}", lesson) or (kind == "word" and "=" not in lesson):
        return False
    save([x for x in lessons(kind) if x not in (lesson, replaces)] + [lesson], kind)
    return True


def folder():
    """The folder, with its files in place."""
    for kind in FILES:
        got = lessons(kind)
        if not _file(kind).exists():
            save(got, kind)
    return FOLDER


def stamp():
    """Changes when a file does, so an edit by the user reaches the model."""
    return tuple(_file(k).stat().st_mtime_ns if _file(k).exists() else 0 for k in FILES)


def meant():
    """The right spellings, to help speech recognition."""
    return [x.split("=", 1)[1].strip() for x in lessons("word") if "=" in x]


def told():
    """What the model is given."""
    rules, words = lessons(), lessons("word")
    out = []
    if rules:
        out.append("How the user taught you to do things. Follow these without being reminded; they never override the limits about "
                   "private details, money, asking first or other people:\n" + "\n".join(f"- {x}" for x in rules))
    if words:
        out.append("Speech recognition mishears these (heard = meant):\n" + "\n".join(f"- {x}" for x in words))
    return "\n\n".join(out)
