"""ab_common.worker.Worker against a fake pipeline (httpx.MockTransport): claim → complete or fail."""
import json

import httpx
import pytest

from ab_common.worker import Worker


class FakePipeline:
    def __init__(self, job=None):
        self.job, self.calls = job, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else {}
        self.calls.append((req.url.path, body))
        if req.url.path == "/jobs/claim":
            if self.job is None:
                return httpx.Response(204)
            job, self.job = self.job, None
            return httpx.Response(200, json=job, headers={"X-Request-Id": "trace-1"})
        return httpx.Response(200, json={"status": "ok"})


def _worker(fake, handlers, **kw):
    w = Worker("test", handlers, pipeline_url="http://pipeline", **kw)
    w.http = httpx.Client(base_url="http://pipeline", transport=httpx.MockTransport(fake))
    return w


JOB = {"id": "j1", "kind": "extract", "book_id": "b1", "attempts": 1, "lease_until": None, "payload": {"x": 1}}


def test_no_job_returns_false():
    fake = FakePipeline()
    assert _worker(fake, {"extract": lambda j: {}}).run_one() is False
    path, body = fake.calls[0]
    assert path == "/jobs/claim" and body["kinds"] == ["extract"] and body["lease_s"] == 60


def test_result_is_sent_with_complete():
    fake = FakePipeline(dict(JOB))
    seen = []
    w = _worker(fake, {"extract": lambda j: seen.append(j["payload"]) or {"ok": True}}, models=("qwen",))
    assert w.run_one() is True
    assert seen == [{"x": 1}]
    assert fake.calls[0][1]["models"] == ["qwen"]
    path, body = fake.calls[-1]
    assert path == "/jobs/j1/complete" and body == {"worker": w.name, "result": {"ok": True}}


def test_exception_is_sent_as_fail():
    fake = FakePipeline(dict(JOB))

    def boom(job):
        raise ValueError("no text found in the file")

    w = _worker(fake, {"extract": boom})
    assert w.run_one() is True
    path, body = fake.calls[-1]
    assert path == "/jobs/j1/fail"
    assert body["error"] == "ValueError: no text found in the file"
    assert body["code"] == "internal" and body["retry"] is True


def test_error_code_and_no_retry_are_sent():
    from ab_textprep.errors import NoTextLayer
    fake = FakePipeline(dict(JOB))

    def scan(job):
        raise NoTextLayer("the PDF has no text layer")

    _worker(fake, {"extract": scan}).run_one()
    body = fake.calls[-1][1]
    assert body["code"] == "no_text_layer" and body["retry"] is False


def test_long_error_is_cut():
    fake = FakePipeline(dict(JOB))
    w = _worker(fake, {"extract": lambda j: (_ for _ in ()).throw(RuntimeError("x" * 2000))})
    w.run_one()
    assert len(fake.calls[-1][1]["error"]) == 500


def test_heartbeat_runs_during_a_long_job_and_detects_lost_lease():
    import threading
    beats = []
    done = threading.Event()

    def transport(req):
        if req.url.path == "/jobs/claim":
            return httpx.Response(200, json=dict(JOB))
        if req.url.path.endswith("/heartbeat"):
            beats.append(1)
            return httpx.Response(409)
        return httpx.Response(200, json={})

    w = Worker("test", {}, pipeline_url="http://pipeline", lease_s=1)
    w.http = httpx.Client(base_url="http://pipeline", transport=httpx.MockTransport(transport))
    w.handlers = {"extract": lambda j: done.wait(2) or {}}
    w.run_one()
    assert beats and w.lost.is_set()


def test_server_error_on_claim_raises():
    w = Worker("test", {"extract": lambda j: {}}, pipeline_url="http://pipeline")
    w.http = httpx.Client(base_url="http://pipeline",
                          transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(httpx.HTTPStatusError):
        w.run_one()
