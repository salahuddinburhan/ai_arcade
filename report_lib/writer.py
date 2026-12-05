"""Write the CSV, summary.json and the readable .md report."""

from collections import defaultdict
import csv
import json
from pathlib import Path

from report_lib.stats import COLUMNS, GAMES, percentile, typed

NAMES = {"mystery": "Midnight Mansion", "kitchen": "Fridge Wars", "quiz": "Quiz Showdown"}


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in COLUMNS})


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as file:
        return [typed(row) for row in csv.DictReader(file)]


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def usd(value, places=6):
    return "n/a" if value is None else f"${value:,.{places}f}"


def sec(value):
    return "n/a" if value is None else f"{value:.2f} s"


def num(value, places=1):
    return "n/a" if value is None else f"{value:,.{places}f}"


DEFINITIONS = """## Definitions

- **Percentile** (p50, p95): nearest rank, `sorted(values)[ceil(p × n) − 1]`.
- **Model call latency**: `latency_s` of one row: from just before the model call to just after it.
- **Game latency** (`latency_game`): for one run, the last `ended_at` minus the first `started_at` of its model calls.
- **Player action latency**: measured by `report.py` itself, from sending the request (the click) to having the whole answer. For Fridge Wars, *cook* runs from the click until the dish is finished (the page polls meanwhile).
- **Per game** values (`calls_avg`, `tokens_in_avg`, `tokens_out_avg`, `cost_game_avg`): totals for one run divided by the number of runs. A run is one game played from start to finish with the fixed scenario.
- **Error rate**: model calls whose `outcome` is not `ok`, as a fraction of all model calls. **Retry rate**: the sum of `retries` divided by the number of model calls.
- **Cost**: `cost_usd = (input_tokens × price_input_per_m + output_tokens × price_output_per_m) / 1,000,000`, unrounded, from the provider's own token counts.
- The warm-up game (one per game, run first) is not in the CSV or in any number here.
"""


def action_table(actions):
    by_name = defaultdict(list)
    for name, seconds, _ in actions:
        by_name[name].append(seconds)
    lines = ["| Player action | Times | p50 | p95 |", "|---|---:|---:|---:|"]
    for name, values in by_name.items():
        lines.append(f"| {name} | {len(values)} | {sec(percentile(values, 0.5))} | {sec(percentile(values, 0.95))} |")
    return lines


def step_costs(rows):
    totals = defaultdict(lambda: [0, 0.0, 0, 0])
    for row in rows:
        entry = totals[(row["game"], row["step"])]
        entry[0] += 1
        entry[1] += row["cost_usd"]
        entry[2] += row["input_tokens"]
        entry[3] += row["output_tokens"]
    return totals


def game_section(game, block, rows, actions, failures):
    retries = sum(row["retries"] for row in rows)
    lines = [
        f"### {NAMES[game]} (`{game}`)",
        "",
        "| Measure | Value |",
        "|---|---:|",
        f"| Runs | {block['runs']} |",
        f"| Model calls per game (avg) | {num(block['calls_avg'])} |",
        f"| Input tokens per game (avg) | {num(block['tokens_in_avg'])} |",
        f"| Output tokens per game (avg) | {num(block['tokens_out_avg'])} |",
        f"| Cost per game (avg) | {usd(block['cost_game_avg'])} |",
        f"| Cost per game (max) | {usd(block['cost_game_max'])} |",
        f"| **Cost per 100 games** | {usd(block['cost_game_avg'] * 100, 4)} |",
        f"| **Cost per 1,000 games** | {usd(block['cost_game_avg'] * 1000, 4)} |",
        f"| Model call latency avg / p50 / p95 | {sec(block['latency_call_avg'])} / {sec(block['latency_call_p50'])} / {sec(block['latency_call_p95'])} |",
        f"| Game latency avg / p95 | {sec(block['latency_game_avg'])} / {sec(block['latency_game_p95'])} |",
        f"| Error rate (model calls) | {block['error_rate']:.1%} |",
        f"| Retry rate (model calls) | {retries / len(rows):.1%} |",
        f"| Games that did not finish normally | {failures} |",
        "",
        *action_table(actions),
        "",
    ]
    return lines


