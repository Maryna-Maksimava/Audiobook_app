"""textprep worker. Job kind `extract`: uploaded file -> text.json (chapters, sentences).

text.json: {"version": 1, "title", "language", "chapters": [{"title", "sentences":
            [{"text", "paragraph", "is_dialogue"}]}]}
"""
import io
import json
import logging
import re

from razdel import sentenize

from ab_common import log, storage
from ab_common.worker import Worker

from . import epub

lg = logging.getLogger("textprep")
DASH = ("—", "–", "- ", "― ")          # Russian dialogue: the paragraph starts with a dash
QUOTE = ("\"", "“", "«", "„")          # English dialogue: the sentence starts with a quote
SPEAKABLE = re.compile(r"\w")
CYR = re.compile(r"[а-яёА-ЯЁ]")
LAT = re.compile(r"[a-zA-Z]")


def guess_language(text: str) -> str:
    return "ru" if len(CYR.findall(text)) >= len(LAT.findall(text)) else "en"


def to_sentences(paragraphs: list[str], language: str) -> list[dict]:
    out = []
    for n, par in enumerate(paragraphs):
        dash = par.startswith(DASH)
        for s in sentenize(par):
            t = s.text.strip()
            if SPEAKABLE.search(t):
                out.append({"text": t, "paragraph": n,
                            "is_dialogue": dash or (language == "en" and t.startswith(QUOTE))})
    return out


def extract(job: dict) -> dict:
    p = job["payload"]
    store = storage.default()
    if p["file_type"] != "epub":
        raise NotImplementedError(f"extraction of {p['file_type']} is not written yet")
    doc = epub.extract(str(store.path(p["file_key"])))
    sample = " ".join(par for ch in doc["chapters"][:3] for par in ch["paragraphs"][:20])
    language = doc["language"] if doc["language"] in ("ru", "en") else guess_language(sample)
    chapters = []
    for ch in doc["chapters"]:
        sents = to_sentences(ch["paragraphs"], language)
        if sents:
            chapters.append({"title": ch["title"], "sentences": sents})
    if not chapters:
        raise ValueError("no text found in the file")
    body = json.dumps({"version": 1, "title": doc["title"], "language": language, "chapters": chapters},
                      ensure_ascii=False).encode()
    store.put(p["text_key"], io.BytesIO(body))
    lg.info("book %s: %d chapters, %d sentences, %s", job["book_id"], len(chapters),
            sum(len(c["sentences"]) for c in chapters), language)
    return {"text_key": p["text_key"], "language": language, "title": doc["title"],
            "chapters": [{"sentences": len(c["sentences"])} for c in chapters]}


if __name__ == "__main__":
    log.setup("textprep")
    Worker("textprep", {"extract": extract}).run()
