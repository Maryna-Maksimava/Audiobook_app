"""tts worker. Job kind `synth`: one chunk (up to 30 sentences of a chapter) -> one audio file per sentence.

Sentence by sentence, not the chunk at once: long inputs make models skip or repeat text, and one file per
sentence gives the player the sentence timings for free (gpu_bench REPORT §2, Q6 and Q7).

For each sentence of the chunk:
1. voice: the dialogue voice for a dialogue sentence when the profile has one, else the narrator;
2. emotion hint: when the profile says `emotions` and the sentence has a label other than neutral;
3. synthesis through the adapter; a clip much longer than its text (a "runaway") or an error is tried once
   more, then the sentence is reported as failed and the chunk goes on;
4. AAC file `books/<book>/audio/<profile hash, 16 chars>/<chapter>-<position>.m4a`.

Result: `{"segments": [{"position", "audio_key", "duration_ms"} | {"position", "failed": true, "error"}]}`;
`position` is the sentence position inside the chapter. If no sentence of the chunk could be voiced, the
job fails instead (the model itself is broken; the queue retries it).
"""
import io
import json
import logging
import os

from ab_common import log, storage
from ab_common.worker import Worker

from . import adapters
from .encode import to_m4a

lg = logging.getLogger("tts")

# Qwen3-TTS 1.7B takes an instruction in English (gpu_bench `emotion` suite)
INSTRUCT = {
    "joy": "Speak in a happy, cheerful tone.",
    "sadness": "Speak in a sad, quiet tone.",
    "surprise": "Speak in a surprised tone.",
    "fear": "Speak in a frightened, tense tone.",
    "anger": "Speak in an angry tone.",
}
SECONDS_PER_CHAR = 0.09         # slow reading; a clip longer than RUNAWAY x this is not speech of the text
RUNAWAY = 2.5
MIN_EXPECTED_S = 1.5


def plan(sentence: dict, params: dict) -> tuple[str, str | None]:
    """(voice code, instruction) for one sentence in one render profile."""
    voice = params["dialogue"] if sentence.get("is_dialogue") and params.get("dialogue") else params["narrator"]
    emotion = sentence.get("emotion")
    instruct = INSTRUCT.get(emotion) if params.get("emotions") else None
    return voice, instruct


def runaway(duration_ms: int, text: str) -> bool:
    expected = max(MIN_EXPECTED_S, SECONDS_PER_CHAR * len(text))
    return duration_ms / 1000 > RUNAWAY * expected


class Synth:
    def __init__(self, adapter: adapters.Adapter, store: storage.Storage | None = None):
        self.adapter = adapter
        self.store = store

    def one(self, text: str, language: str, voice: str, instruct: str | None) -> tuple[bytes, int]:
        """Two tries; raises with the reason of the last one."""
        reason = None
        for _ in range(2):
            try:
                samples, rate = self.adapter.synth(text, language, voice, instruct)
                data, ms = to_m4a(samples, rate)
            except Exception as e:      # one bad sentence must not stop the chunk
                reason = f"{type(e).__name__}: {e}"
                continue
            if runaway(ms, text):
                reason = f"runaway clip: {ms} ms for {len(text)} characters"
                continue
            return data, ms
        raise RuntimeError(reason)

    def __call__(self, job: dict) -> dict:
        p = job["payload"]
        store = self.store or storage.default()
        params, digest = p["profile"]["params"], p["profile"]["hash"]
        with store.open(p["text_key"]) as f:
            sentences = json.load(f)["sentences"]
        first, count = p["first_sentence"], p["sentence_count"]
        out, failed = [], 0
        for pos in range(first, first + count):
            s = sentences[pos]
            voice, instruct = plan(s, params)
            try:
                data, ms = self.one(s["text"], p["language"], voice, instruct)
            except RuntimeError as e:
                lg.warning("chapter %d sentence %d failed: %s", p["chapter"], pos, e)
                out.append({"position": pos, "failed": True, "error": str(e)[:200]})
                failed += 1
                continue
            key = f"books/{job['book_id']}/audio/{digest[:16]}/{p['chapter']:04d}-{pos:05d}.m4a"
            store.put(key, io.BytesIO(data))
            out.append({"position": pos, "audio_key": key, "duration_ms": ms})
        if failed == count:
            raise RuntimeError(f"no sentence of the chunk could be voiced; last: {out[-1]['error']}")
        lg.info("book %s chapter %d chunk %d: %d sentences, %d failed (%s)",
                job["book_id"], p["chapter"], p["idx"], count, failed, self.adapter.name)
        return {"segments": out}


def main() -> None:
    log.setup("tts")
    adapter = adapters.load()
    # the model codes this worker takes jobs for (tts_model.code); the tone adapter in the test stack
    # stands in for the model of the seeded voices
    models = [m for m in os.environ.get("TTS_MODELS", "qwen3-tts-1.7b").split(",") if m]
    lease = int(os.environ.get("TTS_LEASE_S", "120"))
    Worker("tts", {"synth": Synth(adapter)}, models=tuple(models), lease_s=lease).run()


if __name__ == "__main__":
    main()
