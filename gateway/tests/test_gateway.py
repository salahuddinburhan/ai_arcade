from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from gateway import db
from gateway.main import app


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{self.directory / 'accounts.sqlite'}",
            "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver",
        }))
        self.enterContext(patch("gateway.main.RateLimiter"))
        self.mail = self.enterContext(patch("gateway.main.send_reset"))
        self.client = self.enterContext(TestClient(app))
        self.credentials = {"email": "player@example.com", "password": "long-test-password"}
        self.registration = {
            **self.credentials,
            "username": "TestPlayer",
            "password_again": self.credentials["password"],
        }

    def test_registration_hashing_and_duplicate(self):
        self.assertEqual(self.client.post("/auth/register", json=self.registration).status_code, 201)
        with app.state.sessions() as connection:
            user = connection.scalar(select(db.User))
            self.assertTrue(user.password_hash.startswith("$argon2"))
            self.assertNotIn(self.credentials["password"], user.password_hash)
        duplicate = {**self.registration, "email": "PLAYER@example.com", "username": "SecondPlayer"}
        self.assertEqual(self.client.post("/auth/register", json=duplicate).status_code, 409)

    def test_reset_is_single_use_and_revokes_access(self):
        self.client.post("/auth/register", json=self.registration)
        self.assertEqual(self.client.post("/auth/login", json=self.credentials).status_code, 200)
        self.assertEqual(self.client.get("/me").status_code, 200)
        self.client.post("/auth/forgot", json={"email": self.credentials["email"]})
        payload = {"token": self.mail.call_args.args[1], "password": "new-test-password"}
        self.assertEqual(self.client.post("/auth/reset", json=payload).status_code, 200)
        self.assertEqual(self.client.post("/auth/reset", json=payload).status_code, 400)
        self.assertEqual(self.client.get("/me").status_code, 401)

    def test_unknown_email_and_wrong_password_have_same_error(self):
        self.client.post("/auth/register", json=self.registration)
        wrong = self.client.post("/auth/login", json={**self.credentials, "password": "wrong"})
        unknown = self.client.post("/auth/login", json={**self.credentials, "email": "unknown@example.com"})
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.json(), unknown.json())

    def test_signed_out_mystery_requests_are_rejected(self):
        response = self.client.post("/games/mystery/games")
        self.assertEqual(response.status_code, 401)
        app.state.limiter.take.assert_not_called()

    def test_play_mystery_through_gateway_and_resume_after_restart(self):

        from mystery.main import app as mystery_app

        self.enterContext(patch.dict("os.environ", {
            "INTERNAL_SECRET": "local-integration-test-secret",
            "MYSTERY_DB_PATH": str(self.directory / "mystery.sqlite"),
        }))

        class InProcessMystery:
            async def request(self, method, path, *, json, headers):
                return service.request(method, path, json=json, headers=headers)

        def move(action, **fields):
            response = self.client.post(f"{game_path}/action", json={"action": action, **fields})
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        self.assertEqual(self.client.post("/auth/register", json=self.registration).status_code, 201)
        self.assertEqual(self.client.post("/auth/login", json=self.credentials).status_code, 200)
        self.enterContext(patch.dict(app.state.clients, {"mystery": InProcessMystery()}))
        with TestClient(mystery_app) as service:
            self.assertEqual(service.post("/games").status_code, 403)
            created = self.client.post("/games/mystery/games")
            self.assertEqual(created.status_code, 201, created.text)
            game_id = created.json()["id"]
            game_path = f"/games/mystery/games/{game_id}"
            self.assertEqual(move("ask", suspect="s2", question="Where were you?")["questions_used"], 1)
            self.assertEqual(move("search", room="r1")["clues"][0]["id"], "c1")
            self.assertIn("police_notes.md", move("files", question="study clock")["history"][-1]["text"])
            self.assertEqual(move("accuse", suspect="s1", weapon="w1")["status"], "playing")
            wrong_owner = service.get(f"/games/{game_id}", headers={
                "X-Internal-Secret": "local-integration-test-secret",
                "X-Player-ID": "different-player",
            })
            self.assertEqual(wrong_owner.status_code, 404)
        with TestClient(mystery_app) as service:
            saved = self.client.get(game_path)
            self.assertEqual(saved.json()["questions_used"], 1)
            self.assertEqual(saved.json()["pending_accusation"]["suspect"], "s1")
            self.assertEqual(move("confirm", confirm=True)["status"], "won")
            self.assertEqual(self.client.post(f"{game_path}/action", json={
                "action": "search", "room": "r2",
            }).status_code, 409)

    def test_one_request_id_follows_a_click_into_the_game(self):
        import json

        import httpx

        from mystery import llm
        from mystery.main import app as mystery_app
        from shared import recorder
        from shared.logs import new_request_id

        self.enterContext(patch.dict("os.environ", {
            "LLM_PROVIDER": "fake",
            "INTERNAL_SECRET": "local-integration-test-secret",
            "MYSTERY_DB_PATH": str(self.directory / "mystery-ids.sqlite"),
        }))
        llm.reset_models()
        self.addCleanup(llm.reset_models)
        self.client.post("/auth/register", json=self.registration)
        self.client.post("/auth/login", json=self.credentials)
        self.enterContext(TestClient(mystery_app))
        in_process = httpx.AsyncClient(transport=httpx.ASGITransport(app=mystery_app), base_url="http://mystery")
        self.enterContext(patch.dict(app.state.clients, {"mystery": in_process}))
        game_id = self.client.post("/games/mystery/games").json()["id"]

        click = new_request_id()                      # what Nuxt sends for one click
        with self.assertLogs("arcade", "INFO") as captured:
            response = self.client.post(f"/games/mystery/games/{game_id}/action?debug=1", headers={"X-Request-Id": click},
                                        json={"action": "ask", "suspect": "s2", "question": "Where were you?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Request-Id"], click)
        events = [json.loads(line.split(":", 2)[2]) for line in captured.output if '"event"' in line]
        mine = [event for event in events if event["request_id"] == click]
        self.assertEqual({(event["service"], event["event"]) for event in mine}, {
            ("gateway", "request"), ("mystery", "request"), ("mystery", "model_call")})
        gateway_line = next(event for event in mine if event["service"] == "gateway")
        self.assertEqual(gateway_line["path"], f"/games/mystery/games/{game_id}/action")   # no query string
        self.assertTrue(gateway_line["player_id"].startswith("AQ-"))
        self.assertNotIn(self.credentials["email"], "\n".join(captured.output))
        self.assertEqual(recorder.CALLS[-1]["request_id"], click)

        forged = self.client.get("/me", headers={"X-Request-Id": "req_not-valid\nforged"})
        self.assertTrue(forged.headers["X-Request-Id"].startswith("req_"))
        self.assertNotIn("forged", forged.headers["X-Request-Id"])

    def test_mystery_stream_is_forwarded_and_model_failure_message_reaches_the_player(self):
        import httpx

        from mystery import llm
        from mystery.main import app as mystery_app

        self.enterContext(patch.dict("os.environ", {
            "LLM_PROVIDER": "fake",
            "INTERNAL_SECRET": "local-integration-test-secret",
            "MYSTERY_DB_PATH": str(self.directory / "mystery.sqlite"),
        }))
        llm.reset_models()
        self.addCleanup(llm.reset_models)
        self.client.post("/auth/register", json=self.registration)
        self.client.post("/auth/login", json=self.credentials)
        self.enterContext(TestClient(mystery_app))   # runs the mystery service's startup
        in_process = httpx.AsyncClient(transport=httpx.ASGITransport(app=mystery_app), base_url="http://mystery")
        self.enterContext(patch.dict(app.state.clients, {"mystery": in_process}))

        game_id = self.client.post("/games/mystery/games").json()["id"]
        stream_path = f"/games/mystery/games/{game_id}/ask/stream"
        with self.client.stream("POST", stream_path, json={"suspect": "s2", "question": "Where were you?"}) as response:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
            self.assertEqual(response.headers["cache-control"], "no-store")
            body = "".join(response.iter_text())
        self.assertGreater(body.count("event: token"), 1)
        self.assertIn("event: done", body)

        self.assertEqual(self.client.post(stream_path, json={"suspect": "nobody", "question": "Hi?"}).status_code, 400)
        self.client.cookies.clear()
        self.assertEqual(self.client.post(stream_path, json={"suspect": "s2", "question": "Hi?"}).status_code, 401)
        self.client.post("/auth/login", json=self.credentials)

        with patch.object(llm, "get_llm", side_effect=TimeoutError("model timed out")):
            failed = self.client.post(f"/games/mystery/games/{game_id}/action", json={
                "action": "ask", "suspect": "s2", "question": "Again?",
            })
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()["detail"], "The suspect stares blankly. Try again.")
        self.assertEqual(self.client.get(f"/games/mystery/games/{game_id}").json()["questions_used"], 1)
