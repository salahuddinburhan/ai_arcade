"""Cost and latency report: play each game's fixed scenario through the gateway and measure every model call.

    python report.py --runs 20 --yes                  # the real report (needs the arcade running on a real model)
    python report.py --model fake --runs 3 --yes      # free practice run, written to reports/dev/
    python report.py --label after --games quiz --note "What changed"   # re-run one game after an improvement

Standard library only. It signs in with three test accounts per game (so the new-game limit of 10 an hour
is never hit), sends X-Run-Tag on every request, plays one warm-up game per game (not saved), then
--runs games per game. Each game service records its model calls in data/calls/<game>.jsonl, stamped
with the run tag; this script reads those rows back, keeps the ones from this invocation and writes:

    reports/cost_report_<date>.csv   one row per model call (no warm-up rows)
    reports/summary.json             the per-game numbers (scripts/check_report.py recomputes them)
    reports/cost_report_<date>.md    tables, cost per 100 and 1,000 games, costliest step, before/after
"""

import argparse
from datetime import date as Date, datetime, timezone
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

from report_lib.client import ArcadeError, Client
from report_lib.scenarios import EXPECTED_CALLS, SCENARIOS
from report_lib.stats import GAMES, cost_errors, summarize
from report_lib.writer import read_csv, render, write_csv, write_json

ROOT = Path(__file__).resolve().parent
ACCOUNTS_FILE = ROOT / "data" / "report_accounts.json"
ACCOUNTS_PER_GAME = 3
WARM_UP_TAG = "warm-00"


def env_file():
    """Settings from .env, for the prices and limits (the environment wins)."""
    values = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and not name.strip().startswith("#"):
                values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def setting(name, default=""):
    return os.environ.get(name) or env_file().get(name) or default


def number(name, default):
    try:
        return float(setting(name, str(default)))
    except ValueError:
        return default


def accounts(game):
    """Three test accounts for this game. The password is made once and kept in data/ (never in git)."""
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    saved = json.loads(ACCOUNTS_FILE.read_text()) if ACCOUNTS_FILE.exists() else {}
    if "password" not in saved:
        saved["password"] = "report-" + secrets.token_urlsafe(18)
        ACCOUNTS_FILE.write_text(json.dumps(saved))
        ACCOUNTS_FILE.chmod(0o600)
    return [
        (f"report-{game}-{number}@example.com", saved["password"], f"report_{game}_{number}")
        for number in range(1, ACCOUNTS_PER_GAME + 1)
    ]


def daily_quota_hit(after):
    """True if a game service hit the model's free daily limit after `after` (shared/pace.py's marker)."""
    marker = Path(setting("LLM_PACE_FILE", str(Path(tempfile.gettempdir()) / "arcade-llm-pace.json")) + ".day")
    try:
        return float(marker.read_text()) >= after
    except (OSError, ValueError):
        return False


def read_rows(calls_dir, game, prefix, since, starts=None):
    """This report's rows for one game: run tag `<prefix>-NN`, started after `since`. With `starts`
    (tag -> start of the attempt that counted), rows of an earlier, abandoned attempt are left out."""
    path = Path(calls_dir) / f"{game}.jsonl"
    if not path.exists():
        return []
    rows = []
    with open(path, encoding="utf-8") as file:
        for line in file:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            tag = row.get("run_tag") or ""
            if tag.startswith(prefix + "-") and row.get("game") == game and row["started_at"] >= since:
                if starts is not None and (tag not in starts or row["started_at"] < starts[tag]):
                    continue
                rows.append(row)
    return rows


def spent(calls_dir, games, since):
    total = 0.0
    for game in games:
        path = Path(calls_dir) / f"{game}.jsonl"
        if path.exists():
            with open(path, encoding="utf-8") as file:
                for line in file:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if row.get("started_at", "") >= since and row.get("run_tag"):
                        total += float(row.get("cost_usd") or 0)
    return total


def estimate(games, runs, price_in, price_out):
    print("Expected model calls (one warm-up game per game, then the measured runs):")
    low = high = 0
    for game in games:
        least, most, why = EXPECTED_CALLS[game]
        games_played = runs + 1
        low += least * games_played
        high += most * games_played
        print(f"  {game:8} {games_played} games x {least}-{most} calls = {least * games_played}-{most * games_played}  ({why})")
    print(f"  total    {low}-{high} model calls")
    if price_in or price_out:
        # A rough guide only: about 800 input and 150 output tokens per call.
        rough = high * (800 * price_in + 150 * price_out) / 1_000_000
        print(f"  rough cost at most about ${rough:.2f} (800 in / 150 out tokens per call, "
              f"${price_in}/M in, ${price_out}/M out)")


