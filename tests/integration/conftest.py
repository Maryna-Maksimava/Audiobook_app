"""Integration tests: HTTP through the gateway of a running stack.

`make test-int` starts a separate compose project (`abtest`, port 8091, its own volumes and blob
directory), runs these tests and removes it. Against the dev stack: AB_GATEWAY=http://localhost:8090.
"""
import os
import time
import uuid

import httpx
import pytest

GATEWAY = os.environ.get("AB_GATEWAY", "http://localhost:8091")


def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" in str(item.path):
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session", autouse=True)
def _stack_up():
    try:
        r = httpx.get(f"{GATEWAY}/api/library/health", timeout=3)
    except httpx.HTTPError as e:
        pytest.skip(f"no stack at {GATEWAY} ({e}); run `make test-int`")
    if r.status_code != 200:
        pytest.skip(f"stack at {GATEWAY} not healthy: {r.status_code}")


def guest() -> str:
    """Access token of a new guest user (POST /api/auth/guest, S5)."""
    r = httpx.post(f"{GATEWAY}/api/auth/guest", timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def bearer(token: str | None) -> dict:
    return {"Authorization": f"Bearer {token}"} if token else {}


def api(user: str | None = None, service: str = "library") -> httpx.Client:
    """Client for one service through the gateway; `user` = an access token (guest()), None = signed out."""
    return httpx.Client(base_url=f"{GATEWAY}/api/{service}", headers=bearer(user), timeout=30)


@pytest.fixture
def user() -> str:
    return guest()


@pytest.fixture
def lib(user):
    with api(user) as c:
        yield c


@pytest.fixture
def pipe():
    with api(service="pipeline") as c:
        yield c


def upload(c: httpx.Client, path, name: str | None = None) -> httpx.Response:
    with open(path, "rb") as f:
        return c.post("/books", files={"file": (name or path.name, f, "application/octet-stream")})


def wait_for(fn, timeout: float = 60, every: float = 0.5, what: str = "condition"):
    """Call fn until it returns a truthy value; that value is returned."""
    end = time.monotonic() + timeout
    while True:
        v = fn()
        if v:
            return v
        if time.monotonic() > end:
            raise AssertionError(f"timeout after {timeout} s waiting for {what}")
        time.sleep(every)


def jobs(pipe: httpx.Client, book_id: str) -> list[dict]:
    r = pipe.get("/jobs", params={"book_id": book_id})
    r.raise_for_status()
    return r.json()


MODEL = "qwen3-tts-1.7b"            # the model of the seeded voices (library migration 0007)
RYAN, SERENA = 1, 2                 # seeded voice ids


def annotated(lib: httpx.Client, book_id: str, chapters: int = 3) -> dict:
    """Wait until every chapter of the book has its sentences; returns the book answer."""
    def done():
        b = lib.get(f"/books/{book_id}").json()
        return b if b["progress"]["chapters"] == chapters and b["progress"]["chapters_annotated"] == chapters else None
    return wait_for(done, timeout=90, what="all chapters annotated")


def set_voices(lib: httpx.Client, book_id: str, narrator: int = RYAN, dialogue: int | None = None,
               emotions: bool = True, from_segment: str | None = None) -> httpx.Response:
    return lib.put(f"/books/{book_id}/voices", json={"narrator": narrator, "dialogue": dialogue,
                                                     "emotions": emotions, "from_segment": from_segment})


def synth_jobs(pipe: httpx.Client, book_id: str) -> list[dict]:
    return [j for j in jobs(pipe, book_id) if j["kind"] == "synth"]
