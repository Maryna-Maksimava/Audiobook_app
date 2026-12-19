"""ab_textprep.pdf and ab_textprep.docx: chapters from bookmarks / headings, paragraphs from lines."""
import zipfile

import pytest

from ab_textprep import docx, pdf
from ab_textprep.errors import BadFile

# ---- PDF: lines back to paragraphs from the layout ---------------------------------------------

def _lines(*rows, size=11.0, pitch=15.0, page=0):
    """rows: (x offset from the left edge, text) or (x, text, extra gap above) -> Lines going down a page."""
    out, y = [], 700.0
    for row in rows:
        x, text, *gap = row
        y -= pitch + (gap[0] if gap else 0)
        out.append(pdf.Line(text, 72.0 + x, y, size, page))
    return out


def test_layout_indent_style_with_long_last_lines():
    """Books often mark a paragraph by a first-line indent only; the last line may be nearly full."""
    lines = _lines((18, "Снег выпал ночью, тихо, без ветра. Утром деревня"),
                   (0, "проснулась белой и незнакомой, и даже собаки лаяли"),
                   (0, "как-то осторожно, как будто боялись разбудить."),
                   (18, "— Миша? — сказала она шёпотом. А потом закричала"),
                   (0, "так, что с яблони посыпался снег:"),
                   (0, "— Миша!"))
    assert pdf.layout_paragraphs(lines) == [
        "Снег выпал ночью, тихо, без ветра. Утром деревня проснулась белой и незнакомой, и даже собаки "
        "лаяли как-то осторожно, как будто боялись разбудить.",
        "— Миша? — сказала она шёпотом. А потом закричала так, что с яблони посыпался снег: — Миша!"]


def test_layout_space_style_and_dash_inside_a_paragraph():
    """Paragraphs separated by space; a dash that wrapped to the line start does not split."""
    lines = _lines((0, "— Ну, здравствуй, сестрёнка. Я же обещал"), (0, "— до первого снега."),
                   (0, "Он поставил чемодан.", 6), (0, "Короткая строка.", 6))
    assert pdf.layout_paragraphs(lines) == ["— Ну, здравствуй, сестрёнка. Я же обещал — до первого снега.",
                                            "Он поставил чемодан.", "Короткая строка."]


def test_layout_heading_hyphen_and_page_break():
    head = [pdf.Line("Глава первая", 140.0, 720.0, 16.0, 0)]
    body = _lines((0, "Она долго смотрела на дорогу и думала о том, что ска-"),
                  (0, "жет брату, когда он наконец вернётся домой из"))
    nxt = _lines((0, "города, и ещё долго стояла у окна, глядя на снег."), page=1)
    assert pdf.layout_paragraphs(head + body + nxt) == [
        "Глава первая",
        "Она долго смотрела на дорогу и думала о том, что скажет брату, когда он наконец вернётся домой из "
        "города, и ещё долго стояла у окна, глядя на снег."]


# ---- PDF: plain-text fallback -------------------------------------------------------------------


def test_text_short_line_ends_a_paragraph():
    text = ("Это длинная строка, которая занимает почти всю ширину страницы,\n"
            "и это её продолжение, тоже длинное, до самого края.\n"
            "Короткий конец.\n"
            "Новый абзац начинается здесь и снова идёт до края страницы.")
    assert pdf.paragraphs(text) == [
        "Это длинная строка, которая занимает почти всю ширину страницы, "
        "и это её продолжение, тоже длинное, до самого края. Короткий конец.",
        "Новый абзац начинается здесь и снова идёт до края страницы."]


def test_text_dash_starts_a_paragraph_and_hyphen_is_joined():
    text = ("Она долго смотрела на дорогу и думала о том, что ска-\n"
            "жет брату, когда он наконец вернётся домой из города.\n"
            "— Ты где был? — спросила она его прямо с порога дома.")
    out = pdf.paragraphs(text)
    assert out[0].endswith("что скажет брату, когда он наконец вернётся домой из города.")
    assert out[1].startswith("— Ты где был?")


def test_text_page_numbers_and_blank_lines():
    assert pdf.paragraphs("Первый абзац.\n\n12\nВторой абзац.") == ["Первый абзац.", "Второй абзац."]


