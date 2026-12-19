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


def api(user: uuid.UUID | None = None, service: str = "library") -> httpx.Client:
    headers = {"X-User-Id": str(user)} if user else {}
    return httpx.Client(base_url=f"{GATEWAY}/api/{service}", headers=headers, timeout=30)


@pytest.fixture
def user() -> uuid.UUID:
    return uuid.uuid4()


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
