"""Job queue protocol of `pipeline` (as-built.md §8), with the test acting as a `tts` worker.

`make test-int` runs these tests before it starts the `tts` worker, so the `synth` jobs of a book stay
queued and the test can claim them. Claim takes the first queued job by priority and age; a job that goes back to the queue
keeps its place, so the next claim returns it again.
"""
import time
import uuid

import pytest

from tests.integration.conftest import MODEL, annotated, jobs, set_voices, upload, wait_for


@pytest.fixture(scope="module")
def synth_book(test_epub_module):
    """A book whose text is annotated and whose voices are set, so its synth jobs are queued."""
    from tests.integration.conftest import api
    with api(uuid.uuid4()) as lib, api(service="pipeline") as pipe:
        book = upload(lib, test_epub_module).json()
        annotated(lib, book["id"])
        assert set_voices(lib, book["id"]).status_code == 202
        wait_for(lambda: sum(j["kind"] == "synth" for j in jobs(pipe, book["id"])) == 4,
                 timeout=90, what="synth jobs queued")
        return book["id"]


@pytest.fixture(scope="module")
def test_epub_module(tmp_path_factory):
    from tests.conftest import make_test_epub
    out = tmp_path_factory.mktemp("epub") / "test-book.epub"
    make_test_epub.main(str(out))
    return out


def _claim(pipe, worker, lease_s=60, kinds=("synth",), models=(MODEL,)):
    return pipe.post("/jobs/claim", json={"worker": worker, "kinds": list(kinds), "models": list(models),
                                          "lease_s": lease_s})


def _status(pipe, job):
    return next(j for j in jobs(pipe, job["book_id"]) if j["id"] == job["id"])


def test_claim_with_nothing_to_give_is_204(pipe):
    assert _claim(pipe, "w-none", kinds=()).status_code == 204


def test_claim_of_an_unknown_kind_is_refused(pipe):
    assert _claim(pipe, "w-none", kinds=("no-such-kind",)).status_code == 422


def test_claim_heartbeat_complete(pipe, synth_book):
    r = _claim(pipe, "w-a")
    assert r.status_code == 200
    job = r.json()
    assert job["kind"] == "synth" and job["attempts"] >= 1
    assert {"text_key", "chapter", "idx", "first_sentence", "sentence_count"} <= set(job["payload"])

    b = pipe.post(f"/jobs/{job['id']}/heartbeat", json={"worker": "w-a", "lease_s": 120})
    assert b.status_code == 200 and b.json()["lease_until"] > job["lease_until"]
    assert pipe.post(f"/jobs/{job['id']}/heartbeat", json={"worker": "w-b"}).status_code == 409

    done = {"worker": "w-a", "result": {"segments": [{"position": 0, "audio_key": "x.m4a", "duration_ms": 900}]}}
    assert pipe.post(f"/jobs/{job['id']}/complete", json={**done, "worker": "w-b"}).status_code == 409
    bad = pipe.post(f"/jobs/{job['id']}/complete", json={"worker": "w-a", "result": {}})
    assert bad.status_code == 422                               # no segments: result refused
    assert _status(pipe, job)["status"] == "leased"             # and the job stays with its worker
    assert pipe.post(f"/jobs/{job['id']}/complete", json=done).status_code == 200
    assert _status(pipe, job)["status"] == "done"
    assert pipe.post(f"/jobs/{job['id']}/complete", json=done).status_code == 409


def test_third_failure_fails_the_job(pipe, synth_book):
    job = _claim(pipe, "w-f").json()
    for attempt in range(job["attempts"], 4):
        again = job if attempt == job["attempts"] else _claim(pipe, "w-f").json()
        assert again["id"] == job["id"]
        r = pipe.post(f"/jobs/{job['id']}/fail", json={"worker": "w-f", "error": f"boom {attempt}"})
        assert r.status_code == 200
        assert r.json()["status"] == ("failed" if attempt >= 3 else "queued")
        if attempt >= 3:
            break
    st = _status(pipe, job)
    assert st["status"] == "failed" and st["attempts"] == 3 and st["error"] == "boom 3"
    nxt = _claim(pipe, "w-f")
    assert nxt.status_code == 204 or nxt.json()["id"] != job["id"]
    if nxt.status_code == 200:                  # give it back for the other tests
        pipe.post(f"/jobs/{nxt.json()['id']}/fail", json={"worker": "w-f", "error": "released"})


def test_failure_without_retry_fails_at_once(pipe, synth_book):
    job = _claim(pipe, "w-n").json()
    r = pipe.post(f"/jobs/{job['id']}/fail",
                  json={"worker": "w-n", "error": "bad input", "code": "bad_file", "retry": False})
    assert r.json()["status"] == "failed"
    st = _status(pipe, job)
    assert st["status"] == "failed" and st["error_code"] == "bad_file"


def test_expired_lease_requeues_the_job(pipe, synth_book):
    job = _claim(pipe, "w-slow", lease_s=1).json()
    time.sleep(4)                               # lease 1 s + sweeper period 2 s
    assert pipe.post(f"/jobs/{job['id']}/heartbeat", json={"worker": "w-slow"}).status_code == 409
    assert pipe.post(f"/jobs/{job['id']}/complete",
                     json={"worker": "w-slow", "result": {"segments": []}}).status_code == 409
    again = _claim(pipe, "w-next").json()
    assert again["id"] == job["id"] and again["attempts"] == job["attempts"] + 1
    pipe.post(f"/jobs/{job['id']}/complete", json={"worker": "w-next", "result": {"segments": []}})


def test_two_workers_never_get_the_same_job(pipe, synth_book):
    a = _claim(pipe, "w-1").json()
    b = _claim(pipe, "w-2")
    assert b.status_code == 204 or b.json()["id"] != a["id"]
    for j, w in ((a, "w-1"), (b.json() if b.status_code == 200 else None, "w-2")):
        if j:
            pipe.post(f"/jobs/{j['id']}/fail", json={"worker": w, "error": "released"})