@pytest.mark.parametrize("style", ["space", "indent"])
def test_pdf_bookmarks_give_chapters(test_pdf, style, tmp_path):
    """Both common layouts: space between paragraphs (A5, 11 pt) and first-line indents (A4, 12 pt)."""
    from tests.conftest import make_test_pdf
    from make_test_epub import CHAPTERS
    path = test_pdf if style == "space" else tmp_path / "indent.pdf"
    if style == "indent":
        make_test_pdf.main(str(path), "indent")
    doc = pdf.extract(str(path))
    assert doc["title"] == "До первого снега" and doc["language"] == "ru"
    assert [c["title"] for c in doc["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]
    # the paragraphs are exactly those of the source text, whatever font wrapped the lines
    for ch, (title, paras) in zip(doc["chapters"], CHAPTERS):
        assert ch["paragraphs"] == [title] + paras


def test_pdf_without_bookmarks_is_one_chapter(tmp_path):
    from reportlab.pdfgen import canvas
    p = tmp_path / "plain.pdf"
    c = canvas.Canvas(str(p))
    for page in range(2):
        c.drawString(72, 700, f"Page {page + 1} text line that is long enough to count as text.")
        c.showPage()
    c.save()
    doc = pdf.extract(str(p))
    assert len(doc["chapters"]) == 1
    # two full-width lines: a paragraph may go on over a page break, so they are joined
    assert doc["chapters"][0]["paragraphs"] == [
        "Page 1 text line that is long enough to count as text. Page 2 text line that is long enough to count as text."]


def test_not_a_pdf_is_a_bad_file(tmp_path):
    p = tmp_path / "x.pdf"
    p.write_bytes(b"%PDF-1.4\nnot really")
    with pytest.raises(BadFile):
        pdf.extract(str(p))


# ---- DOCX: headings ---------------------------------------------------------------------------

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _docx(path, body: str, styles: str = "") -> str:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
        if styles:
            z.writestr("word/styles.xml", f'<w:styles xmlns:w="{W}">{styles}</w:styles>')
    return str(path)


def _p(text, style=None, lvl=None):
    ppr = ""
    if style or lvl is not None:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + \
              (f'<w:outlineLvl w:val="{lvl}"/>' if lvl is not None else "") + "</w:pPr>"
    return f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"


def test_docx_headings_by_style_name_and_basedon(tmp_path):
    styles = ('<w:style w:styleId="H1"><w:name w:val="heading 1"/></w:style>'
              '<w:style w:styleId="Chap"><w:name w:val="Моя глава"/><w:basedOn w:val="H1"/></w:style>'
              '<w:style w:styleId="H2"><w:name w:val="Heading 2"/></w:style>')
    body = (_p("Предисловие.") + _p("Первая", "H1") + _p("Текст один.") + _p("Раздел", "H2") +
            _p("Текст два.") + _p("Вторая", "Chap") + _p("Текст три."))
    doc = docx.extract(_docx(tmp_path / "a.docx", body, styles))
    assert [c["title"] for c in doc["chapters"]] == ["1", "Первая", "Вторая"]
    assert doc["chapters"][1]["paragraphs"] == ["Первая", "Текст один.", "Раздел", "Текст два."]


def test_docx_direct_outline_level_and_level_9_is_body(tmp_path):
    body = _p("Глава", lvl=1) + _p("Текст.", lvl=9) + _p("Ещё глава", lvl=1) + _p("Ещё текст.")
    doc = docx.extract(_docx(tmp_path / "b.docx", body))
    assert [c["title"] for c in doc["chapters"]] == ["Глава", "Ещё глава"]


def test_docx_without_headings_is_one_chapter_and_empty_paragraphs_skipped(tmp_path):
    doc = docx.extract(_docx(tmp_path / "c.docx", _p("Раз.") + "<w:p/>" + _p("Два.")))
    assert doc["chapters"] == [{"title": "1", "paragraphs": ["Раз.", "Два."]}]
    assert doc["title"] == "" and doc["language"] == ""


def test_docx_tabs_and_breaks_become_spaces(tmp_path):
    body = f'<w:p><w:r><w:t>А</w:t><w:tab/><w:t>Б</w:t><w:br/><w:t xml:space="preserve">  В </w:t></w:r></w:p>'
    assert docx.extract(_docx(tmp_path / "d.docx", body))["chapters"][0]["paragraphs"] == ["А Б В"]


def test_docx_test_book(test_docx):
    doc = docx.extract(str(test_docx))
    assert doc["title"] == "До первого снега" and doc["language"] == "ru"
    assert [c["title"] for c in doc["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]


def test_zip_without_document_is_a_bad_file(tmp_path):
    p = tmp_path / "e.docx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("hello.txt", "x")
    with pytest.raises(BadFile):
        docx.extract(str(p))
