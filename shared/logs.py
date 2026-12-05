"""Structured JSON logs for the gateway and the game services, with one request ID per click.

- `setup(service)` sends every log line, as one JSON object, to stdout and to logs/<service>.log, which
  rotates at UTC midnight and keeps 7 days. Safe to call more than once.
- `install(app, service)` adds the middleware: it keeps a valid incoming X-Request-Id (Nuxt makes one per
  click, the gateway passes it to the games) or makes one, puts it in a context variable for every log
  line and recorder row of that request, writes one `request` line and returns the ID as X-Request-Id.
- `log_event(event, level, **fields)` writes one event. Only the fields in FIELDS are kept.

Never logged: passwords, tokens, keys, secrets, cookies, emails, the mystery solution, the quiz key or
full prompts. Fields outside FIELDS are dropped, and every line, including library messages and stack
traces, is passed through `scrub()`, which removes JWTs, argon2 hashes, API keys and email addresses.
"""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path
import re
import sys
import time
from uuid import uuid4

FIELDS = frozenset({
    "player_id", "game", "game_id", "step", "model", "input_tokens", "output_tokens", "latency_ms",
    "cost_usd", "outcome", "method", "path", "status", "rule", "reason", "round", "retries", "count",
})
REQUEST_ID = re.compile(r"req_[0-9a-f]{32}")
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "logs"
KEEP_DAYS = 7

SECRETS = [
    (re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), "[jwt]"),
    (re.compile(r"\$argon2[a-z]*\$[^\s\"',]+"), "[hash]"),
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[key]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "[key]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"(?i)(\"?(?:password|passwd|secret|token|api_key|apikey|authorization|cookie)\"?\s*[:=]\s*)(\"[^\"]*\"|[^\s,;}]+)"),
     r"\1[removed]"),
]

_request_id: ContextVar[str | None] = ContextVar("arcade_request_id", default=None)
_request_service: ContextVar[str | None] = ContextVar("arcade_service", default=None)
_service = {"name": "arcade"}


def service_name():
    """The service handling this request (tests may run several apps in one process), else this process's."""
    return _request_service.get() or _service["name"]


def new_request_id():
    return "req_" + uuid4().hex


def clean_request_id(value):
    return value if value and REQUEST_ID.fullmatch(value) else None


def current_request_id():
    return _request_id.get()


def scrub(text):
    """Remove anything secret-looking from a log line."""
    for pattern, replacement in SECRETS:
        text = pattern.sub(replacement, text)
    return text


def _clean(value):
    if isinstance(value, str):
        return scrub(value)[:300]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return scrub(str(value))[:300]


def log_event(event, level=logging.INFO, *, request_id=None, service=None, **fields):
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "service": service or service_name(),
        "level": logging.getLevelName(level),
        "event": event,
        "request_id": request_id or current_request_id(),
    }
    entry.update({key: _clean(value) for key, value in fields.items() if key in FIELDS})
    logging.getLogger("arcade").log(level, json.dumps(entry), extra={"arcade_event": True})


class JsonLines(logging.Formatter):
    """Every record as one JSON line. Events from log_event pass through; anything else is wrapped."""

    def format(self, record):
        message = record.getMessage()
        if getattr(record, "arcade_event", False):
            return scrub(message)
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "service": service_name(),
            "level": record.levelname,
            "event": "log",
            "request_id": current_request_id(),
            "logger": record.name,
            "message": message,
        }
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return scrub(json.dumps(entry))


def setup(service):
    """Send JSON lines to stdout and logs/<service>.log (rotated daily, 7 kept). Idempotent."""
    _service["name"] = service
    root = logging.getLogger()
    if any(getattr(handler, "_arcade", False) for handler in root.handlers):
        return
    formatter = JsonLines()
    handlers = [logging.StreamHandler(sys.stdout)]
    folder = Path(os.environ.get("LOG_DIR") or DEFAULT_DIR)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handlers.append(TimedRotatingFileHandler(folder / f"{service}.log", when="midnight", utc=True,
                                                 backupCount=KEEP_DAYS, encoding="utf-8"))
    except OSError:
        logging.getLogger("arcade").warning("Cannot write logs to %s; logging to stdout only", folder)
    for handler in handlers:
        handler.setFormatter(formatter)
        handler._arcade = True
        root.addHandler(handler)
    if root.level > logging.WARNING or root.level == logging.NOTSET:
        root.setLevel(logging.WARNING)
    logging.getLogger("arcade").setLevel(logging.INFO)


def install(app, service, player=None):
    """Request ID middleware and one `request` line per request. `player(request)` names the player."""
    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import JSONResponse

    setup(service)

    @app.middleware("http")
    async def request_ids(request, call_next):
        request_id = clean_request_id(request.headers.get("x-request-id")) or new_request_id()
        token = _request_id.set(request_id)
        named = _request_service.set(service)
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-Id"] = request_id
            return response
        finally:
            fields = {"method": request.method, "path": request.url.path, "status": status,
                      "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
            who = player(request) if player else None
            if who:
                fields["player_id"] = who
            level = logging.WARNING if status >= 500 else logging.INFO
            log_event("request", level, **fields)
            _request_id.reset(token)
            _request_service.reset(named)

    if service != "gateway":
        # The gateway has its own handler with the same message; games log the refusal here.
        @app.exception_handler(RequestValidationError)
        async def invalid_move(request, error):
            log_event("input_rejected", logging.INFO, path=request.url.path, status=422, reason="validation")
            return JSONResponse({"detail": "Check the game action and try again."}, status_code=422)
