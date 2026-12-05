import asyncio
from contextlib import asynccontextmanager
import hmac
import json
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from mystery.case import MAX_QUESTION_LENGTH
from mystery.games import Cases, GameError
from shared.arcade import setting
from shared.guard import clean_input
from shared.logs import install
from shared.recorder import calls_for, carry
from shared.service import TOKENS_HEADER, Tags, send_tokens


@asynccontextmanager
async def lifespan(app):
    app.state.cases = Cases(setting("MYSTERY_DB_PATH", "mystery.sqlite"))
    try:
        yield
    finally:
        app.state.cases.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
install(app, "mystery")   # request ID from the gateway, JSON logs


class Question(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_LENGTH)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value):
        return clean_input(value, MAX_QUESTION_LENGTH)


class Ask(Question):
    action: Literal["ask"]
    suspect: str


class StreamedAsk(Question):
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


@app.get("/health")
def health():
    """For Docker's healthcheck. Says nothing about any game, so it needs no secret."""
    return {"status": "ok"}


@app.get("/games")
def list_games(request: Request, owner: Owner):
    """The player's game IDs. Like every route but /health, it answers only the gateway (403 otherwise)."""
    return {"ids": request.app.state.cases.ids(owner)}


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
def action(request: Request, response: Response, game_id: str, move: Move, owner: Owner, tags: Tags):
    with calls_for(owner, game_id=game_id, **tags) as calls:
        try:
            case = request.app.state.cases.action(owner, game_id, move)
        except GameError as error:
            headers = {TOKENS_HEADER: str(calls.tokens)} if calls.calls else None
            raise HTTPException(error.status, str(error), headers=headers) from error
    send_tokens(response, calls.tokens if calls.calls else None)
    return case


@app.post("/games/{game_id}/ask/stream")
async def ask_stream(request: Request, game_id: str, ask: StreamedAsk, owner: Owner, tags: Tags):
    """Ask a suspect and stream the reply word by word as Server-Sent Events.

    Events: `token` (a piece of the reply), then `usage` (the model tokens used, for the gateway's
    daily budget; the gateway removes it), then `done` (the whole case, as /action returns it) or
    `error` (a message for the player; the case is unchanged). The move runs to the end in a worker
    thread even if the player closes the page, so the saved case is never left half-done.
    """
    cases = request.app.state.cases
    move = {"action": "ask", "suspect": ask.suspect, "question": ask.question}
    try:
        cases.check(owner, game_id, move)
    except GameError as error:
        raise HTTPException(error.status, str(error)) from error

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def put(event, data):
        loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    def work():
        with calls_for(owner, game_id=game_id, **tags) as calls:
            try:
                case = cases.action(owner, game_id, move, on_token=lambda text: put("token", text))
            except GameError as error:
                outcome = ("error", json.dumps({"status": error.status, "detail": str(error)}))
            except Exception:
                outcome = ("error", json.dumps({"status": 500, "detail": "Midnight Mansion could not complete the request."}))
            else:
                outcome = ("done", json.dumps(case))
        if calls.calls:
            put("usage", json.dumps({"tokens": calls.tokens}))
        put(*outcome)

    async def events():
        task = loop.run_in_executor(None, carry(work))   # keeps the request ID in the worker thread
        while True:
            event, data = await queue.get()
            yield {"event": event, "data": data}
            if event in ("done", "error"):
                break
        await task

    return EventSourceResponse(events(), ping=15)


@app.delete("/players/me", status_code=204)
def forget(request: Request, owner: Owner):
    request.app.state.cases.forget(owner)
