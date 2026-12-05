"""Ownership, turn rules and saved games for Midnight Mansion.

Each case is one LangGraph thread, saved by a SQLite checkpointer after every step. A small `cases`
table records who owns which case. Every rule (finished case, pending accusation, question limit,
valid IDs) is checked here in code before the graph runs.
"""

from contextlib import contextmanager
import json
import logging
import sqlite3
from threading import Lock
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from mystery.case import MAX_QUESTIONS, PUBLIC, ROOMS, SUSPECTS, WEAPONS
from mystery.graph import build_graph
from mystery.llm import ModelError
from shared import tracing
from shared.logs import log_event

MODEL_FAILED = "The suspect stares blankly. Try again."
FINISHED = ("won", "lost")


class GameError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def as_dict(move):
    if isinstance(move, dict):
        return dict(move)
    if hasattr(move, "model_dump"):
        return move.model_dump()
    return {key: value for key, value in vars(move).items() if not key.startswith("_")}


class Cases:
    def __init__(self, path):
        self.path = path
        with self.connection() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(cases)")}
            if "state" in columns:
                # Cases saved before the graph: one JSON state per row. Moved into the graph below.
                connection.execute("ALTER TABLE cases RENAME TO cases_before_graph")
            connection.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, owner TEXT NOT NULL)")
        self.saver_connection = sqlite3.connect(path, check_same_thread=False)
        self.saver = SqliteSaver(self.saver_connection)
        self.saver.setup()
        self.graph = build_graph(self.saver)
        self._locks = {}
        self._locks_guard = Lock()
        self._migrate_old_cases()

    def _migrate_old_cases(self):
        """Give every case saved in the old format its own graph thread, as it was. No model is called."""
        with self.connection() as connection:
            if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'cases_before_graph'").fetchone():
                return
            rows = connection.execute("SELECT id, owner, state FROM cases_before_graph").fetchall()
        for game_id, owner, saved in rows:
            old = json.loads(saved)
            self._open(game_id, owner, {
                "history": old.get("history", []),
                "clues": old.get("clues", []),
                "searched": old.get("searched", []),
                "questions_used": old.get("questions_used", 0),
                "status": old.get("status", "playing"),
            })
            pending = old.get("pending_accusation")
            if pending and old.get("status") == "playing":
                # Re-make the pause, so the player can still confirm or withdraw.
                self.graph.invoke({"turn": {"action": "accuse", **pending}}, self.config(game_id))
        with self.connection() as connection:
            connection.execute("DROP TABLE cases_before_graph")

    def close(self):
        self.saver_connection.close()

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _lock(self, game_id):
        with self._locks_guard:
            return self._locks.setdefault(game_id, Lock())

    @staticmethod
    def config(game_id):
        return {"configurable": {"thread_id": game_id}}

    def create(self, owner):
        game_id = uuid4().hex
        self._open(game_id, owner, {})
        return self.get(owner, game_id)

    def _open(self, game_id, owner, saved):
        with self.connection() as connection:
            connection.execute("INSERT INTO cases VALUES (?, ?)", (game_id, owner))
        self.graph.invoke({
            "turn": {"action": "open"},
            "history": [],
            "clues": [],
            "searched": [],
            "questions_used": 0,
            "tokens_used": 0,
            "status": "playing",
            "pending_accusation": None,
            **saved,
        }, self.config(game_id))

    def get(self, owner, game_id):
        self._check_owner(owner, game_id)
        return view(game_id, self._state(game_id))

    def check(self, owner, game_id, move):
        """Refuse a move early, with its proper status, before a stream starts. action() checks again."""
        self._check_owner(owner, game_id)
        check_move(self._state(game_id), as_dict(move))

    def action(self, owner, game_id, move, on_token=None):
        """Apply one checked move. on_token, if given, receives the suspect's reply as it streams."""
        move = as_dict(move)
        self._check_owner(owner, game_id)
        with self._lock(game_id):
            state = self._state(game_id)
            check_move(state, move)
            if move["action"] == "search" and move["room"] in state["searched"]:
                return view(game_id, state)
            graph_input = Command(resume=move["confirm"]) if move["action"] == "confirm" else {"turn": move}
            try:
                self._run(game_id, graph_input, on_token)
            except ModelError as error:
                # Nothing from the failed step was saved, so the case is exactly as it was.
                raise GameError(MODEL_FAILED, 503) from error
            state = self._state(game_id)
            if state["status"] in FINISHED:
                log_event("game_finished", logging.INFO, game="mystery", game_id=game_id, outcome=state["status"])
            return view(game_id, state)

    def _run(self, game_id, graph_input, on_token):
        # With tracing on, the case is one Langfuse session and this step one trace of prompts and replies.
        callbacks = tracing.langchain_callbacks()
        config = {**self.config(game_id), "callbacks": callbacks,
                  "metadata": {"langfuse_session_id": game_id}} if callbacks else self.config(game_id)
        if on_token is None:
            self.graph.invoke(graph_input, config)
            return
        for chunk, meta in self.graph.stream(graph_input, config, stream_mode="messages"):
            if meta.get("langgraph_node") == "interrogate" and isinstance(chunk.content, str) and chunk.content:
                on_token(chunk.content)

    def ids(self, owner):
        """The IDs of the player's games, newest last."""
        with self.connection() as connection:
            return [row[0] for row in connection.execute("SELECT id FROM cases WHERE owner = ? ORDER BY rowid", (owner,))]

    def forget(self, owner):
        with self.connection() as connection:
            ids = [row[0] for row in connection.execute("SELECT id FROM cases WHERE owner = ?", (owner,))]
            connection.execute("DELETE FROM cases WHERE owner = ?", (owner,))
        for game_id in ids:
            self.saver.delete_thread(game_id)

    def _check_owner(self, owner, game_id):
        with self.connection() as connection:
            row = connection.execute("SELECT 1 FROM cases WHERE id = ? AND owner = ?", (game_id, owner)).fetchone()
        if row is None:
            raise GameError("Case not found.", 404)

    def _state(self, game_id):
        values = self.graph.get_state(self.config(game_id)).values
        if not values:
            raise GameError("Case not found.", 404)
        return values


