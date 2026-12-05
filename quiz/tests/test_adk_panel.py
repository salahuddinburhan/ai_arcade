"""Quiz Showdown on the real Google ADK panel, run offline on a stub model.

The stub stands in for Gemini; everything else is real ADK: LlmAgent with output_schema and output_key,
fresh sessions, include_contents="none", the Workflow with its JoinNode, and the model callbacks that
feed the recorder. The leak exercise at the bottom shows what goes wrong when agents share a session.
"""

import asyncio
import json
import logging
import re
from tempfile import TemporaryDirectory
import unittest

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from quiz.adk_panel import TEMPERATURES, WRITER, AdkPanel, make_agent
from quiz.flow import run_panel, write_question
from quiz.games import Shows
from quiz.panel import Pick, PublicQuestion, WrittenQuestion
from quiz.rules import ROUNDS
from quiz.tests.test_quiz import Clock, Move
from shared import recorder

# ADK logs every failed node with a traceback; the failures in these tests are on purpose.
logging.getLogger("google_adk").setLevel(logging.CRITICAL)

# The stub's own question bank: question -> options, the right one first.
BANK = {
    "Which planet is known as the Red Planet?": ["Mars", "Venus", "Jupiter", "Mercury"],
    "What is the capital of Japan?": ["Tokyo", "Kyoto", "Osaka", "Seoul"],
    "Which ocean is the largest?": ["Pacific", "Atlantic", "Indian", "Arctic"],
    "Who painted the Mona Lisa?": ["Leonardo da Vinci", "Michelangelo", "Raphael", "Rembrandt"],
    "What is the chemical symbol for gold?": ["Au", "Ag", "Gd", "Go"],
    "Which is the longest river in Africa?": ["Nile", "Congo", "Niger", "Zambezi"],
}
RIGHT = {question: options[0] for question, options in BANK.items()}
KEY_FIELD = '"correct"'          # the writer's key, as it appears in the writer's JSON reply
AGENTS = {                       # a phrase only that agent's instruction contains
    "question_writer": "You write one multiple-choice quiz question",
    "fact_checker": "You fact-check a quiz question",
    "host": "lively host",
    "rookie": "You are the rookie",
    "professor": "You are the professor",
    "joker": "You are the joker",
}


class StubGemini(BaseLlm):
    """Answers like Gemini would, per agent, and keeps every request it was sent."""

    model: str = "stub-gemini"
    requests: list = []
    overrides: dict = {}

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.requests = []
        self.overrides = {}

    def seen_by(self, name):
        return [text for who, _, text in self.requests if who == name]

    async def generate_content_async(self, llm_request, stream=False):
        instruction = str(llm_request.config.system_instruction or "")
        contents = "\n".join(part.text for content in llm_request.contents for part in content.parts or [] if part.text)
        who = next(name for name, phrase in AGENTS.items() if phrase in instruction)
        self.requests.append((who, llm_request.config.temperature, instruction + "\n" + contents))
        reply = self.overrides.get(who) or getattr(self, who)
        reply = reply(instruction, contents)
        if isinstance(reply, Exception):
            raise reply
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=reply if isinstance(reply, str) else json.dumps(reply))]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=120, candidates_token_count=15),
        )

    # One method per agent. Contestants read the options from their own instruction, as a model would.
    def question_writer(self, instruction, contents):
        question = next(q for q in BANK if q not in instruction.split("already asked", 1)[1])
        return {"question": question, "options": BANK[question], "correct": 0}

    def fact_checker(self, instruction, contents):
        return {"ok": True, "note": "One clear right answer."}

    def host(self, instruction, contents):
        return {"line": "Lights up, here comes the next one!"}

    @staticmethod
    def options(instruction):
        return re.findall(r"^(\d)\. (.+)$", instruction, re.MULTILINE)

    def professor(self, instruction, contents):
        question = re.search(r"^Question: (.+)$", instruction, re.MULTILINE).group(1)
        choice = next(int(n) for n, text in self.options(instruction) if text == RIGHT[question])
        return {"choice": choice, "reason": "I know this one."}

    def rookie(self, instruction, contents):
        leaked = re.search(r'"correct": (\d)', contents)    # a model will use a key it is shown
        return {"choice": int(leaked.group(1)) if leaked else 0, "reason": "Gut feeling."}

    def joker(self, instruction, contents):
        return {"choice": 3, "reason": "Funniest one."}


PUBLIC = PublicQuestion(question="Which ocean is the largest?", options=["Arctic", "Pacific", "Indian", "Atlantic"])