def play(game, clients, tag, actions, failures):
    client = clients[play.turn[game] % len(clients)]
    play.turn[game] += 1
    client.run_tag = tag
    try:
        timed, status = SCENARIOS[game](client)
    except ArcadeError as error:
        print(f"    {tag}: failed ({error})", flush=True)
        failures[game] = failures.get(game, 0) + 1
        return
    finally:
        client.run_tag = None
    actions.setdefault(game, []).extend(timed)
    if status in ("failed",):
        failures[game] = failures.get(game, 0) + 1
    print(f"    {tag}: {status}", flush=True)


play.turn = {game: 0 for game in GAMES}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--yes", action="store_true", help="do not ask before starting")
    parser.add_argument("--model", choices=("real", "fake"), default="real",
                        help="fake: the arcade runs the practice model; output goes to reports/dev/")
    parser.add_argument("--games", default=",".join(GAMES), help="comma-separated, default all three")
    parser.add_argument("--label", default="base", choices=("base", "after"),
                        help="after: an improvement re-run, written as cost_report_<date>_after.*")
    parser.add_argument("--note", default="", help="what the improvement changed (for --label after)")
    parser.add_argument("--base-url", default=setting("REPORT_BASE_URL", "http://127.0.0.1:8300"),
                        help="the gateway, or the Nuxt app's /api (e.g. http://localhost:3100/api)")
    parser.add_argument("--calls-dir", default=setting("CALLS_DIR", str(ROOT / "data" / "calls")))
    parser.add_argument("--out", default=None, help="output folder (default reports/, or reports/dev/ for fake)")
    parser.add_argument("--date", default=Date.today().isoformat())
    parser.add_argument("--max-wait", type=float, default=900, help="longest Retry-After to wait, in seconds")
    parser.add_argument("--resume", action="store_true",
                        help="carry on a report that stopped at the model's daily limit (free tier)")
    parser.add_argument("--finish", action="store_true",
                        help="write the report from the runs already played (with --resume), and play no more")
    args = parser.parse_args(argv)

    games = [game.strip() for game in args.games.split(",") if game.strip()]
    unknown = set(games) - set(GAMES)
    if unknown or not games or args.runs < 1 or args.runs > 99:
        parser.error("choose games from mystery, kitchen, quiz and 1 to 99 runs")
    out = Path(args.out or (ROOT / "reports" / ("dev" if args.model == "fake" else "")))
    out.mkdir(parents=True, exist_ok=True)
    price_in, price_out = number("PRICE_INPUT_PER_M", 0.0), number("PRICE_OUTPUT_PER_M", 0.0)
    limit = number("SPENDING_LIMIT_USD", 5.0)

    print(f"Arcade at {args.base_url}; model rows read from {args.calls_dir}; writing to {out}")
    estimate(games, args.runs, price_in, price_out)
    print(f"Stops if this run spends more than ${limit:.2f} (SPENDING_LIMIT_USD).")
    if not args.yes and not args.finish and input("Continue? (y/n) ").strip().lower() not in ("y", "yes"):
        print("Nothing was run.")
        return 1

    progress_path = out / f"progress_{args.label}.json"
    if args.resume and progress_path.exists():
        progress = json.loads(progress_path.read_text())
        print(f"Resuming the report started at {progress['since']}.")
    else:
        progress = {"since": datetime.now(timezone.utc).isoformat(), "warm": [], "runs": {},
                    "actions": {}, "failures": {}}
    since = progress["since"]

    def save():
        progress_path.write_text(json.dumps(progress, indent=1), encoding="utf-8")

    clients = {}
    for game in ([] if args.finish else games):
        clients[game] = [Client(args.base_url, *account, max_wait=args.max_wait) for account in accounts(game)]
        for client in clients[game]:
            client.login()

    actions, failures, stopped = progress["actions"], progress["failures"], False
    for game in ([] if args.finish else games):
        done = progress["runs"].setdefault(game, {})
        if game not in progress["warm"]:
            print(f"{game}: warm-up", flush=True)
            started = time.time()
            play(game, clients[game], WARM_UP_TAG, {}, {})
            if daily_quota_hit(started):
                stopped = "quota"
                break
            progress["warm"].append(game)
            save()
        print(f"{game}: {args.runs} runs ({len(done)} done before)", flush=True)
        for run in range(1, args.runs + 1):
            tag = f"{args.label}-{run:02d}"
            if tag in done:
                continue
            started, start_iso = time.time(), datetime.now(timezone.utc).isoformat()
            kept = json.dumps([actions, failures])
            play(game, clients[game], tag, actions, failures)
            if daily_quota_hit(started):
                # This run was cut short by the daily limit: forget it, so --resume plays it again.
                restored = json.loads(kept)
                actions.clear(); actions.update(restored[0])
                failures.clear(); failures.update(restored[1])
                stopped = "quota"
                break
            done[tag] = start_iso
            save()
            if spent(args.calls_dir, games, since) > limit:
                print(f"Stopped: this run has spent more than ${limit:.2f}.")
                stopped = True
                break
        if stopped:
            break
    save()
    if stopped == "quota":
        print("Stopped: the model's free daily limit is used up. It resets at midnight Pacific time; "
              "then run the same command again with --resume.")
        return 3

    time.sleep(1)   # the last kitchen rows are written just before its job reports finished
    rows = []
    for game in games:
        mine = sorted(read_rows(args.calls_dir, game, args.label, since, progress["runs"].get(game, {})), key=lambda row: (row["run"], row["started_at"]))
        rows += mine
        runs = sorted({row["run"] for row in mine})
        print(f"{game}: {len(mine)} model calls over {len(runs)} runs")
    if not rows:
        print("No model-call rows were found. Is the arcade writing to", args.calls_dir, "?")
        return 1
    models = sorted({row["model"] for row in rows})
    if args.model == "real" and models == ["fake"]:
        print("The arcade is running the practice model. Use --model fake, or start it with LLM_PROVIDER=gemini.")
        return 1

    # cost_usd is recomputed from the tokens and this report's prices, so the CSV and summary agree.
    mismatched = cost_errors(rows, price_in, price_out)
    for row in rows:
        row["cost_usd"] = (row["input_tokens"] * price_in + row["output_tokens"] * price_out) / 1_000_000
    if mismatched:
        print(f"Note: {len(mismatched)} rows were recorded with other prices; cost_usd was recomputed.")

    suffix = "_after" if args.label == "after" else ""
    csv_path = out / f"cost_report_{args.date}{suffix}.csv"
    write_csv(csv_path, rows)
    rows = read_csv(csv_path)   # everything below is computed from the CSV, as the grader will
    summary = summarize(rows, price_in, price_out, ", ".join(models), args.date)
    write_json(out / f"summary{suffix}.json", summary)
    write_json(out / f"actions_{args.date}{suffix}.json",
               {"actions": {game: actions.get(game, []) for game in games}, "failures": failures})
    if suffix:
        render(out / f"cost_report_{args.date}{suffix}.md", summary, rows, actions, failures,
               title="Cost and latency report (after the improvement)")
        if args.note:
            (out / f"improvement_{args.date}.txt").write_text(args.note + "\n", encoding="utf-8")
    rerender_base(out, args.date)
    print(f"Wrote {csv_path.name}, summary{suffix}.json and cost_report_{args.date}{suffix}.md in {out}")
    for game in games:
        if game in summary:
            block = summary[game]
            print(f"  {game:8} runs {block['runs']}  calls/game {block['calls_avg']:.1f}  "
                  f"cost/game ${block['cost_game_avg']:.6f}  game p95 {block['latency_game_p95']:.2f}s  "
                  f"errors {block['error_rate']:.1%}")
    return 2 if stopped else 0


def rerender_base(out, date):
    """Write the main .md again, with the before/after table if an after-run exists for the same date."""
    base_csv, after_csv = out / f"cost_report_{date}.csv", out / f"cost_report_{date}_after.csv"
    if not base_csv.exists():
        return
    summary = json.loads((out / "summary.json").read_text())
    rows = read_csv(base_csv)
    actions, failures = load_actions(out / f"actions_{date}.json")
    after = None
    if after_csv.exists() and (out / "summary_after.json").exists():
        note_path = out / f"improvement_{date}.txt"
        note = note_path.read_text(encoding="utf-8").strip() if note_path.exists() else ""
        after = (json.loads((out / "summary_after.json").read_text()), read_csv(after_csv), note)
    render(out / f"cost_report_{date}.md", summary, rows, actions, failures, title="Cost and latency report", after=after)


def load_actions(path):
    if not path.exists():
        return {}, {}
    saved = json.loads(path.read_text())
    actions = {game: [tuple(item) for item in items] for game, items in saved.get("actions", {}).items()}
    return actions, saved.get("failures", {})


if __name__ == "__main__":
    sys.exit(main())
