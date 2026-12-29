"""DELETE /books/{id}: rows, files and unfinished jobs go (web-api.md §4, BookFailed screen)."""
import os
import pathlib
import uuid

from tests.integration.conftest import annotated, api, jobs, set_voices, upload, wait_for

# host directory of the stack's file storage; set by `make test-int`. Unset: file checks are skipped.
BLOBS = os.environ.get("AB_BLOBS")


def _files(book_id: str) -> pathlib.Path | None:
    return pathlib.Path(BLOBS) / "books" / book_id if BLOBS else None


def test_delete_a_prepared_book(lib, pipe, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    assert set_voices(lib, book_id).status_code == 202
    js = wait_for(lambda: (js := jobs(pipe, book_id)) and any(j["kind"] == "synth" for j in js) and js,
                  timeout=90, what="synth jobs queued")
    assert any(j["status"] == "queued" for j in js)
    if (d := _files(book_id)) is not None:
        assert (d / "source.epub").exists() and (d / "raw.json").exists()

    r = lib.delete(f"/books/{book_id}")
    assert r.status_code == 204 and r.content == b""
    assert lib.get(f"/books/{book_id}").status_code == 404
    assert lib.get(f"/books/{book_id}/chapters/0").status_code == 404
    assert book_id not in [b["id"] for b in lib.get("/books").json()]
    if d is not None:
        assert not d.exists()

    # pipeline got book.deleted: nothing of this book is left in the queue
    def cancelled():
        js = jobs(pipe, book_id)
        return js if not any(j["status"] in ("queued", "leased") for j in js) else None
    js = wait_for(cancelled, timeout=30, what="jobs cancelled")
    assert {j["status"] for j in js if j["kind"] == "synth"} == {"cancelled"}
    assert {j["status"] for j in js if j["kind"] != "synth"} == {"done"}
    assert lib.delete(f"/books/{book_id}").status_code == 404     # second time


def test_delete_right_after_upload(lib, pipe, test_epub):
    """Deleted while extraction may still run: no job of the book is left queued or leased."""
    book_id = upload(lib, test_epub).json()["id"]
    assert lib.delete(f"/books/{book_id}").status_code == 204
    wait_for(lambda: jobs(pipe, book_id) and not any(j["status"] in ("queued", "leased")
                                                     for j in jobs(pipe, book_id)),
             timeout=30, what="no open jobs")
    assert lib.get(f"/books/{book_id}").status_code == 404


def test_other_user_cannot_delete(lib, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    with api(uuid.uuid4()) as other:
        assert other.delete(f"/books/{book_id}").status_code == 404
    assert lib.get(f"/books/{book_id}").status_code == 200
