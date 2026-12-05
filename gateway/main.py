from contextlib import AsyncExitStack, asynccontextmanager
from datetime import timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
import logging
import secrets
import smtplib

import httpx
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gateway import accounts, db, games, leaderboard, sessions
from gateway.limits import DailyBudget, RateLimiter
from shared.arcade import setting
from shared.logs import install, log_event



@asynccontextmanager
async def lifespan(app):
    engine, sessions = db.database()
    db.Base.metadata.create_all(engine)
    app.state.sessions = sessions
    app.state.limiter = RateLimiter()
    app.state.budget = DailyBudget(app.state.limiter.redis)
    app.state.boards = leaderboard.Boards(sessions)
    try:
        async with AsyncExitStack() as stack:
            app.state.clients = {
                game: await stack.enter_async_context(httpx.AsyncClient(base_url=games.service_url(game), timeout=60))
                for game in games.SERVICES
            }
            yield
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan)
# One JSON `request` line per request (method, path, status, latency, Game ID; never the query string).
install(app, "gateway", player=lambda request: getattr(request.state, "player_id", None))


class LoginInput(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class Registration(LoginInput):
    username: str = Field(max_length=64)
    password_again: str = Field(max_length=256)


class EmailInput(BaseModel):
    email: str = Field(max_length=254)


class ResetInput(BaseModel):
    token: str = Field(max_length=128)
    password: str = Field(max_length=256)


class PasswordInput(BaseModel):
    password: str = Field(max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)
    new_password_again: str = Field(max_length=256)


class UsernameChange(BaseModel):
    current_password: str = Field(max_length=256)
    username: str = Field(max_length=64)


def session(request: Request):
    with request.app.state.sessions() as connection:
        yield connection


def identity(request: Request):
    return request.client.host if request.client else "local"


def public_user(user):
    return {"username": user.username, "game_id": user.game_id}


def load_user(connection, email):
    return connection.scalar(select(db.User).where(db.User.email == email))


def current_session(
    connection=Depends(session), token: str | None = Cookie(default=None, alias=sessions.ACCESS_COOKIE)
):
    try:
        return sessions.authenticate(connection, token)
    except HTTPException as error:
        if token:   # a missing cookie is just a signed-out page; a bad one is worth a line
            log_event("auth_failed", logging.WARNING, reason="bad_or_expired_token", status=error.status_code)
        raise


def current_player(request: Request, signed_in=Depends(current_session)):
    request.state.player_id = signed_in[0].game_id   # for the request log line
    return signed_in[0]


def confirm_password(request: Request, user, password):
    """Check the player's current password, with the same limit as signing in."""
    limiter = request.app.state.limiter
    key = f"account:{user.id}"
    limiter.take("login", key, count=False)
    try:
        accounts.verify_login(password, user.password_hash)
    except accounts.AccountError:
        limiter.take("login", key)
        raise HTTPException(400, "Your current password is wrong.") from None


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    log_event("input_rejected", logging.INFO, path=request.url.path, status=422, reason="validation")
    return JSONResponse({"detail": "Check the fields and try again."}, status_code=422)


@app.get("/", include_in_schema=False)
def play():
    return FileResponse(Path(__file__).with_name("play.html"), media_type="text/html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/register", status_code=201)
def register(payload: Registration, request: Request, connection=Depends(session)):
    request.app.state.limiter.take("register", identity(request))
    try:
        email, username, password_hash = accounts.registration_values(
            payload.email, payload.username, payload.password, payload.password_again
        )
        user = db.User(
            email=email,
            username=username,
            password_hash=password_hash,
            game_id="AQ-" + secrets.token_hex(4).upper(),
        )
        connection.add(user)
        connection.commit()
    except accounts.AccountError as error:
        log_event("input_rejected", logging.INFO, path="/auth/register", status=400, reason="account_rules")
        raise HTTPException(400, str(error)) from error
    except IntegrityError as error:
        connection.rollback()
        raise HTTPException(409, "That email or username is taken.") from error
    return public_user(user)


@app.post("/auth/login")
def login(payload: LoginInput, request: Request, response: Response, connection=Depends(session)):
    try:
        email = accounts.clean_email(payload.email)
    except accounts.AccountError:
        email = payload.email.strip().lower()
    limiter = request.app.state.limiter
    key = f"{identity(request)}:{accounts.digest(email)}"
    limiter.take("login", key, count=False)
    user = load_user(connection, email)
    try:
        accounts.verify_login(payload.password, user.password_hash if user else None)
    except accounts.AccountError:
        log_event("auth_failed", logging.WARNING, reason="wrong_email_or_password", status=401)
        limiter.take("login", key)
        raise HTTPException(401, accounts.LOGIN_ERROR) from None
    sessions.issue(connection, response, user)
    connection.commit()
    return public_user(user)


@app.post("/auth/refresh")
def refresh(
    response: Response,
    connection=Depends(session),
    token: str | None = Cookie(default=None, alias=sessions.REFRESH_COOKIE),
):
    return public_user(sessions.rotate(connection, response, token))


@app.get("/me")
def me(user=Depends(current_player)):
    return public_user(user)


@app.post("/auth/logout")
def logout(
    response: Response,
    signed_in=Depends(current_session),
    connection=Depends(session),
    token: str | None = Cookie(default=None, alias=sessions.REFRESH_COOKIE),
):
    sessions.revoke_access(connection, signed_in[1])
    sessions.end_family(connection, token)
    connection.commit()
    sessions.clear(response)
    return {"status": "signed_out"}


@app.post("/auth/logout-all")
def logout_all(response: Response, user=Depends(current_player), connection=Depends(session)):
    sessions.end_all(connection, user)
    connection.commit()
    sessions.clear(response)
    return {"status": "signed_out_everywhere"}


@app.post("/account/password")
def change_password(
    payload: PasswordChange, request: Request, response: Response,
    user=Depends(current_player), connection=Depends(session),
):
    confirm_password(request, user, payload.current_password)
    try:
        accounts.check_password(payload.new_password, user.email, user.username)
        if payload.new_password != payload.new_password_again:
            raise accounts.AccountError("The new passwords must match.")
    except accounts.AccountError as error:
        raise HTTPException(400, str(error)) from error
    user.password_hash = accounts.hasher.hash(payload.new_password)
    sessions.end_all(connection, user)
    sessions.issue(connection, response, user)
    connection.commit()
    return {"status": "password_changed"}


@app.post("/account/username")
def change_username(
    payload: UsernameChange, request: Request, user=Depends(current_player), connection=Depends(session),
):
    confirm_password(request, user, payload.current_password)
    try:
        user.username = accounts.check_username(payload.username)
        connection.commit()
    except accounts.AccountError as error:
        raise HTTPException(400, str(error)) from error
    except IntegrityError as error:
        connection.rollback()
        raise HTTPException(409, "That username is taken.") from error
    request.app.state.boards.forget()
    return public_user(user)


@app.post("/account/delete")
async def delete_account(
    payload: PasswordInput, request: Request, response: Response,
    user=Depends(current_player), connection=Depends(session),
):
    confirm_password(request, user, payload.password)
    await games.forget_player(request, user)
    connection.delete(user)
    connection.commit()
    request.app.state.boards.forget()
    sessions.clear(response)
    return {"status": "account_deleted"}


def send_reset(email, token):
    message = EmailMessage()
    message["From"] = "arcade@example.test"
    message["To"] = email
    message["Subject"] = "Reset your AI Arcade password"
    message.set_content(
        f'Go to {setting("SITE_URL").rstrip("/")}/reset and enter this one-time code:\n{token}'
    )
    with smtplib.SMTP(setting("SMTP_HOST", "localhost"), int(setting("SMTP_PORT", "1025")), timeout=5) as client:
        client.send_message(message)


@app.post("/auth/forgot")
def forgot(payload: EmailInput, request: Request, connection=Depends(session)):
    email = payload.email.strip().lower()
    request.app.state.limiter.take("forgot", f"{identity(request)}:{accounts.digest(email)}")
    user = load_user(connection, email)
    if user:
        token = secrets.token_urlsafe(32)
        connection.add(db.ResetToken(
            token_hash=accounts.digest(token),
            user_id=user.id,
            expires_at=db.now() + timedelta(minutes=30),
        ))
        connection.commit()
        try:
            send_reset(user.email, token)
        except (OSError, smtplib.SMTPException):
            pass
    return {"message": accounts.RESET_MESSAGE}


@app.post("/auth/reset")
def reset(payload: ResetInput, connection=Depends(session)):
    token = connection.scalar(
        select(db.ResetToken)
        .where(db.ResetToken.token_hash == accounts.digest(payload.token))
        .with_for_update()
    )
    if token is None or token.used_at is not None:
        raise HTTPException(400, "The reset code is invalid or expired.")
    expires_at = token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= db.now():
        raise HTTPException(400, "The reset code is invalid or expired.")
    user = connection.get(db.User, token.user_id, with_for_update=True)
    try:
        accounts.check_password(payload.password, user.email, user.username)
    except accounts.AccountError as error:
        raise HTTPException(400, str(error)) from error
    token.used_at = db.now()
    user.password_hash = accounts.hasher.hash(payload.password)
    sessions.end_all(connection, user)
    connection.commit()
    return {"status": "password_reset"}


@app.get("/kitchen", include_in_schema=False)
def play_kitchen():
    return FileResponse(Path(__file__).with_name("kitchen.html"), media_type="text/html")


@app.get("/quiz", include_in_schema=False)
def play_quiz():
    return FileResponse(Path(__file__).with_name("quiz.html"), media_type="text/html")


@app.get("/arcade.js", include_in_schema=False)
def arcade_script():
    return FileResponse(Path(__file__).with_name("arcade.js"), media_type="text/javascript")


@app.get("/board.js", include_in_schema=False)
def board_script():
    return FileResponse(Path(__file__).with_name("board.js"), media_type="text/javascript")


@app.get("/games/{game}/leaderboard", include_in_schema=False)
def leaderboard_page(game: str):
    if game not in leaderboard.BOARDS:
        raise HTTPException(404, "There is no such game.")
    return FileResponse(Path(__file__).with_name("leaderboard.html"), media_type="text/html")


@app.get("/leaderboard/{game}")
def get_leaderboard(game: str, request: Request, user=Depends(current_player)):
    if game not in leaderboard.BOARDS:
        raise HTTPException(404, "There is no such game.")
    request.app.state.limiter.take("leaderboard", user.id)
    return request.app.state.boards.board(game, user.id)


@app.post("/games/mystery/games", status_code=201)
async def create_mystery(request: Request, user=Depends(current_player)):
    return await games.forward(request, user, "mystery", "POST", "/games")


@app.get("/games/mystery/games/{game_id}")
async def get_mystery(request: Request, game_id: str, user=Depends(current_player)):
    return await games.forward(request, user, "mystery", "GET", games.game_path("mystery", game_id))


@app.post("/games/mystery/games/{game_id}/action")
async def act_mystery(request: Request, game_id: str, move: dict, user=Depends(current_player)):
    path = f"{games.game_path('mystery', game_id)}/action"
    return await games.forward(request, user, "mystery", "POST", path, move=move)


@app.post("/games/mystery/games/{game_id}/ask/stream")
async def ask_mystery_stream(request: Request, game_id: str, move: dict, user=Depends(current_player)):
    path = f"{games.game_path('mystery', game_id)}/ask/stream"
    return await games.forward_stream(request, user, "mystery", path, move=move)


@app.post("/games/kitchen/games", status_code=201)
async def create_kitchen(request: Request, user=Depends(current_player)):
    return await games.forward(request, user, "kitchen", "POST", "/games")


@app.get("/games/kitchen/games/{game_id}")
async def get_kitchen(request: Request, game_id: str, user=Depends(current_player)):
    return await games.forward(request, user, "kitchen", "GET", games.game_path("kitchen", game_id))


@app.post("/games/kitchen/games/{game_id}/action")
async def act_kitchen(request: Request, game_id: str, move: dict, user=Depends(current_player)):
    path = f"{games.game_path('kitchen', game_id)}/action"
    return await games.forward(request, user, "kitchen", "POST", path, move=move)


@app.post("/games/quiz/games", status_code=201)
async def create_quiz(request: Request, user=Depends(current_player)):
    return await games.forward(request, user, "quiz", "POST", "/games")


@app.get("/games/quiz/games/{game_id}")
async def get_quiz(request: Request, game_id: str, user=Depends(current_player)):
    return await games.forward(request, user, "quiz", "GET", games.game_path("quiz", game_id))


@app.post("/games/quiz/games/{game_id}/action")
async def act_quiz(request: Request, game_id: str, move: dict, user=Depends(current_player)):
    path = f"{games.game_path('quiz', game_id)}/action"
    return await games.forward(request, user, "quiz", "POST", path, move=move)
