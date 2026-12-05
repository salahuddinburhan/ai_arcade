"""Traces of full prompts and replies, sent to a local Langfuse. Developer only, and off by default.

    TRACING_ENABLED=true
    LANGFUSE_PUBLIC_KEY=pk-lf-...   LANGFUSE_SECRET_KEY=sk-lf-...   LANGFUSE_BASE_URL=http://localhost:3000

Install the extra packages once per game: `uv sync --project <game> --group tracing`.

- Midnight Mansion: LangChain's callback handler on every graph run. Each case is one Langfuse session,
  each action one trace holding the prompts and replies of that step.
- Fridge Wars: CrewAI through OpenTelemetry (OpenInference's CrewAI instrumentor). Each cooking job is one trace.
- Quiz Showdown: Google ADK through OpenTelemetry (OpenInference's ADK instrumentor). Each round is one trace.

Traces hold whole prompts, so they stay on the developer's machine with a short retention, and are never
turned on in the Player build. With tracing off (the default) nothing here imports Langfuse at all.
"""

from contextlib import contextmanager
import logging

from shared.arcade import setting

log = logging.getLogger("arcade")
_instrumented = set()


def enabled():
    return setting("TRACING_ENABLED", "false").lower() in ("1", "true", "yes")


def _client():
    from langfuse import get_client

    return get_client()


def instrument(framework):
    """Send a framework's spans to Langfuse (crewai or google_adk). Once per process; off unless enabled."""
    if not enabled() or framework in _instrumented:
        return
    try:
        _client()   # sets up the OpenTelemetry tracer provider that exports to Langfuse
        if framework == "crewai":
            from openinference.instrumentation.crewai import CrewAIInstrumentor

            CrewAIInstrumentor().instrument()
        elif framework == "google_adk":
            from openinference.instrumentation.google_adk import GoogleADKInstrumentor

            GoogleADKInstrumentor().instrument()
        _instrumented.add(framework)
    except ImportError:
        log.warning("TRACING_ENABLED is set but the tracing packages are missing: uv sync --group tracing")


def langchain_callbacks():
    """LangChain callbacks for one run: Langfuse's handler when tracing is on, else none."""
    if not enabled():
        return []
    try:
        from langfuse.langchain import CallbackHandler
    except ImportError:
        log.warning("TRACING_ENABLED is set but langfuse is missing: uv sync --group tracing")
        return []
    return [CallbackHandler()]


@contextmanager
def trace(name, session_id=None, **metadata):
    """One trace around a piece of work (a game action, a cooking job, a quiz round). No-op when off."""
    if not enabled():
        yield None
        return
    try:
        from langfuse import propagate_attributes

        client = _client()
    except ImportError:
        log.warning("TRACING_ENABLED is set but langfuse is missing: uv sync --group tracing")
        yield None
        return
    details = {key: str(value) for key, value in metadata.items()}
    with client.start_as_current_observation(name=name, as_type="span", metadata=details) as span, \
            propagate_attributes(session_id=session_id, trace_name=name, metadata=details):
        yield span
