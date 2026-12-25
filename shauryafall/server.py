"""The tools Claude gets, served over MCP on this PC only, behind a random token."""
import asyncio
import re
import secrets
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import uvicorn
from mcp.server.fastmcp import FastMCP, Image

from .frames import Frames
from .guard import Guard
from .away import KEYS, WATCH, Chat, changed, label as ai_label
from . import learned
from .config import HOME
from .private import CHATS, ONLY_CHAT, is_private
from .control import Control, ControlError
from .safety import needs_yes


NOTES = {"question": "Questions", "task": "Important"}


def write_note(kind, title, body, control=None, show=None):
    """One file, so one Notepad tab, for questions and one for important things; each new entry goes at the end."""
    folder = HOME / "notes"
    folder.mkdir(parents=True, exist_ok=True)
    name = NOTES.get(kind, "Questions")
    f = folder / f"{name}.txt"
    head = "" if f.exists() else f"{name.upper()}\n{'=' * 60}\n"
    title, body = title.strip(), body.strip()
    entry = f"\n{time.strftime('%d %b %Y, %I:%M %p')}\n{'Q: ' if kind == 'question' else '• '}{title}\n"
    entry += (f"\n{body}\n" if body else "") + f"{'-' * 60}\n"
    with f.open("a", encoding="utf-8-sig" if head else "utf-8") as out:
        out.write(head + entry)
    if show is None:
        show = kind == "question"        # answers come up at once; important things wait until asked for
    if show:
        show_note(kind, control)
    return f


def show_note(kind, control=None):
    f = HOME / "notes" / f"{NOTES.get(kind, 'Questions')}.txt"
    if not f.exists():
        return None
    # Notepad does not reload a file that changed, so its old tab is closed first (only when unchanged), then opened again.
    if control:
        try:
            control.close_tab("notepad.exe", f.name)
        except Exception:
            pass
    subprocess.Popen(["notepad.exe", str(f)])
    return f


