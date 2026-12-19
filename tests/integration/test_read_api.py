"""Read side for the player (D28, web-api.md §4, §6): book with chapter summaries, one chapter per
request, ETag + If-None-Match -> 304."""
import uuid

import pytest

from tests.conftest import TEST_BOOK_SENTENCES
from tests.integration.conftest import api, upload, wait_for


@pytest.fixture
def annotated(lib, test_epub):
    """(book id, book answer) of the test book once all chapters are annotated."""
    book_id = upload(lib, test_epub).json()["id"]

    def done():
        b = lib.get(f"/books/{book_id}").json()
        return b if b["progress"]["chapters"] and b["progress"]["chapters_annotated"] == 3 else None
    return book_id, wait_for(done, timeout=90, what="annotated")


def test_upload_answer_has_the_full_shape(lib, test_epub):
    b = upload(lib, test_epub).json()
    assert b["version"] == 0 and b["voices"] is None and b["position"] is None and b["failure"] is None
    assert b["progress"] == {"chapters": 0, "chapters_annotated": 0, "segments": 0,
                             "segments_ready": 0, "segments_failed": 0}


def test_book_with_chapter_summaries(lib, annotated):
    book_id, b = annotated
    assert b["status"] == "ready" and b["language"] == "ru" and b["version"] >= 4   # extracted + 3 chapters
    assert b["progress"] == {"chapters": 3, "chapters_annotated": 3, "segments": sum(TEST_BOOK_SENTENCES),
                             "segments_ready": 0, "segments_failed": 0}
    assert [c["title"] for c in b["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]
    assert [c["segments"] for c in b["chapters"]] == TEST_BOOK_SENTENCES
    assert b["chapters"][1]["first_line"] == "Почтальон пришёл в четверг, когда его уже никто не ждал."
    assert all(c["text_ready"] and c["duration_ms"] is None for c in b["chapters"])


def test_book_etag_and_304(lib, annotated):
    book_id, b = annotated
    r = lib.get(f"/books/{book_id}")
    tag = r.headers["ETag"]
    assert tag == f'W/"{book_id}.{b["version"]}"'
    r2 = lib.get(f"/books/{book_id}", headers={"If-None-Match": tag})
    assert r2.status_code == 304 and r2.content == b"" and r2.headers["ETag"] == tag
    assert lib.get(f"/books/{book_id}", headers={"If-None-Match": 'W/"old"'}).status_code == 200


def test_one_chapter(lib, annotated):
    book_id, _ = annotated
    r = lib.get(f"/books/{book_id}/chapters/1")
    assert r.status_code == 200
    ch = r.json()
    assert ch["position"] == 1 and ch["title"] == "Письмо" and ch["text_ready"] is True
    assert len(ch["segments"]) == TEST_BOOK_SENTENCES[1]
    assert [s["position"] for s in ch["segments"]] == list(range(TEST_BOOK_SENTENCES[1]))
    s = next(s for s in ch["segments"] if s["text"] == "— Петровой Анне Сергеевне!")
    assert set(s) == {"id", "position", "paragraph", "text", "is_dialogue", "emotion", "audio", "failed"}
    assert s["is_dialogue"] is True and not ch["segments"][0]["is_dialogue"]
    assert s["audio"] is None and s["failed"] is False
    tag = r.headers["ETag"]
    assert lib.get(f"/books/{book_id}/chapters/1", headers={"If-None-Match": tag}).status_code == 304
    assert lib.get(f"/books/{book_id}/chapters/7").status_code == 404
    with api(uuid.uuid4()) as other:
        assert other.get(f"/books/{book_id}/chapters/1").status_code == 404


def test_etag_changes_while_the_book_is_prepared(lib, test_epub):
    book_id = upload(lib, test_epub).json()["id"]
    first = lib.get(f"/books/{book_id}").headers["ETag"]
    wait_for(lambda: lib.get(f"/books/{book_id}", headers={"If-None-Match": first}).status_code == 200,
             timeout=60, what="a change of the book")


def test_list_etag(lib, test_epub):
    upload(lib, test_epub)
    r = lib.get("/books")
    tag = r.headers["ETag"]
    wait_for(lambda: lib.get("/books", headers={"If-None-Match": (t := lib.get("/books").headers["ETag"])})
             .status_code == 304 and t, timeout=60, what="list stops changing")
    stable = lib.get("/books").headers["ETag"]
    upload(lib, test_epub)
    assert lib.get("/books", headers={"If-None-Match": stable}).status_code == 200
    assert tag
