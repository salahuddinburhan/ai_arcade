"""One leaderboard per game.

Results come only from the replies the game services send back through the gateway, so
the page can never post a score. Each finished game is stored once, keyed by its game ID.
"""

from threading import Lock
import time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from gateway import db

CACHE_SECONDS = 30
TOP = 10
BOARDS = {
    "mystery": {
        "name": "Midnight Mansion",
        "rule": "Most cases solved, then fewest questions used on solved cases.",
        "columns": {"points": "Cases solved", "effort": "Questions used"},
    },
    "kitchen": {
        "name": "Fridge Wars",
        "rule": "Highest total critic score for served dishes, then fewest redos.",
        "columns": {"points": "Critic points", "effort": "Redos"},
    },
    "quiz": {
        "name": "Quiz Showdown",
        "rule": "Most total points across finished shows, then most shows finished.",
        "columns": {"points": "Points", "games": "Shows finished"},
    },
}


def bounded(value, top=10_000):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= top:
        raise ValueError("A game service sent a result out of range.")
    return value


def outcome(game, reply):
    """Return (points, effort) if this game-service reply shows a finished game, otherwise None."""
    status = reply.get("status")
    if game == "mystery" and status in ("won", "lost"):
        won = status == "won"
        return (1, bounded(reply["questions_used"])) if won else (0, 0)
    if game == "kitchen" and status in ("served", "refused", "failed"):
        if status != "served":
            return 0, 0
        return bounded(reply["result"]["score"], 10), bounded(reply["result"]["redos"], 10)
    if game == "quiz" and status == "finished":
        return bounded(reply["scores"]["you"]), 0
    return None


def order(game, row):
    if game == "quiz":
        return (-row["points"], -row["games"])
    return (-row["points"], row["effort"])


class Boards:
    def __init__(self, sessions):
        self.sessions = sessions
        self.cache = {}
        self.lock = Lock()

    def forget(self):
        """Drop cached boards after a player is renamed or deleted."""
        with self.lock:
            self.cache.clear()

    def record(self, game, reply, user_id):
        result = outcome(game, reply)
        if result is None:
            return False
        points, effort = result
        with self.sessions() as connection:
            connection.add(db.Result(
                game=game, game_ref=reply["id"], user_id=user_id, points=points, effort=effort,
            ))
            try:
                connection.commit()
            except IntegrityError:
                connection.rollback()
                return False
        with self.lock:
            self.cache.pop(game, None)
        return True

    def ranking(self, game):
        with self.lock:
            cached = self.cache.get(game)
            if cached and cached[0] > time.monotonic():
                return cached[1]
        with self.sessions() as connection:
            rows = connection.execute(
                select(
                    db.User.id, db.User.username, db.User.game_id,
                    func.sum(db.Result.points), func.sum(db.Result.effort), func.count(db.Result.id),
                )
                .join(db.Result, db.Result.user_id == db.User.id)
                .where(db.Result.game == game)
                .group_by(db.User.id, db.User.username, db.User.game_id)
            ).all()
        players = sorted(
            (
                {"user_id": user_id, "username": username, "game_id": game_id,
                 "points": int(points), "effort": int(effort), "games": int(games)}
                for user_id, username, game_id, points, effort, games in rows
            ),
            key=lambda row: (order(game, row), row["username"].lower()),
        )
        previous = None
        for position, row in enumerate(players, start=1):
            key = order(game, row)
            row["rank"] = previous[1] if previous and previous[0] == key else position
            previous = (key, row["rank"])
        with self.lock:
            self.cache[game] = (time.monotonic() + CACHE_SECONDS, players)
        return players

    def board(self, game, user_id):
        players = self.ranking(game)
        public = lambda row: {key: value for key, value in row.items() if key != "user_id"}
        mine = next((row for row in players if row["user_id"] == user_id), None)
        return {
            "game": game,
            **BOARDS[game],
            "top": [public(row) for row in players[:TOP]],
            "you": public(mine) if mine else None,
        }