def render(path, summary, rows, actions, failures, *, title, after=None):
    """The readable report. `after` is (summary, rows) of the after-improvement run, if there is one."""
    lines = [
        f"# {title}",
        "",
        f"Model `{summary['model']}`, prices ${summary['price_input_per_m']} per million input tokens and "
        f"${summary['price_output_per_m']} per million output tokens, measured on {summary['date']}.",
        "Every number below is computed from the CSV next to this file by `report_lib/stats.py`;",
        "`python scripts/check_report.py` recomputes `summary.json` from the CSV and prints any difference.",
        "",
    ]
    played = [game for game in GAMES if game in summary]
    lines += ["## Per game", ""]
    for game in played:
        mine = [row for row in rows if row["game"] == game]
        lines += game_section(game, summary[game], mine, actions.get(game, []), failures.get(game, 0))

    if played:
        average = sum(summary[game]["cost_game_avg"] for game in played) / len(played)
        total_calls = len(rows)
        total_cost = sum(row["cost_usd"] for row in rows)
        lines += [
            "## Arcade total",
            "",
            "| Measure | Value |",
            "|---|---:|",
            f"| Games measured | {sum(summary[game]['runs'] for game in played)} |",
            f"| Model calls | {total_calls} |",
            f"| Total cost of all measured games | {usd(total_cost)} |",
            f"| Average cost per game (the three games weighted equally) | {usd(average)} |",
            f"| Cost per 100 games | {usd(average * 100, 4)} |",
            f"| Cost per 1,000 games | {usd(average * 1000, 4)} |",
            f"| Error rate (model calls) | {sum(row['outcome'] != 'ok' for row in rows) / total_calls:.1%} |",
            f"| Retry rate (model calls) | {sum(row['retries'] for row in rows) / total_calls:.1%} |",
            "",
        ]

        totals = step_costs(rows)
        lines += ["## Cost by step", "", "| Game | Step | Calls | Total cost | Cost per call | Input tokens per call |",
                  "|---|---|---:|---:|---:|---:|"]
        ranked = sorted(totals.items(), key=lambda item: (-item[1][1], -item[1][2]))
        for (game, step), (calls, cost, tokens_in, _) in ranked:
            lines.append(f"| {game} | {step} | {calls} | {usd(cost)} | {usd(cost / calls, 8)} | {tokens_in / calls:,.0f} |")
        (game, step), (calls, cost, tokens_in, _) = ranked[0]
        share = cost / total_cost if total_cost else 0
        dearest = max(played, key=lambda name: summary[name]["cost_game_avg"])
        lines += [
            "",
            f"**Costliest step:** `{game}` / `{step}`: {calls} calls, {usd(cost)} in all "
            f"({share:.0%} of the total), {tokens_in / calls:,.0f} input tokens per call.",
            "",
            f"**In one sentence:** an average game costs {usd(average, 5)}, so 1,000 games cost about "
            f"{usd(average * 1000, 2)}, and {NAMES[dearest]} is the dearest game to run "
            f"({usd(summary[dearest]['cost_game_avg'], 5)} a game) because it makes "
            f"{summary[dearest]['calls_avg']:.0f} model calls per game.",
            "",
        ]

    if after:
        lines += before_after(summary, rows, *after)
    lines.append(DEFINITIONS)
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def before_after(summary, rows, after_summary, after_rows, note=""):
    lines = ["## One improvement: before and after", ""]
    if note:
        lines += [note, ""]
    games = [game for game in GAMES if game in after_summary and game in summary]
    for game in games:
        before, after = summary[game], after_summary[game]
        lines += [
            f"### {NAMES[game]}",
            "",
            "| Measure | Before | After | Change |",
            "|---|---:|---:|---:|",
        ]
        for key, label, show in (
            ("calls_avg", "Model calls per game", num),
            ("tokens_in_avg", "Input tokens per game", num),
            ("tokens_out_avg", "Output tokens per game", num),
            ("cost_game_avg", "Cost per game", usd),
            ("latency_game_avg", "Game latency (avg)", sec),
            ("latency_game_p95", "Game latency (p95)", sec),
            ("error_rate", "Error rate", lambda value: f"{value:.1%}"),
        ):
            old, new = before[key], after[key]
            change = f"{(new - old) / old:+.0%}" if old else "n/a"
            lines.append(f"| {label} | {show(old)} | {show(new)} | {change} |")
        lines += [
            f"| Cost per 1,000 games | {usd(before['cost_game_avg'] * 1000, 4)} | {usd(after['cost_game_avg'] * 1000, 4)} | |",
            "",
        ]
    return lines
