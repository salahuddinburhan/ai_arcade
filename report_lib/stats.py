"""The numbers in reports/summary.json, computed from the CSV rows alone (standard library only).

scripts/check_report.py imports this same file, so the report and the check can never disagree
about a definition. Definitions (also written into the .md):

- percentile: nearest rank, sorted[ceil(p * n) - 1]
- latency_call_*: over every model call (row) of the game
- latency_game: per run, last ended_at minus first started_at
- calls_avg, tokens_in_avg, tokens_out_avg, cost_game_avg: per run (one game played start to finish)
- error_rate: rows whose outcome is not "ok", as a fraction of all rows
"""

from collections import defaultdict
from datetime import datetime
import math

COLUMNS = (
    "game", "run", "step", "started_at", "ended_at", "latency_s",
    "input_tokens", "output_tokens", "cost_usd", "outcome", "retries", "model",
)
GAMES = ("mystery", "kitchen", "quiz")
GAME_KEYS = (
    "runs", "calls_avg", "latency_call_avg", "latency_call_p50", "latency_call_p95",
    "latency_game_avg", "latency_game_p95", "tokens_in_avg", "tokens_out_avg",
    "cost_game_avg", "cost_game_max", "error_rate",
)


def percentile(values, p):
    """Nearest-rank percentile: sorted[ceil(p * n) - 1]. None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p * len(ordered)) - 1)]


def mean(values):
    return sum(values) / len(values) if values else None


def moment(text):
    return datetime.fromisoformat(text).timestamp()


def typed(row):
    """A CSV row (all strings) as numbers where the column is a number."""
    return {
        **row,
        "run": int(row["run"]),
        "latency_s": float(row["latency_s"]),
        "input_tokens": int(row["input_tokens"]),
        "output_tokens": int(row["output_tokens"]),
        "cost_usd": float(row["cost_usd"]),
        "retries": int(row["retries"]),
    }


def game_summary(rows):
    """The summary for one game's rows (already typed)."""
    by_run = defaultdict(list)
    for row in rows:
        by_run[row["run"]].append(row)
    runs = len(by_run)
    per_run = list(by_run.values())
    game_latency = [
        max(moment(row["ended_at"]) for row in run) - min(moment(row["started_at"]) for row in run)
        for run in per_run
    ]
    costs = [sum(row["cost_usd"] for row in run) for run in per_run]
    latencies = [row["latency_s"] for row in rows]
    return {
        "runs": runs,
        "calls_avg": len(rows) / runs if runs else None,
        "latency_call_avg": mean(latencies),
        "latency_call_p50": percentile(latencies, 0.50),
        "latency_call_p95": percentile(latencies, 0.95),
        "latency_game_avg": mean(game_latency),
        "latency_game_p95": percentile(game_latency, 0.95),
        "tokens_in_avg": sum(row["input_tokens"] for row in rows) / runs if runs else None,
        "tokens_out_avg": sum(row["output_tokens"] for row in rows) / runs if runs else None,
        "cost_game_avg": mean(costs),
        "cost_game_max": max(costs) if costs else None,
        "error_rate": sum(row["outcome"] != "ok" for row in rows) / len(rows) if rows else None,
    }


def summarize(rows, price_input, price_output, model, date):
    """The whole summary.json: prices, model and date at the top, then one block per game played."""
    rows = [typed(row) if isinstance(row["run"], str) else row for row in rows]
    summary = {
        "price_input_per_m": price_input,
        "price_output_per_m": price_output,
        "model": model,
        "date": date,
    }
    for game in GAMES:
        mine = [row for row in rows if row["game"] == game]
        if mine:
            summary[game] = game_summary(mine)
    return summary


def differences(expected, actual, tolerance=1e-9):
    """Every key whose value differs between two summaries, as readable lines."""
    found = []
    for key in sorted(set(expected) | set(actual)):
        left, right = expected.get(key), actual.get(key)
        if isinstance(left, dict) or isinstance(right, dict):
            found += [f"{key}.{line}" for line in differences(left or {}, right or {}, tolerance)]
        elif isinstance(left, (int, float)) and isinstance(right, (int, float)):
            if not math.isclose(left, right, rel_tol=tolerance, abs_tol=tolerance):
                found.append(f"{key}: report says {right!r}, CSV gives {left!r}")
        elif left != right:
            found.append(f"{key}: report says {right!r}, CSV gives {left!r}")
    return found


def cost_errors(rows, price_input, price_output, tolerance=1e-12):
    """Rows whose cost_usd is not (input x price_in + output x price_out) / 1,000,000."""
    bad = []
    for number, row in enumerate(rows, start=2):   # line 1 is the header
        row = typed(row) if isinstance(row["run"], str) else row
        expected = (row["input_tokens"] * price_input + row["output_tokens"] * price_output) / 1_000_000
        if not math.isclose(row["cost_usd"], expected, rel_tol=1e-9, abs_tol=tolerance):
            bad.append(f"line {number}: cost_usd {row['cost_usd']!r}, tokens x price gives {expected!r}")
    return bad