class Server:
    def __init__(self, control: Control, ui, settings):
        self.c, self.ui, self.s = control, ui, settings
        self.chat, self.now, self.seen, self.at = None, "", None, None      # the chat being answered, the running task, the last picture
        self.guard = Guard(settings)
        self.token = secrets.token_urlsafe(32)
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="hands")
        self.pool.submit(control.start).result(20)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.mcp = FastMCP("fall", stateless_http=True)
        self._tools()

    @property
    def config(self):
        return {"mcpServers": {"fall": {"type": "http", "url": f"http://127.0.0.1:{self.port}/mcp",
                                        "headers": {"Authorization": f"Bearer {self.token}"}}}}

    mark = secrets.token_hex(4)            # shows a note in a tool result is from the app, not from the screen

    @staticmethod
    def meanwhile():
        """Set by the brain: what the user said since the task started."""
        return ""

    frames = None

    @staticmethod
    def busy():
        """Set by the brain: is a task running."""
        return False

    def start(self):
        self.frames = Frames(lambda: self.busy(), window=lambda: float(self.s.get("settle_seconds", 1.0)))
        inner, want = self.mcp.streamable_http_app(), f"Bearer {self.token}".encode()

        async def app(scope, receive, send):
            if scope["type"] == "http":
                got = dict(scope["headers"]).get(b"authorization", b"")
                if not secrets.compare_digest(got, want):
                    await send({"type": "http.response.start", "status": 401, "headers": []})
                    await send({"type": "http.response.body", "body": b""})
                    return
            await inner(scope, receive, send)
        srv = uvicorn.Server(uvicorn.Config(app, log_config=None, lifespan="on"))
        threading.Thread(target=lambda: srv.run(sockets=[self.sock]), daemon=True).start()
        end = time.time() + 10
        while not srv.started and time.time() < end:
            time.sleep(0.05)

    async def _run(self, fn, *a):
        return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *a)

    async def _see(self, note="", wait=0.3, act=None, acted=True):
        await asyncio.sleep(wait)
        self.at = (await self._run(self.c.front))[0]      # keys go to this window or nowhere
        began = time.perf_counter()
        jpg, text = await self._run(self.c.look)
        print(f"  capture {(time.perf_counter() - began) * 1000:.0f} ms", flush=True)
        warn = self.guard.seen(act, self.seen, jpg) if acted else ""
        note = f"{note} {warn}".strip() if warn else note
        self.seen = jpg
        if said := self.meanwhile():
            note = f"[user-{self.mark}] The user just said, while you were working: {said}\n{note}"
        return [f"{note}\n{text}" if note else text, Image(data=jpg, format="jpeg")]

    def _may_act(self):
        self.c.check()
        if why := self.guard.limit():
            raise ControlError(f"{why} Do nothing more: tell the user in one sentence what is done and what is left.")
        if self.s["mode"] == "show":
            raise ControlError("Show-only mode: you may only look and point. Tell the user what to do.")

    @property
    def watching(self):
        return self.now.startswith(WATCH)

    async def _same_window(self):
        """Another window can come to the front between looking and typing. Words must not land in it."""
        if self.at and (await self._run(self.c.front))[0] != self.at:
            raise ControlError("Another window came to the front, so nothing more was typed. Call look, go back to the right window "
                               "and click the box again. If this keeps happening, stop: the user is using the PC.")

    async def _only_chat(self, ok=True):
        """While answering for the user it may touch the chat window and nothing else, whatever a message asks for."""
        if not self.watching:
            return
        if not self.chat:
            raise ControlError("The user ended the chat. Stop.")
        if not ok or (await self._run(self.c.front))[1] != self.chat.exe:
            raise ControlError("While answering a chat you may only use that chat. Reply DONE.")

    def news(self):
        """Runs between tasks: did anything change in the chat since Claude last looked?"""
        if self.c.front()[1] != self.chat.exe:
            return False                     # the user is doing something else
        now = self.c.look()[0]
        if not changed(self.seen, now):
            return False
        self.seen = now                      # each change is reported once
        return True

    async def _gate(self, action, what, t=None, **kw):
        """Risky steps wait for the user's click on Allow."""
        self._may_act()
        if t:
            exe, title = t.exe, t.title
            kw.setdefault("label", t.label)
        else:
            _, exe, title = await self._run(self.c.front)
        why = needs_yes(action, exe=exe, title=title, what=what, less=bool(self.s.get("ask_less")), **kw)
        if why:
            ok = await asyncio.wrap_future(self.ui.ask(what or action, why, title))
            self.c.check()
            if not ok:
                raise ControlError("The user said no to this step. Do not try another way. Ask what they want.")
            if t is None and (await self._run(self.c.front))[1:] != (exe, title):
                raise ControlError("The front window changed while waiting. Call look again.")

    async def _fly(self, t, label):
        self.ui.fly(t.x, t.y, label)
        await asyncio.sleep(0.25)
        self.c.check()

    def _tools(self):
        c, run = self.c, self._run
        lock = asyncio.Lock()

        def tool(**kw):
            return self.mcp.tool(structured_output=False, **kw)

        @tool()
        async def look() -> list:
            """See the screen: a screenshot plus the controls in the front window, with ids."""
            async with lock:
                return await self._see(wait=0, acted=False)

        @tool()
        async def click(what: str, element: str = "", x: int | None = None, y: int | None = None,
                        button: str = "left", count: int = 1, real_mouse: bool = False) -> list:
            """Click a control by id (best) or by screenshot x,y. `what` is a short honest description
            the user sees, such as "Open the Files tab". count=2 is a double click. This leaves the user's own pointer alone; only if a
            click clearly did nothing, repeat it with real_mouse=true."""
            async with lock:
                if button not in ("left", "right", "middle"):
                    raise ControlError("button is left, right or middle")
                await self._only_chat()
                t = await run(c.resolve, element or None, x, y)
                act = ("click", t.label, t.x, t.y, button, count)
                if why := self.guard.repeat(act):
                    raise ControlError(why)
                await self._gate("click", what, t)
                await self._fly(t, what)
                # The screen may have changed while the user was deciding.
                t2 = await run(c.resolve, element or None, x, y)
                if (t2.exe, t2.label) != (t.exe, t.label):
                    raise ControlError("The screen changed under that spot. Call look again.")
                await run(c.click, t2, button, max(1, min(count, 3)), real_mouse)
                self.ui.ping()
                return await self._see(f"Clicked {t2.label or 'that spot'}.", act=act)

        @tool(name="type")
        async def type_(text: str, what: str = "Type", enter: bool = False, ai_reply: bool = False,
                        element: str = "") -> list:
            """Type into a text box. Give its id as `element` and it is clicked first, in this same step; without it the text
            goes to whatever has focus. enter=true presses Enter after.
            In chat apps Enter sends the message. ai_reply=true only for a chat reply that you made up yourself and that goes out
            without the user giving its words; the app then labels it. Never for words the user dictated."""
            async with lock:
                if len(text) > 4000:
                    raise ControlError("Type at most 4000 characters at a time.")
                await self._only_chat()
                if element:
                    t = await run(c.resolve, element, None, None)
                    await self._gate("click", what, t)
                    await self._fly(t, what)
                    await run(c.click, t, "left", 1, False)
                    await asyncio.sleep(0.1)
                    await self._same_window()
                if is_private(text, self.now) and not CHATS.search(" ".join((await run(c.front))[1:])):
                    raise ControlError(ONLY_CHAT)
                if self.watching or ai_reply:
                    text = ai_label(text)
                label = await run(c.focus_label)
                await self._gate("type", f'{what}: "{text[:120]}"', text=text, enter=enter, label=label)
                await self._same_window()
                if enter and not self.guard.send(text, self.now):
                    raise ControlError("That exact text was already sent in this task. Do not send it again. Check the screen.")
                await run(c.type, text)
                if enter:
                    await self._same_window()
                    await run(c.press, "enter")
                return await self._see("Typed.")

        @tool()
        async def press(keys: str, what: str = "", times: int = 1) -> list:
            """Press a key or shortcut, such as enter, ctrl+l, alt+tab, volumeup."""
            async with lock:
                await self._only_chat(keys.lower() in KEYS)
                if why := self.guard.repeat(("press", keys.lower())):
                    raise ControlError(why)
                label = await run(c.focus_label)
                await self._gate("press", what or f"Press {keys}", keys=keys, label=label)
                await self._same_window()
                await run(c.press, keys, times)
                return await self._see(f"Pressed {keys}.", act=("press", keys.lower()))

        @tool()
        async def scroll(direction: str, notches: int = 5, element: str = "",
                         x: int | None = None, y: int | None = None) -> list:
            """Scroll up, down, left or right over a control or point."""
            async with lock:
                self._may_act()
                if direction not in ("up", "down", "left", "right"):
                    raise ControlError("direction is up, down, left or right")
                t = await run(c.resolve, element or None, x, y)
                await self._fly(t, f"Scroll {direction}")
                await run(c.scroll, t, direction, notches)
                return await self._see()

        @tool()
        async def drag(what: str, x1: int, y1: int, x2: int, y2: int) -> list:
            """Drag from one screenshot point to another."""
            async with lock:
                await self._only_chat(False)
                a = await run(c.resolve, None, x1, y1)
                b = await run(c.resolve, None, x2, y2)
                for t in (a, b):
                    await self._gate("click", what, t)
                await self._fly(a, what)
                self.ui.fly(b.x, b.y, what)
                await run(c.drag, a, b)
                return await self._see("Dragged.")

        @tool(name="open")
        async def open_(name: str) -> list:
            """Open an app from the Start menu by name, or a website by address."""
            async with lock:
                self._may_act()
                await self._only_chat(False)
                if any(k in name.lower() for k in ("powershell", "command prompt", "terminal", "registry")):
                    if not await asyncio.wrap_future(self.ui.ask(f"Open {name}", "open a system tool", "")):
                        raise ControlError("The user said no.")
                self.ui.state("working", f"Open {name}")
                got = await run(c.open, name)
                return await self._see(f"Opened {got}. If it is still loading, use wait.", 1.4)

        @tool()
        async def note(question: str, answer: str, about_partner: bool, kind: str = "question") -> str:
            """Add to the user's Notepad list. kind="question": the question and your full answer. kind="task": something important to
            do or remember, as `question`, with any details in `answer`. Plain text, short lines, blank lines between parts."""
            async with lock:
                c.check()
                if about_partner or is_private(question, answer, self.now):
                    raise ControlError(ONLY_CHAT)
                self.ui.state("working", "Writing it down")
                await run(write_note, kind, question, answer, c)
                return "Shown in Notepad." if kind == "question" else "Noted in the background."

        @tool()
        async def learn(lesson: str, replaces: str = "", kind: str = "rule") -> str:
            """Remember how the user wants something done: one short, general sentence in English, from what the user said
            themselves. `replaces` is the exact earlier line this corrects. kind="word" stores a misheard word as "heard = meant"."""
            async with lock:
                c.check()
                if self.watching:
                    raise ControlError("Only the user can teach you, not a chat.")
                return "Learned." if await run(learned.add, lesson, replaces, kind) else "That is private and is not stored."

        @tool()
        async def show_notes(kind: str = "task") -> str:
            """Open the user's list in Notepad: kind="task" for the important things, "question" for past answers."""
            async with lock:
                c.check()
                return "Shown." if await run(show_note, kind, c) else "That list is empty."

        @tool()
        async def chat_start(name: str) -> str:
            """Begin answering the chat that is open now, as the user's AI assistant, while the user is busy. Only when the user
            asked for it. `name` is the person as shown at the top of that chat."""
            async with lock:
                self._may_act()
                await self._only_chat(False)
                if not self.s.get("only_me") and not await asyncio.wrap_future(
                        self.ui.ask(f"Answer {name} as your AI assistant", "send messages while you are busy", "")):
                    raise ControlError("The user said no.")
                self.chat = Chat(name, (await run(c.front))[1])
                self.ui.chat(name)
                return "Started. The app tells you when a message comes. Reply DONE now and send nothing yet."

        @tool()
        async def chat_stop() -> str:
            """Stop answering the chat for the user."""
            self.chat = None
            self.ui.chat("")
            return "Stopped."

        @tool()
        async def tell(text: str) -> str:
            """Say something to the user out loud. Use English letters, also for Hindi."""
            self.ui.tell(text)
            return "Said."

        @tool()
        async def switch_window(title: str) -> list:
            """Bring an open window to the front by part of its title."""
            async with lock:
                self._may_act()
                await self._only_chat(False)
                return await self._see(f"In front: {await run(c.focus_window, title)}")

        @tool()
        async def point(label: str, element: str = "", x: int | None = None, y: int | None = None) -> str:
            """Fly the arrow to something and show a label, without clicking. For "show me how"."""
            async with lock:
                t = await run(c.resolve, element or None, x, y)
                self.ui.fly(t.x, t.y, label)
                await asyncio.sleep(2.2)
                return "Shown."

        @tool()
        async def wait(seconds: float = 2) -> list:
            """Wait up to 10 seconds for something to load, then look. Returns sooner once the screen stops changing."""
            async with lock:
                stable, changes = await asyncio.to_thread(self.frames.settled, max(0.2, min(seconds, 10)))
                note = "The screen is still now." if stable else "The screen is still changing."
                if changes > 1:
                    note += " It changed several times while you waited, so something may have appeared and gone."
                return await self._see(note, wait=0, acted=False)
