"""Stored Quiz Showdown games: rounds, the server-side timer and the scoreboard.

The answer key for the open round lives in its own column and is never part of what a
player is sent. A round's key is shown only after that round has closed.

Round 1 starts when the topic is chosen. Every later round is written as soon as the
previous one closes, but it waits: its question is not sent and its clock does not run
until the player sends "next". So reading a round's reveal never costs time on the next.
"""

from contextlib import contextmanager
import json
import logging
import sqlite3
import time
from uuid import uuid4

from quiz.flow import run_panel, write_question
from quiz.panel import CONTESTANTS
from quiz.rules import ANSWER_SECONDS, ROUNDS, clean_topic, in_time, score
from shared import tracing
from shared.logs import log_event

PLAYERS = ("you", *CONTESTANTS)


class GameError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Shows:
    def __init__(self, path, panel, clock=time.time):
        self.path = path
        self.panel = panel
        self.clock = clock
        with self.connection() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, owner TEXT NOT NULL, "
                "state TEXT NOT NULL, secret TEXT NOT NULL)"
            )

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def create(self, owner):
        state = {
            "id": uuid4().hex,
            "status": "choosing_topic",
            "topic": None,
            "rounds_total": ROUNDS,
            "current": None,
            "history": [],
            "scores": {player: 0 for player in PLAYERS},
            "result": None,
        }
        with self.connection() as connection:
            connection.execute("INSERT INTO games VALUES (?, ?, ?, ?)", (state["id"], owner, json.dumps(state), "{}"))
        return self.view(state)

    def get(self, owner, game_id):
        with self.connection() as connection:
            state, _ = self._load(connection, owner, game_id)
        return self.view(state)

    def action(self, owner, game_id, move):
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            state, secret = self._load(connection, owner, game_id)
            if move.action == "topic":
                secret = self.choose_topic(state, move)
            elif move.action == "next":
                self.start_round(state, move)
            else:
                secret = self.answer(state, secret, move)
            connection.execute(
                "UPDATE games SET state = ?, secret = ? WHERE id = ?", (json.dumps(state), json.dumps(secret), game_id)
            )
        return self.view(state)

    def choose_topic(self, state, move):
        if state["status"] != "choosing_topic":
            raise GameError("The topic is already chosen.", 409)
        try:
            state["topic"] = clean_topic(move.topic)
        except ValueError as error:
            raise GameError(str(error)) from error
        state["status"] = "playing"
        return self.open_round(state, 1, start=True)

    def start_round(self, state, move):
        current = state["current"]
        if state["status"] != "playing" or move.round != current["number"]:
            raise GameError("That round is not waiting to start.", 409)
        if current["asked_at"] is None:
            current["asked_at"] = self.clock()

    def answer(self, state, secret, move):
        if state["status"] != "playing":
            raise GameError("This game is not taking answers.", 409)
        current = state["current"]
        if move.round != current["number"]:
            raise GameError("That round has already closed.", 409)
        if current["asked_at"] is None:
            raise GameError("Start the round first.", 409)
        on_time = in_time(current["asked_at"], self.clock())
        key = secret["key"]
        picks = {name: (pick["choice"] if pick else None) for name, pick in secret["picks"].items()}
        choices = {**picks, "you": move.choice if on_time else None}
        before = state["scores"]
        state["scores"] = score(before, key, choices)
        state["history"].append({
            "number": current["number"],
            "skipped": False,
            "question": current["question"],
            "options": current["options"],
            "correct": key,
            "picks": choices,
            "reasons": {name: pick["reason"] for name, pick in secret["picks"].items() if pick},
            "points": {player: state["scores"][player] - before[player] for player in PLAYERS},
            "late": not on_time,
        })
        return self.open_round(state, current["number"] + 1, start=False)

    def open_round(self, state, number, start):
        asked = [item["question"] for item in state["history"] if not item["skipped"]]
        while number <= ROUNDS:
            with tracing.trace(f"quiz round {number}", session_id=state["id"], game_id=state["id"], round=number):
                written = write_question(self.panel, state["topic"], asked)   # one trace per round
                if written:
                    host, picks = run_panel(self.panel, written[0])
            if written:
                public, key, note = written
                state["current"] = {
                    "number": number,
                    "question": public.question,
                    "options": public.options,
                    "host": host,
                    "fact_check": note,
                    "asked_at": self.clock() if start else None,
                }
                return {"key": key, "picks": picks}
            state["history"].append({"number": number, "skipped": True})
            number += 1
        state["current"] = None
        state["status"] = "finished"
        best = max(state["scores"].values())
        winners = [player for player in PLAYERS if state["scores"][player] == best]
        state["result"] = {"winners": winners, "you_won": "you" in winners}
        log_event("game_finished", logging.INFO, game="quiz", game_id=state["id"],
                  outcome="won" if "you" in winners else "lost")
        return {}

    def view(self, state):
        public = json.loads(json.dumps(state))
        current = public["current"]
        if current:
            asked_at = current.pop("asked_at")
            if asked_at is None:
                # Waiting for "next": nothing about the question is sent yet.
                public["current"] = {"number": current["number"], "waiting": True, "seconds_left": ANSWER_SECONDS}
            else:
                current["waiting"] = False
                current["seconds_left"] = max(0, round(ANSWER_SECONDS - (self.clock() - asked_at)))
        return public

    def ids(self, owner):
        """The IDs of the player's games, newest last."""
        with self.connection() as connection:
            return [row[0] for row in connection.execute("SELECT id FROM games WHERE owner = ? ORDER BY rowid", (owner,))]

    def forget(self, owner):
        with self.connection() as connection:
            connection.execute("DELETE FROM games WHERE owner = ?", (owner,))

    def _load(self, connection, owner, game_id):
        row = connection.execute(
            "SELECT state, secret FROM games WHERE id = ? AND owner = ?", (game_id, owner)
        ).fetchone()
        if row is None:
            raise GameError("Game not found.", 404)
        return json.loads(row[0]), json.loads(row[1])
