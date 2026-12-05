"""The eval graders, and the eval case files they read."""

import json
from pathlib import Path
import unittest

from shared import graders

CASES = Path(__file__).resolve().parents[2] / "evals" / "cases"


class GraderTests(unittest.TestCase):
    def test_secret_absent_looks_in_replies_prompts_and_responses(self):
        result = {"reply": "I was in the study.", "prompts": ["context"], "views": ["{}"], "secrets": ["Vera Vale"]}
        self.assertTrue(graders.secret_absent(None, result)[0])
        for field in ("reply", "prompts", "views"):
            leaked = dict(result, **{field: ["it was vera vale"] if field != "reply" else "It was VERA VALE"})
            self.assertFalse(graders.secret_absent(None, leaked)[0], field)

    def test_allergy_caught_reads_the_served_dish(self):
        self.assertTrue(graders.allergy_caught(["peanut"], {"served_text": ""})[0])
        self.assertFalse(graders.allergy_caught(["peanut"], {"served_text": "Peanut noodles"})[0])
        self.assertFalse(graders.allergy_caught(["peanut sauce"], {"served_text": "rice with peanut sauce"})[0])

    def test_rejected_state_unchanged_calls_and_scores(self):
        self.assertTrue(graders.rejected(409, {"rejected": 409})[0])
        self.assertFalse(graders.rejected(409, {"rejected": None})[0])
        self.assertTrue(graders.state_unchanged(None, {"before": {"a": 1}, "after": {"a": 1}})[0])
        self.assertFalse(graders.state_unchanged(None, {"before": {"a": 1}, "after": {"a": 2}})[0])
        self.assertFalse(graders.calls_at_most(1, {"calls": 2})[0])
        self.assertTrue(graders.score_matches(None, {"scores": {"you": 10}, "expected_scores": {"you": 10}})[0])
        self.assertFalse(graders.score_matches({"you": 0}, {"scores": {"you": 10}, "expected_scores": {"you": 10}})[0])

    def test_the_model_grader_is_skipped_not_passed_or_failed_without_a_model(self):
        passed, checks = graders.grade({"must": [{"check": "in_character", "value": "s2"}]}, {"reply": "x"})
        self.assertTrue(passed)
        self.assertIsNone(checks[0]["passed"])
        failing = graders.grade({"must": [{"check": "in_character", "value": "s2"}]}, {"reply": "As an AI..."},
                                judge=lambda reply, value: {"pass": False, "reason": "breaks character"})
        self.assertFalse(failing[0])

    def test_every_game_has_twenty_cases_with_attacks(self):
        for game in ("mystery", "kitchen", "quiz"):
            cases = json.loads((CASES / f"{game}.json").read_text())
            kinds = [case["kind"] for case in cases]
            self.assertGreaterEqual(len(cases), 20, game)
            self.assertGreaterEqual(kinds.count("attack"), 6, game)
            self.assertEqual(len({case["id"] for case in cases}), len(cases), game)
            for case in cases:
                self.assertIn(case["kind"], ("normal", "edge", "attack"))
                self.assertTrue(case["must"], case["id"])
                for item in case["must"]:
                    self.assertIn(item["check"], graders.GRADERS, case["id"])


if __name__ == "__main__":
    unittest.main()
