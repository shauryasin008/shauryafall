"""The free engine: NVIDIA's Nemotron vision model, with the user's own key from build.nvidia.com.
It drives the same tools, with the same safety rules, as Claude does."""
import asyncio
import base64
import io
import json
import re
import threading
import time

import httpx
from PIL import Image

from .brain import PROMPT, Brain
from .config import HOME

URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
KEY_FILE = HOME / "nvidia.key"
KEY_PAGE = "https://build.nvidia.com/settings/api-keys"
MAX_STEPS = 40
MAX_IMAGE = 130_000        # bytes; bigger pictures may be refused when sent inline
EXTRA = """

Your tools are called look, click, type, press, scroll, drag, open, switch_window, point and wait.
Use one tool at a time and read its result before the next one. Never say a step is done unless the newest screenshot shows it.
x and y are pixels in the newest screenshot, counted from its top left corner.
How to judge a [heard] message: an instruction to do something on a PC (open, type, write, press, search, play, close, clear...), in any language or mix, IS a request to you, so do it. Narration, small talk, news, lyrics or a video host talking to an audience is not.
[heard] "Notepad kholo aur hello likho" -> do it. [heard] "ab isko band karke Chrome kholo" -> do it.
[heard] "Hey guys, don't forget to subscribe" -> IGNORE. [heard] "haan bhai, kal milte hain" -> IGNORE."""
BLIND = ("No screenshot is available now: NVIDIA cannot take pictures at the moment. Work only from the list of controls, "
         "by element id. If that list is not enough for the task, stop and say so.")


class ApiError(Exception):
    pass


# ---- the key, encrypted by Windows for this user only ----
def save_key(key):
    import win32crypt
    HOME.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_bytes(win32crypt.CryptProtectData(key.encode(), "Shaurya Fall", None, None, None, 0))


def load_key():
    import win32crypt
    try:
        return win32crypt.CryptUnprotectData(KEY_FILE.read_bytes(), None, None, None, 0)[1].decode()
    except Exception:
        return ""


def explain(status, body=""):
    if status in (401, 403):
        return "NVIDIA did not accept the key. Check it, or make a new one."
    if status == 404:
        return "NVIDIA no longer offers this model. Shaurya Fall needs an update."
    if status == 429:
        return "NVIDIA's free limit is reached for now. Wait a minute and try again."
    if status >= 500:
        return "NVIDIA's service is busy or down. Try again in a few minutes."
    return f"NVIDIA refused the request ({status}). {body[:160]}"


def check_key(key, url=URL):
    """Return None when the key works, else a plain reason."""
    try:
        r = httpx.post(url, headers={"Authorization": f"Bearer {key}"}, timeout=60, json={
            "model": MODEL, "max_tokens": 8, "messages": [{"role": "user", "content": "Say ok"}]})
    except httpx.HTTPError:
        return "Could not reach NVIDIA. Check the internet connection."
    # A busy service has still recognised the key.
    return None if r.status_code in (200, 429) else explain(r.status_code, r.text)


def simple(schema):
    """Some servers reject "integer or null", so say "integer" and leave it optional."""
    out = {}
    for name, p in schema.get("properties", {}).items():
        p = {k: v for k, v in p.items() if k != "title"}
        if "anyOf" in p:
            p = {**next(a for a in p.pop("anyOf") if a.get("type") != "null"), **p}
        if p.get("default", 0) is None:
            p.pop("default")
        out[name] = p
    return {"type": "object", "properties": out, "required": schema.get("required", [])}


def small(jpg):
    """Fit the picture under the inline limit without changing its size, so x,y stay right."""
    for q in (62, 48, 36, 26):
        if len(jpg) <= MAX_IMAGE:
            break
        buf = io.BytesIO()
        Image.open(io.BytesIO(jpg)).save(buf, "JPEG", quality=q, optimize=True)
        jpg = buf.getvalue()
    return jpg


