"""The NVIDIA engine against a stand-in server: tool use, retries, bad keys, Stop, the queue."""
import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as Pic

from shauryafall import nvidia
from shauryafall.nvidia import NvidiaBrain, check_key, right_id, small


class Fake:
    """Answers with the next scripted reply; a reply is (status, message) or seconds to hang."""

    def __init__(self):
        self.script, self.seen = [], []
        me = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.seen.append((self.headers["Authorization"], body))
                step = me.script.pop(0) if me.script else (200, {"content": "ok"})
                if isinstance(step, (int, float)):
                    time.sleep(step)
                    step = (200, {"content": "late"})
                out = json.dumps({"choices": [{"message": step[1]}]}).encode() if step[0] == 200 else str(step[1]).encode()
                try:
                    self.send_response(step[0])
                    self.end_headers()
                    self.wfile.write(out)
                except OSError:
                    pass

            def log_message(self, *a): pass
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.http.server_port}/"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


def call(name, _id="c1", **args):
    return 200, {"content": None, "tool_calls": [
        {"id": _id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


@pytest.fixture
def rig():
    f, clicks, done = Fake(), [], []
    mcp = FastMCP("t")
    buf = io.BytesIO()
    Pic.new("RGB", (64, 40)).save(buf, "JPEG")

    @mcp.tool(structured_output=False)
    async def look() -> str:
        """Look."""
        return "looked"

    @mcp.tool(structured_output=False)
    async def click(what: str, element: str = "", x: int | None = None) -> list:
        """Click."""
        clicks.append(element)
        if element == "covered":
            C.win = 3
            raise ValueError("The screen changed.")
        if element == "bad":
            raise ValueError("That control is gone.")
        return ["Clicked.\nControls in the front window (id):\ne1 button", Image(data=buf.getvalue(), format="jpeg")]

    class C:
        stop = threading.Event()
        els, win = {}, 1

        @classmethod
        def front(cls): return cls.win, "x.exe", "X"

    class S:
        @staticmethod
        async def _run(fn, *a): return fn(*a)
    S.mcp, S.c = mcp, C
    b = NvidiaBrain(S, {}, lambda t: None, lambda *a: done.append(a), url=f.url, key="k")
    b.waits = (0.05, 0.05)

    def wait(n=1, sec=8):
        end = time.time() + sec
        while len(done) < n and time.time() < end:
            time.sleep(0.02)
        assert len(done) >= n, "no answer"
        return done
    return f, b, clicks, wait


def test_uses_tools_then_answers(rig):
    f, b, clicks, wait = rig
    f.script = [call("click", what="a", element="e1"), call("click", what="b", element="bad"),
                (200, {"content": "<think>hm</think>All done."})]
    b.send("go")
    assert wait()[0] == ("go", "All done.", False, 0)
    assert clicks == ["e1", "bad"]
    tool = next(t["function"] for t in f.seen[0][1]["tools"] if t["function"]["name"] == "click")["parameters"]
    assert tool["properties"]["x"] == {"type": "integer"} and tool["required"] == ["what"]
    last = f.seen[-1][1]["messages"]
    assert last[-1]["role"] == "tool" and "control is gone" in last[-1]["content"]
    assert f.seen[0][0] == "Bearer k"


def test_keeps_only_the_newest_picture(rig):
    f, b, _, wait = rig
    f.script = [call("click", what="a", element="e1") for _ in range(4)] + [(200, {"content": "ok"})]
    b.send("go")
    wait()
    msgs = f.seen[-1][1]["messages"]
    assert sum(isinstance(m["content"], list) for m in msgs) == 1
    assert sum("Controls in the front" in m["content"] for m in msgs if m["role"] == "tool") == 1


def test_busy_then_ok_and_quick_setting_refused(rig):
    f, b, _, wait = rig
    f.script = [(400, {}), (429, {}), (200, {"content": "fine"})]
    b.send("go")
    assert wait()[0][1] == "fine"
    assert "chat_template_kwargs" not in f.seen[-1][1]


def test_bad_key_is_explained(rig):
    f, b, _, wait = rig
    f.script = [(401, {})]
    b.send("go")
    assert wait()[0][2] and "key" in wait()[0][1]
    f.script = [(403, {})]
    assert "key" in check_key("x", f.url)
    assert check_key("x", f.url) is None


def test_stop_then_queue_in_order(rig):
    f, b, _, wait = rig
    f.script = [5]
    b.send("slow")
    time.sleep(0.3)
    t = time.time()
    b.interrupt()
    assert wait()[0][1] is None and time.time() - t < 1
    f.script = [0.2, (200, {"content": "two"}), (200, {"content": "three"})]
    for x in ("1", "2", "3"):
        b.send(x)
    assert [(a[0], a[1], a[3]) for a in wait(4)[1:]] == [("1", "late", 2), ("2", "two", 1), ("3", "three", 0)]


def test_picture_fits(rig):
    import numpy as np
    buf = io.BytesIO()
    noise = np.random.default_rng(0).integers(0, 255, (875 // 5, 1400 // 5, 3), dtype="uint8")
    Pic.fromarray(noise).resize((1400, 875)).save(buf, "JPEG", quality=95)
    out = small(buf.getvalue())
    assert len(out) < len(buf.getvalue()) and Pic.open(io.BytesIO(out)).size == (1400, 875)


def test_key_is_encrypted(tmp_path, monkeypatch):
    monkeypatch.setattr(nvidia, "KEY_FILE", tmp_path / "k")
    nvidia.save_key("nvapi-test-value")
    assert b"nvapi" not in (tmp_path / "k").read_bytes() and nvidia.load_key() == "nvapi-test-value"


def test_works_from_names_while_pictures_are_refused(rig):
    f, b, clicks, wait = rig
    f.script = [call("click", what="a", element="e1"), (503, "content safety screening is temporarily unavailable"),
                call("click", what="b", x=5), call("click", what="c", element="e2"), (200, {"content": "ok"})]
    b.send("go")
    assert wait()[0][1] == "ok"
    assert clicks == ["e1", "e2"]                      # never by place while it cannot see
    assert not any(isinstance(m["content"], list) for _, q in f.seen[2:] for m in q["messages"])


def many(*args):
    return 200, {"content": None, "tool_calls": [
        call("click", _id=f"c{i}", **a)[1]["tool_calls"][0] for i, a in enumerate(args)]}


def test_wrong_id_is_put_right():
    els = {i: type("E", (), {"name": n}) for i, n in
           {"e1": "Seven", "e2": "Four", "e3": "Name", "e4": "", "e5": "Save", "e6": "Save as", "e7": "OK", "e8": "OK",
            "e9": "Display is 0", "e10": "Calculator"}.items()}
    assert right_id(els, "e1", "Four") == ("e2", None)
    assert right_id(els, "e2", "Four") == ("e2", None)
    assert right_id(els, "e3", "Click the name box") == ("e3", None)
    assert right_id(els, "e4", "Unlabelled icon") == ("e4", None)
    assert right_id(els, "e99", "Four") == ("e99", None)
    assert right_id(els, "e8", "OK") == ("e8", None)
    assert right_id(els, "e9", "Focus calculator display") == ("e9", None)
    got, why = right_id(els, "e1", "Press the save as button")
    assert got is None and "e6" in why


def test_steps_after_a_failed_one_do_not_run(rig):
    f, b, clicks, wait = rig
    f.script = [many({"what": "a", "element": "e1"}, {"what": "b", "element": "bad"}, {"what": "c", "element": "e3"})]
    b.send("go")
    wait()
    assert clicks == ["e1", "bad"]


def test_no_steps_in_a_window_that_popped_up(rig):
    f, b, clicks, wait = rig
    real = b._ask

    async def ask(http, msgs):
        m = await real(http, msgs)
        if len(f.seen) == 2:
            b.srv.c.win = 2                 # the user switches while the model is thinking
        return m
    b._ask = ask
    f.script = [call("click", what="a", element="e1"),
                many({"what": "b", "element": "e2"}, {"what": "c", "element": "e3"}), call("click", what="d", element="e4")]
    b.send("go")
    wait()
    assert clicks == ["e1", "e4"]


def test_a_stuck_request_gets_a_second_try(rig):
    f, b, _, wait = rig
    b.patience = 0.2
    f.script = [4, (200, {"content": "quick"})]
    t = time.time()
    b.send("go")
    assert wait()[0][1] == "quick" and time.time() - t < 2 and len(f.seen) == 2


def test_a_window_that_covers_a_step_is_reported(rig):
    f, b, _, wait = rig
    f.script = [call("click", what="a", element="covered")]
    b.send("go")
    wait()
    note = f.seen[-1][1]["messages"][-1]["content"]
    assert "screen changed" in note and "switch_window" in note and "looked" in note
