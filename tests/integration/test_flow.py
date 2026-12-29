"""Upload → extract → analyse → annotate per chapter → manifest, through events and workers
(as-built.md §5, §8, §9). Needs the `extract` and `annotate` containers."""
import pytest

from tests.conftest import TEST_BOOK_SENTENCES
from tests.integration.conftest import jobs, set_voices, synth_jobs, upload, wait_for


def _manifest_when_annotated(lib, book_id):
    def ready():
        m = lib.get(f"/books/{book_id}/manifest").json()
        if m["book"]["status"] == "ready" and m["chapters"] and all(c["text_ready"] for c in m["chapters"]):
            return m
    return wait_for(ready, timeout=90, what="all chapters annotated")


@pytest.mark.parametrize("fmt", ["epub", "docx", "pdf"])
def test_test_book_reaches_the_manifest(lib, pipe, fmt, request):
    """The same book as EPUB, DOCX and PDF gives the same chapters and sentences."""
    book = upload(lib, request.getfixturevalue(f"test_{fmt}")).json()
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
    # D27: no synthesis until the user chose the voices
    assert not [j for j in js if j["kind"] == "synth"]
    assert set_voices(lib, book["id"]).status_code == 202
    synth = wait_for(lambda: len(s := synth_jobs(pipe, book["id"])) == 4 and s, what="synth jobs queued")
    assert sorted((j["priority"], j["status"]) for j in synth) == [
        (0, "queued"), (1000, "queued"), (1001, "queued"), (2000, "queued")]


def _failed(lib, book_id):
    return wait_for(lambda: (b := lib.get(f"/books/{book_id}").json())["status"] == "failed" and b,
                    timeout=90, what="book failed")


@pytest.mark.parametrize("fixture, code", [("broken_epub", "bad_file"), ("scan_pdf", "no_text_layer")])
def test_permanent_errors_fail_at_once_with_a_code(lib, pipe, fixture, code, request):
    book = upload(lib, request.getfixturevalue(fixture)).json()
    b = _failed(lib, book["id"])
    assert b["failure"] == {"stage": "extract", "code": code, "attempts": 1}
    (job,) = jobs(pipe, book["id"])
    assert job["kind"] == "extract" and job["status"] == "failed" and job["attempts"] == 1
    assert job["error_code"] == code
    assert lib.get(f"/books/{book['id']}/manifest").json()["chapters"] == []


def test_damaged_docx_is_a_bad_file(lib, tmp_path):
    p = tmp_path / "broken.docx"
    p.write_bytes(b"PK\x03\x04" + b"\0" * 64)
    assert _failed(lib, upload(lib, p).json()["id"])["failure"]["code"] == "bad_file"


def test_book_that_did_not_fail_has_no_failure(lib, test_epub):
    assert upload(lib, test_epub).json()["failure"] is None
