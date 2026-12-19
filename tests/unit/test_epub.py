"""ab_textprep.epub: reading order, chapter titles from EPUB 3 nav and EPUB 2 NCX, paragraph split."""
import zipfile

from ab_textprep import epub

CONTAINER = ('<?xml version="1.0"?><container version="1.0" '
             'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OPS/book.opf" media-type="application/oebps-package+xml"/>'
             '</rootfiles></container>')


def _xhtml(body: str) -> str:
    return f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body>{body}</body></html>'


def test_epub3_titles_order_and_paragraphs(test_epub):
    doc = epub.extract(str(test_epub))
    assert doc["title"] == "До первого снега"
    assert doc["language"] == "ru"
    assert [c["title"] for c in doc["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]
    ch3 = doc["chapters"][2]
    assert ch3["paragraphs"][0] == "Первый снег"            # the <h1> is the first paragraph
    assert ch3["paragraphs"][-1].startswith("— Ну, здравствуй, сестрёнка.")
    assert len(ch3["paragraphs"]) == 7


def _epub2(path, chapters, ncx_labels, extra_spine=""):
    """EPUB 2 package: titles only in the NCX file; optional non-HTML spine item."""
    items = "".join(f'<item id="c{i}" href="c{i}.html" media-type="application/xhtml+xml"/>'
                    for i in range(len(chapters)))
    spine = "".join(f'<itemref idref="c{i}"/>' for i in range(len(chapters)))
    opf = ('<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Old Book</dc:title>'
           '<dc:language>en-GB</dc:language></metadata><manifest>'
           '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
           '<item id="img" href="cover.jpg" media-type="image/jpeg"/>' + items +
           f'</manifest><spine toc="ncx">{extra_spine}{spine}</spine></package>')
    points = "".join(f'<navPoint id="p{i}"><navLabel><text>{t}</text></navLabel><content src="c{i}.html#start"/></navPoint>'
                     for i, t in enumerate(ncx_labels))
    ncx = f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"><navMap>{points}</navMap></ncx>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OPS/book.opf", opf)
        z.writestr("OPS/toc.ncx", ncx)
        for i, body in enumerate(chapters):
            z.writestr(f"OPS/c{i}.html", _xhtml(body))
    return path


def test_epub2_ncx_titles_and_language_cut(tmp_path):
    p = _epub2(tmp_path / "b.epub", ["<p>One.</p><p>Two.</p>", "<p>Three.</p>"], ["First", "Second"])
    doc = epub.extract(str(p))
    assert doc["title"] == "Old Book"
    assert doc["language"] == "en"
    assert [c["title"] for c in doc["chapters"]] == ["First", "Second"]
    assert doc["chapters"][0]["paragraphs"] == ["One.", "Two."]


def test_non_html_and_empty_spine_items_are_skipped(tmp_path):
    p = _epub2(tmp_path / "b.epub", ["<p>Text.</p>", "<script>var x</script>"], ["Only"],
               extra_spine='<itemref idref="img"/>')
    doc = epub.extract(str(p))
    assert [c["title"] for c in doc["chapters"]] == ["Only"]


def test_title_falls_back_to_heading_then_number(tmp_path):
    p = _epub2(tmp_path / "b.epub", ["<h2>Heading  here</h2><p>Body.</p>", "<p>No heading.</p>"], [])
    doc = epub.extract(str(p))
    assert [c["title"] for c in doc["chapters"]] == ["Heading here", "2"]


def test_whitespace_and_inline_tags_are_joined(tmp_path):
    p = _epub2(tmp_path / "b.epub", ["<p>A <i>small</i>\n   <b>test</b>.</p><div>B<br/>C</div>"], ["T"])
    assert epub.extract(str(p))["chapters"][0]["paragraphs"] == ["A small test.", "B", "C"]
