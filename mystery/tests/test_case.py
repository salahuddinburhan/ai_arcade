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

        from mystery.games import Cases

        class Ask:
            action, suspect, question = "ask", "s2", "Where were you?"

        cases = Cases(str(Path(self.enterContext(TemporaryDirectory())) / "m.sqlite"))
        case = cases.create("p1")
        with patch("mystery.games.fake_reply", side_effect=TimeoutError("model timed out")):
            with self.assertRaises(TimeoutError):
                cases.action("p1", case["id"], Ask())
        saved = cases.get("p1", case["id"])
        self.assertEqual((saved["questions_used"], saved["history"]), (0, []))
        self.assertEqual(cases.action("p1", case["id"], Ask())["questions_used"], 1)

    def test_suspect_context_excludes_solution(self):
        from mystery.prompts import suspect_prompt

        prompt = suspect_prompt("s2", "Where were you?", ["c1"], [])
        self.assertIn("Counting linens", prompt)
        self.assertNotIn("Vera Vale", prompt)
        self.assertNotIn("Brass winding key", prompt)
