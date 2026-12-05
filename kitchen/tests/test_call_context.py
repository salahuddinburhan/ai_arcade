"""Fix 4: the cooking job keeps the order's run tag and player, and its tokens reach the next poll."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from kitchen.crew import CrewAICrew
from kitchen.games import FINISHED, Kitchen
from kitchen.llm import register_listener
from kitchen.main import Cook
from kitchen.tests.test_crewai_crew import StubLLM
from shared import recorder
from shared.recorder import calls_for

STEPS = 4            # inspector, chef, nutritionist, critic
TOKENS = 100 + 20    # what StubLLM reports per call


class KitchenCallContextTests(unittest.TestCase):
    def setUp(self):
        register_listener()
        recorder.CALLS.clear()
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.kitchen = Kitchen(str(folder / "kitchen.sqlite"), CrewAICrew(StubLLM()))
        self.addCleanup(self.kitchen.close)

    def wait(self, game_id):
        for _ in range(200):
            state = self.kitchen.get("p1", game_id)
            if state["status"] in FINISHED:
                return state
            time.sleep(0.05)
        self.fail("The dish never finished.")

    def test_job_rows_carry_the_run_tag_and_tokens_are_reported_once(self):
        game = self.kitchen.create("p1")
        with calls_for("p1", "req_" + "b" * 32, "baseline-04"):
            self.kitchen.action("p1", game["id"], Cook(action="cook", ingredients=["rice", "spinach"]))
        self.assertEqual(self.wait(game["id"])["status"], "served")
        rows = [row for row in recorder.CALLS if row["model"] == "stub-gemini"]
        self.assertEqual(len(rows), STEPS)
        for row in rows:
            self.assertEqual((row["player"], row["run"], row["run_tag"], row["request_id"]),
                             ("p1", 4, "baseline-04", "req_" + "b" * 32))
        self.assertEqual(self.kitchen.take_tokens(game["id"], finished=True), STEPS * TOKENS)
        self.assertIsNone(self.kitchen.take_tokens(game["id"], finished=True))


if __name__ == "__main__":
    unittest.main()
