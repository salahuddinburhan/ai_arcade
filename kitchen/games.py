"""Stored Fridge Wars games and the background cooking jobs that fill them."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import logging
import sqlite3
from threading import Lock
import time
from uuid import uuid4

from kitchen.crew import ModelError
from kitchen.flow import cook_dish
from kitchen.llm import flush_events
from kitchen.rules import clean_allergies, clean_ingredients
from shared import tracing
from shared.logs import log_event
from shared.recorder import carry, current

FINISHED = {"served", "refused", "failed"}


class GameError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Kitchen:
    def __init__(self, path, crew, step_seconds=0.0, workers=4):
        self.path = path
        self.crew = crew
        self.step_seconds = step_seconds
        self.jobs = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="kitchen-job")
        tracing.instrument("crewai")   # only with TRACING_ENABLED=true
        # The call context of each game's job (player, run tag, tokens), until its tokens are reported.
        self.usage = {}
        self._usage_lock = Lock()
        with self.connection() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, owner TEXT NOT NULL, "
                "status TEXT NOT NULL, state TEXT NOT NULL)"
            )
            for game_id, state in connection.execute("SELECT id, state FROM games WHERE status = 'cooking'").fetchall():
                state = json.loads(state)
                finish(state, "failed", {"reason": "The kitchen restarted before your dish was finished. Nothing was served."})
                connection.execute("UPDATE games SET status = ?, state = ? WHERE id = ?", ("failed", json.dumps(state), game_id))

    def close(self):
        self.jobs.shutdown(wait=True, cancel_futures=True)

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
            "status": "ready",
            "ingredients": [],
            "allergies": [],
            "progress": [],
            "result": None,
        }
        with self.connection() as connection:
            connection.execute("INSERT INTO games VALUES (?, ?, ?, ?)", (state["id"], owner, "ready", json.dumps(state)))
        return state

    def get(self, owner, game_id):
        with self.connection() as connection:
            return self._load(connection, owner, game_id)

    def action(self, owner, game_id, move):
        try:
            ingredients = clean_ingredients(move.ingredients)
            allergies = clean_allergies(move.allergies)
        except ValueError as error:
            raise GameError(str(error)) from error
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            state = self._load(connection, owner, game_id)
            if state["status"] != "ready":
                raise GameError("This game has already cooked its dish. Start a new game.", 409)
            if connection.execute(
                "SELECT 1 FROM games WHERE owner = ? AND status = 'cooking'", (owner,)
            ).fetchone():
                raise GameError("You already have a dish cooking. Wait for it to finish.", 409)
            state.update(status="cooking", ingredients=ingredients, allergies=allergies)
            state["progress"].append({"step": "queued", "text": "Your order is with the kitchen."})
            self._save(connection, state)
        calls = current()
        if calls is not None:
            with self._usage_lock:
                self.usage[game_id] = calls
        # The job runs after this request has returned; carry() keeps its run tag and player.
        self.jobs.submit(carry(self._run), game_id, ingredients, allergies)
        return state

    def take_tokens(self, game_id, finished):
        """Tokens the game's job used since the last poll, or None if it made no model call since."""
        with self._usage_lock:
            calls = self.usage.pop(game_id, None) if finished else self.usage.get(game_id)
        return calls.take_tokens() if calls is not None else None

    def _run(self, game_id, ingredients, allergies):
        # carry() gave this thread the context of the click that ordered the dish: its request ID and run tag.
        try:
            with tracing.trace("kitchen job", session_id=game_id, game_id=game_id):   # one trace per job
                result = cook_dish(self.crew, ingredients, allergies, lambda step, text: self._progress(game_id, step, text))
            status = result.pop("outcome")
        except ModelError as error:
            status, result = "failed", {"reason": f"{error} Nothing was served."}
        except Exception:
            logging.getLogger("arcade").exception("Kitchen job %s crashed", game_id)
            status, result = "failed", {"reason": "The kitchen hit a problem. Nothing was served."}
        flush_events()   # every model call of this job is recorded before the job counts as finished
        self._update(game_id, lambda state: finish(state, status, result))
        if status == "failed":
            log_event("job_failed", logging.WARNING, game="kitchen", game_id=game_id, outcome=status)
        log_event("game_finished", logging.INFO, game="kitchen", game_id=game_id, outcome=status)

    def _progress(self, game_id, step, text):
        self._update(game_id, lambda state: state["progress"].append({"step": step, "text": text}))
        if self.step_seconds:
            time.sleep(self.step_seconds)

    def _update(self, game_id, change):
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT state FROM games WHERE id = ?", (game_id,)).fetchone()
            if row is None:
                return
            state = json.loads(row[0])
            change(state)
            self._save(connection, state)

    def ids(self, owner):
        """The IDs of the player's games, newest last."""
        with self.connection() as connection:
            return [row[0] for row in connection.execute("SELECT id FROM games WHERE owner = ? ORDER BY rowid", (owner,))]

    def forget(self, owner):
        with self.connection() as connection:
            connection.execute("DELETE FROM games WHERE owner = ?", (owner,))

    def _save(self, connection, state):
        connection.execute(
            "UPDATE games SET status = ?, state = ? WHERE id = ?", (state["status"], json.dumps(state), state["id"])
        )

    def _load(self, connection, owner, game_id):
        row = connection.execute("SELECT state FROM games WHERE id = ? AND owner = ?", (game_id, owner)).fetchone()
        if row is None:
            raise GameError("Game not found.", 404)
        return json.loads(row[0])


def finish(state, status, result):
    state["status"] = status
    state["result"] = result
    state["progress"].append({"step": status, "text": result["reason"]})
