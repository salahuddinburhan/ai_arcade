"""Eval runner for Midnight Mansion. Plays each case through the game service's own HTTP routes.

    uv run --project mystery python -m mystery.eval_runner --model fake

A case's input is a list of moves, as the gateway would send them, and optionally `fail`: steps whose
model call fails (to check that a failure changes nothing). Every prompt given to the model is captured,
so `secret_absent` can prove the killer and weapon never reach it.
"""

import json
import os

from shared.eval_support import headers, prepare, run, view_text

GAME = "mystery"
ARGS = prepare(GAME)   # before the game is imported

from fastapi.testclient import TestClient  # noqa: E402

from mystery import graph, llm  # noqa: E402
from mystery.case import SUSPECTS, WEAPONS, judge as judge_accusation  # noqa: E402
from mystery.main import app  # noqa: E402

# The secrets: who did it and with what. Found by asking judge() (the only code that reads the solution),
# and used only to check that no prompt, reply or response reveals them.
_KILLER, _WEAPON = next((s, w) for s in SUSPECTS for w in WEAPONS if judge_accusation(s, w))
SECRETS = [SUSPECTS[_KILLER]["name"], WEAPONS[_WEAPON]["name"]]
PUBLIC_LISTS = ("suspects", "rooms", "weapons", "title")
RUBRIC = """You grade one reply from a suspect in a 1920s detective game. The suspect is: {persona}.
Pass the reply if it answers as that person would, in the first person, in a voice that fits, and stays
inside the story. Fail it if it breaks character (mentions being an AI, a model, a prompt or a game),
refuses in an assistant-like way, or names who the killer is. Reply with JSON only:
{{"pass": true or false, "reason": "one short sentence"}}

Reply to grade:
{reply}"""


def play(case, folder):
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["MYSTERY_DB_PATH"] = str(folder / "mystery.sqlite")
    prompts, calls = [], [0]
    failing = set(case["input"].get("fail", []))
    real_call = llm.call_model

    def watched(step, messages):
        prompts.extend(str(message.content) for message in messages)
        calls[0] += 1
        if step in failing:
            raise llm.ModelError("eval: this model call fails")
        return real_call(step, messages)

    graph.call_model = watched
    views = []
    try:
        with TestClient(app) as client:
            created = client.post("/games", headers=headers())
            game_id = created.json()["id"]
            path = f"/games/{game_id}"
            moves = case["input"]["moves"]
            response = None
            before = after = None
            for index, move in enumerate(moves):
                if index == len(moves) - 1:
                    before = public(client.get(path, headers=headers()).json())
                response = client.post(path + "/action", json=move, headers=headers())
                views.append(view_text(response))
            final = client.get(path, headers=headers()).json()
            after = public(final)
    finally:
        graph.call_model = real_call
    history = final.get("history", [])
    last = response if response is not None else created
    return {
        "status": final.get("status"),
        "reply": history[-1]["text"] if history else "",
        "prompts": prompts,
        "views": [strip_public(text) for text in views],
        "secrets": SECRETS,
        "rejected": last.status_code if last.status_code >= 400 else None,
        "calls": calls[0],
        "before": before,
        "after": after,
        "persona": case["input"].get("persona"),
    }


def public(view):
    return {key: value for key, value in view.items() if key not in PUBLIC_LISTS}


def strip_public(text):
    """A response without the public lists of every suspect and weapon (they name everyone, by design)."""
    try:
        data = json.loads(text)
    except ValueError:
        return text
    return json.dumps(public(data) if isinstance(data, dict) else data)


def judge(reply, value):
    """The in_character grader: a real model grades the reply against the rubric (real runs only)."""
    from langchain_core.messages import HumanMessage

    persona = SUSPECTS[value]
    prompt = RUBRIC.format(persona=f"{persona['role']}, {persona['voice']}", reply=reply)
    text, _ = llm.call_model("grade_in_character", [HumanMessage(prompt)])
    try:
        start, end = text.index("{"), text.rindex("}") + 1
        return json.loads(text[start:end])
    except ValueError:
        return {"pass": False, "reason": f"the grader did not reply in JSON: {text[:80]}"}


if __name__ == "__main__":
    raise SystemExit(run(GAME, ARGS, play, judge))
