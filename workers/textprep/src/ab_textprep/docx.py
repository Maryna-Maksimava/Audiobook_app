"""DOCX -> chapters of paragraphs. Standard library only.

A DOCX is a ZIP: `word/document.xml` holds the paragraphs (`w:p`, text in `w:t`), `word/styles.xml` the
paragraph styles, `docProps/core.xml` title and language. A paragraph is a heading when it has an outline
level, directly or through its style (Word's "Heading 1" has level 0), or when its style is named
"heading N". Chapters start at the headings of the highest level used in the file; the heading is also the
first paragraph of its chapter (as in EPUB). Text before the first heading is a chapter of its own; no
headings: one chapter. Footnotes, comments, headers and footers are other files and are not read.
"""
import re
import xml.etree.ElementTree as ET
import zipfile

from .errors import BadFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DC = "{http://purl.org/dc/elements/1.1/}"
HEADING_NAME = re.compile(r"^heading\s*(\d)$", re.I)
WS = re.compile(r"\s+")


def _style_levels(z: zipfile.ZipFile) -> dict[str, int]:
    """style id -> outline level (0 = top), following `basedOn`."""
    try:
        root = ET.fromstring(z.read("word/styles.xml"))
    except KeyError:
        return {}
    own, based = {}, {}
    for st in root.iter(f"{W}style"):
        sid = st.get(f"{W}styleId")
        lvl = st.find(f"{W}pPr/{W}outlineLvl")
        name = st.find(f"{W}name")
        if lvl is not None:
            own[sid] = int(lvl.get(f"{W}val"))
        elif name is not None and (m := HEADING_NAME.match(name.get(f"{W}val", ""))):
            own[sid] = int(m.group(1)) - 1
        b = st.find(f"{W}basedOn")
        if b is not None:
            based[sid] = b.get(f"{W}val")
    levels = {}
    for sid in set(own) | set(based):
        cur, seen = sid, set()
        while cur is not None and cur not in own and cur not in seen:
            seen.add(cur)
            cur = based.get(cur)
        if cur in own and own[cur] < 9:     # level 9 = body text
            levels[sid] = own[cur]
    return levels


def _text(p: ET.Element) -> str:
    parts = []
    for el in p.iter():
        if el.tag == f"{W}t":
            parts.append(el.text or "")
        elif el.tag in (f"{W}tab", f"{W}br", f"{W}cr"):
            parts.append(" ")
    return WS.sub(" ", "".join(parts)).strip()


def _level(p: ET.Element, styles: dict[str, int]) -> int | None:
    lvl = p.find(f"{W}pPr/{W}outlineLvl")
    if lvl is not None:
        v = int(lvl.get(f"{W}val"))
        return v if v < 9 else None
    st = p.find(f"{W}pPr/{W}pStyle")
    return styles.get(st.get(f"{W}val")) if st is not None else None


def extract(path: str) -> dict:
    """-> {"title", "language", "chapters": [{"title", "paragraphs": [str]}]}"""
    try:
        with zipfile.ZipFile(path) as z:
            body = ET.fromstring(z.read("word/document.xml"))
            styles = _style_levels(z)
            try:
                core = ET.fromstring(z.read("docProps/core.xml"))
            except KeyError:
                core = None
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise BadFile(f"not a readable DOCX: {e}") from e

    paras = [(t, _level(p, styles)) for p in body.iter(f"{W}p") if (t := _text(p))]
    levels = [lvl for _, lvl in paras if lvl is not None]
    top = min(levels) if levels else None
    chapters: list[dict] = []
    for text, lvl in paras:
        if top is not None and lvl == top:
            chapters.append({"title": text, "paragraphs": []})
        elif not chapters:
            chapters.append({"title": "", "paragraphs": []})
        chapters[-1]["paragraphs"].append(text)
    for n, ch in enumerate(chapters):
        ch["title"] = ch["title"] or str(n + 1)

    def meta(tag: str) -> str:
        el = core.find(f"{DC}{tag}") if core is not None else None
        return (el.text or "").strip() if el is not None else ""

    return {"title": meta("title"), "language": meta("language")[:2].lower(), "chapters": chapters}
