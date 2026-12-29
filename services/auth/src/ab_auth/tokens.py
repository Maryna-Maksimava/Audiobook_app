"""Access and refresh tokens (D6, web-api.md §3).

Access token: a JWT signed with HS256 and the secret `AUTH_JWT_SECRET`. It carries the user id (`sub`),
whether the user is a guest, and an expiry 15 minutes ahead. The gateway asks `auth` to check it on every
request (`GET /verify`); the check is the signature and the expiry only, no database. A short life keeps the
damage of a stolen token small; the browser gets a new one with its refresh token.

Refresh token: `<session id>.<secret>`, 32 random bytes, in an HttpOnly cookie that scripts cannot read and
that is sent only to `/api/auth`. The database keeps a SHA-256 of the secret. Each refresh replaces the
secret; an old secret coming back means the cookie was copied, and the session is closed.
"""
import hashlib
import hmac
import os
import secrets
import time
import uuid

import jwt

ACCESS_TTL_S = 15 * 60
REFRESH_TTL_S = 30 * 24 * 3600
ALGORITHM = "HS256"
ISSUER = "audiobook-auth"


class Invalid(Exception):
    pass


def secret() -> str:
    s = os.environ.get("AUTH_JWT_SECRET", "")
    if len(s) < 32:
        raise RuntimeError("AUTH_JWT_SECRET must be set, at least 32 characters (deploy/.env)")
    return s


def access_token(user_id: uuid.UUID, guest: bool, key: str, now: float | None = None) -> str:
    now = int(now if now is not None else time.time())
    claims = {"sub": str(user_id), "guest": guest, "iat": now, "exp": now + ACCESS_TTL_S, "iss": ISSUER}
    return jwt.encode(claims, key, algorithm=ALGORITHM)


def check(token: str, key: str) -> dict:
    """Claims of a valid access token; Invalid with the reason otherwise."""
    try:
        claims = jwt.decode(token, key, algorithms=[ALGORITHM], issuer=ISSUER,
                            options={"require": ["sub", "exp", "iat"]})
        uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as e:
        raise Invalid(str(e)) from e
    return claims


def bearer(header: str | None) -> str | None:
    if not header:
        return None
    kind, _, value = header.partition(" ")
    return value.strip() if kind.lower() == "bearer" and value.strip() else None


def new_refresh(session_id: uuid.UUID) -> tuple[str, str]:
    """(cookie value, hash to store)."""
    s = secrets.token_urlsafe(32)
    return f"{session_id}.{s}", digest(s)


def split_refresh(value: str | None) -> tuple[uuid.UUID, str]:
    sid, _, s = (value or "").partition(".")
    try:
        return uuid.UUID(sid), s
    except ValueError as e:
        raise Invalid("malformed refresh token") from e


def digest(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def same(s: str, stored_hash: str) -> bool:
    return hmac.compare_digest(digest(s), stored_hash)
