"""Structured, allowlisted events for the gateway and game services."""

from datetime import datetime, timezone
import json
import logging
from uuid import uuid4

FIELDS = frozenset({
    "player_id", "game", "game_id", "step", "model", "input_tokens",
    "output_tokens", "latency_ms", "cost_usd", "outcome",
})


def new_request_id():
    return "req_" + uuid4().hex


def log_event(service, level, event, request_id, **fields):
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "service": service,
        "level": logging.getLevelName(level),
        "event": event,
        "request_id": request_id,
    }
    entry.update({key: value for key, value in fields.items() if key in FIELDS})
    logging.getLogger("arcade").log(level, json.dumps(entry))
