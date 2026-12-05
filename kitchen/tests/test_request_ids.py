"""The cooking job runs after its request has returned, but its logs and model calls keep the click's request ID."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from shared import recorder
from shared.logs import new_request_id

SECRET = "kitchen-request-id-secret"


class RequestIdTests(unittest.TestCase):
    def test_the_job_keeps_the_request_id_of_the_click(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "LLM_PROVIDER": "fake", "INTERNAL_SECRET": SECRET, "KITCHEN_STEP_SECONDS": "0",
            "KITCHEN_DB_PATH": str(folder / "kitchen.sqlite"), "CALLS_DIR": str(folder / "calls"),
        }))
        from kitchen.main import app

        click = new_request_id()
        headers = {"X-Internal-Secret": SECRET, "X-Player-ID": "p1"}
        with self.assertLogs("arcade", "INFO") as captured, TestClient(app) as client:
            game = client.post("/games", headers=headers).json()
            ordered = client.post(f"/games/{game['id']}/action", headers={**headers, "X-Request-ID": click},
                                  json={"action": "cook", "ingredients": ["rice", "egg", "onion"]})
            self.assertEqual(ordered.headers["X-Request-Id"], click)
            for _ in range(200):
                if client.get(f"/games/{game['id']}", headers=headers).json()["status"] == "served":
                    break
                time.sleep(0.02)
        events = [json.loads(line.split(":", 2)[2]) for line in captured.output if '"event"' in line]
        job = [event for event in events if event["event"] in ("model_call", "game_finished")]
        self.assertGreaterEqual(len(job), 5)                   # four agents' calls and the finished game
        self.assertEqual({event["request_id"] for event in job}, {click})
        rows = [row for row in recorder.CALLS if row["request_id"] == click]
        self.assertEqual(len(rows), 4)


if __name__ == "__main__":
    unittest.main()
