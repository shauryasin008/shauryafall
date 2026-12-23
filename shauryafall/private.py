"""Who is who, kept encrypted for this Windows user, and what about the user's partner must stay in the chat with that person."""
import json
import re
import unicodedata

from .config import HOME

LOVE = r"girl\s?friend|boy\s?friend|\bgf\b|\bbf\b|गर्ल\s?फ्र[ेैें]+ड|बॉय\s?फ्र[ेैें]+ड"
CHATS = re.compile(r"whats\s?app|snapchat|instagram|messenger|telegram|signal", re.I)
ONLY_CHAT = ("This is private, about the user's partner. It may be written only in the chat with that person, never in Notepad, a file, a "
             "search or any other app. Put it in that chat's message box; send it only if the user said to send it.")
APPS = ("WhatsApp", "Instagram", "Snapchat")
START = [("Mummy", False), ("Papa", False), ("Best friend", False), ("Friend", False), ("Girlfriend", True)]


def _crypt(data: bytes) -> bytes:
    import win32crypt
    return win32crypt.CryptProtectData(data, "Shaurya Fall", None, None, None, 0)


def load():
    """{"rows": [{"who", "apps": {app: name}, "other", "also", "private"}], "notes": free text}."""
    import win32crypt
    plain, kept = HOME / "people.txt", HOME / "people.bin"
    if plain.exists():                     # only a way in: it is encrypted and then removed
        old = load() if kept.exists() else {"rows": [], "notes": ""}
        old["notes"] = (old["notes"] + "\n" + plain.read_text("utf-8")).strip()
        save(old)
        plain.unlink()
    if not kept.exists():
        return {"rows": [], "notes": ""}
    try:
        text = win32crypt.CryptUnprotectData(kept.read_bytes(), None, None, None, 0)[1].decode("utf-8")
    except Exception:
        return {"rows": [], "notes": ""}
    try:
        data = json.loads(text)
        return {"rows": list(data.get("rows", [])), "notes": data.get("notes", "")}
    except ValueError:
        return {"rows": [], "notes": text}        # the first, plain-text kind


def save(data):
    HOME.mkdir(parents=True, exist_ok=True)
    rows = [r for r in data.get("rows", []) if (r.get("who") or "").strip()]
    (HOME / "people.bin").write_bytes(_crypt(json.dumps({"rows": rows, "notes": data.get("notes", "")}, ensure_ascii=False).encode()))


def people():
    """What Claude is told, so it opens the right chat without asking."""
    data = load()
    out = []
    for r in data["rows"]:
        where = [f'{a} "{n}"' for a, n in r.get("apps", {}).items() if n.strip()]
        if (r.get("other") or "").strip():
            where.append(r["other"].strip())
        if not where:
            continue
        tags = ["private"] if r.get("private") else []
        if (r.get("also") or "").strip():
            tags.append("also called " + r["also"].strip())
        out.append(f"- {r['who'].strip()}" + (f" ({'; '.join(tags)})" if tags else "") + ": " + ", ".join(where))
    if out:
        out.insert(0, "When the user means one of these people, by relation or by name, open that app and that chat at once, "
                      "using the name shown, and do not ask which chat. If no app is said, use the one already open, otherwise the first listed.")
    if data["notes"].strip():
        out.append(data["notes"].strip())
    return "\n".join(out)


def everyone():
    """Every name the user gave, to help speech recognition. Stays in memory."""
    names = []
    for r in load()["rows"]:
        names += [r.get("who", ""), *(r.get("also") or "").split(","), *r.get("apps", {}).values()]
    return list(dict.fromkeys(n.strip() for n in names if n.strip()))


def _names():
    data = load()
    found = []
    for r in data["rows"]:
        if not r.get("private"):
            continue
        for n in [r.get("who", ""), *r.get("apps", {}).values(), *(r.get("also") or "").split(",")]:
            # emoji and punctuation go; Hindi vowel signs are "marks" and must stay
            n = "".join(c if unicodedata.category(c)[0] in "LMN" or c == "'" else " " for c in re.sub(r"\(.*?\)", " ", n)).strip()
            if len(n) > 1:
                found += [n, n.split()[0]] if len(n.split()[0]) > 2 else [n]
    m = re.search(r"^names:(.*)$", data["notes"], re.I | re.M)
    found += [n.strip() for n in m[1].split(",")] if m else []
    return [re.escape(n) for n in dict.fromkeys(found) if n]


def is_private(*texts):
    find = "|".join([LOVE, *(rf"(?<!\w){n}(?!\w)" for n in _names())])
    return any(re.search(find, t or "", re.I) for t in texts)
