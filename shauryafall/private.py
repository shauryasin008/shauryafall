"""What the user says about their partner stays in the chat with that person: no notes, no log, no panel."""
import re

from .config import HOME

LOVE = r"girl\s?friend|boy\s?friend|\bgf\b|\bbf\b|गर्ल\s?फ्र[ेैें]+ड|बॉय\s?फ्र[ेैें]+ड"
CHATS = re.compile(r"whats\s?app|snapchat|instagram|messenger|telegram|signal", re.I)
ONLY_CHAT = ("This is private, about the user's partner. It may be written only in the chat with that person, never in Notepad, a file, a "
             "search or any other app. Put it in that chat's message box; send it only if the user said to send it.")


def people():
    """The user's notes on who is who. people.txt is only a way in: it is encrypted for this Windows user and then removed."""
    import win32crypt
    plain, kept = HOME / "people.txt", HOME / "people.bin"
    if plain.exists():
        kept.write_bytes(win32crypt.CryptProtectData(plain.read_bytes(), "Shaurya Fall", None, None, None, 0))
        plain.unlink()
    if not kept.exists():
        return ""
    try:
        return win32crypt.CryptUnprotectData(kept.read_bytes(), None, None, None, 0)[1].decode("utf-8")
    except Exception:
        return ""


def is_private(*texts):
    names = re.search(r"^names:(.*)$", people(), re.I | re.M)
    names = [re.escape(n.strip()) for n in names[1].split(",") if n.strip()] if names else []
    find = "|".join([LOVE, *(rf"(?<!\w){n}(?!\w)" for n in names)])
    return any(re.search(find, t or "", re.I) for t in texts)
