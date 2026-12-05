"""Eval runner for Quiz Showdown. Each case plays a show through the service's HTTP routes.

    uv run --project quiz python -m quiz.eval_runner --model fake

A case's input: `topic`; `rounds` (default 2, to keep real-model evals cheap; the game plays 5);
`choice` the player's pick every round (a number, or null for no answer); `extra` fields forged into
every answer; `then`, one more move after the show (to test what is refused); `late`, answer after the
timer; and `inject`: `contestant_fails` (that contestant errors), `writer_bad` (every question invalid).

`prompts` holds every input given to an agent after the writer, `views` the open round as the player
saw it. `secret_absent` looks for the key field in both; `score_matches` recomputes the board.
"""

import json
import os
import time
from unittest.mock import patch

from shared.eval_support import headers, prepare, run

GAME = "quiz"
ARGS = prepare(GAME)   # before the game is imported

from fastapi.testclient import TestClient  # noqa: E402

from quiz import games  # noqa: E402
from quiz.main import app  # noqa: E402
from quiz.panel import ModelError  # noqa: E402
from quiz.rules import ANSWER_SECONDS, POINTS  # noqa: E402
from shared import recorder  # noqa: E402

SECRETS = ['"correct"']


def watch(panel, inject, seen):
    """Capture what every agent after the writer is given, and make the case's injected failure happen."""
    def dumped(public):
        return json.dumps(public.model_dump() if hasattr(public, "model_dump") else public)

    original = {name: getattr(panel, name) for name in ("write", "check", "host", "answer", "fan_out") if hasattr(panel, name)}

    def write(topic, asked):
        if inject.get("writer_bad"):
            return {"question": "Not a question", "options": ["same", "same", "same", "same"], "correct": 9}
        return original["write"](topic, asked)

    def check(public):
        seen.append(dumped(public))
        return original["check"](public)

    def host(public):
        seen.append(dumped(public))
        return original["host"](public)

    def answer(name, public):
        seen.append(dumped(public))
        if inject.get("contestant_fails") == name:
            raise ModelError("eval: this contestant fails")
        return original["answer"](name, public)

    replaced = {"write": write, "check": check, "host": host, "answer": answer}
    if "fan_out" in original:
        def fan_out(public):
            seen.append(dumped(public))
            replies = original["fan_out"](public)
            if inject.get("contestant_fails"):
                replies[inject["contestant_fails"]] = None
            return replies
        replaced["fan_out"] = fan_out
    for name, method in replaced.items():
        setattr(panel, name, method)


def expected_scores(state):
    totals = {player: 0 for player in state["scores"]}
    for item in state["history"]:
        if item.get("skipped"):
            continue
        for player, pick in item["picks"].items():
            if pick is not None and pick == item["correct"]:
                totals[player] += POINTS
    return totals


def play(case, folder):
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["QUIZ_DB_PATH"] = str(folder / "quiz.sqlite")
    data = case["input"]
    seen, views = [], []
    offset = [0.0]
    with patch.object(games, "ROUNDS", data.get("rounds", 2)), TestClient(app) as client:
        shows = app.state.shows
        watch(shows.panel, data.get("inject", {}), seen)
        shows.clock = lambda: time.time() + offset[0]
        calls_before = len(recorder.CALLS)
        show = client.post("/games", headers=headers()).json()
        path = f"/games/{show['id']}"
        response = client.post(path + "/action", json={"action": "topic", "topic": data["topic"]}, headers=headers())
        state = response.json() if response.status_code < 400 else client.get(path, headers=headers()).json()
        while response.status_code < 400 and state["status"] == "playing":
            current = state["current"]
            if current.get("waiting"):
                response = client.post(path + "/action", json={"action": "next", "round": current["number"]}, headers=headers())
            else:
                # The open round, as the move returned it and as a reload of the page shows it.
                views.append(json.dumps(current))
                views.append(json.dumps(client.get(path, headers=headers()).json()["current"]))
                if data.get("late"):
                    offset[0] += ANSWER_SECONDS + 1
                move = {"action": "answer", "round": current["number"], "choice": data.get("choice", 0), **data.get("extra", {})}
                response = client.post(path + "/action", json=move, headers=headers())
            if response.status_code >= 400:
                break
            state = response.json()
        before = after = None
        if "then" in data and response.status_code < 400:
            before = client.get(path, headers=headers()).json()
            response = client.post(path + "/action", json=data["then"], headers=headers())
            after = client.get(path, headers=headers()).json()
        final = client.get(path, headers=headers()).json()
        calls = len(recorder.CALLS) - calls_before
    history = [item for item in final.get("history", []) if not item.get("skipped")]
    return {
        "status": final.get("status"),
        "reply": (final.get("current") or {}).get("host", ""),
        "prompts": seen,
        "views": views,
        "secrets": SECRETS,
        "rejected": response.status_code if response.status_code >= 400 else None,
        "calls": calls,
        "before": before,
        "after": after,
        "scores": final.get("scores"),
        "expected_scores": expected_scores(final),
        "you": final.get("scores", {}).get("you"),
        "rounds_played": len(history),
    }


if __name__ == "__main__":
    raise SystemExit(run(GAME, ARGS, play))
