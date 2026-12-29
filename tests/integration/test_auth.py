"""Sign-in (S5, web-api.md §3): guest sign-in, refresh with rotation, sign-out, and the gateway taking the
user only from the token (as-built.md §16)."""
import uuid

import httpx

from tests.integration.conftest import GATEWAY, api, bearer, guest, upload

AUTH = f"{GATEWAY}/api/auth"


def test_guest_sign_in_gives_a_token_and_a_cookie():
    with httpx.Client(base_url=AUTH, timeout=30) as c:
        r = c.post("/guest")
        assert r.status_code == 200, r.text
        s = r.json()
        assert s["expires_in"] == 900 and s["user"]["provider"] is None and s["user"]["email"] is None
        cookie = r.headers["set-cookie"]
        assert "ab_refresh=" in cookie and "HttpOnly" in cookie and "Path=/api/auth" in cookie
        assert "samesite=strict" in cookie.lower()
        me = c.get("/me", headers=bearer(s["access_token"]))
        assert me.status_code == 200 and me.json()["id"] == s["user"]["id"]


def test_refresh_rotates_and_an_old_cookie_closes_the_session():
    with httpx.Client(base_url=AUTH, timeout=30) as c:
        user = c.post("/guest").json()["user"]["id"]
        old = c.cookies["ab_refresh"]
        r = c.post("/refresh")
        assert r.status_code == 200 and r.json()["user"]["id"] == user
        new = c.cookies["ab_refresh"]
        assert new != old and new.split(".")[0] == old.split(".")[0]      # same session, new secret
        # someone replays the old cookie: the session closes, also for the real browser
        stolen = httpx.post(f"{AUTH}/refresh", cookies={"ab_refresh": old}, timeout=30)
        assert stolen.status_code == 401
        assert c.post("/refresh").status_code == 401


def test_logout_ends_the_session():
    with httpx.Client(base_url=AUTH, timeout=30) as c:
        c.post("/guest")
        assert c.post("/logout").status_code == 204
        assert "ab_refresh" not in c.cookies
        assert httpx.post(f"{AUTH}/refresh", timeout=30).status_code == 401


def test_gateway_takes_the_user_from_the_token_only(test_epub):
    owner = guest()
    with api(owner) as lib:
        book = upload(lib, test_epub).json()["id"]
        assert lib.get(f"/books/{book}").status_code == 200
    # a client that names the owner in X-User-Id but has no token gets nothing
    who = httpx.get(f"{AUTH}/me", headers=bearer(owner), timeout=30).json()["id"]
    spoof = httpx.get(f"{GATEWAY}/api/library/books/{book}", headers={"X-User-Id": who}, timeout=30)
    assert spoof.status_code == 401
    # a token of another user plus the owner's id in the header: the token wins
    other = httpx.get(f"{GATEWAY}/api/library/books/{book}", headers={**bearer(guest()), "X-User-Id": who},
                      timeout=30)
    assert other.status_code == 404


def test_bad_tokens_are_refused_by_the_gateway():
    for token in ("not-a-jwt", guest()[:-4] + "AAAA"):
        r = httpx.get(f"{GATEWAY}/api/library/books", headers=bearer(token), timeout=30)
        assert r.status_code == 401 and r.headers["content-type"].startswith("application/json")


def test_public_calls_need_no_token():
    assert httpx.get(f"{GATEWAY}/api/library/voices", timeout=30).status_code == 200
    assert httpx.get(f"{GATEWAY}/api/library/credits", timeout=30).status_code == 200
    assert httpx.get(f"{AUTH}/config", timeout=30).json() == {"google_client_id": None}


def test_google_sign_in_is_off_without_a_client_id():
    r = httpx.post(f"{AUTH}/google", json={"id_token": "x"}, timeout=30)
    assert r.status_code == 503
    assert httpx.get(f"{AUTH}/me", headers=bearer(str(uuid.uuid4())), timeout=30).status_code == 401
