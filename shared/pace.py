"""Keep Gemini calls under a free-tier rate limit. Off unless LLM_MAX_CALLS_PER_MINUTE is set.

    LLM_MAX_CALLS_PER_MINUTE=14     # Google's free tier allows 15 a minute per model

All three frameworks (LangChain, CrewAI, Google ADK) reach Gemini through the google-genai SDK, so
`install()` wraps its generate_content calls once per process:

- Before each call it takes a slot in a one-minute sliding window kept in a small file, so the game
  services (separate processes) share one budget. When the window is full it waits for a free slot.
- When Google still answers 429 for the per-minute limit, it waits the delay Google asks for and tries
  again (a few times). A 503 "high demand" is retried the same way after a short wait. When the per-day limit is hit it raises DailyQuotaReached at once: waiting will
  not help until the quota resets (midnight Pacific time).

The waits happen before the request is sent, so the HTTP timeouts are not affected; callers that wait
for a whole step add `extra_wait()` to their own time limits.
"""

import asyncio
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time

from shared.arcade import setting

try:
    import fcntl
except ImportError:          # Windows (the Player build): lock with msvcrt instead
    fcntl = None
    import msvcrt


@contextmanager
def _locked(handle):
    """An exclusive lock on the pace file, shared by every process (flock on Unix, msvcrt on Windows)."""
    if fcntl:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
        return
    handle.seek(0)
    while True:
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)   # retries for about 10 seconds itself
            break
        except OSError:
            continue
    try:
        yield
    finally:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

log = logging.getLogger("arcade")
WINDOW_SECONDS = 60
RETRIES = 4
_installed = False


class DailyQuotaReached(RuntimeError):
    """Google's per-day request limit for this model is used up."""


def calls_per_minute():
    return int(setting("LLM_MAX_CALLS_PER_MINUTE", "0") or 0)


def enabled():
    return calls_per_minute() > 0


def extra_wait():
    """Seconds a step may spend waiting for slots, on top of its normal time limit."""
    return 180 if enabled() else 0


def _state_file():
    return Path(setting("LLM_PACE_FILE", str(Path(tempfile.gettempdir()) / "arcade-llm-pace.json")))


def _reserve():
    """Block until a call may start, then record it. Shared by every process through a locked file."""
    limit = calls_per_minute()
    path = _state_file()
    while True:
        with open(path, "a+") as handle, _locked(handle):
            handle.seek(0)
            try:
                stamps = json.loads(handle.read() or "[]")
            except ValueError:
                stamps = []
            now = time.time()
            stamps = [stamp for stamp in stamps if now - stamp < WINDOW_SECONDS]
            if len(stamps) < limit:
                stamps.append(now)
                handle.seek(0)
                handle.truncate()
                handle.write(json.dumps(stamps))
                handle.flush()
                return
            wait = WINDOW_SECONDS - (now - min(stamps)) + 0.2
        time.sleep(max(wait, 0.2))


def daily_quota_marker():
    """A file touched when the per-day limit is hit, so report.py can stop and resume later."""
    return Path(str(_state_file()) + ".day")


def _mark_daily_quota():
    daily_quota_marker().write_text(str(time.time()))


def _quota_problem(error):
    """None, 'minute', 'day' or 'busy' (Google's 503 "high demand", which passes) for a google-genai error."""
    if getattr(error, "code", None) == 503:
        return "busy"
    if getattr(error, "code", None) != 429:
        return None
    text = str(error)
    return "day" if "PerDay" in text else "minute"


def _retry_delay(error, attempt=0):
    if _quota_problem(error) == "busy":
        return 5.0 * (attempt + 1)
    found = re.search(r"retry in ([0-9.]+)s", str(error)) or re.search(r"'retryDelay': '([0-9.]+)s'", str(error))
    return float(found.group(1)) + 1 if found else 30.0


def _paced(call):
    def wrapper(*args, **kwargs):
        for attempt in range(RETRIES + 1):
            _reserve()
            try:
                return call(*args, **kwargs)
            except Exception as error:
                problem = _quota_problem(error)
                if problem == "day":
                    _mark_daily_quota()
                    raise DailyQuotaReached("The model's free daily limit is used up. Try again after it resets.") from error
                if problem not in ("minute", "busy") or attempt == RETRIES:
                    raise
                delay = _retry_delay(error, attempt)
                log.warning("Model rate limit reached; waiting %.0f s before trying again", delay)
                time.sleep(delay)
    return wrapper


def _paced_async(call):
    async def wrapper(*args, **kwargs):
        for attempt in range(RETRIES + 1):
            await asyncio.to_thread(_reserve)
            try:
                return await call(*args, **kwargs)
            except Exception as error:
                problem = _quota_problem(error)
                if problem == "day":
                    _mark_daily_quota()
                    raise DailyQuotaReached("The model's free daily limit is used up. Try again after it resets.") from error
                if problem not in ("minute", "busy") or attempt == RETRIES:
                    raise
                delay = _retry_delay(error, attempt)
                log.warning("Model rate limit reached; waiting %.0f s before trying again", delay)
                await asyncio.sleep(delay)
    return wrapper


def install():
    """Wrap google-genai's generate_content calls in this process. Does nothing when pacing is off."""
    global _installed
    if _installed or not enabled():
        return
    from google.genai import models

    models.Models.generate_content = _paced(models.Models.generate_content)
    models.AsyncModels.generate_content = _paced_async(models.AsyncModels.generate_content)
    # A streamed reply cannot be retried halfway, so streams only wait for a slot.
    stream = models.Models.generate_content_stream
    models.Models.generate_content_stream = lambda self, *a, **k: (_reserve(), stream(self, *a, **k))[1]
    async_stream = models.AsyncModels.generate_content_stream

    async def paced_async_stream(self, *args, **kwargs):
        await asyncio.to_thread(_reserve)
        return await async_stream(self, *args, **kwargs)

    models.AsyncModels.generate_content_stream = paced_async_stream
    _installed = True
    log.info("Model calls paced to %d a minute", calls_per_minute())
