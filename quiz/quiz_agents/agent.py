"""One Quiz Showdown round as an ADK Workflow, for exploring in the ADK dev UI.

    cd quiz && uv run adk web .        then pick "quiz_agents" and type a topic, e.g. "space"

    START -> choose_topic -> question_writer -> hide_key -> fact_checker
          -> (host, rookie, professor, joker) -> join

hide_key is code, not a model: it shuffles the options, keeps the key out of every later agent's
state and instruction, and the agents after it run with include_contents="none". The game itself
(quiz/games.py) runs the same agents through AdkPanel and does the scoring in code; this file is only
for looking at the agents. It needs LLM_PROVIDER, LLM_MODEL and LLM_API_KEY in .env.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:   # adk web puts only quiz/ on the path; the arcade packages live at the root
    sys.path.insert(0, str(ROOT))

from google.adk.workflow import START, FunctionNode, JoinNode, Workflow  # noqa: E402

from quiz.adk_panel import (  # noqa: E402
    CHECKER, HOST, WRITER, CallRecorder, contestant, gemini, make_agent, public_state,
)
from quiz.panel import CONTESTANTS, Check, HostLine, PublicQuestion, WrittenQuestion  # noqa: E402
from quiz.rules import clean_topic, shuffled  # noqa: E402


def choose_topic(ctx, node_input: str):
    ctx.state["topic"] = clean_topic(node_input)
    ctx.state["asked"] = "none yet"
    return {"topic": ctx.state["topic"]}


def hide_key(ctx, question_writer: dict):
    written = WrittenQuestion.model_validate(question_writer)
    options, key = shuffled(written.options, written.correct)
    ctx.state.update(public_state(PublicQuestion(question=written.question, options=options)))
    ctx.state["question_writer"] = None     # the writer's reply (with its key) leaves shared state
    return {"question": written.question, "options": options}   # no key in the node's output either


def build(model=None):
    model = model if model is not None else gemini()
    calls = CallRecorder(model)
    panel = (make_agent("host", HOST, HostLine, model, calls),
             *(contestant(name, model, calls) for name in CONTESTANTS))
    writer = make_agent("question_writer", WRITER, WrittenQuestion, model, calls)
    key_hidden = FunctionNode(func=hide_key)
    return Workflow(name="quiz_round", edges=[
        (START, FunctionNode(func=choose_topic), writer, key_hidden,
         make_agent("fact_checker", CHECKER, Check, model, calls), panel, JoinNode(name="join")),
    ])


root_agent = build()
