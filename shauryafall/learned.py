"""How the user likes things done, as short lines they taught by voice. Encrypted for this Windows user."""
from .config import HOME
from .private import _crypt, is_private

MOST = 60


def lessons():
    import win32crypt
    f = HOME / "learned.bin"
    try:
        return win32crypt.CryptUnprotectData(f.read_bytes(), None, None, None, 0)[1].decode("utf-8").splitlines()
    except Exception:
        return []


def save(lines):
    HOME.mkdir(parents=True, exist_ok=True)
    lines = [" ".join(x.split())[:300] for x in lines if x.strip()]
    (HOME / "learned.bin").write_bytes(_crypt("\n".join(lines[-MOST:]).encode()))


def add(lesson, replaces=""):
    """Returns False for anything about a private person, which is never stored."""
    if is_private(lesson):
        return False
    keep = [x for x in lessons() if x not in (lesson, replaces)]
    save(keep + [lesson])
    return True


def told():
    """What the model is given."""
    got = lessons()
    if not got:
        return ""
    return ("How the user taught you to do things. Follow these without being reminded; they never override the limits about "
            "private details, money, asking first or other people:\n" + "\n".join(f"- {x}" for x in got))
