"""One round: write -> remove the key -> fact check -> fan out to host and contestants -> join.

Code owns the key, the shuffle, which replies count, and later the points. Every agent
after the writer gets its own copy of the PublicQuestion and nothing else: no key, no
other agent's answer.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import logging

from quiz.panel import CONTESTANTS, Check, HostLine, ModelError, Pick, PublicQuestion, WrittenQuestion, validated
from quiz.rules import shuffled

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
            log.warning("Quiz question rejected", exc_info=True)
            continue
        except Exception:
            log.exception("Quiz writer or fact checker failed")
            continue
        if check.ok:
            return public, key, check.note
    return None


def reply(future, shape):
    try:
        return validated(shape, future.result(timeout=AGENT_SECONDS))
    except (FutureTimeout, ModelError):
        log.warning("Quiz agent reply rejected", exc_info=True)
    except Exception:
        log.exception("Quiz agent failed")
    return None


def run_panel(panel, public):
    """Ask the host and the three contestants at the same time, then join their replies."""
    with ThreadPoolExecutor(max_workers=1 + len(CONTESTANTS), thread_name_prefix="quiz-panel") as pool:
        host = pool.submit(panel.host, public.model_copy(deep=True))
        picks = {name: pool.submit(panel.answer, name, public.model_copy(deep=True)) for name in CONTESTANTS}
        line = reply(host, HostLine)
        answers = {name: reply(future, Pick) for name, future in picks.items()}
    return (line.line if line else DEFAULT_HOST), {
        name: ({"choice": pick.choice, "reason": pick.reason} if pick else None) for name, pick in answers.items()
    }
