"""Shared fixtures. Unit tests need nothing running; integration tests are in tests/integration."""
import importlib.util
import pathlib
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


make_test_epub = _load_tool("make_test_epub")

# Sentences per chapter of tools/make_test_epub.py after razdel (as-built.md §9, checked 2026-12-05).
TEST_BOOK_SENTENCES = [29, 39, 12]


@pytest.fixture
def test_epub(tmp_path) -> pathlib.Path:
    """The project's Russian test book: 3 chapters with narration and dialogue."""
    out = tmp_path / "test-book.epub"
    make_test_epub.main(str(out))
    return out


@pytest.fixture
def broken_epub(tmp_path) -> pathlib.Path:
    """A ZIP that has the EPUB extension and signature but no EPUB content."""
    out = tmp_path / "broken.epub"
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("hello.txt", "not a book")
    return out
