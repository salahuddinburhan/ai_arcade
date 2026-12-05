"""The recorder: exact columns, cost, run tags, the per-request context and the jsonl files."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from shared import recorder
from shared.recorder import COLUMNS, calls_for, carry, clean_run_tag, record


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(recorder, "CALLS_DIR", self.folder))
        self.enterContext(patch.dict("os.environ", {"PRICE_INPUT_PER_M": "0.10", "PRICE_OUTPUT_PER_M": "0.40"}))

    def rows(self, game):
        return [json.loads(line) for line in (self.folder / f"{game}.jsonl").read_text().splitlines()]

    def test_rows_have_exact_columns_and_unrounded_cost(self):
        entry = record("quiz", "host", time.time(), 1234, 56, "gemini-test")
        self.assertEqual(tuple(entry)[:len(COLUMNS)], COLUMNS)
        self.assertEqual(set(entry) - set(COLUMNS), {"player", "request_id", "run_tag"})
        self.assertEqual(entry["cost_usd"], (1234 * 0.10 + 56 * 0.40) / 1_000_000)

    def test_every_row_is_appended_to_the_game_file(self):
        record("mystery", "interrogate", time.time(), 10, 2, "m")
        record("mystery", "search_room", time.time(), 0, 0, "m", outcome="error")
        record("kitchen", "chef", time.time(), 5, 5, "m")
        self.assertEqual([row["step"] for row in self.rows("mystery")], ["interrogate", "search_room"])
        self.assertEqual(len(self.rows("kitchen")), 1)

    def test_context_stamps_rows_and_counts_tokens_across_threads(self):
        with calls_for("p1", "req_" + "a" * 32, "baseline-07") as calls:
            record("quiz", "writer", time.time(), 100, 20, "m")
            with ThreadPoolExecutor(2) as pool:
                for future in [pool.submit(carry(record), "quiz", name, time.time(), 10, 1, "m") for name in "ab"]:
                    future.result()
        self.assertEqual((calls.calls, calls.tokens), (3, 142))
        for row in self.rows("quiz"):
            self.assertEqual((row["player"], row["run"], row["run_tag"]), ("p1", 7, "baseline-07"))
        self.assertEqual(calls.take_tokens(), 142)
        self.assertIsNone(calls.take_tokens())

    def test_bad_run_tags_and_request_ids_are_dropped(self):
        for bad in ("Baseline-07", "baseline-7", "baseline-007", "a-01; rm", "", None):
            self.assertIsNone(clean_run_tag(bad))
        with calls_for("p1", "not-an-id", "BAD") as calls:
            entry = record("quiz", "host", time.time(), 1, 1, "m")
        self.assertEqual((entry["run"], entry["run_tag"], entry["request_id"]), (None, None, None))
        self.assertEqual(calls.tokens, 2)

    def test_a_file_that_cannot_be_written_does_not_break_the_call(self):
        blocker = self.folder / "not-a-folder"
        blocker.write_text("")
        with patch.object(recorder, "CALLS_DIR", blocker), self.assertLogs("arcade", "ERROR"):
            entry = record("quiz", "host", time.time(), 1, 1, "m")
        self.assertIs(recorder.CALLS[-1], entry)

    def test_outside_a_request_nothing_is_counted(self):
        entry = record("quiz", "host", time.time(), 3, 4, "m")
        self.assertIsNone(entry["player"])
        self.assertIsNone(recorder.current())


if __name__ == "__main__":
    unittest.main()
