"""Shared parts of the emotion classifier study (docs/emotion.md): data, splits, metrics, result files.

Data:
- CEDR (sagteam/cedr_v1, config `main`, Apache-2.0): Russian sentences from LiveJournal, Lenta.ru and
  Twitter, each with zero or more of joy, sadness, surprise, fear, anger. No label = neutral. Rows with
  two or more labels (1.4 %) are left out, so every sentence has one of six classes. 10 % of the train
  split (stratified, fixed seed) is the dev set for choosing epochs; the test split is reported.
- The book set (`ml/emotion/data/book_test.csv`, made with make_sheet.py and labelled by hand): sentences
  from public-domain Russian fiction, the domain of the app. Reported when it exists.

Every model writes `results/<model>__<set>.csv` (text, gold, pred) and the report collects them.
"""
import glob
import json
import os
import pathlib

import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split

LABELS = ["joy", "sadness", "surprise", "fear", "anger", "neutral"]
CEDR_NAMES = ["joy", "sadness", "surprise", "fear", "anger"]       # label ids 0..4 of the dataset
HERE = pathlib.Path(__file__).resolve().parent
RESULTS = HERE / "results"
BOOK_SET = HERE / "data" / "book_test.csv"
MODELS = HERE.parents[1] / "data" / "models" / "emotion"           # trained models, not in Git
SEED = 13


def _cedr_dir() -> str:
    from huggingface_hub import snapshot_download
    return os.path.join(snapshot_download("sagteam/cedr_v1", repo_type="dataset", allow_patterns=["main/*"]), "main")


def cedr(split: str) -> pd.DataFrame:
    """text, label (one of LABELS), source; multi-label rows dropped."""
    df = pd.read_parquet(glob.glob(os.path.join(_cedr_dir(), f"{split}-*.parquet"))[0])
    df = df[df["labels"].map(len) <= 1].copy()
    df["label"] = df["labels"].map(lambda ls: CEDR_NAMES[int(ls[0])] if len(ls) else "neutral")
    return df[["text", "label", "source"]].reset_index(drop=True)


def splits() -> dict[str, pd.DataFrame]:
    """train / dev (from CEDR train) and the evaluation sets: cedr_test, and book_test when labelled."""
    full = cedr("train")
    train, dev = train_test_split(full, test_size=0.1, random_state=SEED, stratify=full["label"])
    out = {"train": train.reset_index(drop=True), "dev": dev.reset_index(drop=True), "cedr_test": cedr("test")}
    book = book_set()
    if book is not None:
        out["book_test"] = book
    return out


def book_set() -> pd.DataFrame | None:
    """The hand-labelled book sentences; None until the sheet is filled in (label column not empty)."""
    if not BOOK_SET.exists():
        return None
    df = pd.read_csv(BOOK_SET, encoding="utf-8-sig")
    df["label"] = df["label"].astype(str).str.strip().str.lower().map(lambda x: RU.get(x, x))
    df = df[df["label"].isin(LABELS)]
    return df[["id", "text", "label"]].reset_index(drop=True) if len(df) else None


# Russian label names accepted in the sheet
RU = {"радость": "joy", "грусть": "sadness", "печаль": "sadness", "удивление": "surprise", "страх": "fear",
      "гнев": "anger", "злость": "anger", "нейтрально": "neutral", "нейтральное": "neutral", "нет": "neutral"}


EVAL_SETS = ("cedr_test", "book_test")


def save(model: str, set_name: str, df: pd.DataFrame, preds: list[str], extra: dict | None = None) -> dict:
    RESULTS.mkdir(exist_ok=True)
    cols = ["id", "text", "label"] if "id" in df else ["text", "label"]
    out = df[cols].rename(columns={"label": "gold"}).assign(pred=preds)
    out.to_csv(RESULTS / f"{model}__{set_name}.csv", index=False)
    m = metrics(out["gold"], out["pred"])
    meta = BOOK_SET.with_name("book_test_meta.csv")
    if set_name == "book_test" and meta.exists():          # the half no model chose (make_sheet.py)
        rnd = out.merge(pd.read_csv(meta)[["id", "sample"]], on="id")
        rnd = rnd[rnd["sample"] == "random"]
        if len(rnd):
            m["random_half"] = {k: v for k, v in metrics(rnd["gold"], rnd["pred"]).items() if k in ("n", "macro_f1", "accuracy")}
    m.update(extra or {})
    (RESULTS / f"{model}__{set_name}.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))
    print(f"{model:>18} {set_name:>10}: macro-F1 {m['macro_f1']:.3f}  accuracy {m['accuracy']:.3f}  n={m['n']}")
    return m


def metrics(gold, pred) -> dict:
    rep = classification_report(gold, pred, labels=LABELS, output_dict=True, zero_division=0)
    return {"n": int(len(gold)),
            "macro_f1": f1_score(gold, pred, labels=LABELS, average="macro", zero_division=0),
            "accuracy": rep["accuracy"] if "accuracy" in rep else float((pd.Series(gold).values == pd.Series(pred).values).mean()),
            "per_class_f1": {k: rep[k]["f1-score"] for k in LABELS},
            "support": {k: int(rep[k]["support"]) for k in LABELS},
            "confusion": confusion_matrix(gold, pred, labels=LABELS).tolist()}
