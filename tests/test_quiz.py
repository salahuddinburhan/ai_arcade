import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from quiz.bank import ANSWERS
from quiz.flow import run_panel, write_question
from quiz.games import GameError, Shows
from quiz.panel import FakePanel, PublicQuestion
from quiz.rules import ANSWER_SECONDS, ROUNDS


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Move:
    def __init__(self, action, **fields):
        self.action = action
        self.__dict__.update(fields)


class SpyPanel(FakePanel):
    """The practice panel, recording what every agent after the writer was given."""

    def __init__(self):
        self.seen = []

    def check(self, public):
        self.seen.append(("fact_checker", public))
        return super().check(public)

    def host(self, public):
        self.seen.append(("host", public))
        return super().host(public)

    def answer(self, contestant, public):
        self.seen.append((contestant, public))
        return super().answer(contestant, public)


class FlowTests(unittest.TestCase):
    def test_key_never_reaches_the_panel(self):
        panel = SpyPanel()
        public, key, _ = write_question(panel, "science", [])
        run_panel(panel, public)
        self.assertEqual({name for name, _ in panel.seen}, {"fact_checker", "host", "rookie", "professor", "joker"})
        for _, given in panel.seen:
            self.assertIs(type(given), PublicQuestion)
            self.assertEqual(set(given.model_dump()), {"question", "options"})
        self.assertEqual(public.options[key], ANSWERS[public.question])

    def test_each_agent_gets_its_own_copy(self):
        class Meddler(FakePanel):
            def host(self, public):
                public.options[0] = "Tampered"
                return super().host(public)

        public, _, _ = write_question(FakePanel(), "food", [])
        original = list(public.options)
        _, picks = run_panel(Meddler(), public)
        self.assertEqual(public.options, original)
        self.assertEqual(picks["professor"]["choice"], public.options.index(ANSWERS[public.question]))

    def test_bad_questions_are_rewritten_then_skipped(self):
        class SloppyWriter(FakePanel):
            calls = 0

            def write(self, topic, asked):
                self.calls += 1
                return {"question": "Pick one?", "options": ["A", "A", "B", "C"], "correct": 0}

        panel = SloppyWriter()
        with self.assertLogs("arcade", "WARNING"):
            self.assertIsNone(write_question(panel, "science", []))
        self.assertEqual(panel.calls, 3)

    def test_failing_or_wild_contestant_gets_no_answer(self):
        class Unruly(FakePanel):
            def answer(self, contestant, public):
                if contestant == "joker":
                    return {"choice": 7, "reason": "Option seven!"}
                if contestant == "rookie":
                    raise TimeoutError("model timed out")
                return super().answer(contestant, public)

        public, _, _ = write_question(FakePanel(), "history", [])
        with self.assertLogs("arcade", "WARNING"):
            host, picks = run_panel(Unruly(), public)
        self.assertIsNone(picks["joker"])
        self.assertIsNone(picks["rookie"])
        self.assertIsNotNone(picks["professor"])
        self.assertTrue(host)


