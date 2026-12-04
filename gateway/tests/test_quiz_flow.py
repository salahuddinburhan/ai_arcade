"""Quiz Showdown played through the gateway, with the quiz service in process on the practice panel."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from quiz.rules import ROUNDS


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
