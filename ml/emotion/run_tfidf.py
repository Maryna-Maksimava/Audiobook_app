"""TF-IDF (word 1–2-grams + character 2–5-grams) + logistic regression, balanced class weights.
C chosen on the dev set; the final model is trained on train and saved with joblib."""
import time

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline, make_union
from sklearn.feature_extraction.text import TfidfVectorizer

from common import EVAL_SETS, LABELS, MODELS, save, splits


def pipeline(c: float):
    feats = make_union(TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=True),
                       TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, lowercase=True))
    return make_pipeline(feats, LogisticRegression(C=c, max_iter=3000, class_weight="balanced"))


if __name__ == "__main__":
    s = splits()
    best = None
    for c in (0.5, 1, 2, 4, 8, 16):
        m = pipeline(c).fit(s["train"]["text"], s["train"]["label"])
        f = f1_score(s["dev"]["label"], m.predict(s["dev"]["text"]), labels=LABELS, average="macro")
        print(f"C={c}: dev macro-F1 {f:.3f}")
        if not best or f > best[0]:
            best = (f, c, m)
    f, c, model = best
    MODELS.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODELS / "tfidf.joblib")
    for name in EVAL_SETS:
        if name in s:
            t = time.perf_counter()
            preds = list(model.predict(s[name]["text"]))
            ms = (time.perf_counter() - t) * 1000 / len(preds)
            save("tfidf", name, s[name], preds, {"C": c, "dev_macro_f1": f, "ms_per_sentence_cpu": ms})