class ShowTests(unittest.TestCase):
    def setUp(self):
        self.path = str(Path(self.enterContext(TemporaryDirectory())) / "quiz.sqlite")
        self.clock = Clock()
        self.shows = Shows(self.path, FakePanel(), clock=self.clock)
        self.game = self.shows.create("p1")
        self.state = self.shows.action("p1", self.game["id"], Move("topic", topic="Geography"))

    def correct_choice(self, state):
        return state["current"]["options"].index(ANSWERS[state["current"]["question"]])

    def answer(self, choice, round_number=None):
        number = round_number or self.state["current"]["number"]
        self.state = self.shows.action("p1", self.game["id"], Move("answer", round=number, choice=choice))
        return self.state

    def next_round(self):
        self.state = self.shows.action("p1", self.game["id"], Move("next", round=self.state["current"]["number"]))
        return self.state

    def test_full_game_scored_by_code(self):
        self.assertEqual(self.state["status"], "playing")
        self.assertNotIn("key", json.dumps(self.state))
        questions = set()
        while self.state["status"] == "playing":
            questions.add(self.state["current"]["question"])
            self.answer(self.correct_choice(self.state))
            if self.state["status"] == "playing":
                self.next_round()
        self.assertEqual(len(questions), ROUNDS)
        self.assertEqual(self.state["scores"]["you"], 10 * ROUNDS)
        self.assertEqual(self.state["scores"]["professor"], 10 * ROUNDS)
        self.assertIn("you", self.state["result"]["winners"])
        self.assertTrue(all(item["question"] in ANSWERS for item in self.state["history"]))
        with self.assertRaises(GameError) as finished:
            self.answer(0, round_number=ROUNDS)
        self.assertEqual(finished.exception.status, 409)

    def test_late_answer_scores_nothing(self):
        right = self.correct_choice(self.state)
        self.clock.now += ANSWER_SECONDS + 1
        self.assertEqual(self.shows.get("p1", self.game["id"])["current"]["seconds_left"], 0)
        self.answer(right)
        closed = self.state["history"][-1]
        self.assertTrue(closed["late"])
        self.assertIsNone(closed["picks"]["you"])
        self.assertEqual(self.state["scores"]["you"], 0)

    def test_next_round_waits_hidden_and_untimed(self):
        self.assertFalse(self.state["current"]["waiting"])
        self.answer(self.correct_choice(self.state))
        waiting = self.state["current"]
        self.assertEqual(waiting, {"number": 2, "waiting": True, "seconds_left": ANSWER_SECONDS})
        self.clock.now += ANSWER_SECONDS * 3
        with self.assertRaises(GameError) as early:
            self.answer(0)
        self.assertEqual(early.exception.status, 409)
        self.assertEqual(self.shows.get("p1", self.game["id"])["current"]["seconds_left"], ANSWER_SECONDS)
        self.next_round()
        self.assertIn(self.state["current"]["question"], ANSWERS)
        self.assertEqual(self.state["current"]["seconds_left"], ANSWER_SECONDS)
        self.next_round()  # Sending it twice does not restart the clock.
        self.clock.now += 5
        self.assertEqual(self.shows.get("p1", self.game["id"])["current"]["seconds_left"], ANSWER_SECONDS - 5)
        self.answer(self.correct_choice(self.state))
        self.assertEqual(self.state["scores"]["you"], 20)
        with self.assertRaises(GameError) as stale:
            self.shows.action("p1", self.game["id"], Move("next", round=1))
        self.assertEqual(stale.exception.status, 409)

    def test_one_answer_per_round(self):
        first_round = self.state["current"]["number"]
        self.answer(self.correct_choice(self.state))
        with self.assertRaises(GameError) as again:
            self.answer(0, round_number=first_round)
        self.assertEqual(again.exception.status, 409)
        self.assertEqual(self.state["scores"]["you"], 10)

    def test_open_round_key_is_stored_apart_and_survives_restart(self):
        restarted = Shows(self.path, FakePanel(), clock=self.clock)
        resumed = restarted.get("p1", self.game["id"])
        self.assertEqual(resumed["current"]["question"], self.state["current"]["question"])
        self.assertNotIn("correct", resumed["current"])
        with self.assertRaises(GameError) as hidden:
            restarted.get("p2", self.game["id"])
        self.assertEqual(hidden.exception.status, 404)

    def test_topic_rules(self):
        game = self.shows.create("p1")
        with self.assertRaises(GameError):
            self.shows.action("p1", game["id"], Move("topic", topic="?"))
        with self.assertRaises(GameError) as twice:
            self.shows.action("p1", self.game["id"], Move("topic", topic="Food"))
        self.assertEqual(twice.exception.status, 409)

    def test_round_with_no_usable_question_is_skipped(self):
        class EmptyWriter(FakePanel):
            def write(self, topic, asked):
                return {"question": "", "options": [], "correct": 9}

        shows = Shows(self.path, EmptyWriter(), clock=self.clock)
        game = shows.create("p1")
        with self.assertLogs("arcade", "WARNING"):
            state = shows.action("p1", game["id"], Move("topic", topic="Science"))
        self.assertEqual(state["status"], "finished")
        self.assertEqual([item["skipped"] for item in state["history"]], [True] * ROUNDS)
        self.assertEqual(set(state["scores"].values()), {0})


class QuizThroughGatewayTests(unittest.TestCase):
    def test_play_quiz_through_gateway(self):
        from gateway.main import app
        from quiz.main import app as quiz_app

        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{directory / 'accounts.sqlite'}",
            "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver",
            "INTERNAL_SECRET": "local-integration-test-secret",
            "QUIZ_DB_PATH": str(directory / "quiz.sqlite"),
        }))
        self.enterContext(patch("gateway.main.RateLimiter"))
        client = self.enterContext(TestClient(app))
        service = self.enterContext(TestClient(quiz_app))

        class InProcessQuiz:
            async def request(self, method, path, *, json, headers):
                return service.request(method, path, json=json, headers=headers)

        self.enterContext(patch.dict(app.state.clients, {"quiz": InProcessQuiz()}))
        self.assertEqual(client.post("/games/quiz/games").status_code, 401)
        account = {"email": "quizzer@example.com", "password": "long-test-password"}
        client.post("/auth/register", json={**account, "username": "TestQuizzer", "password_again": account["password"]})
        self.assertEqual(client.post("/auth/login", json=account).status_code, 200)
        self.assertEqual(service.post("/games").status_code, 403)

        game_id = client.post("/games/quiz/games").json()["id"]
        path = f"/games/quiz/games/{game_id}"
        state = client.post(f"{path}/action", json={"action": "topic", "topic": "history"}).json()
        while state["status"] == "playing":
            self.assertNotIn("correct", state["current"])
            response = client.post(f"{path}/action", json={
                "action": "answer", "round": state["current"]["number"], "choice": 0,
            })
            self.assertEqual(response.status_code, 200, response.text)
            state = response.json()
            if state["status"] == "playing":
                self.assertEqual(set(state["current"]), {"number", "waiting", "seconds_left"})
                state = client.post(f"{path}/action", json={"action": "next", "round": state["current"]["number"]}).json()
        self.assertEqual(state["status"], "finished")
        self.assertEqual(len(state["history"]), ROUNDS)
        bad = client.post(f"{path}/action", json={"action": "answer", "round": 1, "choice": 9})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(client.get("/quiz").status_code, 200)
