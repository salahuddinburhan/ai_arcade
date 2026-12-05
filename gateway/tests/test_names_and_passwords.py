"""Usernames: no offensive or reserved names. Passwords: none of about 100 common ones. No old game pages."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from gateway import accounts


class NameAndPasswordTests(unittest.TestCase):
    def test_offensive_and_reserved_usernames_are_refused(self):
        for name in ("admin", "ROOT", "fuckface", "N4zi_99", "Shit_Lord", "bodoh_sangat", "xX_hitler_Xx", "5lut"):
            with self.assertRaises(accounts.AccountError, msg=name):
                accounts.check_username(name)
        for name in ("Skillful_Sam", "Scorpion_7", "Aisyah_22", "Dickens_Fan", "PlayerOne"):
            self.assertEqual(accounts.check_username(name), name)

    def test_common_passwords_are_refused(self):
        self.assertGreaterEqual(len(accounts.COMMON_PASSWORDS), 95)
        for password in ("password123", "Qwertyuiop", "iloveyou123", "1q2w3e4r5t", "malaysia123"):
            with self.assertRaises(accounts.AccountError, msg=password):
                accounts.check_password(password, "player@example.com", "Player")
        accounts.check_password("correct-horse-battery", "player@example.com", "Player")


class OldPagesTests(unittest.TestCase):
    def test_gateway_serves_no_game_pages(self):
        from gateway.main import app

        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{folder / 'a.sqlite'}", "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver"}))
        self.enterContext(patch("gateway.main.RateLimiter"))
        client = self.enterContext(TestClient(app))
        for path in ("/", "/kitchen", "/quiz", "/arcade.js", "/board.js", "/games/quiz/leaderboard"):
            response = client.get(path)
            self.assertIn(response.status_code, (401, 404, 405), path)
            self.assertNotIn("text/html", response.headers.get("content-type", ""), path)
        self.assertEqual(sorted(p.name for p in Path(app.router.routes[0].endpoint.__code__.co_filename).parent.glob("*.html")), [])


if __name__ == "__main__":
    unittest.main()
