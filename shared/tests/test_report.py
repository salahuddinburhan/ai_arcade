"""report.py's numbers and scripts/check_report.py, on made-up rows with real token counts."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import redirect_stdout
import io

from report_lib import stats
from report_lib.writer import read_csv, render, write_csv, write_json
from scripts import check_report

PRICE_IN, PRICE_OUT = 0.10, 0.40


def row(game, run, step, start, seconds, tokens_in, tokens_out, outcome="ok"):
    return {
        "game": game, "run": run, "step": step,
        "started_at": f"2026-12-05T10:00:{start:06.3f}+00:00",
        "ended_at": f"2026-12-05T10:00:{start + seconds:06.3f}+00:00",
        "latency_s": seconds, "input_tokens": tokens_in, "output_tokens": tokens_out,
        "cost_usd": (tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1_000_000,
        "outcome": outcome, "retries": 0, "model": "test-model",
    }


ROWS = [
    row("mystery", 1, "interrogate", 0, 1.0, 1000, 100),
    row("mystery", 1, "search_room", 2, 0.5, 400, 20),
    row("mystery", 2, "interrogate", 0, 2.0, 1200, 120, outcome="error"),
    row("mystery", 2, "consult_files", 5, 1.5, 900, 60),
]


class StatsTests(unittest.TestCase):
    def test_nearest_rank_percentile(self):
        values = [5, 1, 4, 2, 3]
        self.assertEqual(stats.percentile(values, 0.5), 3)    # ceil(2.5) - 1 = 2 -> 3
        self.assertEqual(stats.percentile(values, 0.95), 5)   # ceil(4.75) - 1 = 4 -> 5
        self.assertEqual(stats.percentile([7], 0.95), 7)
        self.assertIsNone(stats.percentile([], 0.5))

    def test_game_summary_definitions(self):
        block = stats.summarize(ROWS, PRICE_IN, PRICE_OUT, "test-model", "2026-12-05")["mystery"]
        self.assertEqual(block["runs"], 2)
        self.assertEqual(block["calls_avg"], 2)
        self.assertAlmostEqual(block["latency_game_avg"], (2.5 + 6.5) / 2)   # last end - first start per run
        self.assertAlmostEqual(block["latency_game_p95"], 6.5)
        self.assertAlmostEqual(block["tokens_in_avg"], (1400 + 2100) / 2)
        self.assertAlmostEqual(block["error_rate"], 0.25)
        run_costs = [(1400 * PRICE_IN + 120 * PRICE_OUT) / 1e6, (2100 * PRICE_IN + 180 * PRICE_OUT) / 1e6]
        self.assertAlmostEqual(block["cost_game_avg"], sum(run_costs) / 2)
        self.assertAlmostEqual(block["cost_game_max"], max(run_costs))

    def test_a_wrong_cost_is_found(self):
        bad = [dict(ROWS[0], cost_usd=0.5)]
        self.assertEqual(len(stats.cost_errors(bad, PRICE_IN, PRICE_OUT)), 1)
        self.assertEqual(stats.cost_errors(ROWS, PRICE_IN, PRICE_OUT), [])


class CheckReportTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.csv = self.folder / "cost_report_2026-12-05.csv"
        write_csv(self.csv, ROWS)
        self.summary = stats.summarize(read_csv(self.csv), PRICE_IN, PRICE_OUT, "test-model", "2026-12-05")
        write_json(self.folder / "summary.json", self.summary)

    def check(self, *extra):
        output = io.StringIO()
        with redirect_stdout(output):
            code = check_report.main(["--dir", str(self.folder), *extra])
        return code, output.getvalue()

    def test_a_matching_summary_passes(self):
        code, output = self.check("--runs", "2")
        self.assertEqual(code, 0, output)
        self.assertIn("0 differences", output)

    def test_an_edited_summary_fails(self):
        self.summary["mystery"]["cost_game_avg"] *= 2
        write_json(self.folder / "summary.json", self.summary)
        code, output = self.check()
        self.assertEqual(code, 1)
        self.assertIn("mystery.cost_game_avg", output)

    def test_a_missing_run_fails(self):
        code, output = self.check("--runs", "20")
        self.assertEqual(code, 1)
        self.assertIn("expected 20", output)

    def test_the_markdown_has_the_required_parts(self):
        rows = read_csv(self.csv)
        after = stats.summarize(rows[:2], PRICE_IN, PRICE_OUT, "test-model", "2026-12-05")
        path = self.folder / "report.md"
        render(path, self.summary, rows, {"mystery": [("ask", 1.2, "ok")]}, {}, title="Test",
               after=(after, rows[:2], "Shorter prompt."))
        text = path.read_text()
        for part in ("Cost per 100 games", "Cost per 1,000 games", "Costliest step", "before and after",
                     "nearest rank", "In one sentence", "Shorter prompt."):
            self.assertIn(part, text)
        self.assertEqual(json.loads((self.folder / "summary.json").read_text())["model"], "test-model")


if __name__ == "__main__":
    unittest.main()
