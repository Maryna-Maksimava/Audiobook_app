#!/usr/bin/env python3
"""Write the test book (same text as make_test_epub.py) as a text PDF with one bookmark per chapter.

usage: tools/make_test_pdf.py [--indent] [out.pdf]
Paragraphs are separated by space; `--indent` marks them by a first-line indent instead (A4, 12 pt), the
other common book layout. Needs reportlab (dev dependency) and a TrueType font with Cyrillic letters (DejaVu Sans or Arial).
`--scan` writes a PDF without a text layer (pages with drawn shapes only), for the failure path.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from make_test_epub import CHAPTERS  # noqa: E402

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
         "C:/Windows/Fonts/arial.ttf", "/Library/Fonts/Arial.ttf",
         "/System/Library/Fonts/Supplemental/Arial.ttf"]


def find_font() -> str | None:
    return next((f for f in FONTS if pathlib.Path(f).exists()), None)


def main(out: str, style: str = "space") -> None:
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    font = find_font()
    if font is None:
        raise SystemExit("no TrueType font with Cyrillic found; looked in: " + ", ".join(FONTS))
    pdfmetrics.registerFont(TTFont("Body", font))
    if style == "indent":
        from reportlab.lib.pagesizes import A4 as page
        body = ParagraphStyle("body", fontName="Body", fontSize=12, leading=16, firstLineIndent=20)
    else:
        page = A5
        body = ParagraphStyle("body", fontName="Body", fontSize=11, leading=15, spaceAfter=6)
    head = ParagraphStyle("head", fontName="Body", fontSize=16, leading=20, spaceAfter=12)

    class Heading(Paragraph):
        def __init__(self, text, key):
            super().__init__(text, head)
            self.key = key

        def draw(self):
            super().draw()
            self.canv.bookmarkPage(self.key)
            self.canv.addOutlineEntry(self.getPlainText(), self.key, level=0)

    story = []
    for n, (title, paras) in enumerate(CHAPTERS):
        if n:
            story.append(PageBreak())
        story.append(Heading(title, f"ch{n}"))
        story += [Paragraph(p, body) for p in paras]
    doc = SimpleDocTemplate(out, pagesize=page, title="До первого снега", lang="ru-RU")
    doc.build(story)
    print(out)


def scan(out: str) -> None:
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(out, pagesize=A5)
    for _ in range(2):
        for y in range(80, 560, 24):
            c.rect(40, y, 340, 10, fill=1)      # grey bars where text lines would be
        c.showPage()
    c.save()
    print(out)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else "test-book.pdf"
    if "--scan" in sys.argv:
        scan(out)
    else:
        main(out, "indent" if "--indent" in sys.argv else "space")
