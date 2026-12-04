"""Access-token issuance and verification."""

import time
from uuid import uuid4

import jwt

from shared.arcade import setting

ACCESS_SECONDS = 15 * 60
ALGORITHM = "HS256"


def signing_key():
    key = setting("JWT_SECRET")
    if len(key.encode()) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 bytes.")
    return key


def make_access_token(user_id, version, role="player"):
    now = int(time.time())
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + ACCESS_SECONDS,
        "jti": uuid4().hex,
        "role": role,
        "ver": version,
    }
    return jwt.encode(claims, signing_key(), algorithm=ALGORITHM)


def read_token(token):
    return jwt.decode(
        token,
        signing_key(),
        algorithms=[ALGORITHM],
        options={"require": ["sub", "iat", "exp", "jti", "role", "ver"]},
    )
