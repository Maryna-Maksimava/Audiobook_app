"""extract and annotate worker handlers (as-built.md §9), run against a temporary storage directory."""
import io
import json

import pytest

from ab_common import storage
from ab_textprep import annotate, extract
from ab_textprep.emotion_rules import LABELS as EMOTIONS
from ab_textprep.errors import BadFile, NoTextLayer, NotSupported
from tests.conftest import TEST_BOOK_SENTENCES


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = storage.Storage(str(tmp_path / "blobs"))
    monkeypatch.setattr(storage, "_default", s)
    return s


def _read(store, key):
    with store.open(key) as f:
        return json.load(f)


@pytest.mark.parametrize("text, lang", [("Привет, мир", "ru"), ("Hello world", "en"),
                                        ("Глава первая. Chapter", "ru"), ("Глава. Chapter one", "en"), ("", "ru")])
def test_guess_language(text, lang):
    assert extract.guess_language(text) == lang


def test_russian_dialogue_flags_whole_paragraph():
    s = annotate.to_sentences(["Он ушёл. Было тихо.", "— Ты где? — спросила она. Никто не ответил."], "ru")
    assert [(x["paragraph"], x["is_dialogue"]) for x in s] == [(0, False), (0, False), (1, True), (1, True)]
    assert s[2]["text"] == "— Ты где? — спросила она."
    assert all(x["speaker"] is None and x["emotion"] is None for x in s)


def test_english_dialogue_by_quote_and_dash_ignored():
    s = annotate.to_sentences(["“Come here,” he said. She did not move.", "— Not dialogue in English? Yes."], "en")
    assert [x["is_dialogue"] for x in s] == [True, False, True, True]


def test_unspeakable_fragments_are_dropped():
    s = annotate.to_sentences(["* * *", "…", "Текст."], "ru")
    assert [x["text"] for x in s] == ["Текст."]


def _upload(store, path, key="books/b/source.epub"):
    with open(path, "rb") as f:
        store.put(key, f)
    return key


@pytest.mark.parametrize("fmt", ["epub", "docx", "pdf"])
def test_full_text_preparation_of_test_book(store, fmt, request):
    """The same book in the three formats gives the same chapters and sentences."""
    path = request.getfixturevalue(f"test_{fmt}")
    key = _upload(store, path, f"books/b/source.{fmt}")
    raw_key, ctx_key = "books/b/raw.json", "books/b/context.json"

    r = extract.extract({"book_id": "b", "payload": {"file_key": key, "file_type": fmt, "raw_key": raw_key}})
    assert r["language"] == "ru" and r["title"] == "До первого снега"
    assert [c["title"] for c in r["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]
    assert _read(store, raw_key)["version"] == 1

    r = annotate.analyse({"book_id": "b", "payload": {"raw_key": raw_key, "context_key": ctx_key}})
    ctx = _read(store, ctx_key)
    assert r == {"context_key": ctx_key, "characters": 0}
    assert ctx["language"] == "ru" and ctx["characters"] == [] and ctx["analyser"] == annotate.ANNOTATOR

    counts = []
    for n in range(3):
        text_key = f"books/b/text/{n:04d}.json"
        r = annotate.annotate({"book_id": "b", "payload": {"raw_key": raw_key, "context_key": ctx_key,
                                                           "chapter": n, "text_key": text_key}})
        doc = _read(store, text_key)
        assert r["sentences"] == len(doc["sentences"]) and r["context_delta"] is None
        assert doc["chapter"] == n
        assert all(s["emotion"] in EMOTIONS for s in doc["sentences"])     # rules here: no model in unit tests
        assert doc["annotator"].startswith(annotate.ANNOTATOR + "+emotion:")
        counts.append(r["sentences"])
    assert counts == TEST_BOOK_SENTENCES
    last = _read(store, "books/b/text/0002.json")["sentences"]
    assert any(s["is_dialogue"] for s in last) and not last[0]["is_dialogue"]


def _extract(store, key, ftype):
    return extract.extract({"book_id": "b", "payload": {"file_key": key, "file_type": ftype,
                                                        "raw_key": "books/b/raw.json"}})


def test_unknown_type_is_not_supported(store):
    store.put("books/b/source.odt", io.BytesIO(b"x"))
    with pytest.raises(NotSupported) as e:
        _extract(store, "books/b/source.odt", "odt")
    assert e.value.code == "type_not_supported" and e.value.retry is False


def test_broken_epub_is_a_bad_file(store, broken_epub):
    with pytest.raises(BadFile) as e:
        _extract(store, _upload(store, broken_epub), "epub")
    assert e.value.code == "bad_file" and e.value.retry is False


@pytest.mark.parametrize("ftype, content", [("pdf", b"%PDF-1.4 then nothing"), ("docx", b"PK\x03\x04 broken"),
                                            ("epub", b"PK\x03\x04 broken")])
def test_damaged_files_are_bad_files(store, ftype, content):
    store.put(f"books/b/source.{ftype}", io.BytesIO(content))
    with pytest.raises(BadFile):
        _extract(store, f"books/b/source.{ftype}", ftype)


def test_scanned_pdf_has_no_text_layer(store, scan_pdf):
    with pytest.raises(NoTextLayer) as e:
        _extract(store, _upload(store, scan_pdf, "books/b/source.pdf"), "pdf")
    assert e.value.code == "no_text_layer" and e.value.retry is False