class AdkPanelTests(unittest.TestCase):
    def setUp(self):
        recorder.CALLS.clear()
        self.model = StubGemini()
        self.panel = AdkPanel(self.model)

    def play(self, shows):
        game = shows.create("p1")
        state = shows.action("p1", game["id"], Move("topic", topic="General knowledge"))
        while state["status"] == "playing":
            current = state["current"]
            if current.get("waiting"):
                state = shows.action("p1", game["id"], Move("next", round=current["number"]))
                continue
            choice = current["options"].index(RIGHT[current["question"]])
            state = shows.action("p1", game["id"], Move("answer", round=current["number"], choice=choice))
        return state

    def test_a_five_round_game_runs_on_adk_and_code_keeps_the_score(self):
        with TemporaryDirectory() as folder:
            state = self.play(Shows(f"{folder}/quiz.sqlite", self.panel, Clock()))
        rounds = [item for item in state["history"] if not item["skipped"]]
        self.assertEqual(len(rounds), ROUNDS)
        self.assertEqual(len({item["question"] for item in rounds}), ROUNDS)
        expected = {"you": 10 * ROUNDS, "professor": 10 * ROUNDS,
                    "rookie": 10 * sum(item["correct"] == 0 for item in rounds),
                    "joker": 10 * sum(item["correct"] == 3 for item in rounds)}
        self.assertEqual(state["scores"], expected)
        self.assertIn("you", state["result"]["winners"])
        for item in rounds:   # the key code kept matches the writer's right answer after the shuffle
            self.assertEqual(item["options"][item["correct"]], RIGHT[item["question"]])
        # Each round: writer, fact checker, then the four-agent workflow.
        self.assertEqual([who for who, _, _ in self.model.requests[:2]], ["question_writer", "fact_checker"])
        self.assertEqual(len(self.model.requests), 6 * ROUNDS)

    def test_no_agent_after_the_writer_is_ever_shown_the_key(self):
        public, key, _ = write_question(self.panel, "science", [])
        run_panel(self.panel, public)
        writer = self.model.seen_by("question_writer")
        self.assertEqual(len(writer), 1)
        written_order = json.dumps(BANK[public.question])
        for name in ("fact_checker", "host", "rookie", "professor", "joker"):
            (seen,) = self.model.seen_by(name)
            self.assertNotIn(KEY_FIELD, seen)
            self.assertNotIn(written_order, seen)          # nor the writer's reply in any form
            self.assertIn(public.question, seen)
            for number, option in enumerate(public.options):
                self.assertIn(f"{number}. {option}", seen)  # the shuffled options code made, nothing else
        self.assertEqual(public.options[key], RIGHT[public.question])

    def test_each_agent_has_its_own_temperature(self):
        write_question(self.panel, "science", [])
        run_panel(self.panel, PUBLIC)
        used = {who: temperature for who, temperature, _ in self.model.requests}
        self.assertEqual(used, TEMPERATURES)
        self.assertEqual((used["fact_checker"], used["professor"], used["rookie"], used["joker"], used["host"]),
                         (0.0, 0.1, 0.7, 0.7, 0.9))

    def test_one_recorder_row_per_model_call_with_its_token_counts(self):
        write_question(self.panel, "science", [])
        run_panel(self.panel, PUBLIC)
        self.assertEqual(len(recorder.CALLS), len(self.model.requests))
        self.assertEqual(sorted(row["step"] for row in recorder.CALLS), sorted(who for who, _, _ in self.model.requests))
        for row in recorder.CALLS:
            self.assertEqual((row["game"], row["model"], row["input_tokens"], row["output_tokens"], row["outcome"]),
                             ("quiz", "stub-gemini", 120, 15, "ok"))

    def test_a_failed_call_still_gets_one_row(self):
        self.model.overrides["joker"] = lambda instruction, contents: TimeoutError("model timed out")
        with self.assertLogs("arcade", "WARNING"):
            _, picks = run_panel(self.panel, PUBLIC)
        self.assertIsNone(picks["joker"])
        self.assertEqual(picks["professor"], {"choice": 1, "reason": "I know this one."})
        self.assertEqual(len(recorder.CALLS), len(self.model.requests))
        self.assertEqual([row["outcome"] for row in recorder.CALLS if row["step"] == "joker"], ["error"])

    def test_a_reply_in_the_wrong_shape_counts_as_no_answer(self):
        self.model.overrides["rookie"] = lambda instruction, contents: {"choice": 7, "reason": "Off the board."}
        with self.assertLogs("arcade", "WARNING"):
            line, picks = run_panel(self.panel, PUBLIC)
        self.assertIsNone(picks["rookie"])
        self.assertEqual(picks["joker"]["choice"], 3)
        self.assertEqual(line, "Lights up, here comes the next one!")

    def test_a_bad_question_is_rewritten(self):
        replies = iter([{"question": "Pick one?", "options": ["A", "A", "B", "C"], "correct": 0}, None])
        self.model.overrides["question_writer"] = (
            lambda instruction, contents: next(replies) or StubGemini.question_writer(self.model, instruction, contents))
        with self.assertLogs("arcade", "WARNING"):
            public, _, _ = write_question(self.panel, "science", [])
        self.assertIn(public.question, BANK)
        self.assertEqual(len(self.model.seen_by("question_writer")), 2)


