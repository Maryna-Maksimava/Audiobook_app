#!/usr/bin/env python3
"""Write a small Russian EPUB 3 for tests and demos: 3 chapters, narration + dialogue, ~60 sentences.

usage: tools/make_test_epub.py [out.epub]      (text: written for this project, no licence limits)
"""
import sys
import zipfile

CHAPTERS = [
    ("Деревня у реки", [
        "Деревня стояла на высоком берегу, и из каждого окна была видна река. Летом по ней ходили баржи с лесом, а зимой мальчишки расчищали лёд и до темноты гоняли шайбу.",
        "Дом Петровых был последним на улице, сразу за ним начиналось поле, а дальше темнел лес. В тот год осень выдалась сухой и тёплой, и яблоки на старой яблоне висели до самых заморозков.",
        "Каждое утро Аня выходила на крыльцо и смотрела, не идёт ли почтальон. Письма от брата приходили редко, раз в месяц, а то и реже.",
        "— Опять ждёшь? — спросила бабушка, не отрываясь от вязания.",
        "— Жду. Он обещал написать до первого снега.",
        "— Обещал… Мужчины много чего обещают. Иди лучше воды принеси.",
        "Аня взяла вёдра и пошла к колодцу. Вода в нём была такая холодная, что сводило зубы, и такая чистая, что на дне виднелся каждый камешек.",
    ] * 2),
    ("Письмо", [
        "Почтальон пришёл в четверг, когда его уже никто не ждал. Он долго рылся в сумке, вздыхал и наконец достал серый конверт с тремя марками.",
        "— Петровой Анне Сергеевне! Распишитесь вот здесь.",
        "— Это от Миши? Правда от Миши?",
        "— А мне откуда знать? Я чужих писем не читаю.",
        "Аня разорвала конверт прямо на крыльце. Руки у неё дрожали. В письме было всего двенадцать строк, но она перечитала их раз двадцать.",
        "Брат писал, что жив и здоров, что в городе шумно и дорого, что устроился на завод и к Новому году приедет. В конце стояла приписка: «Привези бабушке платок, я деньги выслал».",
        "— Ну что там? — крикнула бабушка из комнаты. — Не молчи!",
        "— Приедет! К Новому году приедет!",
        "Бабушка ничего не ответила. Только спицы застучали быстрее.",
    ] * 2),
    ("Первый снег", [
        "Снег выпал ночью, тихо, без ветра. Утром деревня проснулась белой и незнакомой, и даже собаки лаяли как-то осторожно.",
        "Аня выбежала во двор без шапки. Она ловила снежинки ладонью и смеялась, а потом вдруг остановилась и посмотрела на дорогу.",
        "По дороге от станции шёл человек с чемоданом. Шёл медленно, проваливаясь в снег, и всё время поправлял шапку.",
        "— Миша? — сказала она шёпотом. А потом закричала так, что с яблони посыпался снег: — Миша!",
        "Он поставил чемодан, раскинул руки и засмеялся.",
        "— Ну, здравствуй, сестрёнка. Я же обещал — до первого снега.",
    ]),
]

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""


def xhtml(title: str, body: str) -> str:
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml" '
            f'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ru"><head><title>{title}</title></head>'
            f'<body>{body}</body></html>')


def main(out: str, chapters: list | None = None) -> None:
    """chapters: [(title, [paragraph, ...])]; default the test book."""
    chapters = chapters or CHAPTERS
    n = range(1, len(chapters) + 1)
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
           'unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           '<dc:identifier id="id">audiobookapp-test-1</dc:identifier><dc:title>До первого снега</dc:title>'
           '<dc:language>ru</dc:language></metadata><manifest>'
           '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
           + "".join(f'<item id="c{i}" href="text/ch{i}.xhtml" media-type="application/xhtml+xml"/>' for i in n)
           + '</manifest><spine>' + "".join(f'<itemref idref="c{i}"/>' for i in n) + '</spine></package>')
    nav = xhtml("Содержание", '<nav epub:type="toc"><ol>' + "".join(
        f'<li><a href="text/ch{i}.xhtml">{t}</a></li>' for i, (t, _) in zip(n, chapters)) + '</ol></nav>')
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/nav.xhtml", nav)
        for i, (t, paras) in zip(n, chapters):
            z.writestr(f"OEBPS/text/ch{i}.xhtml",
                       xhtml(t, f"<h1>{t}</h1>" + "".join(f"<p>{p}</p>" for p in paras)))
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test-book.epub")
