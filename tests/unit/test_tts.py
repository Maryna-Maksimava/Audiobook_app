"""ab_tts: AAC encoding, voice and emotion per sentence, the synth handler with the tone adapter."""
import io
import json

import numpy as np
import pytest

from ab_common.storage import Storage
from ab_tts import adapters, encode
from ab_tts.worker import INSTRUCT, Synth, plan, runaway

PARAMS = {"model": "qwen3-tts-1.7b", "narrator": "ryan", "dialogue": "serena", "emotions": True}


def test_m4a_round_trip():
    rate = 24_000
    samples = 0.2 * np.sin(np.linspace(0, 2 * np.pi * 440, rate * 2)).astype(np.float32)
    data, ms = encode.to_m4a(samples, rate)
    assert data[4:8] == b"ftyp" and ms == 2000
    assert data.find(b"moov") < data.find(b"mdat")      # faststart: the index first
    assert abs(encode.duration_ms(data) - 2000) < 100
    assert len(data) < 2 * 64_000 / 8 * 1.3            # about 64 kbit/s
    with pytest.raises(ValueError):
        encode.to_m4a(np.zeros(0, dtype=np.float32), rate)


def test_voice_and_emotion_per_sentence():
    assert plan({"is_dialogue": True, "emotion": "joy"}, PARAMS) == ("serena", INSTRUCT["joy"])
    assert plan({"is_dialogue": False, "emotion": "neutral"}, PARAMS) == ("ryan", None)
    assert plan({"is_dialogue": True, "emotion": None}, {**PARAMS, "dialogue": None}) == ("ryan", None)
    assert plan({"is_dialogue": False, "emotion": "fear"}, {**PARAMS, "emotions": False}) == ("ryan", None)


def test_runaway_rule():
    assert not runaway(3000, "Короткая фраза.")             # 15 chars -> 1.5 s expected, up to 3.75 s
    assert runaway(4000, "Короткая фраза.")
    assert not runaway(20_000, "x" * 100)                     # 9 s expected, up to 22.5 s


def _job(store, sentences, first=0, count=None):
    store.put("books/b/text/0001.json", io.BytesIO(json.dumps({"sentences": sentences}).encode()))
    return {"book_id": "b", "payload": {
        "text_key": "books/b/text/0001.json", "chapter": 1, "idx": 0, "first_sentence": first,
        "sentence_count": count if count is not None else len(sentences) - first, "language": "ru",
        "profile": {"id": "p", "hash": "ab" * 32, "model": "qwen3-tts-1.7b", "params": PARAMS}}}


def _s(text, dialogue=False, emotion=None):
    return {"text": text, "paragraph": 0, "is_dialogue": dialogue, "emotion": emotion}


def test_chunk_becomes_one_file_per_sentence(tmp_path):
    store = Storage(tmp_path)
    job = _job(store, [_s("Первое."), _s("— Второе!", True), _s("Третье предложение подлиннее.")], first=1)
    r = Synth(adapters.Tone(), store)(job)
    assert [s["position"] for s in r["segments"]] == [1, 2]
    for s in r["segments"]:
        assert s["audio_key"] == f"books/b/audio/{'ab' * 8}/0001-{s['position']:05d}.m4a"
        with store.open(s["audio_key"]) as f:
            assert abs(encode.duration_ms(f.read()) - s["duration_ms"]) < 100
    assert r["segments"][1]["duration_ms"] > r["segments"][0]["duration_ms"]   # longer text, longer clip


def test_bad_sentences_fail_alone(tmp_path):
    store = Storage(tmp_path)
    job = _job(store, [_s("Хорошее."), _s("Плохое [[fail]]."), _s("Бесконечное [[runaway]].")])
    segs = Synth(adapters.Tone(), store)(job)["segments"]
    assert "audio_key" in segs[0]
    assert segs[1]["failed"] and "cannot read" in segs[1]["error"]
    assert segs[2]["failed"] and "runaway" in segs[2]["error"]


def test_chunk_with_no_voiced_sentence_fails(tmp_path):
    store = Storage(tmp_path)
    with pytest.raises(RuntimeError, match="no sentence"):
        Synth(adapters.Tone(), store)(_job(store, [_s("[[fail]]"), _s("[[fail]] тоже")]))


def test_adapter_by_name():
    assert isinstance(adapters.load("tone"), adapters.Tone)
    with pytest.raises(SystemExit):
        adapters.load("nope")


def test_sample_keys_and_qwen_token_cap():
    from ab_tts import samples
    assert samples.key("ryan") == "voices/qwen3-tts-1.7b/ryan.m4a"
    q = adapters.Qwen3.__new__(adapters.Qwen3)             # no model load: the cap is plain arithmetic
    text = "x" * 100                                         # the worker calls a clip > 22.5 s a runaway
    assert q.max_tokens(text) / adapters.Qwen3.TOKENS_PER_S > 22.5
    assert q.max_tokens(text) / adapters.Qwen3.TOKENS_PER_S < 30
    assert set(adapters.ADAPTERS) == {"tone", "qwen3"}
