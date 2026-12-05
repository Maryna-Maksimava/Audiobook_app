"""annotate worker: text analysis. Two job kinds, both rules only in this version (ANNOTATOR).

`analyse`  once per book: raw text -> context.json, what holds for the whole book and every chapter job
           needs. Later (ARCHITECTURE.md section 12): the characters and their traits, found by an LLM,
           i.e. the shared part of the prompt. Now: language and an empty character list.
`annotate` once per chapter, chapters in parallel: raw text + context -> sentences with labels.
           A chapter job may find something the context lacks (a new character): it reports it in the
           result as `context_delta`. Nothing merges deltas yet.

context.json:         {"version": 1, "analyser", "title", "language", "characters": []}
text/<chapter>.json:  {"version": 1, "chapter", "annotator", "sentences":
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


def analyse(job: dict) -> dict:
    p = job["payload"]
    store = storage.default()
    with store.open(p["raw_key"]) as f:
        raw = json.load(f)
    body = json.dumps({"version": 1, "analyser": ANNOTATOR, "title": raw["title"], "language": raw["language"],
                       "characters": []}, ensure_ascii=False).encode()
    store.put(p["context_key"], io.BytesIO(body))
    lg.info("book %s: context written, 0 characters", job["book_id"])
    return {"context_key": p["context_key"], "characters": 0}


def annotate(job: dict) -> dict:
    p = job["payload"]
    store = storage.default()
    with store.open(p["context_key"]) as f:
        context = json.load(f)
    with store.open(p["raw_key"]) as f:
        chapter = json.load(f)["chapters"][p["chapter"]]
    sents = to_sentences(chapter["paragraphs"], context["language"])
    body = json.dumps({"version": 1, "chapter": p["chapter"], "annotator": ANNOTATOR, "sentences": sents},
                      ensure_ascii=False).encode()
    store.put(p["text_key"], io.BytesIO(body))
    lg.info("book %s chapter %d: %d sentences", job["book_id"], p["chapter"], len(sents))
    return {"text_key": p["text_key"], "sentences": len(sents), "context_delta": None}


if __name__ == "__main__":
    log.setup("annotate")
    Worker("annotate", {"analyse": analyse, "annotate": annotate}).run()
