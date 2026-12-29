"""Voice catalogue, choosing the voices, and the voice switch (D27, web-api.md §4, §5).

Runs before the `tts` worker starts (`make test-int`), so synth jobs stay queued and their statuses show
what `pipeline` did with them.
"""
import os
import pathlib
import uuid

import httpx
import numpy as np
import pytest

from tests.integration.conftest import (GATEWAY, MODEL, RYAN, SERENA, annotated, api, set_voices, synth_jobs, upload,
                                        wait_for)


def test_catalogue(lib):
    voices = lib.get("/voices", params={"language": "ru"}).json()
    assert [(v["id"], v["name"], v["model"], v["class"]) for v in voices] == [
        (RYAN, "Райан", MODEL, "expressive"), (SERENA, "Серена", MODEL, "expressive")]
    assert all(v["languages"] == ["en", "ru"] and v["emotions"] and v["sample_url"] is None for v in voices)
    assert lib.get(f"/voices/{RYAN}/sample").status_code == 404       # no samples made yet
    (credit,) = lib.get("/credits").json()
    assert credit["licence"] == "Apache-2.0" and "Qwen3-TTS" in credit["attribution"]


BLOBS = os.environ.get("AB_BLOBS")


@pytest.mark.skipif(not BLOBS, reason="needs AB_BLOBS (the blob folder of the test stack)")
def test_sample_offered_once_its_file_exists(lib):
    """`make voice-samples` writes voices/<model>/<voice>.m4a; library then offers it (US-08)."""
    from ab_tts.encode import to_m4a
    data, _ = to_m4a(0.1 * np.sin(np.linspace(0, 2 * np.pi * 300, 24_000)).astype(np.float32), 24_000)
    f = pathlib.Path(BLOBS) / "voices" / MODEL / "serena.m4a"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    try:
        urls = {v["id"]: v["sample_url"] for v in lib.get("/voices").json()}
        assert urls[RYAN] is None and urls[SERENA] == f"/api/library/voices/{SERENA}/sample"
        r = httpx.get(GATEWAY + urls[SERENA], timeout=30)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mp4" and r.content == data
    finally:
        f.unlink()
    assert lib.get(f"/voices/{SERENA}/sample").status_code == 404


@pytest.fixture
def book(lib, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    return book_id


def _queued_by_voice(pipe, book_id):
    """{(chapter priority, status)} of synth jobs, as a sorted list."""
    return sorted((j["priority"], j["status"]) for j in synth_jobs(pipe, book_id))


def test_choose_voices_starts_synthesis(lib, pipe, book):
    before = lib.get(f"/books/{book}").json()
    assert before["voices"] is None and not synth_jobs(pipe, book)
    r = set_voices(lib, book, RYAN, SERENA, emotions=False)
    assert r.status_code == 202
    b = r.json()
    assert b["voices"] == {"narrator": RYAN, "dialogue": SERENA, "emotions": False}
    assert b["version"] > before["version"]
    wait_for(lambda: len(synth_jobs(pipe, book)) == 4, what="synth jobs")
    # same voices again: nothing changes
    assert set_voices(lib, book, RYAN, SERENA, emotions=False).status_code == 202
    assert _queued_by_voice(pipe, book) == [(0, "queued"), (1000, "queued"), (1001, "queued"), (2000, "queued")]


def test_voice_switch_from_a_sentence(lib, pipe, book):
    set_voices(lib, book, RYAN)
    wait_for(lambda: len(synth_jobs(pipe, book)) == 4, what="synth jobs")
    sentence = lib.get(f"/books/{book}/chapters/1").json()["segments"][5]["id"]

    # chapter 1 from sentence 5 on: chunks (1, 0), (1, 1), (2, 0) are voiced again; (0, 0) stays
    assert set_voices(lib, book, SERENA, from_segment=sentence).status_code == 202
    want = [(0, "queued"), (1000, "cancelled"), (1000, "queued"), (1001, "cancelled"), (1001, "queued"),
            (2000, "cancelled"), (2000, "queued")]
    wait_for(lambda: _queued_by_voice(pipe, book) == want, what="switch to Serena")

    # back to Ryan for the whole book: Serena's queued jobs go, chapter 0 keeps its Ryan job
    assert set_voices(lib, book, RYAN).status_code == 202
    want = [(0, "queued"), (1000, "cancelled"), (1000, "cancelled"), (1000, "queued"),
            (1001, "cancelled"), (1001, "cancelled"), (1001, "queued"),
            (2000, "cancelled"), (2000, "cancelled"), (2000, "queued")]
    wait_for(lambda: _queued_by_voice(pipe, book) == want, what="switch back to Ryan")


def test_voices_set_before_annotation_finished(lib, pipe, test_epub):
    """Chunks that appear after the voices were set get their jobs when the chapter is annotated."""
    book_id = upload(lib, test_epub).json()["id"]
    wait_for(lambda: lib.get(f"/books/{book_id}").json()["language"], what="text extracted")
    assert set_voices(lib, book_id).status_code == 202
    wait_for(lambda: len(synth_jobs(pipe, book_id)) == 4, timeout=90, what="synth jobs of all chapters")


def test_refused_choices(lib, book, test_epub, tmp_path):
    assert set_voices(lib, book, 999).status_code == 422
    assert set_voices(lib, book, RYAN, 999).status_code == 422
    other = upload(lib, test_epub).json()["id"]
    annotated(lib, other)
    foreign = lib.get(f"/books/{other}/chapters/0").json()["segments"][0]["id"]
    assert set_voices(lib, book, RYAN, from_segment=foreign).status_code == 422
    with api(uuid.uuid4()) as stranger:
        assert set_voices(stranger, book).status_code == 404
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"PK\x03\x04" + b"\0" * 64)
    failed = upload(lib, broken).json()["id"]
    wait_for(lambda: lib.get(f"/books/{failed}").json()["status"] == "failed", what="failed")
    assert set_voices(lib, failed).status_code == 409
