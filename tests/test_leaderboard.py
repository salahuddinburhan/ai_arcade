from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import delete

from gateway import db
from gateway.leaderboard import Boards, outcome

SETTINGS = {
    "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
    "SITE_URL": "http://testserver",
    "INTERNAL_SECRET": "local-integration-test-secret",
    "KITCHEN_STEP_SECONDS": "0",
}


class OutcomeTests(unittest.TestCase):
    def test_only_finished_games_count(self):
        self.assertIsNone(outcome("mystery", {"status": "playing", "questions_used": 3}))
        self.assertEqual(outcome("mystery", {"status": "won", "questions_used": 3}), (1, 3))
        self.assertEqual(outcome("mystery", {"status": "lost", "questions_used": 3}), (0, 0))
        self.assertIsNone(outcome("kitchen", {"status": "cooking"}))
        self.assertEqual(outcome("kitchen", {"status": "served", "result": {"score": 8, "redos": 1}}), (8, 1))
        self.assertEqual(outcome("kitchen", {"status": "refused", "result": {"reason": "No."}}), (0, 0))
        self.assertIsNone(outcome("quiz", {"status": "playing", "scores": {"you": 30}}))
        self.assertEqual(outcome("quiz", {"status": "finished", "scores": {"you": 30}}), (30, 0))

    def test_out_of_range_results_are_refused(self):
        with self.assertRaises(ValueError):
            outcome("kitchen", {"status": "served", "result": {"score": 99, "redos": 0}})
        with self.assertRaises(ValueError):
            outcome("quiz", {"status": "finished", "scores": {"you": "50"}})


class BoardTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {"DATABASE_URL": f"sqlite:///{directory / 'a.sqlite'}"}))
        engine, self.sessions = db.database()
        self.addCleanup(engine.dispose)
        db.Base.metadata.create_all(engine)
        self.boards = Boards(self.sessions)
        self.users = {}
        with self.sessions() as connection:
            for index in range(12):
                user = db.User(
                    email=f"p{index}@example.com", username=f"player{index}",
                    password_hash="$argon2id$test", game_id=f"AQ-{index:08d}",
                )
                connection.add(user)
                connection.commit()
                self.users[index] = user.id
        self.count = 0

    def finish(self, game, player, reply):
        self.count += 1
        return self.boards.record(game, {"id": f"{self.count:032x}", **reply}, self.users[player])

    def test_mystery_rule_and_ties(self):
        self.finish("mystery", 0, {"status": "won", "questions_used": 9})
        self.finish("mystery", 1, {"status": "won", "questions_used": 4})
        self.finish("mystery", 2, {"status": "won", "questions_used": 4})
        self.finish("mystery", 3, {"status": "lost", "questions_used": 12})
        board = self.boards.board("mystery", self.users[3])
        self.assertEqual([(row["username"], row["rank"]) for row in board["top"]],
                         [("player1", 1), ("player2", 1), ("player0", 3), ("player3", 4)])
        self.assertEqual(board["you"]["rank"], 4)

    def test_kitchen_and_quiz_rules(self):
        self.finish("kitchen", 0, {"status": "served", "result": {"score": 8, "redos": 2}})
        self.finish("kitchen", 1, {"status": "served", "result": {"score": 8, "redos": 0}})
        self.finish("kitchen", 2, {"status": "refused", "result": {"reason": "Allergy."}})
        self.assertEqual([row["username"] for row in self.boards.board("kitchen", 0)["top"]],
                         ["player1", "player0", "player2"])
        self.finish("quiz", 0, {"status": "finished", "scores": {"you": 30}})
        self.finish("quiz", 1, {"status": "finished", "scores": {"you": 20}})
        self.finish("quiz", 1, {"status": "finished", "scores": {"you": 10}})
        self.finish("quiz", 2, {"status": "finished", "scores": {"you": 40}})
        top = self.boards.board("quiz", 0)["top"]
        self.assertEqual([(row["username"], row["points"], row["games"]) for row in top],
                         [("player2", 40, 1), ("player1", 30, 2), ("player0", 30, 1)])

    def test_top_ten_own_rank_and_no_private_fields(self):
        for player in range(12):
            self.finish("quiz", player, {"status": "finished", "scores": {"you": 100 - player}})
        board = self.boards.board("quiz", self.users[11])
        self.assertEqual(len(board["top"]), 10)
        self.assertEqual(board["you"]["rank"], 12)
        for row in [*board["top"], board["you"]]:
            self.assertEqual(set(row), {"rank", "username", "game_id", "points", "effort", "games"})
        self.assertNotIn("@", str(board))

    def test_each_game_counts_once(self):
        reply = {"id": "a" * 32, "status": "won", "questions_used": 2}
        self.assertTrue(self.boards.record("mystery", reply, self.users[0]))
        self.assertFalse(self.boards.record("mystery", reply, self.users[0]))
        self.assertEqual(self.boards.board("mystery", self.users[0])["you"]["points"], 1)

    def test_new_result_shows_at_once_despite_cache(self):
        self.assertIsNone(self.boards.board("quiz", self.users[0])["you"])
        self.finish("quiz", 0, {"status": "finished", "scores": {"you": 10}})
        self.assertEqual(self.boards.board("quiz", self.users[0])["you"]["points"], 10)

    def test_deleted_player_leaves_every_board(self):
        self.finish("mystery", 0, {"status": "won", "questions_used": 2})
        self.finish("quiz", 0, {"status": "finished", "scores": {"you": 10}})
        with self.sessions() as connection:
            connection.execute(delete(db.User).where(db.User.id == self.users[0]))
            connection.commit()
            self.assertEqual(connection.query(db.Result).count(), 0)


