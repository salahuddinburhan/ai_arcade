"""Recompute reports/summary.json from the CSV and print every difference (as the grader does).

    python scripts/check_report.py                   # newest reports/cost_report_<date>.csv
    python scripts/check_report.py --dir reports/dev
    python scripts/check_report.py --after           # the after-improvement files

Also checks: the exact CSV columns, runs numbered 1..N with the same N for every game, and that every
cost_usd equals tokens x price. Exit code 0 only when there is nothing to report. Standard library only.
"""

import argparse
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from report_lib.stats import COLUMNS, cost_errors, differences, summarize, typed  # noqa: E402


def newest_csv(folder, after):
    pattern = "cost_report_*_after.csv" if after else "cost_report_*.csv"
    found = sorted(path for path in Path(folder).glob(pattern) if after or not path.stem.endswith("_after"))
    return found[-1] if found else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Recompute summary.json from the cost report CSV.")
    parser.add_argument("--dir", default="reports")
    parser.add_argument("--csv", default=None)
    parser.add_argument("--after", action="store_true")
    parser.add_argument("--runs", type=int, default=None, help="runs expected per game (default: any, but equal)")
    args = parser.parse_args(argv)

    folder = Path(args.dir)
    path = Path(args.csv) if args.csv else newest_csv(folder, args.after)
    summary_path = folder / ("summary_after.json" if args.after else "summary.json")
    if path is None or not path.exists() or not summary_path.exists():
        print(f"FAIL: no cost report CSV or {summary_path.name} in {folder}")
        return 1

    problems = []
    with open(path, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            problems.append(f"columns are {reader.fieldnames}, expected {list(COLUMNS)}")
        rows = [typed(row) for row in reader]
    reported = json.loads(summary_path.read_text(encoding="utf-8"))

    price_in, price_out = reported["price_input_per_m"], reported["price_output_per_m"]
    problems += cost_errors(rows, price_in, price_out)

    for game in sorted({row["game"] for row in rows}):
        runs = sorted({row["run"] for row in rows if row["game"] == game})
        if runs != list(range(1, len(runs) + 1)):
            problems.append(f"{game}: runs are {runs}, expected 1..{len(runs)}")
        if args.runs is not None and len(runs) != args.runs:
            problems.append(f"{game}: {len(runs)} runs, expected {args.runs}")
    counts = {len({row["run"] for row in rows if row["game"] == game}) for game in {row["game"] for row in rows}}
    if len(counts) > 1:
        problems.append(f"the games have different numbers of runs: {sorted(counts)}")

    recomputed = summarize(rows, price_in, price_out, reported.get("model"), reported.get("date"))
    problems += differences(recomputed, reported)

    print(f"Checked {path} ({len(rows)} model calls) against {summary_path}")
    if problems:
        for line in problems:
            print("  DIFF", line)
        print(f"FAIL: {len(problems)} difference(s)")
        return 1
    print("PASS: 0 differences; every cost_usd equals tokens x price")
    return 0


if __name__ == "__main__":
    sys.exit(main())
