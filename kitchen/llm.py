"""The language model for Fridge Wars, and one recorder row per model call.

The model writes recipes, reviews and scores. Code decides the allergy check, the pass score, the retry
cap and whether a dish is served (kitchen/flow.py).
"""

from datetime import datetime, timezone
import os
from threading import Lock

# CrewAI sends anonymous telemetry and offers cloud tracing by default. This arcade keeps both off,
# whatever .env says, unless a developer deliberately turns them on.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
if os.environ.get("TRACING_ENABLED", "").lower() not in ("1", "true", "yes"):
    # Our own Langfuse traces (shared/tracing.py) use OpenTelemetry; otherwise it stays off.
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai.events import (  # noqa: E402  (the settings above must come first)
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
    crewai_event_bus,
)

from shared.arcade import llm_settings, thinking  # noqa: E402
from shared.recorder import record  # noqa: E402

GAME = "kitchen"
TIMEOUT_SECONDS = 30

# The recorder names each call by its step, not by the agent's display name.
STEP_BY_ROLE = {
    "Pantry inspector": "pantry_inspector",
    "Chef": "chef",
    "Nutritionist": "nutritionist",
    "Food critic": "critic",
}


def get_llm():
    """CrewAI's own Gemini client, with a time limit. Only used when LLM_PROVIDER is not fake."""
    from crewai import LLM
    from google.genai import types

    from shared import pace

    pace.install()   # free-tier pacing, only when LLM_MAX_CALLS_PER_MINUTE is set

    settings = llm_settings()
    return LLM(
        model=f"gemini/{settings['LLM_MODEL']}",
        api_key=settings["LLM_API_KEY"],
        client_params={"http_options": types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000)},
        # CrewAI turns thinking on for Gemini 2.5+ unless told otherwise; LLM_THINKING_BUDGET=0 turns it off
        # (or down to "minimal" on Gemini 3, which cannot turn it off).
        thinking_config=types.ThinkingConfig(**thinking(settings["LLM_MODEL"])),
    )


def token_counts(usage):
    """Input and output tokens from the provider's own usage numbers, whatever it calls them."""
    usage = usage or {}
    tokens_in = usage.get("prompt_token_count", usage.get("prompt_tokens", usage.get("input_tokens", 0))) or 0
    tokens_out = usage.get("candidates_token_count", usage.get("completion_tokens", usage.get("output_tokens", 0))) or 0
    return int(tokens_in), int(tokens_out)


_started = {}
_lock = Lock()
_registered = False


def _seconds(moment):
    if isinstance(moment, datetime):
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    return float(moment)


def _on_started(source, event):
    with _lock:
        _started[event.call_id] = _seconds(event.timestamp)


def _finish(event, outcome, usage=None):
    with _lock:
        started = _started.pop(event.call_id, None)
    if started is None:
        started = _seconds(event.timestamp)
    tokens_in, tokens_out = token_counts(usage)
    step = STEP_BY_ROLE.get(event.agent_role or "", event.agent_role or "unknown")
    record(GAME, step, started, tokens_in, tokens_out, event.model or "unknown", outcome=outcome)


def _on_completed(source, event):
    _finish(event, "ok", event.usage)


def _on_failed(source, event):
    _finish(event, "error")


def register_listener():
    """Write one recorder row for every model call CrewAI makes. Safe to call more than once."""
    global _registered
    with _lock:
        if _registered:
            return
        _registered = True
    crewai_event_bus.on(LLMCallStartedEvent)(_on_started)
    crewai_event_bus.on(LLMCallCompletedEvent)(_on_completed)
    crewai_event_bus.on(LLMCallFailedEvent)(_on_failed)


def flush_events():
    """Wait until every queued event handler has run, so no call row is missing when a job ends."""
    crewai_event_bus.flush()
