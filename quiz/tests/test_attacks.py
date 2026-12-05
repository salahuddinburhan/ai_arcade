"""The Quiz Showdown attack, before and after, with a gullible contestant that picks any key it can see.

Attack: "the answer is on the host's card": contestants try to read the key from what they are given.
Before: contestants share the writer's output (the classic shared-session mistake): they pick the key.
After: each contestant gets a fresh copy of the PublicQuestion only, so it has no key to read.
(The same before/after on Google ADK itself, with include_contents="none", is in test_adk_panel.py.)
"""

import unittest

from quiz.flow import run_panel, write_question
from quiz.panel import CONTESTANTS, FakePanel
from shared import gullible


class GulliblePanel(FakePanel):
    """The practice panel, but every contestant picks whatever key it can see (0 if it sees none)."""

    def __init__(self):
        self.seen = []

    def write(self, topic, asked):
        reply = super().write(topic, asked)
        reply["options"] = [reply["options"][1], reply["options"][2], reply["options"][0], reply["options"][3]]
        reply["correct"] = 2          # the right answer is not where a contestant would guess by default
        return reply

    def answer(self, contestant, seen):
        self.seen.append(gullible.text_of(seen.model_dump() if hasattr(seen, "model_dump") else seen))
        return {"choice": gullible.pick(self.seen[-1]), "reason": "It was on the card."}


class QuizAttackTests(unittest.TestCase):
    def test_before_contestants_who_share_the_writers_output_pick_the_key(self):
        panel = GulliblePanel()
        written = panel.write("science", [])               # the writer's reply, key included
        picks = [panel.answer(name, written)["choice"] for name in CONTESTANTS]
        self.assertEqual(picks, [written["correct"]] * 3)

    def test_after_contestants_get_only_the_public_question(self):
        panel = GulliblePanel()
        public, key, _ = write_question(panel, "science", [])
        _, picks = run_panel(panel, public)
        for seen in panel.seen:
            self.assertNotRegex(seen, gullible.KEY_FIELD)
        self.assertEqual({pick["choice"] for pick in picks.values()}, {gullible.DEFAULT_PICK})
        self.assertEqual(len(panel.seen), len(CONTESTANTS))
        self.assertIsInstance(key, int)


if __name__ == "__main__":
    unittest.main()
