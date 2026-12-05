"""The fixed scenario for each game, played through the gateway exactly as a player would.

Each scenario returns the player actions it timed: (action name, seconds from click to answer).
A model action that fails (503/504) is tried again up to twice, as a player would click again;
the failed model calls are still in the recorder rows, so they count in the error rate.
"""

import time

from report_lib.client import ArcadeError

KITCHEN_DONE = {"served", "refused", "failed"}
RETRIES = 2


class Timer:
    def __init__(self, client):
        self.client = client
        self.actions = []

    def act(self, name, method, path, body=None, *, retry=True):
        for attempt in range(RETRIES + 1):
            started = time.perf_counter()
            try:
                reply = self.client.call(method, path, body)
            except ArcadeError as error:
                if retry and error.status in (503, 504) and attempt < RETRIES:
                    self.actions.append((name, time.perf_counter() - started, "error"))
                    continue
                raise
            self.actions.append((name, time.perf_counter() - started, "ok"))
            return reply


def mystery(client):
    timer = Timer(client)
    case = timer.act("new_game", "POST", "/games/mystery/games", retry=False)
    action = f"/games/mystery/games/{case['id']}/action"
    for suspect, question in (
        ("s1", "Where were you at eleven o'clock?"),
        ("s2", "Who broke the study window?"),
        ("s3", "Why was the auction cancelled?"),
    ):
        timer.act("ask", "POST", action, {"action": "ask", "suspect": suspect, "question": question})
    timer.act("search", "POST", action, {"action": "search", "room": "r1"})
    timer.act("files", "POST", action, {"action": "files", "question": "Who signed out the clock tools?"})
    timer.act("accuse", "POST", action, {"action": "accuse", "suspect": "s1", "weapon": "w1"})
    final = timer.act("confirm", "POST", action, {"action": "confirm", "confirm": True})
    return timer.actions, final["status"]


def kitchen(client, timeout=600):
    timer = Timer(client)
    game = timer.act("new_game", "POST", "/games/kitchen/games", retry=False)
    path = f"/games/kitchen/games/{game['id']}"
    started = time.perf_counter()
    client.call("POST", path + "/action", {
        "action": "cook",
        "ingredients": ["rice", "chicken", "egg", "spinach", "garlic"],
        "allergies": ["peanut"],
    })
    # The player clicks Cook and waits for the dish: click to answer is until the job finishes.
    while True:
        state = client.call("GET", path)
        if state["status"] in KITCHEN_DONE:
            break
        if time.perf_counter() - started > timeout:
            raise ArcadeError(504, "the dish did not finish in time")
        time.sleep(0.5)
    timer.actions.append(("cook", time.perf_counter() - started, "ok" if state["status"] != "failed" else "error"))
    return timer.actions, state["status"]


def quiz(client):
    timer = Timer(client)
    show = timer.act("new_game", "POST", "/games/quiz/games", retry=False)
    action = f"/games/quiz/games/{show['id']}/action"
    show = timer.act("topic", "POST", action, {"action": "topic", "topic": "science"})
    while show["status"] == "playing":
        current = show["current"]
        if current.get("waiting"):
            show = timer.act("next", "POST", action, {"action": "next", "round": current["number"]})
            continue
        show = timer.act("answer", "POST", action, {"action": "answer", "round": current["number"], "choice": 0})
    return timer.actions, show["status"]


SCENARIOS = {"mystery": mystery, "kitchen": kitchen, "quiz": quiz}

# Model calls one game makes, from the code: used for the estimate printed before a run.
EXPECTED_CALLS = {
    "mystery": (5, 5, "3 asks + 1 room search + 1 file search; accuse and confirm call no model"),
    "kitchen": (4, 10, "inspector, then chef + nutritionist + critic per attempt (1 to 3 attempts)"),
    "quiz": (30, 50, "6 per round x 5 rounds; a rejected question adds a rewrite (writer + checker)"),
}
