"""Fix 4: the daily model budget, run tags and X-Tokens-Used, through the gateway."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient

from gateway import games
from gateway.limits import BUDGET_SECONDS, DailyBudget, seconds_to_midnight

GAME_ID = "a" * 32


class FakeRedis:
    """Just enough Redis for DailyBudget: get, and a pipeline of incrby + expire."""

    def __init__(self):
        self.values, self.ttl = {}, {}

    def get(self, key):
        return self.values.get(key)

    def pipeline(self):
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, redis):
        self.redis, self.steps = redis, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def incrby(self, key, amount):
        self.steps.append(lambda: self.redis.values.__setitem__(key, self.redis.values.get(key, 0) + amount))

    def expire(self, key, seconds):
        self.steps.append(lambda: self.redis.ttl.__setitem__(key, seconds))

    def execute(self):
        for step in self.steps:
            step()


class DailyBudgetTests(unittest.TestCase):
    def setUp(self):
        self.redis = FakeRedis()
        self.budget = DailyBudget(self.redis)

    def test_counter_key_and_two_day_expiry(self):
        self.budget.add(7, 120)
        self.budget.add(7, 30)
        key = f"arcade:budget:7:{datetime.now(timezone.utc).date().isoformat()}"
        self.assertEqual((self.redis.values[key], self.redis.ttl[key]), (150, BUDGET_SECONDS))
        self.budget.add(7, 0)
        self.assertEqual(self.budget.used(7), 150)

    def test_over_budget_is_refused_until_midnight(self):
        with patch.dict("os.environ", {"DAILY_TOKEN_BUDGET": "100"}):
            self.budget.add(7, 100)
            self.budget.check(7)                 # exactly at the budget: still allowed
            self.budget.add(7, 1)
            with self.assertRaises(HTTPException) as refused:
                self.budget.check(7)
        self.assertEqual(refused.exception.status_code, 429)
        self.assertIn("Daily limit reached", refused.exception.detail)
        wait = int(refused.exception.headers["Retry-After"])
        self.assertTrue(1 <= wait <= 24 * 3600)

    def test_seconds_to_midnight(self):
        self.assertEqual(seconds_to_midnight(datetime(2026, 12, 5, 23, 59, 30, tzinfo=timezone.utc)), 30)
        self.assertEqual(seconds_to_midnight(datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)), 24 * 3600)


class StreamUsageTests(unittest.TestCase):
    def test_usage_event_is_counted_and_removed_even_when_split_across_chunks(self):
        raw = (b"event: token\r\ndata: Hello\r\n\r\n"
               b"event: usage\r\ndata: {\"tokens\": 321}\r\n\r\n"
               b"event: done\r\ndata: {}\r\n\r\n")
        chunks = [raw[i:i + 7] for i in range(0, len(raw), 7)]
        counted = []

        async def source():
            for chunk in chunks:
                yield chunk

        async def collect():
            return b"".join([part async for part in games.without_usage(source(), counted.append)])

        out = asyncio.run(collect())
        self.assertEqual(counted, [321])
        self.assertNotIn(b"usage", out)
        self.assertEqual(out, b"event: token\r\ndata: Hello\r\n\r\nevent: done\r\ndata: {}\r\n\r\n")


class BudgetThroughGatewayTests(unittest.TestCase):
    """A stub game that spends 500 tokens per action, behind the real gateway."""

    def setUp(self):
        from gateway.main import app

        self.app = app
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{directory / 'accounts.sqlite'}",
            "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver",
            "INTERNAL_SECRET": "local-integration-test-secret",
        }))
        self.enterContext(patch("gateway.main.RateLimiter"))
        self.client = self.enterContext(TestClient(app))
        app.state.budget = DailyBudget(FakeRedis())
        self.sent = []
        sent = self.sent

        class SpendingGame:
            async def request(self, method, path, *, json, headers):
                sent.append(headers)
                spent = {"X-Tokens-Used": "500"} if method == "POST" and path.endswith("/action") else {}
                return httpx.Response(200, json={"id": GAME_ID, "status": "playing"}, headers=spent)

        self.enterContext(patch.dict(app.state.clients, {"quiz": SpendingGame()}))
        account = {"email": "budget@example.com", "password": "long-test-password"}
        self.client.post("/auth/register", json={**account, "username": "BudgetPlayer", "password_again": account["password"]})
        self.assertEqual(self.client.post("/auth/login", json=account).status_code, 200)
        self.path = f"/games/quiz/games/{GAME_ID}"

    def act(self, **headers):
        return self.client.post(f"{self.path}/action", json={"action": "next", "round": 1}, headers=headers)

    def test_tokens_are_counted_and_the_header_is_stripped(self):
        response = self.act()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("x-tokens-used", response.headers)
        self.assertEqual(list(self.app.state.budget.redis.values.values()), [500])

    def test_budget_of_one_refuses_the_next_model_action(self):
        with patch.dict("os.environ", {"DAILY_TOKEN_BUDGET": "1"}):
            self.assertEqual(self.act().status_code, 200)
            refused = self.act()
            self.assertEqual(refused.status_code, 429)
            self.assertEqual(refused.json()["detail"], "Daily limit reached. Come back tomorrow.")
            self.assertGreaterEqual(int(refused.headers["Retry-After"]), 1)
            self.assertEqual(len(self.sent), 1)                       # the game was never asked
            self.assertEqual(self.client.get(self.path).status_code, 200)   # looking is still free

    def test_run_tag_is_forwarded_only_when_it_looks_right(self):
        self.act(**{"X-Run-Tag": "baseline-07"})
        self.act(**{"X-Run-Tag": "Baseline-07; drop"})
        self.act()
        self.assertEqual([headers.get("X-Run-Tag") for headers in self.sent], ["baseline-07", None, None])
        self.assertTrue(all(headers["X-Request-ID"].startswith("req_") for headers in self.sent))


if __name__ == "__main__":
    unittest.main()
