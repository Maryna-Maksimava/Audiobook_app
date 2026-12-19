"""extract worker. Job kind `extract`: uploaded file -> raw.json (chapters of paragraphs, no interpretation).

raw.json: {"version": 1, "title", "language", "chapters": [{"title", "paragraphs": [str]}]}
One reader per file type (`epub.py`, `pdf.py`, `docx.py`), all with the same output.
"""
import io
import json
import logging
import re
import xml.etree.ElementTree as ET
import zipfile

from ab_common import log, storage
from ab_common.worker import Worker

from . import docx, epub, pdf
from .errors import BadFile, NotSupported

lg = logging.getLogger("extract")
CYR = re.compile(r"[а-яёА-ЯЁ]")
LAT = re.compile(r"[a-zA-Z]")


def guess_language(text: str) -> str:
    return "ru" if len(CYR.findall(text)) >= len(LAT.findall(text)) else "en"


def read_epub(path: str) -> dict:
    try:
        return epub.extract(path)
    except (zipfile.BadZipFile, KeyError, AttributeError, ET.ParseError) as e:
        raise BadFile(f"not a readable EPUB: {type(e).__name__}: {e}") from e


READERS = {"epub": read_epub, "pdf": pdf.extract, "docx": docx.extract}


def extract(job: dict) -> dict:
    p = job["payload"]
    store = storage.default()
    reader = READERS.get(p["file_type"])
    if reader is None:
        raise NotSupported(f"no reader for {p['file_type']}")
    doc = reader(str(store.path(p["file_key"])))
    if not doc["chapters"]:
        raise BadFile("no text found in the file")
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