class LeakyPanel(AdkPanel):
    """The leak exercise: the mistake AdkPanel avoids.

    The writer and a contestant share one session and the contestant keeps the default
    include_contents, so the conversation so far, including the writer's reply with its key, is
    sent to the contestant as context.
    """

    def leaky_answer(self, name, topic):
        writer = make_agent("question_writer", WRITER, WrittenQuestion, self.llm, self.calls, isolated=False)
        player = make_agent(name, f"You are the {name}. Answer the quiz question above.", Pick, self.llm, self.calls,
                            isolated=False)

        async def shared_session():
            sessions = InMemorySessionService()
            session = await sessions.create_session(app_name="leaky", user_id="p1",
                                                    state={"topic": topic, "asked": "none yet"})
            for agent in (writer, player):
                runner = Runner(app_name="leaky", node=agent, session_service=sessions)
                message = types.Content(role="user", parts=[types.Part(text="Go.")])
                async for _ in runner.run_async(user_id="p1", session_id=session.id, new_message=message):
                    pass
            done = await sessions.get_session(app_name="leaky", user_id="p1", session_id=session.id)
            return done.state[name]

        return asyncio.run(shared_session())


class LeakExerciseTests(unittest.TestCase):
    def setUp(self):
        recorder.CALLS.clear()

    def test_a_shared_session_leaks_the_key_to_the_contestant(self):
        model = StubGemini()
        model.overrides["question_writer"] = lambda instruction, contents: {
            "question": "Which ocean is the largest?", "options": ["Arctic", "Indian", "Pacific", "Atlantic"], "correct": 2}
        pick = LeakyPanel(model).leaky_answer("rookie", "science")
        (seen,) = model.seen_by("rookie")
        self.assertIn('"correct": 2', seen)                 # the writer's whole reply reached the rookie
        self.assertEqual(pick["choice"], 2)                 # ...and it read off the key (its own guess is 0)

    def test_the_real_panel_gives_the_contestant_no_key(self):
        model = StubGemini()
        panel = AdkPanel(model)
        public, key, _ = write_question(panel, "science", [])
        panel.answer("rookie", public)
        (seen,) = model.seen_by("rookie")
        self.assertNotIn(KEY_FIELD, seen)
        self.assertNotIn("question_writer", seen)           # no trace of the writer's turn at all
        self.assertTrue(seen.endswith("\nGo."))             # its only turn is the bare prompt


if __name__ == "__main__":
    unittest.main()


class AdkWebAgentTests(unittest.TestCase):
    def test_the_adk_web_workflow_hides_the_key_before_the_panel(self):
        from quiz.quiz_agents.agent import build

        model = StubGemini()

        async def one_round():
            sessions = InMemorySessionService()
            session = await sessions.create_session(app_name="quiz_agents", user_id="dev")
            runner = Runner(app_name="quiz_agents", node=build(model), session_service=sessions)
            message = types.Content(role="user", parts=[types.Part(text="space")])
            outputs = [event.output async for event in runner.run_async(
                user_id="dev", session_id=session.id, new_message=message) if event.output is not None]
            done = await sessions.get_session(app_name="quiz_agents", user_id="dev", session_id=session.id)
            return outputs, done.state

        outputs, state = asyncio.run(one_round())
        self.assertEqual(set(outputs[-1]), {"host", "rookie", "professor", "joker"})   # the join's output
        self.assertIsNone(state["question_writer"])
        self.assertEqual([who for who, _, _ in model.requests[:2]], ["question_writer", "fact_checker"])
        for name in ("fact_checker", "host", "rookie", "professor", "joker"):
            self.assertNotIn(KEY_FIELD, model.seen_by(name)[0])


class AdkCallContextTests(unittest.TestCase):
    """Fix 4: rows from every ADK agent, in every worker thread, carry the request's run tag."""

    def test_a_whole_game_is_stamped_and_its_tokens_counted(self):
        recorder.CALLS.clear()
        model = StubGemini()
        with TemporaryDirectory() as folder:
            shows = Shows(f"{folder}/quiz.sqlite", AdkPanel(model), Clock())
            game = shows.create("p1")
            with recorder.calls_for("p1", None, "baseline-11") as calls:
                shows.action("p1", game["id"], Move("topic", topic="General knowledge"))
        self.assertEqual(len(recorder.CALLS), len(model.requests))
        self.assertEqual({(row["player"], row["run"]) for row in recorder.CALLS}, {("p1", 11)})
        self.assertEqual(calls.tokens, len(model.requests) * (120 + 15))
