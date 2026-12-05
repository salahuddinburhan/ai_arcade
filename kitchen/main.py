from contextlib import asynccontextmanager
import hmac
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from kitchen.crew import CrewAICrew, FakeCrew
from kitchen.games import FINISHED, GameError, Kitchen
from shared.arcade import is_fake, setting
from shared.logs import install
from shared.recorder import calls_for
from shared.service import Tags, send_tokens


@asynccontextmanager
async def lifespan(app):
    app.state.kitchen = Kitchen(
        setting("KITCHEN_DB_PATH", "kitchen.sqlite"),
        FakeCrew() if is_fake() else CrewAICrew(),
        step_seconds=float(setting("KITCHEN_STEP_SECONDS", "0.6")),
    )
    try:
        yield
    finally:
        app.state.kitchen.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
install(app, "kitchen")   # request ID from the gateway, JSON logs


class Cook(BaseModel):
    action: Literal["cook"]
    ingredients: list[Annotated[str, Field(max_length=60)]] = Field(min_length=1, max_length=20)
    allergies: list[Annotated[str, Field(max_length=30)]] = Field(default_factory=list, max_length=6)


def from_gateway(
    x_internal_secret: Annotated[str, Header()] = "",
    x_player_id: Annotated[str, Header()] = "",
):
    expected = setting("INTERNAL_SECRET")
    if not x_player_id or not hmac.compare_digest(x_internal_secret.encode(), expected.encode()):
        raise HTTPException(403, "Only the gateway may call this service.")
    return x_player_id


Owner = Annotated[str, Depends(from_gateway)]


def guarded(task):
    try:
        return task()
    except GameError as error:
        raise HTTPException(error.status, str(error)) from error


@app.get("/health")
def health():
    """For Docker's healthcheck. Says nothing about any game, so it needs no secret."""
    return {"status": "ok"}


@app.get("/games")
def list_games(request: Request, owner: Owner):
    """The player's game IDs. Like every route but /health, it answers only the gateway (403 otherwise)."""
    return {"ids": request.app.state.kitchen.ids(owner)}


@app.post("/games", status_code=201)
def create(request: Request, owner: Owner):
    return request.app.state.kitchen.create(owner)


@app.get("/games/{game_id}")
def get(request: Request, response: Response, game_id: str, owner: Owner):
    """The game. The cooking job calls the model after /action has returned, so its tokens are
    reported here, on the next poll, as X-Tokens-Used."""
    kitchen = request.app.state.kitchen
    state = guarded(lambda: kitchen.get(owner, game_id))
    send_tokens(response, kitchen.take_tokens(game_id, state["status"] in FINISHED))
    return state


@app.post("/games/{game_id}/action")
def action(request: Request, game_id: str, move: Cook, owner: Owner, tags: Tags):
    with calls_for(owner, game_id=game_id, **tags):
        return guarded(lambda: request.app.state.kitchen.action(owner, game_id, move))


@app.delete("/players/me", status_code=204)
def forget(request: Request, owner: Owner):
    request.app.state.kitchen.forget(owner)
