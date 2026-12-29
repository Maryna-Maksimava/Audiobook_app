"""Audio end to end with the test tts worker (`tts-test`, tone adapter): second phase of `make test-int`.

upload -> text -> voices -> synth jobs -> audio files -> library -> player answers -> /audio through the gateway.
"""
import os
import pathlib

import pytest

from tests.conftest import TEST_BOOK_SENTENCES
from tests.integration.conftest import annotated, set_voices, synth_jobs, upload, wait_for

pytestmark = pytest.mark.tts
BLOBS = os.environ.get("AB_BLOBS")


@pytest.fixture
def voiced(lib, pipe, test_epub):
    """A test book with voices set and every synth job finished."""
    book_id = upload(lib, test_epub).json()["id"]
    annotated(lib, book_id)
    assert set_voices(lib, book_id).status_code == 202
    js = wait_for(lambda: (js := synth_jobs(pipe, book_id)) and len(js) == 4
                  and all(j["status"] == "done" for j in js) and js, timeout=120, what="synth jobs done")
    return book_id, js


def test_worker_writes_one_file_per_sentence(voiced):
    book_id, js = voiced
    assert all(j["attempts"] == 1 for j in js)
    if BLOBS:
        files = sorted(pathlib.Path(BLOBS, "books", book_id, "audio").glob("*/*.m4a"))
        assert len(files) == sum(TEST_BOOK_SENTENCES)
        assert all(f.read_bytes()[4:8] == b"ftyp" for f in files)
