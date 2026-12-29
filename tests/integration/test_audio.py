"""Audio end to end with the test tts worker (`tts-test`, tone adapter): second phase of `make test-int`.

upload -> text -> voices -> synth jobs -> audio files -> library -> player answers -> /audio through the gateway.
"""
import os
import pathlib
import uuid

import httpx
import pytest

from tests.conftest import TEST_BOOK_SENTENCES
from tests.integration.conftest import GATEWAY, SERENA, annotated, set_voices, synth_jobs, upload, wait_for

pytestmark = pytest.mark.tts
BLOBS = os.environ.get("AB_BLOBS")


@pytest.fixture
def voiced(lib, pipe, test_epub):
    """A test book with voices set and every synth job finished."""
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    assert set_voices(lib, book_id).status_code == 202
    js = wait_for(lambda: (js := synth_jobs(pipe, book_id)) and len(js) == 4
                  and all(j["status"] == "done" for j in js) and js, timeout=120, what="synth jobs done")
    return book_id, js


def test_worker_writes_one_file_per_sentence(voiced):
    book_id, js = voiced
    assert all(j["attempts"] == 1 for j in js)
    if BLOBS:
        files = sorted(pathlib.Path(BLOBS, "books", book_id, "audio").glob("*/*.m4a"))
        assert len(files) == sum(TEST_BOOK_SENTENCES)
        assert all(f.read_bytes()[4:8] == b"ftyp" for f in files)


def _ready(lib, book_id, n=sum(TEST_BOOK_SENTENCES)):
    return wait_for(lambda: (b := lib.get(f"/books/{book_id}").json())["progress"]["segments_ready"] == n and b,
                    timeout=60, what=f"{n} sentences with audio")


def test_progress_and_chapter_answer_carry_the_audio(lib, voiced):
    book_id, _ = voiced
    b = _ready(lib, book_id)
    assert b["progress"]["segments_failed"] == 0
    assert all(c["segments_ready"] == c["segments"] and c["duration_ms"] > 0 for c in b["chapters"])
    ch = lib.get(f"/books/{book_id}/chapters/0").json()
    assert all(s["audio"] and s["audio"]["duration_ms"] >= 400 and not s["failed"] for s in ch["segments"])
    assert sum(s["audio"]["duration_ms"] for s in ch["segments"]) == b["chapters"][0]["duration_ms"]
    url = ch["segments"][0]["audio"]["url"]
    assert url.startswith(f"/api/library/audio/{ch['segments'][0]['id']}?p=")


def test_audio_through_the_gateway(lib, voiced):
    """library checks the owner, nginx sends the file (X-Accel-Redirect), Range works for seeking."""
    book_id, _ = voiced
    _ready(lib, book_id)
    seg = lib.get(f"/books/{book_id}/chapters/1").json()["segments"][3]
    with httpx.Client(base_url=GATEWAY, headers=lib.headers, timeout=10) as h:
        r = h.get(seg["audio"]["url"])
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mp4"
        assert r.content[4:8] == b"ftyp" and "x-accel-redirect" not in r.headers
        assert "immutable" in r.headers.get("cache-control", "")
        part = h.get(seg["audio"]["url"], headers={"Range": "bytes=0-99"})
        assert part.status_code == 206 and len(part.content) == 100
        assert h.get(f"/api/library/audio/{seg['id']}").status_code == 200       # without p
    with httpx.Client(base_url=GATEWAY, headers={"X-User-Id": str(uuid.uuid4())}, timeout=10) as other:
        assert other.get(seg["audio"]["url"]).status_code == 404
    assert httpx.get(f"{GATEWAY}/_blobs/books/{book_id}/raw.json").status_code == 404   # internal only


def test_voice_switch_keeps_old_audio_before_the_switch(lib, pipe, voiced):
    book_id, _ = voiced
    _ready(lib, book_id)
    before = {c: lib.get(f"/books/{book_id}/chapters/{c}").json()["segments"] for c in range(3)}
    start = before[1][0]["id"]
    assert set_voices(lib, book_id, SERENA, from_segment=start).status_code == 202
    wait_for(lambda: sum(j["status"] == "done" for j in synth_jobs(pipe, book_id)) == 7, timeout=120,
             what="chapters 1 and 2 voiced again")

    def switched():
        segs = lib.get(f"/books/{book_id}/chapters/2").json()["segments"]
        return all(s["audio"]["url"] != o["audio"]["url"] for s, o in zip(segs, before[2])) and segs
    wait_for(switched, timeout=30, what="new audio in chapter 2")
    ch0 = lib.get(f"/books/{book_id}/chapters/0").json()["segments"]
    assert [s["audio"]["url"] for s in ch0] == [s["audio"]["url"] for s in before[0]]   # old voice kept
    assert lib.get(f"/books/{book_id}").json()["progress"]["segments_ready"] == sum(TEST_BOOK_SENTENCES)


def test_failed_sentence_is_marked(lib, pipe, tmp_path):
    """A sentence the model cannot read fails alone; the player skips it."""
    from tests.conftest import make_test_epub
    chapters = [("Глава", ["Первое предложение.", "Второе [[fail]] предложение.", "Третье предложение."])]
    path = tmp_path / "fail.epub"
    make_test_epub.main(str(path), chapters=chapters)
    book_id = upload(lib, path).json()["id"]
    annotated(lib, book_id, chapters=1)
    set_voices(lib, book_id)
    b = wait_for(lambda: (b := lib.get(f"/books/{book_id}").json())["progress"]["segments_failed"] == 1 and b,
                 timeout=60, what="one failed sentence")
    assert b["progress"]["segments_ready"] == 3       # title + 2 good sentences
    segs = lib.get(f"/books/{book_id}/chapters/0").json()["segments"]
    bad = next(s for s in segs if "[[fail]]" in s["text"])
    assert bad["failed"] is True and bad["audio"] is None
    assert b["chapters"][0]["duration_ms"] is None    # not every sentence has audio
