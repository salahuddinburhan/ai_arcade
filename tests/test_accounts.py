from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select

from gateway import db, sessions
from gateway.main import app
from kitchen.main import app as kitchen_app
from mystery.main import app as mystery_app
from quiz.main import app as quiz_app

PASSWORD = "long-test-password"


class InProcess:
    def __init__(self, service):
        self.service = service

    async def request(self, method, path, *, json, headers):
        return self.service.request(method, path, json=json, headers=headers)


class Down:
    async def request(self, method, path, *, json, headers):
        raise httpx.ConnectError("refused")


class AccountTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{directory / 'accounts.sqlite'}",
            "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver",
            "INTERNAL_SECRET": "local-integration-test-secret",
            "MYSTERY_DB_PATH": str(directory / "mystery.sqlite"),
            "KITCHEN_DB_PATH": str(directory / "kitchen.sqlite"),
            "QUIZ_DB_PATH": str(directory / "quiz.sqlite"),
            "KITCHEN_STEP_SECONDS": "0",
        }))
        self.enterContext(patch("gateway.main.RateLimiter"))
        self.client = self.enterContext(TestClient(app))
        self.services = {
            name: self.enterContext(TestClient(service))
            for name, service in (("mystery", mystery_app), ("kitchen", kitchen_app), ("quiz", quiz_app))
        }
        self.enterContext(patch.dict(app.state.clients, {name: InProcess(s) for name, s in self.services.items()}))
        self.client.post("/auth/register", json={
            "email": "player@example.com", "username": "Player", "password": PASSWORD, "password_again": PASSWORD,
        })
        self.sign_in(self.client)

    def sign_in(self, client, password=PASSWORD):
        return client.post("/auth/login", json={"email": "player@example.com", "password": password})

    def other_device(self):
        device = TestClient(app)
        self.assertEqual(self.sign_in(device).status_code, 200)
        return device

    def with_cookie(self, name, value):
        return {"Cookie": f"{name}={value}"}

    def test_refresh_rotates_and_reuse_signs_out_everywhere(self):
        old = self.client.cookies.get(sessions.REFRESH_COOKIE)
        refreshed = self.client.post("/auth/refresh")
        self.assertEqual(refreshed.status_code, 200)
        self.assertNotEqual(self.client.cookies.get(sessions.REFRESH_COOKIE), old)
        self.assertEqual(self.client.get("/me").status_code, 200)

        attacker = TestClient(app)
        self.assertEqual(attacker.post("/auth/refresh", headers=self.with_cookie(sessions.REFRESH_COOKIE, old)).status_code, 401)
        self.assertEqual(self.client.get("/me").status_code, 200, "A reuse inside the grace window is only refused.")

        with patch.object(sessions, "REUSE_GRACE", -1):
            self.assertEqual(attacker.post("/auth/refresh", headers=self.with_cookie(sessions.REFRESH_COOKIE, old)).status_code, 401)
        self.assertEqual(self.client.get("/me").status_code, 401)
        self.assertEqual(self.client.post("/auth/refresh").status_code, 401)

    def test_refresh_tokens_are_stored_hashed(self):
        token = self.client.cookies.get(sessions.REFRESH_COOKIE)
        with app.state.sessions() as connection:
            stored = connection.scalars(select(db.RefreshToken.token_hash)).all()
        self.assertEqual(len(stored), 1)
        self.assertNotIn(token, stored[0])

    def test_sign_out_kills_this_session_only(self):
        other = self.other_device()
        access = self.client.cookies.get(sessions.ACCESS_COOKIE)
        refresh = self.client.cookies.get(sessions.REFRESH_COOKIE)
        self.assertEqual(self.client.post("/auth/logout").status_code, 200)
        replay = TestClient(app)
        self.assertEqual(replay.get("/me", headers=self.with_cookie(sessions.ACCESS_COOKIE, access)).status_code, 401)
        self.assertEqual(replay.post("/auth/refresh", headers=self.with_cookie(sessions.REFRESH_COOKIE, refresh)).status_code, 401)
        self.assertEqual(other.get("/me").status_code, 200)

    def test_sign_out_everywhere(self):
        other = self.other_device()
        self.assertEqual(self.client.post("/auth/logout-all").status_code, 200)
        self.assertEqual(other.get("/me").status_code, 401)
        self.assertEqual(other.post("/auth/refresh").status_code, 401)

    def test_change_password(self):
        other = self.other_device()
        change = lambda current, new, again=None: self.client.post("/account/password", json={
            "current_password": current, "new_password": new, "new_password_again": again or new,
        })
        self.assertEqual(change("wrong-password", "brand-new-password").status_code, 400)
        self.assertEqual(change(PASSWORD, "short").status_code, 400)
        self.assertEqual(change(PASSWORD, "brand-new-password", "different-password").status_code, 400)
        self.assertEqual(change(PASSWORD, "brand-new-password").status_code, 200)
        self.assertEqual(self.client.get("/me").status_code, 200)
        self.assertEqual(other.get("/me").status_code, 401)
        self.assertEqual(self.sign_in(TestClient(app)).status_code, 401)
        self.assertEqual(self.sign_in(TestClient(app), "brand-new-password").status_code, 200)

    def test_change_username(self):
        self.client.post("/auth/register", json={
            "email": "second@example.com", "username": "Second", "password": PASSWORD, "password_again": PASSWORD,
        })
        change = lambda name, password=PASSWORD: self.client.post(
            "/account/username", json={"current_password": password, "username": name},
        )
        self.assertEqual(change("NewName", "wrong-password").status_code, 400)
        self.assertEqual(change("admin").status_code, 400)
        self.assertEqual(change("SECOND").status_code, 409)
        renamed = change("NewName")
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(self.client.get("/me").json()["username"], "NewName")

    def test_delete_account_removes_everything(self):
        case = self.client.post("/games/mystery/games").json()["id"]
        self.client.post(f"/games/mystery/games/{case}/action", json={"action": "accuse", "suspect": "s1", "weapon": "w1"})
        self.client.post(f"/games/mystery/games/{case}/action", json={"action": "confirm", "confirm": True})
        show = self.client.post("/games/quiz/games").json()["id"]
        self.assertEqual(self.client.get("/leaderboard/mystery").json()["you"]["points"], 1)
        with app.state.sessions() as connection:
            player_id = str(connection.scalar(select(db.User.id)))

        self.assertEqual(self.client.post("/account/delete", json={"password": "wrong-password"}).status_code, 400)
        with patch.dict(app.state.clients, {"kitchen": Down()}):
            blocked = self.client.post("/account/delete", json={"password": PASSWORD})
        self.assertEqual(blocked.status_code, 503)
        self.assertEqual(self.client.get("/me").status_code, 200)

        self.assertEqual(self.client.post("/account/delete", json={"password": PASSWORD}).status_code, 200)
        self.assertEqual(self.client.get("/me").status_code, 401)
        self.assertEqual(self.sign_in(TestClient(app)).status_code, 401)
        internal = {"X-Internal-Secret": "local-integration-test-secret", "X-Player-ID": player_id}
        self.assertEqual(self.services["mystery"].get(f"/games/{case}", headers=internal).status_code, 404)
        self.assertEqual(self.services["quiz"].get(f"/games/{show}", headers=internal).status_code, 404)
        with app.state.sessions() as connection:
            for table in (db.User, db.Result, db.RefreshToken):
                self.assertEqual(connection.query(table).count(), 0, table.__name__)

    def test_game_services_refuse_deletes_without_the_secret(self):
        for service in self.services.values():
            self.assertEqual(service.delete("/players/me", headers={"X-Player-ID": "1"}).status_code, 403)
