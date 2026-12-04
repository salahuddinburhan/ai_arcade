from datetime import datetime, timezone
from threading import Lock
import time

CALLS = []
_lock = Lock()


def record(game, step, started, input_tokens, output_tokens, model, outcome="ok", retries=0, *, run=None):
    ended = time.time()
    entry = {
        "game": game,
        "run": run,
        "step": step,
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "ended_at": datetime.fromtimestamp(ended, timezone.utc).isoformat(),
        "latency_s": max(0, ended - started),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "model": model,
        "outcome": outcome,
        "retries": retries,
    }
    with _lock:
        CALLS.append(entry)
    return entry
