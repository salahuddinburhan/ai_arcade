from contextlib import asynccontextmanager
import hmac
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from mystery.case import MAX_QUESTION_LENGTH
from mystery.games import Cases, GameError
from shared.arcade import is_fake, setting
from shared.guard import clean_input


@asynccontextmanager
async def lifespan(app):
    if not is_fake():
        raise RuntimeError("The mystery base requires LLM_PROVIDER=fake.")
    app.state.cases = Cases(setting("MYSTERY_DB_PATH", "mystery.sqlite"))
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


class Question(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_LENGTH)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value):
        return clean_input(value, MAX_QUESTION_LENGTH)


class Ask(Question):
    action: Literal["ask"]
    suspect: str


class Search(BaseModel):
    action: Literal["search"]
    room: str


class Files(Question):
    action: Literal["files"]


class Accuse(BaseModel):
    action: Literal["accuse"]
    suspect: str
    weapon: str


class Confirm(BaseModel):
    action: Literal["confirm"]
    confirm: bool


Move = Annotated[Ask | Search | Files | Accuse | Confirm, Field(discriminator="action")]


def from_gateway(
    x_internal_secret: Annotated[str, Header()] = "",
    x_player_id: Annotated[str, Header()] = "",
):
    expected = setting("INTERNAL_SECRET")
    if not x_player_id or not hmac.compare_digest(x_internal_secret.encode(), expected.encode()):
        raise HTTPException(403, "Only the gateway may call this service.")
    return x_player_id


Owner = Annotated[str, Depends(from_gateway)]


@app.post("/games", status_code=201)
def create(request: Request, owner: Owner):
    return request.app.state.cases.create(owner)


@app.get("/games/{game_id}")
def get(request: Request, game_id: str, owner: Owner):
    try:
        return request.app.state.cases.get(owner, game_id)
    except GameError as error:
        raise HTTPException(error.status, str(error)) from error


@app.post("/games/{game_id}/action")
def action(request: Request, game_id: str, move: Move, owner: Owner):
    try:
        return request.app.state.cases.action(owner, game_id, move)
    except GameError as error:
        raise HTTPException(error.status, str(error)) from error


@app.delete("/players/me", status_code=204)
def forget(request: Request, owner: Owner):
    request.app.state.cases.forget(owner)
