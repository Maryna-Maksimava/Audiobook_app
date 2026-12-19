"""ab_common.storage: atomic write, size limit, key checks (as-built.md §6)."""
import io

import pytest

from ab_common.storage import Storage, TooLarge


@pytest.fixture
def store(tmp_path):
    return Storage(str(tmp_path / "blobs"))


def test_put_and_open_round_trip(store):
    n = store.put("books/b1/source.epub", io.BytesIO(b"abc" * 1000))
    assert n == 3000
    with store.open("books/b1/source.epub") as f:
        assert f.read() == b"abc" * 1000


def test_put_leaves_no_part_file(store):
    store.put("a/b.json", io.BytesIO(b"{}"))
    assert [p.name for p in store.path("a").iterdir()] == ["b.json"]


def test_too_large_leaves_nothing(store):
    with pytest.raises(TooLarge):
        store.put("a/big.bin", io.BytesIO(b"x" * 101), max_bytes=100)
    assert list(store.path("a").iterdir()) == []


def test_limit_is_inclusive(store):
    assert store.put("a/ok.bin", io.BytesIO(b"x" * 100), max_bytes=100) == 100


def test_put_replaces_existing(store):
    store.put("k", io.BytesIO(b"old"))
    store.put("k", io.BytesIO(b"new"))
    with store.open("k") as f:
        assert f.read() == b"new"


@pytest.mark.parametrize("key", ["../escape", "a/../../escape", "/etc/passwd"])
def test_key_outside_root_is_refused(store, key):
    with pytest.raises(ValueError):
        store.path(key)


def test_delete_and_delete_prefix(store):
    store.put("books/b1/source.epub", io.BytesIO(b"1"))
    store.put("books/b1/text/0000.json", io.BytesIO(b"2"))
    store.put("books/b2/source.epub", io.BytesIO(b"3"))
    store.delete("books/b1/source.epub")
    assert not store.path("books/b1/source.epub").exists()
    store.delete("books/b1/missing")          # no error for a missing key
    store.delete_prefix("books/b1")
    assert not store.path("books/b1").exists()
    assert store.path("books/b2/source.epub").exists()
