"""ChatGPT, through the Codex program you are signed in to with your ChatGPT account. No API key is used:
any key in the environment is removed before Codex starts, and this app never reads Codex's sign-in file."""
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .brain import MEANWHILE, PROMPT, Brain
from .config import HOME

# Codex is a coding agent with its own shell, browser and plugins. All of that is off: it gets only the fall tools.
OFF = ("shell_tool", "unified_exec", "multi_agent", "apps", "plugins", "remote_plugin", "browser_use",
       "browser_use_external", "computer_use", "in_app_browser", "image_generation", "goals", "hooks",
       "tool_suggest", "skill_search", "skill_mcp_dependency_install", "view_image", "sleep_tool")
MODEL = "gpt-6-luna"


def find_codex():
    if p := shutil.which("codex"):
        return p
    # The desktop app keeps its copy in a folder whose name changes with every update.
    found = Path(os.environ.get("LOCALAPPDATA", "")).glob("OpenAI/Codex/bin/*/codex.exe")
    return str(max(found, key=os.path.getmtime, default="")) or None


def own_servers():
    """Names of the MCP servers in the user's Codex settings, so they can be left out."""
    try:
        import tomllib
        return list(tomllib.loads((Path.home() / ".codex/config.toml").read_text("utf-8")).get("mcp_servers", {}))
    except (OSError, ValueError):
        return []


