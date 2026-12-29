"""Google sign-in: check the ID token that Google Identity Services gave the browser (web-api.md §3).

The token is a JWT signed by Google (RS256). It is valid when the signature matches one of Google's public
keys (fetched from Google and cached), the audience is our client id (`AUTH_GOOGLE_CLIENT_ID`), the issuer
is Google and it has not expired. Without a client id Google sign-in is off: `/config` says so and the web
app shows only the guest button.
"""
import os

import jwt

CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_keys = None


class NotConfigured(Exception):
    pass


def client_id() -> str | None:
    return os.environ.get("AUTH_GOOGLE_CLIENT_ID") or None


def _signing_key(token: str):
    global _keys
    if _keys is None:
        _keys = jwt.PyJWKClient(CERTS_URL, cache_keys=True, lifespan=3600)
    return _keys.get_signing_key_from_jwt(token).key


def verify(id_token: str, audience: str | None = None, key=None) -> dict:
    """Claims (`sub`, `email`, `name`, …) of a valid Google ID token. `key` is for tests."""
    audience = audience or client_id()
    if not audience:
        raise NotConfigured("Google sign-in is not configured (AUTH_GOOGLE_CLIENT_ID)")
    claims = jwt.decode(id_token, key or _signing_key(id_token), algorithms=["RS256"], audience=audience,
                        options={"require": ["sub", "iss", "exp", "aud"]})
    if claims["iss"] not in ISSUERS:
        raise jwt.InvalidIssuerError(f"not a Google token: {claims['iss']}")
    return claims
