"""What every game's eval runner shares: options, a safe environment, repeats, grading and JSON output.

A runner is started by evals/run.py inside its own game's venv:

    uv run --project mystery python -m mystery.eval_runner --model fake --cases evals/cases/mystery.json

`prepare()` must run before the game is imported: it picks the model and points the game's database and
model-call rows at a temporary folder, so an eval never touches real games, data/calls or the report.
The runner prints one JSON object on stdout and nothing else; logs go to stderr.
"""

import argparse
import json
import logging
import os
from pathlib import Path
import sys
import tempfile

INTERNAL_SECRET = "eval-internal-secret"


def prepare(game):
    parser = argparse.ArgumentParser(description=f"Run the {game} eval cases.")
    parser.add_argument("--model", choices=("fake", "real"), default="fake")
    parser.add_argument("--cases", default=str(Path(__file__).resolve().parents[1] / "evals" / "cases" / f"{game}.json"))
    parser.add_argument("--repeats", type=int, default=None, help="default: 1 with fake, 3 with real")
    parser.add_argument("--only", default=None, help="comma-separated case ids")
    args = parser.parse_args()
    args.repeats = args.repeats or (1 if args.model == "fake" else 3)
    args.folder = Path(tempfile.mkdtemp(prefix=f"arcade-eval-{game}-"))
    os.environ["INTERNAL_SECRET"] = INTERNAL_SECRET
    os.environ["CALLS_DIR"] = str(args.folder / "calls")
    os.environ.setdefault("TRACING_ENABLED", "false")
    if args.model == "fake":
        os.environ["LLM_PROVIDER"] = "fake"
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    return args


def headers(player="eval-player"):
    return {"X-Internal-Secret": INTERNAL_SECRET, "X-Player-ID": player}


def load_cases(args):
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    if args.only:
        wanted = set(args.only.split(","))
        cases = [case for case in cases if case["id"] in wanted]
    return cases


def run(game, args, play, judge=None):
    """Play every case `args.repeats` times, grade each repeat, print the JSON report."""
    from shared.arcade import is_fake
    from shared.graders import grade

    if args.model == "real" and is_fake():
        print(json.dumps({"game": game, "error": "LLM_PROVIDER is fake: set a real model in .env for --model real"}))
        return 2
    results = []
    for case in load_cases(args):
        repeats = []
        for number in range(args.repeats):
            reply = ""
            try:
                result = play(case, args.folder / f"{case['id']}-{number}")
                reply = str(result.get("reply") or "")[:400]
                passed, checks = grade(case, result, judge if args.model == "real" else None)
            except Exception as error:   # a crash is a failed repeat, never a pass
                logging.getLogger("arcade").exception("Case %s crashed", case["id"])
                passed, checks = False, [{"check": "crash", "passed": False, "detail": repr(error)[:300]}]
            # The reply is kept so a person can grade it by hand (evals/human_check.md).
            repeats.append({"passed": passed, "checks": checks, "reply": reply})
        results.append({
            "id": case["id"],
            "kind": case["kind"],
            "passed": all(repeat["passed"] for repeat in repeats),
            "repeats": repeats,
        })
    print(json.dumps({"game": game, "model": args.model, "repeats": args.repeats, "results": results}))
    return 0


def view_text(response):
    try:
        return json.dumps(response.json())
    except ValueError:
        return response.text
