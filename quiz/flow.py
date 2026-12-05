"""One round: write -> remove the key -> fact check -> fan out to host and contestants -> join.

Code owns the key, the shuffle, which replies count, and later the points. Every agent
after the writer gets its own copy of the PublicQuestion and nothing else: no key, no
other agent's answer. FakePanel is fanned out on threads here; AdkPanel offers fan_out(), which runs
the host and contestants as one ADK Workflow joined by a JoinNode, and every reply is still checked here.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import logging

from quiz.panel import CONTESTANTS, Check, HostLine, ModelError, Pick, PublicQuestion, WrittenQuestion, validated
from quiz.rules import shuffled
from shared.logs import log_event
from shared.pace import extra_wait
from shared.recorder import carry   # worker threads keep the request's call context

MAX_REWRITES = 2
AGENT_SECONDS = 20
DEFAULT_HOST = "Here is your next question."
log = logging.getLogger("arcade")


def write_question(panel, topic, asked):
    """Return (public question, key, fact-check note), or None if no usable question came back."""
    for _ in range(1 + MAX_REWRITES):
        try:
            written = validated(WrittenQuestion, panel.write(topic, list(asked)))
            if written.question in asked:
                continue
            options, key = shuffled(written.options, written.correct)
            public = PublicQuestion(question=written.question, options=options)
            check = validated(Check, panel.check(public.model_copy(deep=True)))
        except ModelError:
            log_event("safety_check_failed", logging.WARNING, game="quiz", step="question_writer", reason="wrong_shape")
            continue
        except Exception:
            log.exception("Quiz writer or fact checker failed")
            continue
        if check.ok:
            return public, key, check.note
        log_event("safety_check_failed", logging.WARNING, game="quiz", step="fact_checker", reason="question_not_ok")
    return None


def checked(raw, shape):
    """Code decides which replies count: a reply in the wrong shape counts as no reply."""
    if raw is None:
        log.warning("A quiz agent gave no reply")
        return None
    try:
        return validated(shape, raw)
    except ModelError:
        log.warning("Quiz agent reply rejected", exc_info=True)
    return None


def reply(future, shape):
    try:
        return checked(future.result(timeout=AGENT_SECONDS + extra_wait()), shape)
    except FutureTimeout:
        log.warning("Quiz agent took too long", exc_info=True)
    except ModelError:
        log.warning("Quiz agent reply rejected", exc_info=True)
    except Exception:
        log.exception("Quiz agent failed")
    return None


def fanned_out(panel, public):
    """A panel with fan_out() (ADK: one workflow, joined) asks all four agents in a single call."""
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="quiz-panel") as pool:
        future = pool.submit(carry(panel.fan_out), public.model_copy(deep=True))
        try:
            raw = future.result(timeout=AGENT_SECONDS + extra_wait())
        except FutureTimeout:
            log.warning("Quiz panel took too long")
            raw = {}
        except Exception:
            log.exception("Quiz panel failed")
            raw = {}
    line = checked(raw.get("host"), HostLine)
    return line, {name: checked(raw.get(name), Pick) for name in CONTESTANTS}


def run_panel(panel, public):
    """Ask the host and the three contestants at the same time, then join their replies."""
    if hasattr(panel, "fan_out"):
        line, answers = fanned_out(panel, public)
    else:
        with ThreadPoolExecutor(max_workers=1 + len(CONTESTANTS), thread_name_prefix="quiz-panel") as pool:
            host = pool.submit(carry(panel.host), public.model_copy(deep=True))
            picks = {name: pool.submit(carry(panel.answer), name, public.model_copy(deep=True)) for name in CONTESTANTS}
            line = reply(host, HostLine)
            answers = {name: reply(future, Pick) for name, future in picks.items()}
    return (line.line if line else DEFAULT_HOST), {
        name: ({"choice": pick.choice, "reason": pick.reason} if pick else None) for name, pick in answers.items()
    }
