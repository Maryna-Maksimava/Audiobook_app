"""Gateway routes and /health of each service; request id set by the gateway (as-built.md §3)."""
import httpx
import pytest

from tests.integration.conftest import GATEWAY


@pytest.mark.parametrize("service", ["auth", "library", "pipeline"])
def test_health_through_gateway(service):
    r = httpx.get(f"{GATEWAY}/api/{service}/health", headers={"X-Request-Id": "client-made"})
    assert r.status_code == 200
    body = r.json()
    assert body == {"service": service, "status": "ok", "db_role": f"{service}_app"}
    rid = r.headers["X-Request-Id"]
    assert rid and rid != "client-made"          # the gateway replaces a client value


def test_request_ids_differ():
    a = httpx.get(f"{GATEWAY}/api/library/health").headers["X-Request-Id"]
    b = httpx.get(f"{GATEWAY}/api/library/health").headers["X-Request-Id"]
    assert a != b


def test_unknown_route_is_not_forwarded():
    assert httpx.get(f"{GATEWAY}/api/nosuch/health").status_code == 404


@pytest.mark.parametrize("service", ["auth", "library", "pipeline"])
def test_openapi_and_docs_through_the_gateway(service):
    """uvicorn runs with --root-path /api/<service>: the docs page finds its document behind the gateway."""
    with httpx.Client(base_url=GATEWAY, timeout=10) as h:
        doc = h.get(f"/api/{service}/openapi.json").json()
        assert doc["openapi"] == "3.0.3"
        assert [s["url"] for s in doc["servers"]] == [f"/api/{service}"]
        page = h.get(f"/api/{service}/docs")
        assert page.status_code == 200 and f"/api/{service}/openapi.json" in page.text
