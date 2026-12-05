from contextlib import asynccontextmanager
import hmac
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from quiz.games import GameError, Shows
from quiz.panel import FakePanel
from shared.arcade import is_fake, setting
from shared.logs import install
from shared.recorder import calls_for
from shared.service import TOKENS_HEADER, Tags, send_tokens


@asynccontextmanager
async def lifespan(app):
    if is_fake():
        panel = FakePanel()
    else:
        from quiz.adk_panel import AdkPanel   # Google ADK is only loaded for a real model

        panel = AdkPanel()
    app.state.shows = Shows(setting("QUIZ_DB_PATH", "quiz.sqlite"), panel)
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
install(app, "quiz")   # request ID from the gateway, JSON logs


class Topic(BaseModel):
    action: Literal["topic"]
    topic: str = Field(max_length=60)


class Answer(BaseModel):
    action: Literal["answer"]
    round: int = Field(ge=1, le=100)
    choice: int | None = Field(default=None, ge=0, le=3)


class Next(BaseModel):
    action: Literal["next"]
    round: int = Field(ge=1, le=100)


Move = Annotated[Topic | Answer | Next, Field(discriminator="action")]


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
    return {"ids": request.app.state.shows.ids(owner)}


@app.post("/games", status_code=201)
def create(request: Request, owner: Owner):
    return request.app.state.shows.create(owner)


@app.get("/games/{game_id}")
def get(request: Request, game_id: str, owner: Owner):
    return guarded(lambda: request.app.state.shows.get(owner, game_id))


@app.post("/games/{game_id}/action")
def action(request: Request, response: Response, game_id: str, move: Move, owner: Owner, tags: Tags):
    with calls_for(owner, game_id=game_id, **tags) as calls:
        try:
            show = request.app.state.shows.action(owner, game_id, move)
        except GameError as error:
            headers = {TOKENS_HEADER: str(calls.tokens)} if calls.calls else None
            raise HTTPException(error.status, str(error), headers=headers) from error
    send_tokens(response, calls.tokens if calls.calls else None)
    return show


@app.delete("/players/me", status_code=204)
def forget(request: Request, owner: Owner):
    request.app.state.shows.forget(owner)
