"""Upload → extract → analyse → annotate per chapter → manifest, through events and workers
(as-built.md §5, §8, §9). Needs the `extract` and `annotate` containers."""
import pytest

from tests.conftest import TEST_BOOK_SENTENCES
from tests.integration.conftest import jobs, upload, wait_for


def _manifest_when_annotated(lib, book_id):
    def ready():
        m = lib.get(f"/books/{book_id}/manifest").json()
        if m["book"]["status"] == "ready" and m["chapters"] and all(c["text_ready"] for c in m["chapters"]):
            return m
    return wait_for(ready, timeout=90, what="all chapters annotated")


def test_test_book_reaches_the_manifest(lib, pipe, test_epub):
    book = upload(lib, test_epub).json()
    m = _manifest_when_annotated(lib, book["id"])

    assert m["book"]["language"] == "ru"
    assert [c["title"] for c in m["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]
    assert [c["position"] for c in m["chapters"]] == [0, 1, 2]
    assert [len(c["segments"]) for c in m["chapters"]] == TEST_BOOK_SENTENCES
    for ch in m["chapters"]:
        pos = [s["position"] for s in ch["segments"]]
        assert pos == list(range(len(pos)))
        assert all(s["audio"] is None and s["emotion"] is None for s in ch["segments"])
        paras = [s["paragraph"] for s in ch["segments"]]
        assert paras == sorted(paras)
    first = m["chapters"][1]["segments"][0]
    assert first["text"] == "Письмо" and first["is_dialogue"] is False
    assert any(s["is_dialogue"] for s in m["chapters"][1]["segments"])

    # Queue: one extract, one analyse, one annotate per chapter, synth per chunk of 30 sentences.
    def all_annotated():
        js = jobs(pipe, book["id"])
        return js if all(j["status"] == "done" for j in js if j["kind"] != "synth") else None
    js = wait_for(all_annotated, what="text jobs done")
    kinds = sorted(j["kind"] for j in js if j["kind"] != "synth")
    assert kinds == ["analyse", "annotate", "annotate", "annotate", "extract"]
    synth = sorted((j["priority"], j["status"]) for j in js if j["kind"] == "synth")
    assert synth == [(0, "queued"), (1000, "queued"), (1001, "queued"), (2000, "queued")]


def test_broken_epub_fails_after_three_attempts(lib, pipe, broken_epub):
    book = upload(lib, broken_epub).json()
    wait_for(lambda: lib.get(f"/books/{book['id']}").json()["status"] == "failed",
             timeout=90, what="book failed")
    (job,) = jobs(pipe, book["id"])
    assert job["kind"] == "extract" and job["status"] == "failed" and job["attempts"] == 3
    assert "KeyError" in job["error"]
    assert lib.get(f"/books/{book['id']}/manifest").json()["chapters"] == []


@pytest.mark.parametrize("ext, head", [("pdf", b"%PDF-1.4\n"), ("docx", b"PK\x03\x04")])
def test_pdf_and_docx_fail_until_extraction_exists(lib, pipe, tmp_path, ext, head):
    p = tmp_path / f"book.{ext}"
    p.write_bytes(head + b"\0" * 64)
    book = upload(lib, p).json()
    wait_for(lambda: lib.get(f"/books/{book['id']}").json()["status"] == "failed",
             timeout=90, what=f"{ext} book failed")
    assert "NotImplementedError" in jobs(pipe, book["id"])[0]["error"]
