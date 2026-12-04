"""Persistent state and turn rules for the first playable mystery case."""

from contextlib import contextmanager
import json
import sqlite3
from uuid import uuid4

from mystery.case import MAX_QUESTIONS, PUBLIC, ROOMS, SUSPECTS, WEAPONS, judge, search_case_files
from shared.fake_model import fake_reply


class GameError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Cases:
    def __init__(self, path):
        self.path = path
        with self.connection() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, owner TEXT NOT NULL, state TEXT NOT NULL)"
            )

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def create(self, owner):
        state = {
            "id": uuid4().hex,
            "status": "playing",
            "questions_used": 0,
            "clues": [],
            "searched": [],
            "history": [],
            "pending_accusation": None,
        }
        with self.connection() as connection:
            connection.execute("INSERT INTO cases VALUES (?, ?, ?)", (state["id"], owner, json.dumps(state)))
        return view(state)

    def get(self, owner, game_id):
        with self.connection() as connection:
            return view(self._load(connection, owner, game_id))

    def action(self, owner, game_id, move):
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            state = self._load(connection, owner, game_id)
            apply_move(state, move)
            connection.execute("UPDATE cases SET state = ? WHERE id = ?", (json.dumps(state), game_id))
        return view(state)

    def forget(self, owner):
        with self.connection() as connection:
            connection.execute("DELETE FROM cases WHERE owner = ?", (owner,))

    def _load(self, connection, owner, game_id):
        row = connection.execute(
            "SELECT state FROM cases WHERE id = ? AND owner = ?", (game_id, owner)
        ).fetchone()
        if row is None:
            raise GameError("Case not found.", 404)
        return json.loads(row[0])


def view(state):
    return {
        **state,
        "title": PUBLIC["title"],
        "questions_left": MAX_QUESTIONS - state["questions_used"],
        "suspects": [{key: person[key] for key in ("id", "name", "role")} for person in SUSPECTS.values()],
        "rooms": [{key: room[key] for key in ("id", "name")} for room in ROOMS.values()],
        "weapons": list(WEAPONS.values()),
    }


def add_line(state, speaker, text):
    state["history"].append({"speaker": speaker, "text": text})


def interrogate(state, move):
    if move.suspect not in SUSPECTS:
        raise GameError("Choose a suspect.")
    if state["questions_used"] >= MAX_QUESTIONS:
        raise GameError("No questions left.", 409)
    question = move.question.strip()
    add_line(state, "You", question)
    add_line(state, SUSPECTS[move.suspect]["name"], fake_reply("mystery"))
    state["questions_used"] += 1


def search_room(state, move):
    room = ROOMS.get(move.room)
    if room is None:
        raise GameError("Choose a room.")
    if move.room not in state["searched"]:
        state["searched"].append(move.room)
        state["clues"].extend(room["clues"])
        add_line(state, "Case notes", f"You searched the {room['name']}.")


def consult_files(state, move):
    passages = search_case_files(move.question)
    text = "\n\n".join(f"{item['text']} ({item['source']})" for item in passages)
    add_line(state, "Case files", text or "No matching passage was found.")


def prepare_accusation(state, move):
    if move.suspect not in SUSPECTS or move.weapon not in WEAPONS:
        raise GameError("Choose a suspect and a weapon.")
    state["pending_accusation"] = {"suspect": move.suspect, "weapon": move.weapon}


def confirm_accusation(state, move):
    pending = state["pending_accusation"]
    if pending is None:
        raise GameError("There is no accusation to confirm.", 409)
    state["pending_accusation"] = None
    if not move.confirm:
        add_line(state, "Case notes", "You withdraw the accusation.")
        return
    won = judge(pending["suspect"], pending["weapon"])
    state["status"] = "won" if won else "lost"
    add_line(state, "Verdict", "You solved the case." if won else "The accusation was incorrect.")


MOVES = {
    "ask": interrogate,
    "search": search_room,
    "files": consult_files,
    "accuse": prepare_accusation,
    "confirm": confirm_accusation,
}


def apply_move(state, move):
    if state["status"] != "playing":
        raise GameError("This case has finished.", 409)
    if state["pending_accusation"] and move.action != "confirm":
        raise GameError("Confirm or withdraw the pending accusation first.", 409)
    MOVES[move.action](state, move)
