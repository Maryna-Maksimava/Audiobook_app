"""Upload checks and per-user access in `library` (as-built.md §4; BA US-02, US-03, NFR-4, NFR-5)."""
import uuid

import pytest

from tests.integration.conftest import api, upload


def _count(c):
    r = c.get("/books")
    assert r.status_code == 200
    return len(r.json())


def test_accepted_upload_is_listed_only_for_its_owner(lib, test_epub):
    r = upload(lib, test_epub, "Моя книга.epub")
    assert r.status_code == 201, r.text
    book = r.json()
    assert book["title"] == "Моя книга" and book["file_type"] == "epub"
    assert book["file_size"] == test_epub.stat().st_size
    assert book["status"] in ("uploaded", "ready")
    assert book["id"] in [b["id"] for b in lib.get("/books").json()]
    assert lib.get(f"/books/{book['id']}").json()["id"] == book["id"]

    with api(uuid.uuid4()) as other:
        assert book["id"] not in [b["id"] for b in other.get("/books").json()]
        assert other.get(f"/books/{book['id']}").status_code == 404
        assert other.get(f"/books/{book['id']}/chapters/0").status_code == 404


@pytest.mark.parametrize("name, content", [
    ("notes.txt", b"plain text"),              # extension not allowed
    ("book", b"%PDF-1.4 no extension"),
    ("fake.pdf", b"PK\x03\x04 a zip, not a pdf"),   # signature does not match the extension
    ("fake.epub", b"%PDF-1.4"),
    ("fake.docx", b"hello"),
])
def test_wrong_type_is_rejected_and_nothing_stored(lib, tmp_path, name, content):
    p = tmp_path / "f"
    p.write_bytes(content)
    before = _count(lib)
    r = upload(lib, p, name)
    assert r.status_code == 415, r.text
    assert _count(lib) == before


def test_file_over_100_mb_is_rejected(lib, tmp_path):
    p = tmp_path / "big.pdf"
    with open(p, "wb") as f:
        f.write(b"%PDF-1.4\n")
        f.seek(100 * 1024 * 1024)
        f.write(b"\n")                          # 100 MB + 10 bytes
    before = _count(lib)
    r = upload(lib, p)
    assert r.status_code == 413, r.text
    assert _count(lib) == before


def test_missing_user_header_is_rejected(test_epub):
    with api(None) as anon:
        assert upload(anon, test_epub).status_code == 422
        assert anon.get("/books").status_code == 422


def test_unknown_book_is_404(lib):
    assert lib.get(f"/books/{uuid.uuid4()}").status_code == 404
    assert lib.get("/books/not-a-uuid").status_code == 422
