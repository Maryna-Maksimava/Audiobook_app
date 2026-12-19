"""Pure rules of the pipeline service: chunk cutting and job priority (as-built.md §8)."""
import pytest

from ab_pipeline.jobs import CHUNK_SENTENCES, cut_chunks, reading_order


def test_chunk_size_is_in_the_ba_range():
    assert 20 <= CHUNK_SENTENCES <= 50


@pytest.mark.parametrize("sentences, sizes", [(45, [30, 15]), (10, [10]), (30, [30]), (31, [30, 1]),
                                              (90, [30, 30, 30]), (0, [])])
def test_cut_chunks_sizes(sentences, sizes):
    assert [c["sentence_count"] for c in cut_chunks(4, sentences)] == sizes


def test_cut_chunks_fields_cover_every_sentence_once():
    chunks = cut_chunks(2, 71)
    assert [c["idx"] for c in chunks] == [0, 1, 2]
    assert all(c["chapter"] == 2 for c in chunks)
    covered = [i for c in chunks for i in range(c["first_sentence"], c["first_sentence"] + c["sentence_count"])]
    assert covered == list(range(71))


def test_reading_order_follows_the_book():
    order = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (12, 0)]
    prios = [reading_order(ch, idx) for ch, idx in order]
    assert prios == sorted(prios) and len(set(prios)) == len(prios)
    assert reading_order(3) == reading_order(3, 0)