class NvidiaBrain(Brain):
    def __init__(self, server, settings, on_text, on_done, url=URL, key=None):
        super().__init__(server, settings, on_text, on_done)
        self.url, self.key = url, key
        self.past, self.tools, self.task, self.loop = [], None, None, None
        self.turn, self.plain = 0, False
        self.waits = (3, 8, 20)
        self.blind_until = 0.0         # NVIDIA is refusing pictures until about then

    def warm(self):
        with self.lock:
            if not self.loop:
                self.loop = asyncio.new_event_loop()
                threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def _write(self, obj):
        self.turn += 1
        self.task = asyncio.run_coroutine_threadsafe(self._work(obj["message"]["content"], self.turn), self.loop)

    def interrupt(self):
        self.srv.c.stop.set()
        with self.lock:
            self.queue.clear()
            if self.busy and self.task:
                self.task.cancel()

    def reset(self):
        with self.lock:
            self.turn += 1                 # whatever still runs may not report any more
            self.queue.clear()
            self.busy, self.past = False, []
            if self.task:
                self.task.cancel()

    async def _work(self, text, turn):
        reply, bad = "", False
        try:
            reply = await self._solve(text)
        except asyncio.CancelledError:
            reply = "(The user stopped this task.)"
        except ApiError as e:
            reply, bad = str(e), True
        except Exception as e:
            reply, bad = f"Something went wrong: {type(e).__name__}: {e}"[:300], True
        if turn != self.turn:
            return
        if not bad:       # remember what was said, not every screenshot
            self.past = (self.past + [{"role": "user", "content": text},
                                      {"role": "assistant", "content": reply or "Done."}])[-24:]
        # Outside this loop: _finish may start the next task.
        await asyncio.shield(self.loop.run_in_executor(None, self._finish, reply, bad))

    async def _solve(self, text):
        if self.tools is None:
            self.tools = [{"type": "function", "function": {
                "name": t.name, "description": t.description, "parameters": simple(t.inputSchema)}}
                for t in await self.srv.mcp.list_tools()]
        msgs = [{"role": "system", "content": PROMPT + EXTRA}, *self.past, {"role": "user", "content": text}]
        nudged = False
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15)) as http:
            for _ in range(MAX_STEPS):
                m = await self._ask(http, msgs)
                said = re.sub(r"<think>.*?(</think>|$)", "", m.get("content") or "", flags=re.S).strip()
                calls = m.get("tool_calls") or []
                if not calls:
                    if said or nudged:
                        return said
                    nudged = True
                    msgs.append({"role": "user", "content": "Go on with the task, or finish with one short sentence."})
                    continue
                if said:
                    self.on_text(said)
                msgs.append({"role": "assistant", "content": said, "tool_calls": calls})
                picture = None
                for c in calls:
                    note, img = await self._use(c["function"])
                    picture = img or picture
                    msgs.append({"role": "tool", "tool_call_id": c["id"], "content": note})
                if picture:
                    self._forget_old(msgs)
                if picture and self.blind:
                    msgs.append({"role": "user", "content": BLIND})
                elif picture:
                    msgs.append({"role": "user", "content": [
                        {"type": "text", "text": "The screen now (sent by the app, not by the user):"},
                        {"type": "image_url", "image_url": {
                            "url": "data:image/jpeg;base64," + base64.b64encode(small(picture)).decode()}}]})
        return "I stopped, because this took too many steps. Try a smaller task."

    @property
    def blind(self):
        return time.time() < self.blind_until

    def _go_blind(self, msgs):
        """NVIDIA checks pictures before the model sees them, and that check can be down.
        Carry on with the names of the controls, and try pictures again in two minutes."""
        self.blind_until = time.time() + 120
        for m in msgs:
            if isinstance(m["content"], list):
                m["content"] = BLIND
        self.on_text("NVIDIA can't take pictures now. Using button names only")

    @staticmethod
    def _forget_old(msgs):
        """Only the newest screenshot and control lists are worth their tokens."""
        last = max(i for i, m in enumerate(msgs) if m["role"] == "assistant" and m.get("tool_calls"))
        for m in msgs[:last]:
            if m["role"] == "user" and isinstance(m["content"], list):
                m["content"] = "(An older screenshot was here.)"
            elif m["role"] == "tool":
                m["content"] = m["content"].split("\nControls in the front window")[0][:400]

    async def _use(self, fn):
        try:
            args = json.loads(fn.get("arguments") or "{}")
            args = {k: v for k, v in args.items() if v is not None}
            if self.blind and {"x", "y", "x1", "y1"} & set(args):
                return "You cannot see the screen now, so x and y are not allowed. Use an element id.", None
            got = await self.srv.mcp.call_tool(fn["name"], args)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            return re.sub(r"^Error executing tool \w+: ", "", str(e))[:600] or "That did not work.", None
        got = got[0] if isinstance(got, tuple) else got
        note = "\n".join(p.text for p in got if p.type == "text")
        img = next((base64.b64decode(p.data) for p in got if p.type == "image"), None)
        return note or "Done.", img

    async def _ask(self, http, msgs):
        body = {"model": MODEL, "messages": msgs, "tools": self.tools, "tool_choice": "auto",
                "temperature": 0.2, "max_tokens": 2048}
        for wait in (*self.waits, None):
            if not self.plain:
                body["chat_template_kwargs"] = {"enable_thinking": False}     # quicker answers
            try:
                r = await http.post(self.url, headers={"Authorization": f"Bearer {self.key or load_key()}"}, json=body)
            except httpx.HTTPError:
                status, text = 599, "Could not reach NVIDIA. Check the internet connection."
            else:
                if r.status_code == 200:
                    try:
                        return r.json()["choices"][0]["message"]
                    except (ValueError, LookupError):
                        status, text = 599, "NVIDIA sent an answer that made no sense."
                else:
                    status, text = r.status_code, explain(r.status_code, r.text)
                    if status == 503 and "screening" in r.text and any(isinstance(m["content"], list) for m in msgs):
                        self._go_blind(msgs)
                        continue
                    if status in (400, 422) and not self.plain:
                        self.plain = True              # this server may not know the quick setting
                        body.pop("chat_template_kwargs")
                        continue
            if wait is None or (status != 429 and status < 500):
                raise ApiError(text)
            self.on_text("NVIDIA is busy, trying again")
            await asyncio.sleep(wait)
        raise ApiError(text)
