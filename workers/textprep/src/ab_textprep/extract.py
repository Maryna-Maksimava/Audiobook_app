"""extract worker. Job kind `extract`: uploaded file -> raw.json (chapters of paragraphs, no interpretation).

raw.json: {"version": 1, "title", "language", "chapters": [{"title", "paragraphs": [str]}]}
"""
import io
import json
import logging
import re

from ab_common import log, storage
from ab_common.worker import Worker

from . import epub

lg = logging.getLogger("extract")
CYR = re.compile(r"[а-яёА-ЯЁ]")
LAT = re.compile(r"[a-zA-Z]")


def guess_language(text: str) -> str:
    return "ru" if len(CYR.findall(text)) >= len(LAT.findall(text)) else "en"


def extract(job: dict) -> dict:
    p = job["payload"]
    store = storage.default()
    if p["file_type"] != "epub":
        raise NotImplementedError(f"extraction of {p['file_type']} is not written yet")
    doc = epub.extract(str(store.path(p["file_key"])))
    if not doc["chapters"]:
        raise ValueError("no text found in the file")
    sample = " ".join(par for ch in doc["chapters"][:3] for par in ch["paragraphs"][:20])
    language = doc["language"] if doc["language"] in ("ru", "en") else guess_language(sample)
    body = json.dumps({"version": 1, "title": doc["title"], "language": language, "chapters": doc["chapters"]},
                      ensure_ascii=False).encode()
    store.put(p["raw_key"], io.BytesIO(body))
    lg.info("book %s: %d chapters, %s", job["book_id"], len(doc["chapters"]), language)
    return {"raw_key": p["raw_key"], "title": doc["title"], "language": language,
            "chapters": [{"title": c["title"], "paragraphs": len(c["paragraphs"])} for c in doc["chapters"]]}


if __name__ == "__main__":
    log.setup("extract")
    Worker("extract", {"extract": extract}).run()
