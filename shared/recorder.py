"""One row per model call: who, which step, how long, how many tokens, what it cost.

Every row is kept in CALLS (for tests) and appended to data/calls/<game>.jsonl, so report.py, which
runs in another process, can read them. A game service wraps each request in `calls_for(...)`; every
row recorded inside it is stamped with that request's player, request id and run tag, and its tokens
are added up so the service can send X-Tokens-Used to the gateway (the daily budget).
"""

from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
from threading import Lock
import time

from shared.arcade import setting
from shared.logs import current_request_id, log_event

# The columns report.py writes, in order. player, request_id and run_tag are internal only.
COLUMNS = (
    "game", "run", "step", "started_at", "ended_at", "latency_s",
    "input_tokens", "output_tokens", "cost_usd", "outcome", "retries", "model",
)
RUN_TAG = re.compile(r"[a-z]+-\d{2}")
REQUEST_ID = re.compile(r"req_[0-9a-f]{32}")
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "calls"
CALLS_DIR = None   # tests point this at a temporary folder

CALLS = []
_lock = Lock()


@dataclass
class CallContext:
    """The request a model call belongs to, and the tokens its calls have used so far."""

    player: str | None = None
    request_id: str | None = None
    run_tag: str | None = None
    game_id: str | None = None
    calls: int = 0
    tokens: int = 0
    _lock: Lock = field(default_factory=Lock, repr=False, compare=False)

    def add(self, tokens):
        with self._lock:
            self.calls += 1
            self.tokens += tokens

    def take_tokens(self):
        """Tokens used since the last take, or None if the model was not called since then.

        For work that outlives its request (the kitchen job): each poll reports what is new.
        """
        with self._lock:
            calls, tokens = self.calls, self.tokens
            self.calls = self.tokens = 0
        return tokens if calls else None


_current: ContextVar[CallContext | None] = ContextVar("arcade_calls", default=None)


def clean_run_tag(value):
    """The run tag if it looks like `baseline-07`; anything else is ignored."""
    return value if value and RUN_TAG.fullmatch(value) else None


def clean_request_id(value):
    return value if value and REQUEST_ID.fullmatch(value) else None


def run_number(run_tag):
    """`baseline-07` -> 7. No tag, no run number."""
    return int(run_tag.rsplit("-", 1)[1]) if run_tag else None


@contextmanager
def calls_for(player=None, request_id=None, run_tag=None, context=None, game_id=None):
    """Stamp every model call made inside this block (and in threads it starts with `carry`)."""
    context = context or CallContext(player, clean_request_id(request_id), clean_run_tag(run_tag), game_id)
    token = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(token)


def current():
    return _current.get()


def carry(function):
    """Wrap `function` so a worker thread runs it inside the caller's call context."""
    context = copy_context()

    def run(*args, **kwargs):
        return context.run(function, *args, **kwargs)
    return run


def price(name):
    try:
        return float(setting(name, "0"))
    except ValueError:
        return 0.0


def cost_usd(input_tokens, output_tokens):
    """Unrounded: (input x PRICE_INPUT_PER_M + output x PRICE_OUTPUT_PER_M) / 1,000,000."""
    return (input_tokens * price("PRICE_INPUT_PER_M") + output_tokens * price("PRICE_OUTPUT_PER_M")) / 1_000_000


def calls_dir():
    return Path(CALLS_DIR or setting("CALLS_DIR", str(DEFAULT_DIR)))


def record(game, step, started, input_tokens, output_tokens, model, outcome="ok", retries=0, *, run=None):
    ended = time.time()
    context = current()
    run_tag = context.run_tag if context else None
    input_tokens, output_tokens = int(input_tokens or 0), int(output_tokens or 0)
    entry = {
        "game": game,
        "run": run if run is not None else run_number(run_tag),
        "step": step,
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "ended_at": datetime.fromtimestamp(ended, timezone.utc).isoformat(),
        "latency_s": max(0, ended - started),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd(input_tokens, output_tokens),
        "outcome": outcome,
        "retries": retries,
        "model": model,
        "player": context.player if context else None,
        "request_id": (context.request_id if context else None) or current_request_id(),
        "run_tag": run_tag,
    }
    if context:
        context.add(input_tokens + output_tokens)
    # One log line per model call: numbers only, never the prompt or the reply.
    log_event("model_call", logging.INFO if outcome == "ok" else logging.WARNING, request_id=entry["request_id"],
              game=game, game_id=context.game_id if context else None, step=step, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
              latency_ms=round(entry["latency_s"] * 1000, 1), cost_usd=entry["cost_usd"], outcome=outcome,
              retries=retries)
    with _lock:
        CALLS.append(entry)
        try:
            folder = calls_dir()
            folder.mkdir(parents=True, exist_ok=True)
            with open(folder / f"{game}.jsonl", "a", encoding="utf-8") as file:
                file.write(json.dumps(entry) + "\n")
        except OSError:
            # A full disk must not break the game; the row is still in CALLS and the log says why.
            logging.getLogger("arcade").exception("Could not write the model-call row for %s", game)
    return entry
