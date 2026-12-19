"""ab_textprep.pdf and ab_textprep.docx: chapters from bookmarks / headings, paragraphs from lines."""
import zipfile

import pytest

from ab_textprep import docx, pdf
from ab_textprep.errors import BadFile

# ---- PDF: lines back to paragraphs ----------------------------------------------------------


def test_short_line_ends_a_paragraph():
    text = ("Это длинная строка, которая занимает почти всю ширину страницы,\n"
            "и это её продолжение, тоже длинное, до самого края.\n"
            "Короткий конец.\n"
            "Новый абзац начинается здесь и снова идёт до края страницы.")
    assert pdf.paragraphs(text) == [
        "Это длинная строка, которая занимает почти всю ширину страницы, "
        "и это её продолжение, тоже длинное, до самого края. Короткий конец.",
        "Новый абзац начинается здесь и снова идёт до края страницы."]


def test_dash_starts_a_paragraph_and_hyphen_is_joined():
    text = ("Она долго смотрела на дорогу и думала о том, что ска-\n"
            "жет брату, когда он наконец вернётся домой из города.\n"
            "— Ты где был? — спросила она его прямо с порога дома.")
    out = pdf.paragraphs(text)
    assert out[0].endswith("что скажет брату, когда он наконец вернётся домой из города.")
    assert out[1].startswith("— Ты где был?")


def test_page_numbers_and_blank_lines():
    assert pdf.paragraphs("Первый абзац.\n\n12\nВторой абзац.") == ["Первый абзац.", "Второй абзац."]


def test_pdf_bookmarks_give_chapters(test_pdf):
    doc = pdf.extract(str(test_pdf))
    assert doc["title"] == "До первого снега" and doc["language"] == "ru"
    assert [c["title"] for c in doc["chapters"]] == ["Деревня у реки", "Письмо", "Первый снег"]
    assert doc["chapters"][0]["paragraphs"][0] == "Деревня у реки"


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