def check_move(state, move):
    """The rules, in code, before the graph or the model sees anything."""
    action = move["action"]
    if state["status"] in FINISHED:
        raise GameError("This case has finished.", 409)
    if state["pending_accusation"] and action != "confirm":
        raise GameError("Confirm or withdraw the pending accusation first.", 409)
    if action == "confirm" and not state["pending_accusation"]:
        raise GameError("There is no accusation to confirm.", 409)
    if action == "ask":
        if move.get("suspect") not in SUSPECTS:
            raise GameError("Choose a suspect.")
        if state["questions_used"] >= MAX_QUESTIONS:
            raise GameError("No questions left.", 409)
        if not move.get("question", "").strip():
            raise GameError("Type a question.")
    if action == "search" and move.get("room") not in ROOMS:
        raise GameError("Choose a room.")
    if action == "accuse" and (move.get("suspect") not in SUSPECTS or move.get("weapon") not in WEAPONS):
        raise GameError("Choose a suspect and a weapon.")


def view(game_id, state):
    """What the page may see. A pending accusation still shows as playing, as it always has."""
    status = state["status"]
    return {
        "id": game_id,
        "status": status if status in FINISHED else "playing",
        "questions_used": state["questions_used"],
        "clues": state["clues"],
        "searched": state["searched"],
        "history": state["history"],
        "pending_accusation": state["pending_accusation"],
        "title": PUBLIC["title"],
        "questions_left": MAX_QUESTIONS - state["questions_used"],
        "suspects": [{key: person[key] for key in ("id", "name", "role")} for person in SUSPECTS.values()],
        "rooms": [{key: room[key] for key in ("id", "name")} for room in ROOMS.values()],
        "weapons": list(WEAPONS.values()),
    }
