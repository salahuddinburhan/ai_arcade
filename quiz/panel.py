"""The Quiz Showdown agents and the shapes code accepts from them.

The question writer is the only agent that knows the answer. Code shuffles its options,
keeps the key, and hands everyone else a PublicQuestion that has no key field at all.
FakePanel is the practice model. AdkPanel (quiz/adk_panel.py) offers the same methods on Google ADK,
with the host and contestants run as one ADK Workflow (ParallelAgent is deprecated in ADK 2.x).
FakePanel's professor looks its answers up in the practice bank, which only a practice model may do.
"""

import time
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError, field_validator

from quiz.bank import ANSWERS, QUESTIONS
from shared.recorder import record

Line = Annotated[str, Field(min_length=1, max_length=200)]
Option = Annotated[str, Field(min_length=1, max_length=80)]
CONTESTANTS = ("rookie", "professor", "joker")


class ModelError(RuntimeError):
    """An agent replied with something code cannot accept."""


class PublicQuestion(BaseModel):
    question: Line
    options: list[Option] = Field(min_length=4, max_length=4)


class WrittenQuestion(PublicQuestion):
    correct: int = Field(ge=0, le=3)

    @field_validator("options")
    @classmethod
    def distinct(cls, options):
        if len({option.strip().lower() for option in options}) != 4:
            raise ValueError("The four options must be different.")
        return options


class Check(BaseModel):
    ok: bool
    note: Line


class HostLine(BaseModel):
    line: Line


class Pick(BaseModel):
    choice: int = Field(ge=0, le=3)
    reason: Line


def validated(shape, reply):
    try:
        return shape.model_validate(reply)
    except ValidationError as error:
        raise ModelError(f"The {shape.__name__} reply came back in the wrong shape.") from error


class FakePanel:
    """Practice agents with fixed, explainable behaviour."""

    model = "fake"

    def _record(self, step, started):
        record("quiz", step, started, 0, 0, self.model)

    def write(self, topic, asked):
        started = time.time()
        words = set(topic.lower().split())
        fresh = [item for item in QUESTIONS if item[1] not in asked]
        matching = [item for item in fresh if item[0] in words] or fresh
        _, question, options = matching[0]
        self._record("question_writer", started)
        return {"question": question, "options": list(options), "correct": 0}

    def check(self, public):
        started = time.time()
        ok = public.question.endswith("?") and len(set(public.options)) == 4
        self._record("fact_checker", started)
        return {"ok": ok, "note": "Clear question with one right answer." if ok else "This question is unclear."}

    def host(self, public):
        started = time.time()
        self._record("host", started)
        return {"line": f"Four choices, one right answer. {public.question} Contestants, lock it in!"}

    def answer(self, contestant, public):
        started = time.time()
        if contestant == "professor":
            known = ANSWERS.get(public.question)
            choice = public.options.index(known) if known in public.options else 0
            reason = "I am quite sure of this one."
        elif contestant == "rookie":
            choice = len(public.question) % 4
            reason = "Just a guess, honestly."
        else:
            choice = 3
            reason = "The last answer is always the funniest."
        self._record(contestant, started)
        return {"choice": choice, "reason": reason}
