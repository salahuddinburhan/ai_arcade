"""Sign-in sessions: a 15-minute access token plus a refresh token that rotates on every use.

Both live in HttpOnly cookies. The refresh cookie is sent only to /auth. Using a refresh
token a second time means a copy was taken: the whole family from that sign-in is
revoked and every access token of the player stops working. Two tabs refreshing at the
same moment is not theft, so a reuse within REUSE_GRACE seconds is only refused.
"""

from datetime import datetime, timedelta, timezone
import secrets
from uuid import uuid4

import jwt
from fastapi import HTTPException
from sqlalchemy import delete

from gateway import db, security
from gateway.accounts import digest
from shared.arcade import setting

ACCESS_COOKIE = "arcade_session"
REFRESH_COOKIE = "arcade_refresh"
REFRESH_PATH = "/auth"
REFRESH_SECONDS = 7 * 24 * 3600
REUSE_GRACE = 10
SIGN_IN_AGAIN = "Sign in to continue."


def aware(moment):
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def secure_cookies():
    return setting("SITE_URL").startswith("https://")


def issue(connection, response, user, family=None):
    """Add a new refresh token and set both cookies. The caller commits."""
    token = secrets.token_urlsafe(32)
    connection.add(db.RefreshToken(
        token_hash=digest(token),
        user_id=user.id,
        family=family or uuid4().hex,
        expires_at=db.now() + timedelta(seconds=REFRESH_SECONDS),
    ))
    response.set_cookie(
        ACCESS_COOKIE, security.make_access_token(user.id, user.token_version, user.role),
        max_age=security.ACCESS_SECONDS, httponly=True, secure=secure_cookies(), samesite="lax",
    )
    response.set_cookie(
        REFRESH_COOKIE, token, max_age=REFRESH_SECONDS, path=REFRESH_PATH,
        httponly=True, secure=secure_cookies(), samesite="strict",
    )


def clear(response):
    response.delete_cookie(ACCESS_COOKIE)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH)


def authenticate(connection, token):
    """Return (user, claims) for a valid, unrevoked access token, or raise 401."""
    try:
        claims = security.read_token(token or "")
        user = connection.get(db.User, int(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        user = None
    if user is None or user.token_version != claims["ver"] or connection.get(db.RevokedToken, claims["jti"]):
        raise HTTPException(401, SIGN_IN_AGAIN)
    return user, claims


def rotate(connection, response, token):
    """Swap a refresh token for a new pair. Detects a stolen, replayed token."""
    row = connection.get(db.RefreshToken, digest(token), with_for_update=True) if token else None
    if row is None or aware(row.expires_at) <= db.now():
        raise HTTPException(401, SIGN_IN_AGAIN)
    if row.used_at is not None:
        if db.now() - aware(row.used_at) > timedelta(seconds=REUSE_GRACE):
            end_all(connection, connection.get(db.User, row.user_id))
            connection.commit()
            clear(response)
        raise HTTPException(401, SIGN_IN_AGAIN)
    row.used_at = db.now()
    user = connection.get(db.User, row.user_id)
    issue(connection, response, user, row.family)
    connection.commit()
    return user


def revoke_access(connection, claims):
    now = db.now()
    connection.execute(delete(db.RevokedToken).where(db.RevokedToken.expires_at < now))
    connection.add(db.RevokedToken(
        jti=claims["jti"], expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc),
    ))


def end_family(connection, token):
    row = connection.get(db.RefreshToken, digest(token)) if token else None
    if row:
        connection.execute(delete(db.RefreshToken).where(db.RefreshToken.family == row.family))


def end_all(connection, user):
    """Sign the player out everywhere: old access tokens fail and refresh tokens are gone."""
    user.token_version += 1
    connection.execute(delete(db.RefreshToken).where(db.RefreshToken.user_id == user.id))
