"""annotate worker. Job kind `annotate`: one chapter of raw text -> sentences with labels.

This version is rules only (ANNOTATOR). The job contract is made for a later annotator that uses a small
LLM (ARCHITECTURE.md D25, section 12): it gets one chapter per job, in order, and `state_key`, a file it
may read and rewrite to carry knowledge (the characters met so far) to the next chapter.

text/<chapter>.json: {"version": 1, "chapter", "annotator", "sentences":
                      [{"text", "paragraph", "is_dialogue", "speaker", "emotion"}]}
speaker and emotion are null here: nothing in this version fills them.
"""
import io
import json
import logging
import re

from razdel import sentenize

from ab_common import log, storage
from ab_common.worker import Worker

lg = logging.getLogger("annotate")
ANNOTATOR = "rules-1"
DASH = ("—", "–", "- ", "― ")          # Russian dialogue: the paragraph starts with a dash
QUOTE = ("\"", "“", "«", "„")          # English dialogue: the sentence starts with a quote
SPEAKABLE = re.compile(r"\w")


def to_sentences(paragraphs: list[str], language: str) -> list[dict]:
    out = []
    for n, par in enumerate(paragraphs):
        dash = par.startswith(DASH)
        for s in sentenize(par):
            t = s.text.strip()
            if SPEAKABLE.search(t):
                out.append({"text": t, "paragraph": n,
                            "is_dialogue": dash or (language == "en" and t.startswith(QUOTE)),
                            "speaker": None, "emotion": None})
    return out


def annotate(job: dict) -> dict:
    p = job["payload"]
    store = storage.default()
    with store.open(p["raw_key"]) as f:
        chapter = json.load(f)["chapters"][p["chapter"]]
    sents = to_sentences(chapter["paragraphs"], p["language"])
    body = json.dumps({"version": 1, "chapter": p["chapter"], "annotator": ANNOTATOR, "sentences": sents},
                      ensure_ascii=False).encode()
    store.put(p["text_key"], io.BytesIO(body))
    lg.info("book %s chapter %d: %d sentences", job["book_id"], p["chapter"], len(sents))
    return {"text_key": p["text_key"], "sentences": len(sents)}


if __name__ == "__main__":
    log.setup("annotate")
    Worker("annotate", {"annotate": annotate}).run()
