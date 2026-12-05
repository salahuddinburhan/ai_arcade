"""Player build settings: rate limits in memory (REDIS_URL=memory) and password reset off without an email."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from gateway.limits import DailyBudget, MemoryStore, RateLimiter
from gateway.main import app


class MemoryLimiterTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.enterContext(patch.dict("os.environ", {"REDIS_URL": "memory"}))
        self.limiter = RateLimiter()
        self.limiter.redis.clock = lambda: self.now

    def test_sixth_login_is_refused_with_retry_after_then_allowed_later(self):
        for _ in range(5):
            self.limiter.take("login", "player")
        with self.assertRaises(Exception) as refused:
            self.limiter.take("login", "player")
        self.assertEqual(refused.exception.status_code, 429)
        self.assertEqual(refused.exception.headers["Retry-After"], "900")
        self.now += 901
        self.limiter.take("login", "player")

    def test_check_without_count_does_not_use_up_the_window(self):
        for _ in range(10):
            self.limiter.take("login", "player", count=False)
        self.limiter.take("login", "player")

    def test_daily_budget_works_on_the_memory_store(self):
        budget = DailyBudget(MemoryStore())
        budget.add("p1", 150)
        budget.add("p1", 50)
        self.assertEqual(budget.used("p1"), 200)
        self.assertEqual(budget.used("p2"), 0)


class ResetOffTests(unittest.TestCase):
    def client(self, reset):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{directory / 'accounts.sqlite'}",
            "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver",
            "REDIS_URL": "memory",
            "PASSWORD_RESET": reset,
        }))
        self.mail = self.enterContext(patch("gateway.main.send_reset"))
        return self.enterContext(TestClient(app))

    def test_reset_off_is_reported_and_refused(self):
        client = self.client("off")
        self.assertEqual(client.get("/health").json(), {"status": "ok", "password_reset": False})
        response = client.post("/auth/forgot", json={"email": "player@example.com"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "Password reset is off.")
        self.mail.assert_not_called()

    def test_reset_on_by_default(self):
        client = self.client("")
        self.assertTrue(client.get("/health").json()["password_reset"])
        self.assertEqual(client.post("/auth/forgot", json={"email": "nobody@example.com"}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
