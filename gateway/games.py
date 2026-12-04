"""Forward signed-in players' game requests to the game services."""

import logging
import re

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

from shared.arcade import setting

log = logging.getLogger("arcade")

SERVICES = {
    "mystery": {"name": "Midnight Mansion", "url": ("MYSTERY_URL", "http://127.0.0.1:8301"), "missing": "Case not found."},
    "kitchen": {"name": "Fridge Wars", "url": ("KITCHEN_URL", "http://127.0.0.1:8302"), "missing": "Game not found."},
    "quiz": {"name": "Quiz Showdown", "url": ("QUIZ_URL", "http://127.0.0.1:8303"), "missing": "Game not found."},
}


def service_url(game):
    return setting(*SERVICES[game]["url"])


def game_path(game, game_id):
    if not re.fullmatch(r"[0-9a-f]{32}", game_id):
        raise HTTPException(404, SERVICES[game]["missing"])
    return f"/games/{game_id}"


def limit_rule(method, path):
    if path == "/games":
        return "new_game"
    return "poll" if method == "GET" else "action"


def internal_headers(user):
    return {
        "X-Internal-Secret": setting("INTERNAL_SECRET"),
        "X-Player-ID": str(user.id),
    }


def refuse_failed(name, response):
    """Turn a game service's error into the player's message. A 503 carries the game's own friendly
    message (for example a model that timed out); anything unexpected becomes a plain 502."""
    if response.status_code == 422:
        raise HTTPException(422, "Check the game action and try again.")
    if response.status_code in (400, 404, 409, 503):
        try:
            detail = response.json()["detail"]
        except (ValueError, KeyError, TypeError):
            detail = f"{name} is unavailable."
        raise HTTPException(response.status_code, detail)
    if response.status_code not in (200, 201):
        raise HTTPException(502, f"{name} could not complete the request.")


async def forward(request: Request, user, game, method, path, *, move=None):
    request.app.state.limiter.take(limit_rule(method, path), user.id)
    name = SERVICES[game]["name"]
    try:
        response = await request.app.state.clients[game].request(method, path, json=move, headers=internal_headers(user))
    except httpx.TimeoutException as error:
        raise HTTPException(504, f"{name} took too long to respond.") from error
    except httpx.RequestError as error:
        raise HTTPException(503, f"{name} is unavailable.") from error
    refuse_failed(name, response)
    reply = response.json()
    try:
        request.app.state.boards.record(game, reply, user.id)
    except (KeyError, TypeError, ValueError):
        log.exception("%s sent a finished game the leaderboard could not read", name)
    return JSONResponse(reply, status_code=response.status_code)


async def forward_stream(request: Request, user, game, path, *, move):
    """Forward a streamed game action (Server-Sent Events) without buffering it.

    The same JWT check and action rate limit apply as for /action. Errors before the stream starts
    come back as normal status codes; once it starts, the game sends its own `error` event.
    """
    request.app.state.limiter.take("action", user.id)
    name = SERVICES[game]["name"]
    client = request.app.state.clients[game]
    outgoing = client.build_request("POST", path, json=move, headers=internal_headers(user))
    try:
        response = await client.send(outgoing, stream=True)
    except httpx.TimeoutException as error:
        raise HTTPException(504, f"{name} took too long to respond.") from error
    except httpx.RequestError as error:
        raise HTTPException(503, f"{name} is unavailable.") from error
    if response.status_code != 200:
        try:
            await response.aread()
            refuse_failed(name, response)
        finally:
            await response.aclose()
    return StreamingResponse(
        response.aiter_raw(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
        background=BackgroundTask(response.aclose),
    )


async def forget_player(request: Request, user):
    """Ask every game service to delete the player's games. Any failure stops the deletion."""
    headers = internal_headers(user)
    for game, client in request.app.state.clients.items():
        name = SERVICES[game]["name"]
        try:
            response = await client.request("DELETE", "/players/me", json=None, headers=headers)
        except httpx.RequestError as error:
            raise HTTPException(503, f"{name} is unavailable, so your account was not deleted. Try again later.") from error
        if response.status_code != 204:
            raise HTTPException(503, f"{name} could not delete your games, so your account was not deleted.")
