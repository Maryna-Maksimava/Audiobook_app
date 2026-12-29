"""Make the sheet for the hand-labelled book test set (BA: 200–300 sentences of public-domain fiction).

    python make_sheet.py book1.epub book2.fb2.txt ... [--n 250]

Books go through the same text preparation as in the app (ab_textprep readers + sentence splitting),
EPUB, PDF, DOCX or plain UTF-8 text. Sentences of 4–60 words are the pool. Half of the sheet is drawn at
random from the pool; the other half from sentences the best model calls emotional, the same number per
emotion, because in fiction most sentences are neutral and a random sample would hold too few angry or
frightened ones to measure them. The half each sentence came from is kept in a separate file
(`book_test_meta.csv`), so the person labelling does not see it, and the report can also give the score
on the random half alone, which no model chose.

Writes ml/emotion/data/book_test.csv (UTF-8 with BOM, so Excel shows Cyrillic): id, book, context (the
sentence before), text, label. Fill `label` with one of: joy, sadness, surprise, fear, anger, neutral
(or радость, грусть, удивление, страх, гнев, нейтрально). An existing sheet is never overwritten.
"""
import argparse
import pathlib
import random
import re

import pandas as pd
from ab_textprep import annotate, docx, emotion, epub, pdf

from common import BOOK_SET, LABELS, MODELS, SEED

READERS = {".epub": epub.extract, ".pdf": pdf.extract, ".docx": docx.extract}
WORDS = re.compile(r"\w+")


def sentences(path: pathlib.Path) -> list[str]:
    if path.suffix.lower() in READERS:
        chapters = READERS[path.suffix.lower()](str(path))["chapters"]
        paragraphs = [p for c in chapters for p in c["paragraphs"]]
    else:
        paragraphs = [p.strip() for p in path.read_text(encoding="utf-8").split("\n") if p.strip()]
    return [s["text"] for s in annotate.to_sentences(paragraphs, "ru")]


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("books", nargs="+", type=pathlib.Path)
    a.add_argument("--n", type=int, default=250)
    a.add_argument("--model", default=str(MODELS / "bert-base-onnx"))
    args = a.parse_args()
    if BOOK_SET.exists():
        raise SystemExit(f"{BOOK_SET} exists; move it away first (it may hold labels)")
    rows = []
    for b in args.books:
        ss = sentences(b)
        rows += [{"book": b.stem, "pos": i, "context": ss[i - 1] if i else "", "text": s}
                 for i, s in enumerate(ss) if 4 <= len(WORDS.findall(s)) <= 60]
        print(f"{b.name}: {len(ss)} sentences, {sum(r['book'] == b.stem for r in rows)} in the pool")
    pool = pd.DataFrame(rows)
    pool["pred"] = emotion.load(args.model)(list(pool["text"]))
    rng = random.Random(SEED)
    half = args.n // 2
    random_part = set(rng.sample(range(len(pool)), min(half, len(pool))))
    emotional_part: set[int] = set()
    per = (args.n - len(random_part)) // 5
    for label in LABELS[:5]:
        idx = [i for i in pool.index[pool["pred"] == label] if i not in random_part]
        emotional_part |= set(rng.sample(idx, min(per, len(idx))))
    order = sorted(random_part | emotional_part)
    rng.shuffle(order)
    sheet = pool.loc[order].reset_index(drop=False).rename(columns={"index": "pool_index"})
    sheet.insert(0, "id", range(1, len(sheet) + 1))
    sheet["sample"] = ["random" if k in random_part else "emotional" for k in sheet["pool_index"]]
    BOOK_SET.parent.mkdir(exist_ok=True)
    sheet.assign(label="")[["id", "book", "context", "text", "label"]].to_csv(BOOK_SET, index=False, encoding="utf-8-sig")
    sheet[["id", "book", "pos", "sample"]].to_csv(BOOK_SET.with_name("book_test_meta.csv"), index=False)
    print(f"{len(sheet)} sentences -> {BOOK_SET} ({len(random_part)} random, {len(emotional_part)} chosen as emotional)")


if __name__ == "__main__":
    main()
