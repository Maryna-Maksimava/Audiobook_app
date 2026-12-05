"""EPUB -> chapters of paragraphs. Standard library only.

Namespace wildcard `{*}` works in find / findall, not in Element.iter().

An EPUB is a ZIP: META-INF/container.xml names the package file (.opf); its <spine> lists the XHTML
files in reading order; the navigation document (EPUB 3) or the NCX file (EPUB 2) gives chapter titles.
Chapter = one spine file with text. Limit: a file that holds several chapters stays one chapter.
"""
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from urllib.parse import unquote

BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "br", "tr", "section",
         "article", "body", "dt", "dd", "pre", "hr", "figcaption"}
HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}
SKIP = {"script", "style", "head", "nav", "svg"}
WS = re.compile(r"\s+")


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paras: list[str] = []
        self.heading: str | None = None
        self._buf: list[str] = []
        self._skip = 0
        self._in_head = False

    def _flush(self):
        t = WS.sub(" ", "".join(self._buf)).strip()
        self._buf = []
        if t:
            if self._in_head and self.heading is None:
                self.heading = t
            self.paras.append(t)

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self._skip += 1
        elif tag in BLOCK:
            self._flush()
            self._in_head = tag in HEAD

    def handle_endtag(self, tag):
        if tag in SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in BLOCK:
            self._flush()
            self._in_head = False

    def handle_data(self, data):
        if not self._skip:
            self._buf.append(data)

    def close(self):
        super().close()
        self._flush()


class _Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out: list[tuple[str, str]] = []
        self._href, self._buf = None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._buf = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.out.append((self._href, WS.sub(" ", "".join(self._buf)).strip()))
            self._href = None


def _resolve(base_file: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_file), unquote(href.split("#")[0])))


def _titles(z: zipfile.ZipFile, opf_path: str, items: list[ET.Element]) -> tuple[dict[str, str], str | None]:
    """file path -> title of the first navigation entry that points into it; + path of the nav document."""
    titles: dict[str, str] = {}
    nav = next((i for i in items if "nav" in (i.get("properties") or "").split()), None)
    if nav is not None:
        nav_path = _resolve(opf_path, nav.get("href"))
        p = _Anchors()
        p.feed(z.read(nav_path).decode("utf-8", "replace"))
        for href, text in p.out:
            if text:
                titles.setdefault(_resolve(nav_path, href), text)
        return titles, nav_path
    ncx = next((i for i in items if i.get("media-type") == "application/x-dtbncx+xml"), None)
    if ncx is not None:
        ncx_path = _resolve(opf_path, ncx.get("href"))
        for np in ET.fromstring(z.read(ncx_path)).findall(".//{*}navPoint"):
            label, content = np.find("{*}navLabel/{*}text"), np.find("{*}content")
            if label is not None and content is not None and (label.text or "").strip():
                titles.setdefault(_resolve(ncx_path, content.get("src")), label.text.strip())
    return titles, None


def extract(path: str) -> dict:
    """-> {"title", "language", "chapters": [{"title", "paragraphs": [str]}]}"""
    with zipfile.ZipFile(path) as z:
        opf_path = ET.fromstring(z.read("META-INF/container.xml")).find(".//{*}rootfile").get("full-path")
        opf = ET.fromstring(z.read(opf_path))
        items = list(opf.findall(".//{*}item"))
        by_id = {i.get("id"): i for i in items}
        titles, nav_path = _titles(z, opf_path, items)
        lang = opf.find(".//{*}language")
        title = opf.find(".//{*}title")
        chapters = []
        for ref in opf.findall(".//{*}itemref"):
            item = by_id.get(ref.get("idref"))
            if item is None or "html" not in (item.get("media-type") or ""):
                continue
            fpath = _resolve(opf_path, item.get("href"))
            if fpath == nav_path:
                continue
            p = _Blocks()
            p.feed(z.read(fpath).decode("utf-8", "replace"))
            p.close()
            if not p.paras:
                continue
            chapters.append({"title": titles.get(fpath) or p.heading or f"{len(chapters) + 1}",
                             "paragraphs": p.paras})
    return {"title": (title.text or "").strip() if title is not None else "",
            "language": (lang.text or "").strip()[:2].lower() if lang is not None else "",
            "chapters": chapters}
