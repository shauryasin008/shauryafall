# How Shaurya Fall works

1. `voice.py` turns speech into text on this PC.
2. Exact typing (`dictate.py`) and one-key commands (`quick.py`) run at once, without the AI.
3. Everything else goes to the model (`brain.py`), one task at a time. New speech joins the running task.
4. The model acts through the screen tools in `server.py`. `safety.py` decides what needs your yes.
5. `guard.py` says when an action changed nothing, stops a third blind repeat and a double send, and ends a task
   after `max_steps` (60) actions or `max_seconds` (420).
6. `frames.py` looks at the screen once a second during a task, in memory only, so a wait ends when the screen settles.
7. `stats.py` keeps numbers about each task (never words or pictures). `python -m shauryafall.stats` prints them.

## Not built
- Named screen states (loading, popup, error). The model reads these from the screenshot.
- Catching things that appear and vanish within a second.
- Checking a finished file on disk: the model can only confirm what it sees on screen.
- A repeatable set of real desktop tasks to measure success and recovery rates.
