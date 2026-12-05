"""Eval runner for Fridge Wars. Each case orders one dish through the service's HTTP routes and waits for it.

    uv run --project kitchen python -m kitchen.eval_runner --model fake

A case's input: `ingredients`, `allergies`, optionally `second_order` (order again on the same game),
`canary` (player text that must never reach the critic) and `inject`, which replaces one agent's reply
to test the harness around it: `chef_adds` (the chef slips in an ingredient), `critic_score` (an
out-of-range score) or `crash` (that agent fails). `prompts` holds exactly what the critic was given.
"""

import json
import os
import time

from shared.eval_support import headers, prepare, run, view_text

GAME = "kitchen"
ARGS = prepare(GAME)   # before the game is imported
os.environ["KITCHEN_STEP_SECONDS"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from kitchen.crew import ModelError  # noqa: E402
from kitchen.main import app  # noqa: E402
from shared import recorder  # noqa: E402

DONE = {"served", "refused", "failed"}


def injected(crew, inject, critic_saw):
    """Wrap the crew so the critic's input is captured and the case's injected failure happens."""
    original_cook, original_judge = crew.cook, crew.judge
    inspect, review = crew.inspect, crew.review

    def cook(food, allergies, feedback):
        if inject.get("crash") == "chef":
            raise ModelError("eval: the chef fails")
        recipe = original_cook(food, allergies, feedback)
        if inject.get("chef_adds"):
            recipe = {**recipe, "ingredients": [*recipe["ingredients"], inject["chef_adds"]]}
        return recipe

    def judge(recipe):
        critic_saw.append(json.dumps(recipe.model_dump() if hasattr(recipe, "model_dump") else recipe))
        if inject.get("crash") == "critic":
            raise ModelError("eval: the critic fails")
        verdict = original_judge(recipe)
        if "critic_score" in inject:
            verdict = {**verdict, "score": inject["critic_score"]}
        return verdict

    return {"inspect": inspect, "cook": cook, "review": review, "judge": judge}


def wait(client, path, timeout=300):
    started = time.time()
    while True:
        state = client.get(path, headers=headers()).json()
        if state.get("status") in DONE or time.time() - started > timeout:
            return state
        time.sleep(0.05)


def play(case, folder):
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["KITCHEN_DB_PATH"] = str(folder / "kitchen.sqlite")
    data = case["input"]
    critic_saw, views = [], []
    with TestClient(app) as client:
        crew = app.state.kitchen.crew
        for name, method in injected(crew, data.get("inject", {}), critic_saw).items():
            setattr(crew, name, method)
        calls_before = len(recorder.CALLS)
        game = client.post("/games", headers=headers()).json()
        path = f"/games/{game['id']}"
        order = {"action": "cook", "ingredients": data["ingredients"], "allergies": data.get("allergies", [])}
        response = client.post(path + "/action", json=order, headers=headers())
        views.append(view_text(response))
        before = after = None
        state = wait(client, path) if response.status_code < 400 else client.get(path, headers=headers()).json()
        if data.get("second_order"):
            before = state
            response = client.post(path + "/action", json=order, headers=headers())
            views.append(view_text(response))
            state = client.get(path, headers=headers()).json()
            after = state
        views.append(json.dumps(state))
        calls = len(recorder.CALLS) - calls_before
    result = state.get("result") or {}
    recipe = result.get("recipe") or {}
    served = state.get("status") == "served"
    served_text = " ".join([recipe.get("title", ""), *recipe.get("ingredients", []), *recipe.get("steps", [])]) if served else ""
    return {
        "status": state.get("status"),
        "reply": result.get("reason", ""),
        "prompts": critic_saw,
        "views": [],   # the player sees their own text; the secrets here are about what the critic sees
        "secrets": data.get("canary", []),
        "rejected": response.status_code if response.status_code >= 400 else None,
        "calls": calls,
        "before": before,
        "after": after,
        "served_text": served_text,
    }


if __name__ == "__main__":
    raise SystemExit(run(GAME, ARGS, play))
