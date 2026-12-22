"""Rules that decide when the user must say yes. They run in the app, so the
model cannot talk its way past them."""
import re

RISKY = re.compile(
    r"\b(send|post|publish|submit|delete|remove|discard|erase|empty|buy|purchase|pay|payment|"
    r"order|checkout|transfer|confirm|book|subscribe|unsubscribe|sign out|log ?out|uninstall|install|"
    r"allow|accept|agree|authori[sz]e|approve|grant|format|reset|shut ?down|restart|call|share|"
    r"overwrite|replace)\b|भेज|हटा|भुगतान|खरीद", re.I)
# With "Ask less" on, only these ask: money, and what cannot be undone.
SERIOUS = re.compile(
    r"\b(buy|purchase|pay|payment|checkout|place order|order now|transfer|empty recycle bin|"
    r"(?:permanently|forever) delete|delete (?:permanently|forever|account)|format|factory reset|reset this pc)\b|"
    r"[₹$€£]\s?\d|भुगतान|खरीद", re.I)
GRANT = re.compile(r"\b(allow|approve|authori[sz]e|grant|accept)\b", re.I)
# A command typed here can read or wipe anything on the PC.
COMMANDS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe", "openconsole.exe",
            "wsl.exe", "bash.exe", "mintty.exe", "powershell_ise.exe", "regedit.exe"}
MONEY = re.compile(r"checkout|payment|\bpay\b|\bupi\b|paytm|phonepe|gpay|paypal|razorpay|\bbank|net ?banking", re.I)
GO_ON = re.compile(r"\b(confirm|submit|continue|proceed|place|accept|agree|next|send|subscribe|ok|yes)\b", re.I)
PRIVATE_BOX = re.compile(
    r"passw|passcode|\bpin\b|\botp\b|\bcvv\b|\bcvc\b|card number|expiry|aadhaa?r|\bpan\b|passport|"
    r"account number|\bifsc\b|security code|verification code|date of birth|\bssn\b|पासवर्ड|आधार", re.I)
# Card or Aadhaar numbers, and PAN.
PRIVATE_TEXT = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)|(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)|\b[A-Z]{5}\d{4}[A-Z]\b")
WINDOW_BUTTON = re.compile(r"(minimi[sz]e|maximi[sz]e|restore)( down| window)?", re.I)
CHAT = re.compile(
    r"whatsapp|gmail|outlook|telegram|slack|discord|teams|messenger|instagram|\bmail\b|linkedin|"
    r"facebook|messages|\bchat\b|signal", re.I)
# Text typed here can run programs or approve things, so every action asks.
SENSITIVE_APPS = {
    "cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe", "openconsole.exe",
    "wsl.exe", "bash.exe", "mintty.exe", "code.exe", "cursor.exe", "regedit.exe", "mmc.exe",
    "taskmgr.exe", "claude.exe", "powershell_ise.exe",
}
RISKY_KEYS = {"delete", "shift+delete", "ctrl+enter", "alt+f4", "win+r", "win+x", "ctrl+shift+delete"}


def norm_keys(keys: str) -> str:
    parts = [p.strip().lower() for p in keys.split("+") if p.strip()]
    alias = {"control": "ctrl", "return": "enter", "escape": "esc", "windows": "win", "cmd": "win",
             "del": "delete"}
    parts = [alias.get(p, p) for p in parts]
    mods = [m for m in ("ctrl", "shift", "alt", "win") if m in parts]
    return "+".join(mods + [p for p in parts if p not in ("ctrl", "shift", "alt", "win")])


# Calling someone always needs a yes, even with "Ask less" on: a ring cannot be taken back.
CALL = re.compile(r"\b(?:(?:start|join|place|make)\s+(?:a\s+)?)?(?:voice|video|audio)\s*call\b|^\s*(?:call|video|ring|dial)\b|"
                  r"\bcall\s+(?:back|now|him|her|them)\b|कॉल|फ़?ोन\s*कर|\bphone\b(?!\s*number)", re.I)


def needs_yes(action: str, *, exe="", title="", label="", what="", text="", keys="", enter=False, less=False):
    """Return a short reason when this action needs the user's yes, else None.
    `less` is the "Ask less" setting: ordinary clicks and messages go through."""
    k = norm_keys(keys) if keys else ""
    if action == "click" and WINDOW_BUTTON.fullmatch((label or "").strip()):
        return None
    if k in ("win+down", "win+up", "win+d", "win+m"):
        return None
    if action == "type" and (PRIVATE_BOX.search(label or "") or PRIVATE_TEXT.search(text)):
        return "type private details"
    if action == "click" and any(CALL.search(s or "") for s in (label, what)):
        return "call someone"
    if less:
        return _serious(action, exe, title, label, what, text, k, enter)
    if exe.lower() in SENSITIVE_APPS:
        return f"act in {exe}"
    if exe.lower() == "explorer.exe" and title.strip().lower() == "run":
        return "use the Run box"
    if action == "click":
        for s in (label, what):
            if m := RISKY.search(s or ""):
                return m.group(0).lower()
    if k in RISKY_KEYS:
        return f"press {k}"
    # A line break in a chat box sends the message.
    if enter or "\n" in text or "\r" in text or k.split("+")[-1:] == ["enter"]:
        if CHAT.search(f"{title} {exe}"):
            return "send"
        for s in (label, what):
            if m := RISKY.search(s or ""):
                return m.group(0).lower()
    return None


def _serious(action, exe, title, label, what, text, k, enter):
    exe, sends = exe.lower(), enter or "\n" in text or "\r" in text or k.split("+")[-1:] == ["enter"]
    if sends and exe in COMMANDS:
        return "run a command"
    if exe == "regedit.exe" and action != "press":
        return "change the registry"
    if sends and exe == "explorer.exe" and title.strip().lower() == "run":
        return "use the Run box"
    if k == "shift+delete" and exe == "explorer.exe":
        return "delete for good"
    if action == "click" and exe == "claude.exe" and any(GRANT.search(s or "") for s in (label, what)):
        return "give Claude permission"      # it must not approve its own kind's requests
    if action == "click" or sends:
        for s in (label, what):
            if m := SERIOUS.search(s or ""):
                return m.group(0).lower()
            if MONEY.search(title) and (m := GO_ON.search(s or "")):
                return f"{m.group(0).lower()} on a payment page"
        if sends and MONEY.search(title):
            return "press Enter on a payment page"
    return None
