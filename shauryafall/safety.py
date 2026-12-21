"""Rules that decide when the user must say yes. They run in the app, so the
model cannot talk its way past them."""
import re

RISKY = re.compile(
    r"\b(send|post|publish|submit|delete|remove|discard|erase|empty|buy|purchase|pay|payment|"
    r"order|checkout|transfer|confirm|book|subscribe|unsubscribe|sign out|log ?out|uninstall|install|"
    r"allow|accept|agree|authori[sz]e|approve|grant|format|reset|shut ?down|restart|call|share|"
    r"overwrite|replace)\b|भेज|हटा|भुगतान|खरीद", re.I)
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


def needs_yes(action: str, *, exe="", title="", label="", what="", text="", keys="", enter=False):
    """Return a short reason when this action needs the user's yes, else None."""
    if exe.lower() in SENSITIVE_APPS:
        return f"act in {exe}"
    if exe.lower() == "explorer.exe" and title.strip().lower() == "run":
        return "use the Run box"
    if action == "click":
        for s in (label, what):
            if m := RISKY.search(s or ""):
                return m.group(0).lower()
    k = norm_keys(keys) if keys else ""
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