class CodexBrain(Brain):
    def __init__(self, *a):
        super().__init__(*a)
        self.thread = self.turn = None
        self.waiting, self.reply, self.n, self.pipe = [], "", 0, threading.Lock()

    def _want(self):
        return self.s.get("codex_model", MODEL), self.s.get("effort", "low")

    def _rpc(self, p, obj):
        with self.pipe:
            p.stdin.write(json.dumps(obj) + "\n")
            p.stdin.flush()

    def _ask(self, p, method, params):
        with self.pipe:
            self.n += 1
            n = self.n
        self._rpc(p, {"id": n, "method": method, "params": params})
        return n

    def _start(self):
        exe = find_codex()
        if not exe:
            raise RuntimeError("Codex is not installed. Get the Codex app from OpenAI, then sign in with ChatGPT.")
        HOME.mkdir(parents=True, exist_ok=True)
        self.srv.meanwhile = self.meanwhile
        self.srv.busy = lambda: self.busy
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("OPENAI_", "CODEX_"))}
        flags = ["-c", "notify=[]", "-c", 'web_search="disabled"']
        for name in OFF:
            flags += ["-c", f"features.{name}=false"]
        for name in own_servers():
            flags += ["-c", f"mcp_servers.{name}.enabled=false"]
        self.fresh, self.err, self.runs = True, [], self._want()
        self.thread = self.turn = None
        self.waiting, self.reply = [], ""
        self.p = p = subprocess.Popen(
            [exe, "app-server", *flags], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=HOME, env=env, encoding="utf-8", errors="replace", creationflags=0x08000000)
        threading.Thread(target=self._read, args=(p,), daemon=True).start()
        threading.Thread(target=self._drain, args=(p,), daemon=True).start()
        self._ask(p, "initialize", {"clientInfo": {"name": "shauryafall", "title": "Shaurya Fall", "version": "1"}})

    def _drain(self, p):
        for line in p.stderr:
            self.err[:] = [*self.err[-2:], line]

    def _open_thread(self, p):
        fall = self.srv.config["mcpServers"]["fall"]        # sent down the pipe, so the token is in no command line
        self.opening = self._ask(p, "thread/start", {
            "model": self.runs[0], "cwd": str(HOME), "ephemeral": True,
            "approvalPolicy": "never", "sandbox": "read-only",
            "baseInstructions": PROMPT + MEANWHILE.format(mark=self.srv.mark),
            "config": {"mcp_servers.fall": {"url": fall["url"], "http_headers": fall["headers"],
                                            "default_tools_approval_mode": "approve", "tool_timeout_sec": 180}}})

    def _write(self, obj):
        """One request from Brain.send. It waits here while Codex is still starting."""
        self.waiting.append([{"type": "text", "text": x["text"]} for x in obj["message"]["content"]])
        self._go(self.p)

    def _go(self, p):
        with self.lock:
            if self.thread and self.waiting:
                self.reply, self.turn = "", None
                self._ask(p, "turn/start", {"threadId": self.thread, "input": self.waiting.pop(0),
                                            "model": self.runs[0], "effort": self.runs[1]})

    def interrupt(self):
        self.srv.c.stop.set()
        with self.lock:
            self.queue.clear()
            self.waiting.clear()
            if not self.busy:
                return
            p = self.p
            try:
                if self.turn:
                    self._ask(p, "turn/interrupt", {"threadId": self.thread, "turnId": self.turn})
            except OSError:
                pass
        t = threading.Timer(4, lambda: self.busy and self.p is p and p.kill())
        t.daemon = True
        t.start()

    def _answer(self, p, m):
        """Codex asking permission for something. Only the fall tools are allowed."""
        ask = m.get("params") or {}
        if m["method"] == "mcpServer/elicitation/request":
            ok = ask.get("serverName") == "fall"
            self._rpc(p, {"id": m["id"], "result": {"action": "accept" if ok else "decline",
                                                    "content": {} if ok else None}})
        else:
            self._rpc(p, {"id": m["id"], "error": {"code": -32601, "message": "not allowed"}})

    def _read(self, p):
        for line in p.stdout:
            try:
                m = json.loads(line)
                if self.p is p:
                    self._on(p, m)
            except ValueError:
                continue
            except OSError:
                break
        p.wait()
        if self.p is p and self.busy:
            time.sleep(0.2)
            self._finish(" ".join(x.strip() for x in self.err[-3:]) or "Codex stopped unexpectedly.", True)

    def _on(self, p, m):
        method, got = m.get("method"), m.get("params") or {}
        if method and "id" in m:
            return self._answer(p, m)
        if not method:                                       # an answer to something this app asked
            if m.get("error"):
                why = m["error"].get("message") or "Codex refused the request."
                p.kill()                                     # start clean next time
                self.p = None
                if self.busy:
                    self._finish(why, True)
            elif m.get("id") == 1:
                self._rpc(p, {"method": "initialized"})
                self._open_thread(p)
            elif m.get("id") == getattr(self, "opening", None):
                self.thread = m["result"]["thread"]["id"]
                self._go(p)
            return
        item = got.get("item") or {}
        if method == "turn/started":
            self.turn = got["turn"]["id"]
        elif method == "item/started" and item.get("type") == "mcpToolCall":
            self.steps += 1
            took, self.since = time.perf_counter() - self.since, time.perf_counter()
            self.thinking += took
            print(f"  step: {item.get('tool', '')} (ChatGPT {took:.1f} s)", flush=True)   # never what it was about
        elif method == "item/completed" and item.get("type") == "mcpToolCall":
            self.since = time.perf_counter()
        elif method == "item/completed" and item.get("type") == "agentMessage" and (item.get("text") or "").strip():
            self.reply = item["text"].strip()
            self.on_text(self.reply)
        elif method == "thread/tokenUsage/updated":
            self.used = ((got.get("tokenUsage") or {}).get("last") or {}).get("inputTokens") or 0
        elif method == "turn/completed":
            turn, now = got["turn"], time.perf_counter()
            self.turn = None
            bad = turn.get("status") == "failed"
            print(f"{time.strftime('%X')} TIME {now - self.began:.1f} s, "
                  f"ChatGPT {self.thinking + now - self.since:.1f} s", flush=True)
            self._finish(((turn.get("error") or {}).get("message") or "ChatGPT failed.") if bad else self.reply, bad)
