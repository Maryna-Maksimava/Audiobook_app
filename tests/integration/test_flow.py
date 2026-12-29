"""Upload → extract → analyse → annotate per chapter → book and chapter answers, through events and workers
(as-built.md §5, §8, §9). Needs the `extract` and `annotate` containers."""
import pytest

from tests.conftest import TEST_BOOK_SENTENCES

EMOTIONS = {"joy", "sadness", "surprise", "fear", "anger", "neutral"}
from tests.integration.conftest import jobs, set_voices, synth_jobs, upload, wait_for


def _text_when_annotated(lib, book_id):
    """The book answer plus every chapter with its sentences, once all chapters are annotated."""
    def ready():
        b = lib.get(f"/books/{book_id}").json()
        if b["status"] == "ready" and b["chapters"] and all(c["text_ready"] for c in b["chapters"]):
            return b
    b = wait_for(ready, timeout=90, what="all chapters annotated")
    return b, [lib.get(f"/books/{book_id}/chapters/{c['position']}").json() for c in b["chapters"]]


@pytest.mark.parametrize("fmt", ["epub", "docx", "pdf"])
def test_test_book_reaches_the_reader(lib, pipe, fmt, request):
    """The same book as EPUB, DOCX and PDF gives the same chapters and sentences."""
    book = upload(lib, request.getfixturevalue(f"test_{fmt}")).json()
    b, chapters = _text_when_annotated(lib, book["id"])

    assert b["language"] == "ru"
    assert [c["title"] for c in chapters] == ["Деревня у реки", "Письмо", "Первый снег"]
    assert [c["position"] for c in chapters] == [0, 1, 2]
    assert [len(c["segments"]) for c in chapters] == TEST_BOOK_SENTENCES
    assert [c["segments"] for c in b["chapters"]] == TEST_BOOK_SENTENCES
    for ch in chapters:
        pos = [s["position"] for s in ch["segments"]]
        assert pos == list(range(len(pos)))
        # every sentence has an emotion: from the trained model when data/models has it, else the rules
        assert all(s["audio"] is None and s["emotion"] in EMOTIONS for s in ch["segments"])
        paras = [s["paragraph"] for s in ch["segments"]]
        assert paras == sorted(paras)
    first = chapters[1]["segments"][0]
    assert first["text"] == "Письмо" and first["is_dialogue"] is False
    assert any(s["is_dialogue"] for s in chapters[1]["segments"])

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
    assert lib.get(f"/books/{book['id']}").json()["chapters"] == []


def test_damaged_docx_is_a_bad_file(lib, tmp_path):
    p = tmp_path / "broken.docx"
    p.write_bytes(b"PK\x03\x04" + b"\0" * 64)
    assert _failed(lib, upload(lib, p).json()["id"])["failure"]["code"] == "bad_file"


def test_book_that_did_not_fail_has_no_failure(lib, test_epub):
    assert upload(lib, test_epub).json()["failure"] is None
