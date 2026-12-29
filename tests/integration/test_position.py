"""Playback position (US-10) and "voice this sentence first" (segment.wanted). Phase 1: no tts worker runs,
so the synth jobs stay queued and their priorities can be read."""
import uuid

from tests.integration.conftest import guest, annotated, api, set_voices, synth_jobs, upload, wait_for


def test_position_is_saved_and_returned(lib, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    assert lib.get(f"/books/{book_id}").json()["position"] is None
    seg = lib.get(f"/books/{book_id}/chapters/1").json()["segments"][4]
    r1 = lib.get(f"/books/{book_id}")
    assert lib.put(f"/books/{book_id}/position", json={"segment_id": seg["id"], "offset_ms": 1200}).status_code == 204
    b = lib.get(f"/books/{book_id}").json()
    assert {k: b["position"][k] for k in ("chapter", "segment_id", "offset_ms")} == \
        {"chapter": 1, "segment_id": seg["id"], "offset_ms": 1200}
    assert b["position"]["updated_at"]
    assert next(x for x in lib.get("/books").json() if x["id"] == book_id)["position"]["chapter"] == 1
    # the position is part of the book's ETag, not of the chapter's (chapters stay cached while playing)
    assert lib.get(f"/books/{book_id}", headers={"If-None-Match": r1.headers["etag"]}).status_code == 200
    ch = lib.get(f"/books/{book_id}/chapters/1")
    lib.put(f"/books/{book_id}/position", json={"segment_id": seg["id"], "offset_ms": 1500})
    assert lib.get(f"/books/{book_id}/chapters/1", headers={"If-None-Match": ch.headers["etag"]}).status_code == 304


def test_position_must_be_in_the_book(lib, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    assert lib.put(f"/books/{book_id}/position", json={"segment_id": str(uuid.uuid4())}).status_code == 422
    assert lib.put(f"/books/{book_id}/position", json={"segment_id": str(uuid.uuid4()), "offset_ms": -1}).status_code == 422
    seg = lib.get(f"/books/{book_id}/chapters/0").json()["segments"][0]["id"]
    with api(guest()) as other:
        assert other.put(f"/books/{book_id}/position", json={"segment_id": seg}).status_code == 404
        assert other.post(f"/books/{book_id}/priority", json={"segment_id": seg}).status_code == 404


def test_wanted_sentence_moves_its_chunk_first(lib, pipe, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    set_voices(lib, book_id)
    wait_for(lambda: len(synth_jobs(pipe, book_id)) == 4, what="4 synth jobs")
    ch1 = lib.get(f"/books/{book_id}/chapters/1").json()["segments"]

    def prios():
        return [j["priority"] for j in synth_jobs(pipe, book_id)]
    assert prios() == [0, 1000, 1001, 2000]
    # a sentence in the second chunk of chapter 1: that chunk goes first, its first chunk stays
    assert lib.post(f"/books/{book_id}/priority", json={"segment_id": ch1[35]["id"]}).status_code == 202
    wait_for(lambda: sorted(prios()) == [-1000, 0, 1000, 2000], what="chunk 1 of chapter 1 first")
    # then the first sentence of chapter 1: both chunks of the chapter, in reading order, before everything
    lib.post(f"/books/{book_id}/priority", json={"segment_id": ch1[0]["id"]})
    wait_for(lambda: sorted(prios()) == [-2000, -1999, 0, 2000], what="chapter 1 first, in order")
    assert lib.post(f"/books/{book_id}/priority", json={"segment_id": str(uuid.uuid4())}).status_code == 422
