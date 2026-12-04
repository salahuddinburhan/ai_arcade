import unittest

from quiz.rules import in_time, score, shuffled


class QuizRuleTests(unittest.TestCase):
    def test_shuffle_preserves_correct_answer(self):
        for _ in range(20):
            choices, key = shuffled(["A", "B", "C", "D"], 2)
            self.assertEqual(choices[key], "C")

    def test_timer_and_scoring(self):
        self.assertTrue(in_time(100, 130))
        self.assertFalse(in_time(100, 131))
        self.assertEqual(score({"player": 0, "rookie": 0}, 1, {"player": 1}), {"player": 10, "rookie": 0})
