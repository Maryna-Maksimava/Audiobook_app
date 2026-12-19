"""PDF -> chapters of paragraphs, with pypdf (BSD-3). Text PDFs only, no OCR (BA US-02).

Chapters come from the document structure only (BA §pipeline stage 1): the top level of the outline
(bookmarks). A chapter is the pages from its bookmark up to the next bookmark. Pages before the first
bookmark (title page, contents) become a chapter of their own when they hold text. No outline: one chapter.

A PDF stores lines, not paragraphs. Lines are joined back into paragraphs with two rules:
- a line much shorter than the longest line of the chapter ends a paragraph (last line, heading);
- a line that starts with a dash starts a paragraph (Russian dialogue).
A word split with a hyphen at the end of a line is joined again; a line that is only a number (page
number) is dropped. Headers, footers, columns and footnotes are not handled (BA: out of scope).
"""
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .errors import BadFile, NoTextLayer

HYPHEN = re.compile(r"(\w)[-\u00ad]\n(\w)")
WS = re.compile(r"[ \t\u00a0]+")
DASH = ("—", "–", "―", "- ")
LETTER = re.compile(r"[^\W\d_]")
SHORT = 0.7                     # a line shorter than this share of the longest line ends a paragraph


def paragraphs(text: str) -> list[str]:
    text = HYPHEN.sub(r"\1\2", text)
    lines = [WS.sub(" ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if not ln.isdigit()]
    longest = max((len(ln) for ln in lines), default=0)
    out, cur = [], []

    def flush():
        if cur:
            out.append(" ".join(cur))
            cur.clear()

    for ln in lines:
        if not ln:
            flush()
            continue
        if ln.startswith(DASH):
            flush()
        cur.append(ln)
        if len(ln) < SHORT * longest:
            flush()
    flush()
    return out


def _outline(reader: PdfReader) -> list[tuple[str, int]]:
    """Top-level bookmarks as (title, first page), in page order; nested lists are sub-entries."""
    marks = []
    for item in reader.outline:
        if isinstance(item, list):
            continue
        try:
            page = reader.get_destination_page_number(item)
        except Exception:
            continue
        title = WS.sub(" ", str(item.title or "")).strip()
        if page is not None and page >= 0:
            marks.append((title, page))
    return sorted(marks, key=lambda m: m[1])


def extract(path: str) -> dict:
    """-> {"title", "language", "chapters": [{"title", "paragraphs": [str]}]}"""
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise BadFile("the PDF is protected by a password")
        pages = [p.extract_text() or "" for p in reader.pages]
        marks = _outline(reader)
        meta = reader.metadata
        lang = reader.trailer["/Root"].get("/Lang")
    except PdfReadError as e:
        raise BadFile(f"not a readable PDF: {e}") from e
    if sum(len(LETTER.findall(t)) for t in pages) < 20:
        raise NoTextLayer("the PDF has no text layer (scanned pages?)")

    # (title, first page); None = pages before the first bookmark, or the whole book without bookmarks
    starts = ([(None, 0)] if not marks or marks[0][1] > 0 else []) + marks
    chapters = []
    for i, (title, first) in enumerate(starts):
        last = starts[i + 1][1] if i + 1 < len(starts) else len(pages)
        paras = paragraphs("\n".join(pages[first:last]))
        if not paras:
            continue
        chapters.append({"title": title or (paras[0] if title is None and len(paras[0]) < 80 else "")
                         or str(len(chapters) + 1), "paragraphs": paras})
    return {"title": WS.sub(" ", str((meta or {}).get("/Title") or "")).strip(),
            "language": str(lang or "")[:2].lower(),
            "chapters": chapters}