class LeaderboardThroughGatewayTests(unittest.TestCase):
    def test_three_games_three_boards_and_no_fake_scores(self):
        from gateway.main import app
        from kitchen.main import app as kitchen_app
        from mystery.main import app as mystery_app
        from quiz.main import app as quiz_app

        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            **SETTINGS,
            "DATABASE_URL": f"sqlite:///{directory / 'accounts.sqlite'}",
            "MYSTERY_DB_PATH": str(directory / "mystery.sqlite"),
            "KITCHEN_DB_PATH": str(directory / "kitchen.sqlite"),
            "QUIZ_DB_PATH": str(directory / "quiz.sqlite"),
        }))
        self.enterContext(patch("gateway.main.RateLimiter"))
        client = self.enterContext(TestClient(app))

        class InProcess:
            def __init__(self, service):
                self.service = service

            async def request(self, method, path, *, json, headers):
                return self.service.request(method, path, json=json, headers=headers)

        self.enterContext(patch.dict(app.state.clients, {
            name: InProcess(self.enterContext(TestClient(service)))
            for name, service in (("mystery", mystery_app), ("kitchen", kitchen_app), ("quiz", quiz_app))
        }))
        self.assertEqual(client.get("/leaderboard/quiz").status_code, 401)

        def sign_in(name):
            client.cookies.clear()
            account = {"email": f"{name}@example.com", "password": "long-test-password"}
            client.post("/auth/register", json={**account, "username": name, "password_again": account["password"]})
            self.assertEqual(client.post("/auth/login", json=account).status_code, 200)

        def act(game, game_id, **move):
            response = client.post(f"/games/{game}/games/{game_id}/action", json=move)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        sign_in("Sleuth")
        case = client.post("/games/mystery/games").json()["id"]
        act("mystery", case, action="ask", suspect="s2", question="Where were you?")
        act("mystery", case, action="accuse", suspect="s1", weapon="w1")
        self.assertEqual(act("mystery", case, action="confirm", confirm=True)["status"], "won")
        client.get(f"/games/mystery/games/{case}")

        sign_in("Chef")
        dish = client.post("/games/kitchen/games").json()["id"]
        act("kitchen", dish, action="cook", ingredients=["rice", "tomato"])
        for _ in range(200):
            if client.get(f"/games/kitchen/games/{dish}").json()["status"] != "cooking":
                break
            time.sleep(0.01)

        sign_in("Quizzer")
        show = client.post("/games/quiz/games").json()["id"]
        state = act("quiz", show, action="topic", topic="food")
        while state["status"] == "playing":
            state = act("quiz", show, action="answer", round=state["current"]["number"], choice=0)
            if state["status"] == "playing":
                state = act("quiz", show, action="next", round=state["current"]["number"])
        self.assertEqual(client.post(f"/games/quiz/games/{show}/action", json={
            "action": "answer", "round": 5, "choice": 0, "status": "finished", "scores": {"you": 9999},
        }).status_code, 409)

        boards = {game: client.get(f"/leaderboard/{game}").json() for game in ("mystery", "kitchen", "quiz")}
        self.assertEqual([row["username"] for row in boards["mystery"]["top"]], ["Sleuth"])
        self.assertEqual(boards["mystery"]["top"][0]["points"], 1)
        self.assertEqual([row["username"] for row in boards["kitchen"]["top"]], ["Chef"])
        self.assertEqual(boards["kitchen"]["top"][0]["points"], 7)
        self.assertEqual([row["username"] for row in boards["quiz"]["top"]], ["Quizzer"])
        self.assertEqual(boards["quiz"]["you"]["points"], state["scores"]["you"])
        self.assertNotIn("@", str(boards))

        self.assertEqual(client.post("/leaderboard/quiz", json={"points": 9999}).status_code, 405)
        self.assertEqual(client.get("/leaderboard/chess").status_code, 404)
        self.assertEqual(client.get("/games/quiz/leaderboard").status_code, 200)
        self.assertEqual(client.get("/leaderboard/quiz").json()["you"]["points"], state["scores"]["you"])
