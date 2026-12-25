"""How tasks have gone: numbers only, never what was asked or seen. `python -m shauryafall.stats` prints the summary."""
import json
import statistics

from .config import HOME

MOST = 500


def add(record, file=None):
    file = file or HOME / "tasks.jsonl"
    try:
        lines = file.read_text("utf-8").splitlines() if file.exists() else []
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("\n".join(lines[1 - MOST:] + [json.dumps(record)]) + "\n", "utf-8")
    except OSError:
        pass                                          # a record is never worth failing a task for


def summary(file=None):
    file = file or HOME / "tasks.jsonl"
    if not file.exists():
        return "No tasks recorded yet."
    rows = [json.loads(x) for x in file.read_text("utf-8").splitlines() if x.strip()]
    done = [r for r in rows if not r["stopped"]]
    if not done:
        return "No finished tasks yet."
    mid = lambda key: statistics.median(r[key] for r in done)
    return (f"{len(done)} tasks, {100 * sum(r['ok'] for r in done) / len(done):.0f}% finished without an error. "
            f"Median: {mid('seconds'):.1f} s, Claude {mid('claude'):.1f} s, {mid('actions'):.0f} actions. "
            f"Actions that changed nothing: {sum(r['misses'] for r in done)}. Stopped by you: {len(rows) - len(done)}.")


if __name__ == "__main__":
    print(summary())
