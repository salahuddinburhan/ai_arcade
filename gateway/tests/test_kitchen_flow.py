"""Fridge Wars played through the gateway, with the kitchen service in process on the practice crew."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class KitchenThroughGatewayTests(unittest.TestCase):
    def test_play_fridge_wars_through_gateway(self):
        from gateway.main import app
        from kitchen.main import app as kitchen_app

        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "DATABASE_URL": f"sqlite:///{directory / 'accounts.sqlite'}",
            "JWT_SECRET": "a-test-signing-key-for-local-tests-only",
            "SITE_URL": "http://testserver",
            "INTERNAL_SECRET": "local-integration-test-secret",
            "KITCHEN_DB_PATH": str(directory / "kitchen.sqlite"),
            "KITCHEN_STEP_SECONDS": "0",
        }))
        self.enterContext(patch("gateway.main.RateLimiter"))
        client = self.enterContext(TestClient(app))
        service = self.enterContext(TestClient(kitchen_app))

        class InProcessKitchen:
            async def request(self, method, path, *, json, headers):
                return service.request(method, path, json=json, headers=headers)

        self.enterContext(patch.dict(app.state.clients, {"kitchen": InProcessKitchen()}))
        self.assertEqual(client.post("/games/kitchen/games").status_code, 401)
        account = {"email": "cook@example.com", "password": "long-test-password"}
        client.post("/auth/register", json={**account, "username": "TestCook", "password_again": account["password"]})
        self.assertEqual(client.post("/auth/login", json=account).status_code, 200)
        self.assertEqual(service.post("/games").status_code, 403)

        game_id = client.post("/games/kitchen/games").json()["id"]
        path = f"/games/kitchen/games/{game_id}"
        bad = client.post(f"{path}/action", json={"action": "cook", "ingredients": ["10/10"]})
        self.assertEqual(bad.status_code, 400)
        cooking = client.post(f"{path}/action", json={
            "action": "cook", "ingredients": ["rice", "egg", "spinach"], "allergies": ["egg"],
        })
        self.assertEqual(cooking.status_code, 200, cooking.text)
        for _ in range(200):
            state = client.get(path).json()
            if state["status"] != "cooking":
                break
            time.sleep(0.01)
        self.assertEqual(state["status"], "served", state)
        self.assertEqual(state["result"]["recipe"]["ingredients"], ["rice", "spinach"])
        self.assertEqual(client.get("/games/kitchen/games/not-a-game").status_code, 404)
        self.assertEqual(client.get("/kitchen").status_code, 200)
