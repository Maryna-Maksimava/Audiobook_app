"""Sign-in endpoints (web-api.md §3, D6, D29) and the token check for the gateway.

Every way in ends the same: a session row, the refresh cookie and a short access token in the answer
(`Session`). The browser keeps the access token in memory only and sends it as `Authorization: Bearer`.
"""
import asyncio
import datetime as dt
import logging
import os
import uuid

import jwt
from fastapi import APIRouter, Cookie, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import google, tokens

router = APIRouter()
lg = logging.getLogger("auth")
COOKIE = "ab_refresh"
COOKIE_PATH = "/api/auth"
GUEST_NAME = None           # a guest has no name; the web app shows "Гость"


class Error(BaseModel):
    detail: str


class User(BaseModel):
    id: uuid.UUID
    display_name: str | None = Field(description="from Google; null for a guest")
    email: str | None = Field(description="null for a guest")
    provider: str | None = Field(description="`google`, or null for a guest")


class Session(BaseModel):
    access_token: str = Field(description="JWT for `Authorization: Bearer`; the refresh token is in a cookie")
    expires_in: int = Field(description="seconds until the access token expires")
    user: User


class GoogleIn(BaseModel):
    id_token: str = Field(description="the credential Google Identity Services gave the browser")


class Config(BaseModel):
    google_client_id: str | None = Field(description="null: Google sign-in is off, show the guest button only")


USER_SQL = ("select u.id, u.display_name, i.email, p.code as provider from app_user u "
            "left join identity i on i.user_id = u.id left join provider p on p.id = i.provider_id "
            "where u.id = %s and u.deleted_at is null")
UNAUTHORIZED = {401: {"model": Error, "description": "no valid token or refresh cookie"}}


def _key(request: Request) -> str:
    return tokens.secret()      # from the environment; a missing or short secret fails the request loudly


def _cookie(response: Response, value: str | None) -> None:
    secure = os.environ.get("AUTH_COOKIE_SECURE") == "1"        # on with HTTPS (hardening phase)
    if value is None:
        response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, samesite="strict", secure=secure)
    else:
        response.set_cookie(COOKIE, value, max_age=tokens.REFRESH_TTL_S, path=COOKIE_PATH, httponly=True,
                            samesite="strict", secure=secure)


async def _user(c, user_id) -> dict | None:
    return await (await c.execute(USER_SQL, (user_id,))).fetchone()


async def _open(request: Request, response: Response, c, user_id: uuid.UUID) -> dict:
    """New session for the user: cookie set, answer with an access token."""
    sid = uuid.uuid4()
    value, digest = tokens.new_refresh(sid)
    await c.execute("insert into session (id, user_id, refresh_token_hash, expires_at) "
                    "values (%s, %s, %s, now() + make_interval(secs => %s))",
                    (sid, user_id, digest, tokens.REFRESH_TTL_S))
    user = await _user(c, user_id)
    _cookie(response, value)
    return _answer(request, user)


def _answer(request: Request, user: dict) -> dict:
    token = tokens.access_token(user["id"], user["provider"] is None, _key(request))
    return {"access_token": token, "expires_in": tokens.ACCESS_TTL_S, "user": user}


def _claims(request: Request, authorization: str | None) -> dict | None:
    t = tokens.bearer(authorization)
    if not t:
        return None
    try:
        return tokens.check(t, _key(request))
    except tokens.Invalid:
        return None


@router.get("/config", response_model=Config, tags=["sign-in"])
async def config():
    """What the sign-in screen can offer."""
    return {"google_client_id": google.client_id()}


@router.post("/guest", response_model=Session, tags=["sign-in"])
async def guest(request: Request, response: Response):
    """Sign in without an account (D6, D29): a new user with no identity. The books belong to this browser
    (its refresh cookie); signing in with Google later keeps them (the same user id)."""
    async with request.app.state.db.connection() as c, c.transaction():
        row = await (await c.execute("insert into app_user (display_name) values (%s) returning id",
                                     (GUEST_NAME,))).fetchone()
        out = await _open(request, response, c, row["id"])
    lg.info("guest %s signed in", row["id"])
    return out


@router.post("/google", response_model=Session, tags=["sign-in"],
             responses={401: {"model": Error, "description": "the Google token is not valid"},
                        503: {"model": Error, "description": "Google sign-in is not configured"}})
