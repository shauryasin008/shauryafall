"""Eyes and hands: screenshots, Windows UI Automation, mouse and keyboard.
Everything here runs on one worker thread (see server.py)."""
import ctypes
import io
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes as w
from dataclasses import dataclass

import mss
from PIL import Image, ImageDraw

from .safety import norm_keys

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwm = ctypes.WinDLL("dwmapi")
ULONG_PTR = ctypes.c_size_t
u32.WindowFromPoint.argtypes = [w.POINT]
u32.WindowFromPoint.restype = w.HWND
u32.GetForegroundWindow.restype = w.HWND
u32.GetAncestor.argtypes = [w.HWND, w.UINT]
u32.GetAncestor.restype = w.HWND
u32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
u32.VkKeyScanW.argtypes = [w.WCHAR]
u32.VkKeyScanW.restype = ctypes.c_short
k32.OpenProcess.restype = w.HANDLE
k32.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
k32.CloseHandle.argtypes = [w.HANDLE]
for f in ("GetWindowTextW", "GetWindowThreadProcessId", "IsWindowVisible", "IsIconic", "ShowWindow",
          "SetForegroundWindow", "GetWindowTextLengthW"):
    getattr(u32, f).argtypes = {
        "GetWindowTextW": [w.HWND, w.LPWSTR, ctypes.c_int],
        "GetWindowThreadProcessId": [w.HWND, ctypes.POINTER(w.DWORD)],
        "ShowWindow": [w.HWND, ctypes.c_int]}.get(f, [w.HWND])
dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", w.DWORD), ("u", _U)]


VK = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08, "delete": 0x2E,
      "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25,
      "up": 0x26, "right": 0x27, "down": 0x28, "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
      "volumeup": 0xAF, "volumedown": 0xAE, "mute": 0xAD, "playpause": 0xB3, "printscreen": 0x2C,
      **{f"f{i}": 0x6F + i for i in range(1, 13)}}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0xAF, 0xAE, 0xAD, 0xB3}

TYPES = {50000: "button", 50002: "checkbox", 50003: "dropdown", 50004: "textbox", 50005: "link",
         50007: "item", 50011: "menu item", 50013: "radio", 50015: "slider", 50016: "spinner",
         50019: "tab", 50024: "tree item", 50029: "row", 50030: "document", 50031: "split button",
         50020: "text"}


def default_browser():
    import winreg
    key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        prog = winreg.QueryValueEx(k, "ProgId")[0]
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command") as k:
        cmd = os.path.expandvars(winreg.QueryValueEx(k, "")[0])
    return re.match(r'"([^"]+)"|(\S+)', cmd).group(0).strip('"')


def site_name(url):
    """"snapchat" for https://www.snapchat.com or snapchat.com/web; "" for a particular page, which must really be opened."""
    m = re.match(r"(?:https?://)?(?:www\.|web\.)?([\w-]+)\.com(?:/web)?/?$", url, re.I)
    return m[1].lower() if m else ""


def shows(title, name):
    """Is this window or tab title that app or site? "(2) Instagram • Chats" is; "fix the snapchat bug" is not."""
    t = re.sub(r"^\(\d+\+?\)\s*", "", title.strip().lower())
    return any(re.match(rf"{re.escape(name.lower())}(?![\w.])", part.strip()) for part in re.split(r"[|•·–—]| - ", t))


class ControlError(Exception):
    """A plain message for the model."""


class Stopped(ControlError):
    pass


@dataclass
class Target:
    x: int
    y: int
    label: str
    exe: str
    title: str
    com: object = None      # the control itself, when Windows knows it
    kind: str = ""


@dataclass
class El:
    com: object
    kind: str
    name: str
    rect: tuple
    password: bool


