"""ab_auth: access tokens, refresh tokens, the Google ID token check (with a local key instead of Google's)."""
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from ab_auth import google, tokens

KEY = "k" * 64


def test_access_token_round_trip_and_expiry():
    uid = uuid.uuid4()
    t = tokens.access_token(uid, True, KEY)
    c = tokens.check(t, KEY)
    assert c["sub"] == str(uid) and c["guest"] is True and c["exp"] - c["iat"] == tokens.ACCESS_TTL_S
    with pytest.raises(tokens.Invalid):
        tokens.check(t, "x" * 40)                                        # other secret
    with pytest.raises(tokens.Invalid):
        tokens.check(tokens.access_token(uid, False, KEY, now=time.time() - 3600), KEY)   # expired
    forged = jwt.encode({"sub": str(uid), "iat": 1, "exp": 2**31, "iss": tokens.ISSUER}, KEY, algorithm="HS512")
    with pytest.raises(tokens.Invalid):
        tokens.check(forged, KEY)                                        # only HS256 is accepted
    with pytest.raises(tokens.Invalid):
        tokens.check(jwt.encode({"sub": "nobody", "iat": 1, "exp": 2**31, "iss": tokens.ISSUER}, KEY), KEY)


def test_secret_must_be_long(monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", "short")
    with pytest.raises(RuntimeError):
        tokens.secret()
    monkeypatch.setenv("AUTH_JWT_SECRET", KEY)
    assert tokens.secret() == KEY


def test_bearer_header():
    assert tokens.bearer("Bearer abc") == "abc" and tokens.bearer("bearer  abc ") == "abc"
    assert tokens.bearer(None) is None and tokens.bearer("Basic abc") is None and tokens.bearer("Bearer ") is None


def test_refresh_token_split_and_hash():
    sid = uuid.uuid4()
    value, stored = tokens.new_refresh(sid)
    got_sid, secret = tokens.split_refresh(value)
    assert got_sid == sid and tokens.same(secret, stored) and not tokens.same(secret + "x", stored)
    assert secret not in stored
    for bad in (None, "", "nope", "x.y"):
        with pytest.raises(tokens.Invalid):
            tokens.split_refresh(bad)


def _google_token(key, **over):
    claims = {"sub": "1234", "email": "a@example.com", "name": "Анна", "iss": "https://accounts.google.com",
              "aud": "client-1", "iat": int(time.time()), "exp": int(time.time()) + 600, **over}
    return jwt.encode(claims, key, algorithm="RS256")


def test_google_id_token_check():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = key.public_key()
    c = google.verify(_google_token(key), audience="client-1", key=pub)
    assert c["sub"] == "1234" and c["name"] == "Анна"
    with pytest.raises(jwt.InvalidAudienceError):
        google.verify(_google_token(key, aud="someone-else"), audience="client-1", key=pub)
    with pytest.raises(jwt.InvalidIssuerError):
        google.verify(_google_token(key, iss="https://evil.example"), audience="client-1", key=pub)
    with pytest.raises(jwt.ExpiredSignatureError):
        google.verify(_google_token(key, exp=int(time.time()) - 10), audience="client-1", key=pub)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(jwt.InvalidSignatureError):
        google.verify(_google_token(other), audience="client-1", key=pub)


def test_google_off_without_client_id(monkeypatch):
    monkeypatch.delenv("AUTH_GOOGLE_CLIENT_ID", raising=False)
    with pytest.raises(google.NotConfigured):
        google.verify("x")
