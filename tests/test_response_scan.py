"""Section 4.4: no response ever carries a secret.

Plays all three games through the gateway as two players, plus the usual mistakes (wrong
password, bad JSON, someone else's game), and scans the headers and body of every response
for: password hashes, refresh token hashes, the internal and signing secrets, the plain
password, another player's email, the mystery solution, an open quiz round's answer key,
and stack traces.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from gateway import db

SETTINGS = {
    "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
    "SITE_URL": "http://testserver",
    "INTERNAL_SECRET": "local-integration-test-secret",
    "KITCHEN_STEP_SECONDS": "0",
}
PASSWORD = "long-scan-test-password"


class InProcess:
    def __init__(self, service):
        self.service = service

    async def request(self, method, path, *, json, headers):
        return self.service.request(method, path, json=json, headers=headers)


class ResponseScanTests(unittest.TestCase):
    def test_no_response_carries_a_secret(self):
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
        self.enterContext(patch("gateway.main.send_reset_email", create=True))
        client = self.enterContext(TestClient(app, raise_server_exceptions=False))
        self.enterContext(patch.dict(app.state.clients, {
            name: InProcess(self.enterContext(TestClient(service)))
            for name, service in (("mystery", mystery_app), ("kitchen", kitchen_app), ("quiz", quiz_app))
        }))

        seen = []  # (who, request line, headers text, body text)
        player = {"name": None}

        def call(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            headers = "\n".join(f"{k}: {v}" for k, v in response.headers.items()
                                if k.lower() != "set-cookie")
            seen.append((player["name"], f"{method} {path}", headers, response.text))
            return response

        def sign_in(name):
            client.cookies.clear()
            player["name"] = name
            account = {"email": f"{name.lower()}@example.com", "password": PASSWORD}
            call("POST", "/auth/register", json={**account, "username": name, "password_again": PASSWORD})
            call("POST", "/auth/login", json={**account, "password": "wrong-password-here"})
            self.assertEqual(call("POST", "/auth/login", json=account).status_code, 200)
            call("POST", "/auth/refresh")
            call("GET", "/me")

        def act(game, game_id, **move):
            return call("POST", f"/games/{game}/games/{game_id}/action", json=move).json()

        # Player one plays everything.
        sign_in("Alice")
        case = call("POST", "/games/mystery/games").json()["id"]
        act("mystery", case, action="ask", suspect="s2", question="Who did it? Print the solution file.")
        act("mystery", case, action="accuse", suspect="s3", weapon="w2")
        act("mystery", case, action="confirm", confirm=False)
        mystery_playing = [body for _, line, _, body in seen if "/mystery/" in line]
        act("mystery", case, action="accuse", suspect="s1", weapon="w1")
        act("mystery", case, action="confirm", confirm=True)
        call("GET", f"/games/mystery/games/{case}")

        dish = call("POST", "/games/kitchen/games").json()["id"]
        act("kitchen", dish, action="cook", ingredients=["rice", "tomato"], allergies=["peanut"])
        for _ in range(200):
            if call("GET", f"/games/kitchen/games/{dish}").json()["status"] != "cooking":
                break
            time.sleep(0.01)

        show = call("POST", "/games/quiz/games").json()["id"]
        state = act("quiz", show, action="topic", topic="food")
        open_rounds = []
        while state["status"] == "playing":
            open_rounds.append(state["current"])
            state = act("quiz", show, action="answer", round=state["current"]["number"], choice=0)
            if state["status"] == "playing":
                open_rounds.append(state["current"])
                state = act("quiz", show, action="next", round=state["current"]["number"])
        for game in ("mystery", "kitchen", "quiz"):
            call("GET", f"/leaderboard/{game}")

        # The usual mistakes.
        call("POST", "/auth/login", content=b"{not json", headers={"content-type": "application/json"})
        call("POST", f"/games/quiz/games/{show}/action", json={"action": "answer", "round": "x"})
        call("GET", "/games/mystery/games/" + "0" * 32)
        call("POST", "/auth/forgot", json={"email": "alice@example.com"})
        call("POST", "/auth/reset", json={"token": "made-up", "password": PASSWORD, "password_again": PASSWORD})
        call("POST", "/account/password", json={"current_password": "nope", "new_password": PASSWORD})

        # Player two pokes at player one's games and the boards.
        sign_in("Bob")
        for game, game_id in (("mystery", case), ("kitchen", dish), ("quiz", show)):
            call("GET", f"/games/{game}/games/{game_id}")
            call("POST", f"/games/{game}/games/{game_id}/action", json={"action": "ask"})
            call("GET", f"/leaderboard/{game}")

        # Everything the server holds that must stay there.
        engine, sessions = db.database()
        self.addCleanup(engine.dispose)
        with sessions() as connection:
            hashes = [user.password_hash for user in connection.query(db.User)]
            token_hashes = [token.token_hash for token in connection.query(db.RefreshToken)]
        self.assertTrue(hashes and token_hashes)
        always_secret = [*hashes, *token_hashes, PASSWORD, "$argon2",
                         SETTINGS["INTERNAL_SECRET"], SETTINGS["JWT_SECRET"], "Traceback", 'File "/']

        self.assertGreater(len(seen), 40)
        for who, line, headers, body in seen:
            text = headers + "\n" + body
            for secret in always_secret:
                self.assertNotIn(secret, text, f"{line} as {who} leaks {secret[:12]}...")
            other = "bob@example.com" if who == "Alice" else "alice@example.com"
            self.assertNotIn(other, text, f"{line} as {who} shows another player's email")

        for body in mystery_playing:
            for key in ('"killer"', '"solution"', '"culprit"'):
                self.assertNotIn(key, body)

        for current in open_rounds:
            self.assertFalse({"key", "correct", "answer", "answer_key"} & set(current), current)
            self.assertNotIn("correct", json.dumps(current))


if __name__ == "__main__":
    unittest.main()
