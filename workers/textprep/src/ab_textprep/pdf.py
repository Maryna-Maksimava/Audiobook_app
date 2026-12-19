"""PDF -> chapters of paragraphs, with pypdf (BSD-3). Text PDFs only, no OCR (BA US-02).

Chapters come from the document structure only (BA §pipeline stage 1): the top level of the outline
(bookmarks). A chapter is the pages from its bookmark up to the next bookmark. Pages before the first
bookmark (title page, contents) become a chapter of their own when they hold text. No outline: one chapter.

A PDF stores lines at positions, not paragraphs. `layout_paragraphs` joins lines back into paragraphs
from the page layout, the way a reader sees them. A new paragraph starts before a line when
- the gap above it is clearly larger than the usual line distance (space between paragraphs), or
- it starts to the right of the text's left edge (first-line indent, centred heading), or
- its font size differs from the line before (heading), or
- the line before was a short one-line paragraph or heading (indented and short), or
- the line before ended a sentence and was much shorter than a full line (last line of a paragraph);
  this weak signal is used only where the text gives no other: not in a text with first-line indents,
  and in a text with space between paragraphs only across a page break;
- across a page break (no gap to see), a line that opens with a dash after a finished sentence (dialogue).
A word split with a hyphen at the end of a line is joined again; a line that is only a number (page
number) is dropped. Headers, footers, columns and footnotes are not handled (BA: out of scope).
If pypdf reports no positions, `paragraphs` works on the plain text with line-length rules only.
"""
import re
import statistics
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .errors import BadFile, NoTextLayer

HYPHEN = re.compile(r"(\w)[-\u00ad]\n(\w)")
WS = re.compile(r"[ \t\u00a0]+")
DASH = ("—", "–", "―", "- ")
LETTER = re.compile(r"[^\W\d_]")
SENTENCE_END = tuple(".!?…:»\"")
SHORT = 0.7                     # text mode: a line shorter than this share of the longest ends a paragraph
LAST_LINE = 0.85                # layout mode: same, but only after a sentence end
GAP = 1.3                       # a gap this many times the usual line distance separates paragraphs


@dataclass
class Line:
    text: str
    x: float                    # left edge, points
    y: float                    # baseline, points from the bottom of the page
    size: float                 # font size, points
    page: int


def page_lines(page, number: int) -> list[Line]:
    """Text pieces of one page grouped into lines by baseline, top to bottom."""
    lines: list[Line] = []

    def visit(text, cm, tm, font, size):
        if not text.strip():
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        size = abs(size * (tm[3] or 1) * (cm[3] or 1))
        for ln in lines:
            if ln.page == number and abs(ln.y - y) < 1:     # same baseline: more of the same line
                ln.text += text
                ln.x = min(ln.x, x)
                return
        lines.append(Line(text, x, y, size, number))

    page.extract_text(visitor_text=visit)
    for ln in lines:
        ln.text = WS.sub(" ", ln.text.replace("\n", " ")).strip()
    lines = [ln for ln in lines if ln.text and not ln.text.isdigit()]
    return sorted(lines, key=lambda ln: -ln.y)


def _join(parts: list[str]) -> str:
    out = parts[0]
    for nxt in parts[1:]:
        if re.search(r"\w[-\u00ad]$", out) and nxt[:1].islower():
            out = out[:-1] + nxt                            # word split at the line end
        else:
            out += " " + nxt
    return out


def layout_paragraphs(lines: list[Line]) -> list[str]:
    if not lines:
        return []
    # left edge of the body text: the leftmost position used by more than one line (in a chapter of short
    # paragraphs the indented first lines can outnumber the others, so not simply the most common one)
    xs = [round(ln.x) for ln in lines]
    left = min((x for x in set(xs) if xs.count(x) > 1), default=min(xs))
    drops = [a.y - b.y for a, b in zip(lines, lines[1:]) if a.page == b.page and a.y > b.y]
    pitch = statistics.median(drops) if drops else 0       # usual distance between lines
    longest = max(len(ln.text) for ln in lines)

    def indented(ln: Line) -> bool:
        return ln.x - left > max(3.0, 0.5 * ln.size)

    # How does this text mark paragraphs? By space between them, by first-line indents, or neither.
    spaced = pitch > 0 and any(a.page == b.page and a.y - b.y > GAP * pitch for a, b in zip(lines, lines[1:]))
    indent_style = sum(map(indented, lines)) >= max(2, 0.03 * len(lines))
    out, cur = [], []
    for i, ln in enumerate(lines):
        prev = lines[i - 1] if i else None
        new = prev is None or indented(ln)
        if not new:
            page_break = prev.page != ln.page
            last_line = prev.text.endswith(SENTENCE_END) and len(prev.text) < LAST_LINE * longest
            new = ((not page_break and pitch and prev.y - ln.y > GAP * pitch)
                   or abs(prev.size - ln.size) > 1
                   or (indented(prev) and len(prev.text) < SHORT * longest)
                   # line length is a weak signal: only when the text gives no other one here
                   or (last_line and not indent_style and (page_break or not spaced))
                   # across a page there is no gap to see; after a finished sentence a line that opens
                   # with a dash is new dialogue (a dash inside a paragraph rarely follows a full stop)
                   or (page_break and not indent_style and prev.text.endswith(tuple(".!?…"))
                       and ln.text.startswith(DASH)))
        if new and cur:
            out.append(_join(cur))
            cur = []
        cur.append(ln.text)
    if cur:
        out.append(_join(cur))
    return out


def paragraphs(text: str) -> list[str]:
    """Plain-text fallback: a short line ends a paragraph, a line starting with a dash starts one."""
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
        lines = [page_lines(p, n) for n, p in enumerate(reader.pages)]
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
        chunk = [ln for page in lines[first:last] for ln in page]
        paras = layout_paragraphs(chunk) if chunk else paragraphs("\n".join(pages[first:last]))
        if not paras:
            continue
        chapters.append({"title": title or (paras[0] if title is None and len(paras[0]) < 80 else "")
                         or str(len(chapters) + 1), "paragraphs": paras})
    return {"title": WS.sub(" ", str((meta or {}).get("/Title") or "")).strip(),
            "language": str(lang or "")[:2].lower(),
            "chapters": chapters}