class Control:
    MAX_EDGE = 1400

    def __init__(self, stop: threading.Event, front_only=lambda: False):
        self.stop, self.front_only = stop, front_only
        self.scale, self.origin = 1.0, (0, 0)
        self.els: dict[str, El] = {}
        self.ids: dict[tuple, str] = {}     # (type, name, place) -> id
        self.next_id = 0
        self.last_esc = 0.0       # when we pressed Esc ourselves
        self.apps: dict[str, str] | None = None
        self.uia = None

    # ---- setup -----------------------------------------------------------
    def start(self):
        import sys
        sys.coinit_flags = 0      # multithreaded COM on this worker thread
        import comtypes.client as cc
        self.m = m = cc.GetModule("UIAutomationCore.dll")
        self.uia = cc.CreateObject("{e22ad333-b25f-460c-83d0-0581107395c9}", interface=m.IUIAutomation2)
        self.uia.ConnectionTimeout = self.uia.TransactionTimeout = 3000
        self.cache = self.uia.CreateCacheRequest()
        for p in (30001, 30003, 30005, 30010, 30019, 30022, 30008):
            self.cache.AddProperty(p)
        cond = None
        for t in TYPES:
            c = self.uia.CreatePropertyCondition(30003, t)
            cond = c if cond is None else self.uia.CreateOrCondition(cond, c)
        on = self.uia.CreatePropertyCondition(30022, False)
        self.cond = self.uia.CreateAndCondition(cond, on)

    def check(self):
        if self.stop.is_set():
            raise Stopped("The user stopped this task. Do nothing more.")

    # ---- windows ---------------------------------------------------------
    @staticmethod
    def title(h):
        n = u32.GetWindowTextLengthW(h) + 1
        b = ctypes.create_unicode_buffer(n)
        u32.GetWindowTextW(h, b, n)
        return b.value

    @staticmethod
    def pid(h):
        p = w.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        return p.value

    def exe(self, h):
        p = k32.OpenProcess(0x1000, False, self.pid(h))
        if not p:
            return ""
        try:
            b, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            k32.QueryFullProcessImageNameW(p, 0, b, ctypes.byref(n))
            return os.path.basename(b.value)
        finally:
            k32.CloseHandle(p)

    @staticmethod
    def frame(h):
        r = w.RECT()
        if dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):
            u32.GetWindowRect(w.HWND(h), ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def windows(self):
        out = []

        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def cb(h, _):
            cloaked = w.DWORD()
            dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)
            t = self.title(h)
            if (u32.IsWindowVisible(h) and t and not cloaked.value and self.pid(h) != os.getpid()
                    and t != "Program Manager"):
                out.append((h, t))
            return True
        u32.EnumWindows(cb, 0)
        return out

    def front(self):
        h = u32.GetForegroundWindow()
        return (h, self.exe(h), self.title(h)) if h else (None, "", "")

    # ---- seeing ----------------------------------------------------------
    def look(self):
        self.check()
        h, exe, title = self.front()
        with mss.mss() as s:
            mon = s.monitors[1]
            shot = s.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        self.origin = (mon["left"], mon["top"])
        mine = h and self.pid(h) == os.getpid()
        if self.front_only():
            keep = Image.new("RGB", img.size)
            if h and not mine:
                l, t, r, b = self.frame(h)
                box = (max(0, l - mon["left"]), max(0, t - mon["top"]),
                       min(img.width, r - mon["left"]), min(img.height, b - mon["top"]))
                if box[2] > box[0] and box[3] > box[1]:
                    keep.paste(img.crop(box), box[:2])
            img = keep
        self.els = {}
        if h and not mine:
            self._read(h, mon)
        d = ImageDraw.Draw(img)
        for e in self.els.values():      # password boxes never leave this PC
            if e.password:
                l, t, r, b = e.rect
                d.rectangle((l - mon["left"], t - mon["top"], r - mon["left"], b - mon["top"]), fill="black")
        self.scale = max(1.0, max(img.size) / self.MAX_EDGE)
        size = (round(img.width / self.scale), round(img.height / self.scale))
        img = img.resize(size, Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=78)
        lines = [f"Screenshot {size[0]}x{size[1]}. Window in front: {title!r} ({exe})."]
        if not self.front_only():
            others = [t[:60] for x, t in self.windows() if x != h][:12]
            lines.append("Other open windows: " + ("; ".join(others) or "none"))
        lines.append("Controls in the front window (id, type, name, centre in the screenshot):")
        for i, e in self.els.items():
            cx, cy = self._to_img(*self._mid(e.rect))
            lines.append(f"{i} {e.kind} {e.name!r} ({cx},{cy})" + (" password, off limits" if e.password else ""))
        if not self.els:
            lines.append("none reported; use x,y from the screenshot")
        return buf.getvalue(), "\n".join(lines)

    def _read(self, h, mon):
        try:
            root = self.uia.ElementFromHandle(h)
            found = root.FindAllBuildCache(4, self.cond, self.cache)
            total = found.Length
        except Exception:
            return
        texts, n = 0, 0
        for i in range(min(total, 1500)):
            try:
                e = found.GetElement(i)
                r = e.CachedBoundingRectangle
                kind, name = TYPES[e.CachedControlType], (e.CachedName or "").strip()
                pw, enabled = bool(e.CachedIsPassword), e.CachedIsEnabled
            except Exception:
                continue
            rect = (r.left, r.top, r.right, r.bottom)
            cx, cy = self._mid(rect)
            if (rect[2] - rect[0] < 4 or rect[3] - rect[1] < 4
                    or not (mon["left"] <= cx < mon["left"] + mon["width"])
                    or not (mon["top"] <= cy < mon["top"] + mon["height"])):
                continue
            if kind == "text":
                texts += 1
                if texts > 40 or not name:
                    continue
            if not enabled or (not name and kind not in ("textbox", "document")):
                continue
            n += 1
            name = re.sub(r"\s+", " ", name)[:80]
            key = (h, kind, name, rect)
            if key not in self.ids:
                self.next_id += 1
                self.ids[key] = f"e{self.next_id}"
            self.els[self.ids[key]] = El(e, kind, name, rect, pw)
            if n >= 160:
                break

    @staticmethod
    def _mid(r):
        return (r[0] + r[2]) // 2, (r[1] + r[3]) // 2

    def _to_img(self, x, y):
        return round((x - self.origin[0]) / self.scale), round((y - self.origin[1]) / self.scale)

    def to_screen(self, x, y):
        return round(x * self.scale + self.origin[0]), round(y * self.scale + self.origin[1])

    def resolve(self, element=None, x=None, y=None, guard=True) -> Target:
        """Turn an element id or screenshot point into a checked screen point."""
        self.check()
        label, el, com, kind = "", None, None, ""
        if element:
            el = self.els.get(element)
            if not el:
                raise ControlError(f"No control {element}. Call look and use a fresh id.")
            if el.password:
                raise ControlError("That is a password box. Ask the user to fill it in.")
            try:
                r = el.com.CurrentBoundingRectangle
                rect = (r.left, r.top, r.right, r.bottom)
                now = re.sub(r"\s+", " ", el.com.CurrentName or "").strip()[:80]
            except Exception:
                raise ControlError("That control is gone. Call look again.") from None
            if rect[2] <= rect[0]:
                raise ControlError("That control is not visible now. Call look again.")
            if now != el.name:
                raise ControlError(f"That control now says {now!r}. Call look again.")
            px, py = self._mid(rect)
            label, com, kind = el.name, el.com, el.kind
        elif x is not None and y is not None:
            px, py = self.to_screen(x, y)
            try:
                com = self.uia.ElementFromPoint(self.m.tagPOINT(px, py))
                label, kind = com.CurrentName or "", TYPES.get(com.CurrentControlType, "")
            except Exception:
                label, com = "", None
        else:
            raise ControlError("Give an element id, or both x and y.")
        h = u32.GetAncestor(u32.WindowFromPoint(w.POINT(px, py)), 2)
        if guard and h and self.pid(h) == os.getpid():
            raise ControlError("That is Shaurya Fall's own window. It is off limits.")
        if el:
            f = u32.GetForegroundWindow()
            if h and f and self.pid(h) != self.pid(f):
                raise ControlError("Another window covers that control. Call look again.")
        return Target(px, py, re.sub(r"\s+", " ", label)[:80], self.exe(h) if h else "",
                      self.title(h) if h else "", com, kind)

    # ---- acting ----------------------------------------------------------
    @staticmethod
    def _send(*items):
        arr = (INPUT * len(items))(*items)
        if u32.SendInput(len(items), arr, ctypes.sizeof(INPUT)) != len(items):
            raise ControlError("Windows blocked the input. The window may be running as administrator.")

    @staticmethod
    def _mouse(flags, data=0):
        return INPUT(0, _U(mi=MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))

    @staticmethod
    def _key(vk=0, scan=0, flags=0):
        return INPUT(1, _U(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))

    @staticmethod
    def cursor():
        p = w.POINT()
        u32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def _wait_for_hand(self):
        """Let the user finish moving the mouse before borrowing it."""
        end = time.time() + 6
        a = self.cursor()
        while True:
            self.check()
            time.sleep(0.09)
            b = self.cursor()
            held = u32.GetAsyncKeyState(1) & 0x8000 or u32.GetAsyncKeyState(2) & 0x8000
            if a == b and not held:
                return b
            if time.time() > end:
                raise ControlError("The user is using the mouse. Wait a moment, then look again.")
            a = b

    def _pattern(self, com, name):
        ids = {"Invoke": 10000, "ExpandCollapse": 10005, "SelectionItem": 10010, "Toggle": 10015}
        p = com.GetCurrentPattern(ids[name])
        return p.QueryInterface(getattr(self.m, f"IUIAutomation{name}Pattern")) if p else None

    def press_control(self, t: Target, count=1):
        """Work the control through Windows, so the user's pointer never moves.
        Returns False when the control offers no such way."""
        com, kind = t.com, t.kind
        if not com:
            return False
        if kind == "textbox" and count == 1:
            try:
                com.SetFocus()
                for _ in range(10):        # browsers report focus a moment late
                    if com.CurrentHasKeyboardFocus:
                        return True
                    time.sleep(0.05)
                return False
            except Exception:
                return False
        if kind in ("document", "slider", "spinner"):
            return False
        order = ["Invoke", "Toggle", "SelectionItem", "ExpandCollapse"]
        if count == 1 and kind in ("item", "row", "tree item", "tab", "radio"):
            order = ["SelectionItem", "Invoke", "Toggle", "ExpandCollapse"]
        elif kind == "dropdown":
            order = ["ExpandCollapse", "Invoke"]
        if count > 1:
            order = ["Invoke"]
        walk = self.uia.ControlViewWalker
        for _ in range(3):                 # the words inside a link belong to the link
            for name in order:
                try:
                    p = self._pattern(com, name)
                except Exception:
                    p = None
                if not p:
                    continue
                try:
                    if name == "ExpandCollapse":
                        p.Collapse() if p.CurrentExpandCollapseState == 1 else p.Expand()
                    else:
                        getattr(p, {"SelectionItem": "Select"}.get(name, name))()
                    return True
                except Exception as e:
                    # A timeout means the press landed and the app is busy. Never press twice.
                    if getattr(e, "hresult", 0) & 0xFFFFFFFF == 0x80131505:
                        return True
            if kind not in ("text", ""):
                break
            try:
                com = walk.GetParentElement(com)
                kind = TYPES.get(com.CurrentControlType, "")
            except Exception:
                break
        return False

    def click(self, t: Target, button="left", count=1, real_mouse=False):
        if button == "left" and count < 3 and not real_mouse and self.press_control(t, count):
            return
        back = self._wait_for_hand()
        down, up = {"left": (2, 4), "right": (8, 16), "middle": (32, 64)}[button]
        u32.SetCursorPos(t.x, t.y)
        try:
            time.sleep(0.04)
            for _ in range(count):
                self._send(self._mouse(down))
                time.sleep(0.02)
                self._send(self._mouse(up))
                time.sleep(0.05)
        finally:
            u32.SetCursorPos(*back)

    def drag(self, a: Target, b: Target):
        back = self._wait_for_hand()
        u32.SetCursorPos(a.x, a.y)
        time.sleep(0.05)
        self._send(self._mouse(2))
        try:
            for i in range(1, 25):
                self.check()
                u32.SetCursorPos(a.x + (b.x - a.x) * i // 24, a.y + (b.y - a.y) * i // 24)
                time.sleep(0.015)
            time.sleep(0.08)
        finally:
            self._send(self._mouse(4))
            u32.SetCursorPos(*back)

    def _patch(self, t):
        """A small picture around the target, to see whether a scroll did anything. Stays here."""
        with mss.mss() as s:
            m = s.monitors[1]
            l, tp = max(m["left"], t.x - 250), max(m["top"], t.y - 200)
            return s.grab({"left": l, "top": tp, "width": min(500, m["left"] + m["width"] - l),
                           "height": min(400, m["top"] + m["height"] - tp)}).rgb

    def _post_wheel(self, t, direction, notches):
        h = u32.WindowFromPoint(w.POINT(t.x, t.y))
        if not h:
            return False
        before = self._patch(t)
        msg = 0x020A if direction in ("up", "down") else 0x020E
        step = 120 if direction in ("up", "right") else -120
        where = ((t.y & 0xFFFF) << 16) | (t.x & 0xFFFF)
        for _ in range(max(1, min(notches, 30))):
            self.check()
            u32.PostMessageW(h, msg, (step & 0xFFFF) << 16, where)
            time.sleep(0.02)
        time.sleep(0.35)
        return self._patch(t) != before

    def scroll(self, t: Target, direction, notches):
        if self._post_wheel(t, direction, notches):
            return
        back = self._wait_for_hand()
        u32.SetCursorPos(t.x, t.y)
        try:
            flag = 0x0800 if direction in ("up", "down") else 0x1000
            step = 120 if direction in ("up", "right") else -120
            for _ in range(max(1, min(notches, 30))):
                self.check()
                self._send(self._mouse(flag, step))
                time.sleep(0.02)
        finally:
            time.sleep(0.05)
            u32.SetCursorPos(*back)

    def focus_is_password(self):
        try:
            return bool(self.uia.GetFocusedElement().CurrentIsPassword)
        except Exception:
            return False

    def focus_label(self):
        try:
            return (self.uia.GetFocusedElement().CurrentName or "")[:80]
        except Exception:
            return ""

    def type(self, text):
        if self.focus_is_password():
            raise ControlError("The cursor is in a password box. Ask the user to type it.")
        home = u32.GetForegroundWindow()
        for ch in text.replace("\r\n", "\n"):
            self.check()
            if u32.GetForegroundWindow() != home:
                raise ControlError("Another window came to the front, so typing stopped. Call look.")
            if ch in "\n\t":
                self._tap([VK["enter" if ch == "\n" else "tab"]])
            else:
                raw = ch.encode("utf-16-le")
                for i in range(0, len(raw), 2):
                    s = int.from_bytes(raw[i:i + 2], "little")
                    self._send(self._key(0, s, 4), self._key(0, s, 6))
            time.sleep(0.008)

    def _tap(self, vks):
        ext = lambda v: 1 if v in EXTENDED else 0
        self._send(*[self._key(v, 0, ext(v)) for v in vks],
                   *[self._key(v, 0, ext(v) | 2) for v in reversed(vks)])

    @staticmethod
    def copy_screen():
        """A screenshot on the clipboard. Windows' own key would also save it as a file."""
        import win32clipboard
        with mss.mss() as s:
            shot = s.grab(s.monitors[1])
        buf = io.BytesIO()
        Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").save(buf, "BMP")     # in memory
        for tries in range(20):              # another program may be holding the clipboard for a moment
            try:
                win32clipboard.OpenClipboard()
                break
            except Exception:
                if tries == 19:
                    raise ControlError("The clipboard is busy. Try again.")
                time.sleep(0.05)
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_DIB, buf.getvalue()[14:])
        finally:
            win32clipboard.CloseClipboard()

    def press(self, keys, times=1):
        if norm_keys(keys) == "win+printscreen":
            self.check()
            return self.copy_screen()
        vks = []
        for p in norm_keys(keys).split("+"):
            if p in VK:
                vks.append(VK[p])
            elif len(p) == 1 and (s := u32.VkKeyScanW(p)) != -1:
                vks.append(s & 0xFF)
            else:
                raise ControlError(f"Unknown key {p!r}.")
        if VK["esc"] in vks:
            self.last_esc = time.time()
        for _ in range(max(1, min(times, 30))):
            self.check()
            self._tap(vks)
            time.sleep(0.04)

    def focus_window(self, name):
        for h, t in self.windows():
            if name.lower() in t.lower():
                if u32.IsIconic(h):
                    u32.ShowWindow(h, 9)
                self._tap([VK["alt"]])   # Windows only lets an active app change the front window
                u32.SetForegroundWindow(h)
                time.sleep(0.3)
                if u32.GetForegroundWindow() == h:
                    return t
                raise ControlError(f"Windows would not bring {t!r} to the front.")
        raise ControlError(f"No open window matches {name!r}.")

    def _bring(self, h):
        if u32.IsIconic(h):
            u32.ShowWindow(h, 9)
        self._tap([VK["alt"]])      # Windows only lets an active app change the front window
        u32.SetForegroundWindow(h)
        time.sleep(0.3)
        return u32.GetForegroundWindow() == h

    def reuse(self, name):
        """Go to it if it is already open, as a window or a browser tab. Returns its title, or None."""
        wins = self.windows()
        if name == "browser":
            exe = os.path.basename(default_browser()).lower()
            return next((t for h, t in wins if self.exe(h).lower() == exe and self._bring(h)), None)
        site = site_name(name) or ("" if "." in name or ":" in name else name.strip())
        if not site:
            return None
        for h, t in wins:
            if shows(t, site) and self._bring(h):
                return t
        for h, _ in wins:           # a tab behind the one showing
            try:
                tabs = self.uia.ElementFromHandle(h).FindAll(4, self.uia.CreatePropertyCondition(30003, 50019))
                for i in range(tabs.Length):
                    tab = tabs.GetElement(i)
                    if shows(tab.CurrentName or "", site) and self._bring(h):
                        self._pattern(tab, "SelectionItem").Select()
                        return tab.CurrentName
            except Exception:
                continue
        return self._step_tabs(site, wins)

    def _step_tabs(self, site, wins):
        """Some browsers (Dia) tell Windows about the showing tab only, so go through tabs 1 to 9 and read the title."""
        browsers = {os.path.basename(default_browser()).lower(), "dia.exe", "chrome.exe", "msedge.exe", "brave.exe", "firefox.exe"}
        seen = self.__dict__.setdefault("tabs", {})        # (window, number) -> title, from earlier looks
        open_now = {h for h, _ in wins}
        for (h, n), title in list(seen.items()):
            if h in open_now and shows(title, site) and self._bring(h):
                self.check()
                if u32.GetForegroundWindow() == h:
                    self.press(f"ctrl+{n}")
                    time.sleep(0.12)
                    if shows(self.title(h), site):
                        return self.title(h)
                del seen[h, n]                             # tabs have moved since: look again
        for h, _ in wins:
            if self.exe(h).lower() not in browsers or not self._bring(h):
                continue
            for n in range(1, 10):
                self.check()
                if u32.GetForegroundWindow() != h:      # never press keys into another window
                    break
                self.press(f"ctrl+{n}")
                time.sleep(0.12)
                seen[h, n] = self.title(h)
                if shows(seen[h, n], site):
                    return seen[h, n]
        return None

    def close_tab(self, exe, name):
        """Close a tab of that file if it holds no unsaved change, through Windows, with no keys. True if one was closed or none was open."""
        for h, _ in self.windows():
            if self.exe(h).lower() != exe:
                continue
            tabs = self.uia.ElementFromHandle(h).FindAll(4, self.uia.CreatePropertyCondition(30003, 50019))
            for i in range(tabs.Length):
                tab = tabs.GetElement(i)
                label = tab.CurrentName or ""
                if not label.lower().startswith(name.lower() + "."):
                    continue
                if "unmodified" not in label.lower():
                    return False                   # the user is writing in it: leave it alone
                buttons = tab.FindAll(4, self.uia.CreatePropertyCondition(30003, 50000))
                for k in range(buttons.Length):
                    b = buttons.GetElement(k)
                    if "close" in (b.CurrentName or "").lower():
                        self._pattern(b, "Invoke").Invoke()
                        time.sleep(0.3)
                        return True
                return False
        return True

    @staticmethod
    def front_title():
        b = ctypes.create_unicode_buffer(300)
        u32.GetWindowTextW(u32.GetForegroundWindow(), b, 300)
        return b.value

    def load_apps(self):
        """The Start menu, read once."""
        if self.apps is None:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | % { $_.Name + \"`t\" + $_.AppID }"],
                capture_output=True, encoding="utf-8", errors="replace", timeout=30, creationflags=0x08000000).stdout
            self.apps = dict(l.split("\t", 1) for l in out.splitlines() if "\t" in l)
    def open(self, name):
        """Open a Start menu app or an http(s) address. Nothing else can be run. What is open already is only brought up."""
        if got := self.reuse(name):
            return f"{got!r}, which was already open"
        if re.match(r"https?://\S+$", name, re.I):
            os.startfile(name)
            return name
        if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", name) and not name.lower().endswith((".exe", ".bat", ".cmd", ".lnk", ".msi", ".ps1", ".vbs")):
            os.startfile("https://" + name)
            return "https://" + name
        if name == "browser":
            subprocess.Popen([default_browser()])
            return "the default browser"
        self.load_apps()
        q = name.lower().strip()
        hits = sorted((a for a in self.apps if q in a.lower()),
                      key=lambda a: (a.lower() != q, not a.lower().startswith(q), len(a)))
        if not hits:
            raise ControlError(f"No Start menu app matches {name!r}. For a website, give its address.")
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + self.apps[hits[0]]])
        return hits[0]