async def google_sign_in(request: Request, response: Response, body: GoogleIn,
                         authorization: str | None = Header(None, description="a guest's access token: "
                                                            "the guest becomes this Google account")):
    """Sign in with Google. A known Google account gets its user. A new one gets a new user, unless the
    caller is signed in as a guest: then the identity is added to the guest, who keeps the books
    (ARCHITECTURE.md §10 point 5)."""
    try:
        g = await asyncio.to_thread(google.verify, body.id_token)
    except google.NotConfigured as e:
        raise HTTPException(503, str(e))
    except (jwt.PyJWTError, jwt.PyJWKClientError) as e:
        raise HTTPException(401, f"Google token not valid: {e}")
    me = _claims(request, authorization)
    async with request.app.state.db.connection() as c, c.transaction():
        row = await (await c.execute("select user_id from identity where provider_id = 1 and subject = %s",
                                     (g["sub"],))).fetchone()
        if row:
            user_id = row["user_id"]
        elif me and me.get("guest"):
            user_id = uuid.UUID(me["sub"])
            await c.execute("update app_user set display_name = %s where id = %s", (g.get("name"), user_id))
            lg.info("guest %s became a Google user", user_id)
        else:
            user_id = (await (await c.execute("insert into app_user (display_name) values (%s) returning id",
                                              (g.get("name"),))).fetchone())["id"]
        if not row:
            await c.execute("insert into identity (user_id, provider_id, subject, email) values (%s, 1, %s, %s)",
                            (user_id, g["sub"], g.get("email")))
        return await _open(request, response, c, user_id)


@router.post("/refresh", response_model=Session, tags=["sign-in"], responses=UNAUTHORIZED)
async def refresh(request: Request, response: Response, ab_refresh: str | None = Cookie(None)):
    """A new access token for the refresh cookie; the cookie gets a new secret (rotation). A secret that was
    already replaced closes the session: someone else has a copy of the cookie."""
    try:
        sid, s = tokens.split_refresh(ab_refresh)
    except tokens.Invalid:
        raise HTTPException(401, "not signed in", headers=_clear())
    user, replayed = None, False
    async with request.app.state.db.connection() as c, c.transaction():
        row = await (await c.execute(
            "select user_id, refresh_token_hash, expires_at < now() as expired, revoked_at is not null as revoked "
            "from session where id = %s for update", (sid,))).fetchone()
        if row and not row["expired"] and not row["revoked"]:
            if tokens.same(s, row["refresh_token_hash"]):
                value, digest = tokens.new_refresh(sid)
                await c.execute("update session set refresh_token_hash = %s, refreshed_at = now(), "
                                "expires_at = now() + make_interval(secs => %s) where id = %s",
                                (digest, tokens.REFRESH_TTL_S, sid))
                user = await _user(c, row["user_id"])
            else:
                await c.execute("update session set revoked_at = now() where id = %s", (sid,))
                replayed = True
    # raised only after the transaction committed: raising inside it would roll the closing back
    if replayed:
        lg.warning("session %s: an old refresh token came back; session closed", sid)
    if not user:
        raise HTTPException(401, "session ended; sign in again", headers=_clear())
    _cookie(response, value)
    return _answer(request, user)


def _clear() -> dict:
    r = Response()
    _cookie(r, None)
    return {"set-cookie": r.headers["set-cookie"]}


@router.post("/logout", status_code=204, tags=["sign-in"])
async def logout(request: Request, ab_refresh: str | None = Cookie(None)):
    """Close the session of this browser. A guest who signs out cannot get back to the books."""
    try:
        sid, _ = tokens.split_refresh(ab_refresh)
        async with request.app.state.db.connection() as c:
            await c.execute("update session set revoked_at = now() where id = %s and revoked_at is null", (sid,))
    except tokens.Invalid:
        pass
    r = Response(status_code=204)
    _cookie(r, None)
    return r


@router.get("/me", response_model=User, tags=["sign-in"], responses=UNAUTHORIZED)
async def me(request: Request, authorization: str | None = Header(None)):
    """Who the access token belongs to."""
    claims = _claims(request, authorization)
    if not claims:
        raise HTTPException(401, "not signed in")
    async with request.app.state.db.connection() as c:
        user = await _user(c, claims["sub"])
    if not user:
        raise HTTPException(401, "user deleted")
    return user


@router.get("/verify", status_code=204, tags=["gateway"], responses=UNAUTHORIZED)
async def verify(request: Request, authorization: str | None = Header(None)):
    """For the gateway (`auth_request`), before every call to `library`. A valid token: 204 with
    `X-User-Id`, which the gateway passes on (and any `X-User-Id` the client sent is replaced). No token:
    204 without it, so public calls (voices, credits, docs) work and the others answer 401. A bad or expired
    token: 401, so the web app refreshes it. No database: signature and expiry only."""
    t = tokens.bearer(authorization)
    if not t:
        return Response(status_code=204)
    try:
        claims = tokens.check(t, _key(request))
    except tokens.Invalid as e:
        raise HTTPException(401, f"token not valid: {e}")
    return Response(status_code=204, headers={"X-User-Id": claims["sub"]})
