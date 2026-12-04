import unittest


class MysteryRuleTests(unittest.TestCase):
    def test_judge_requires_both_parts(self):
        from mystery.case import judge

        self.assertTrue(judge("s1", "w1"))
        self.assertFalse(judge("s1", "w2"))
        self.assertFalse(judge("s2", "w1"))

    def test_case_file_search_returns_cited_passages(self):
        from mystery.case import search_case_files

        matches = search_case_files("study clock")
        self.assertEqual(matches[0]["source"], "police_notes.md")
        self.assertIn("eleven twenty", matches[0]["text"])
        self.assertEqual(search_case_files("spaceship"), [])

    def test_model_failure_leaves_case_unchanged(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from mystery.games import Cases, GameError

        ask = {"action": "ask", "suspect": "s2", "question": "Where were you?"}
        cases = Cases(str(Path(self.enterContext(TemporaryDirectory())) / "m.sqlite"))
        self.addCleanup(cases.close)
        case = cases.create("p1")
        with patch("mystery.llm.get_llm", side_effect=TimeoutError("model timed out")):
            with self.assertRaises(GameError) as failed:
                cases.action("p1", case["id"], ask)
        self.assertEqual((failed.exception.status, str(failed.exception)), (503, "The suspect stares blankly. Try again."))
        saved = cases.get("p1", case["id"])
        self.assertEqual((saved["questions_used"], saved["history"]), (0, []))
        self.assertEqual(cases.action("p1", case["id"], ask)["questions_used"], 1)

    def test_suspect_context_excludes_solution(self):
        from mystery.prompts import suspect_prompt

        prompt = suspect_prompt("s2", "Where were you?", ["c1"], [])
        self.assertIn("Counting linens", prompt)
        self.assertNotIn("Vera Vale", prompt)
        self.assertNotIn("Brass winding key", prompt)
