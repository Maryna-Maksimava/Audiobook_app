"""Fine-tune a Russian BERT for the six emotions: `python run_bert.py tiny` (cointegrated/rubert-tiny2,
29 M parameters) or `python run_bert.py base` (ai-forever/ruBert-base, 178 M). Cross-entropy, AdamW,
linear warm-up and decay, up to EPOCHS epochs; the epoch with the best dev macro-F1 is kept and saved to
data/models/emotion/<name>/ (weights + tokenizer + label order)."""
import json
import sys
import time

import numpy as np
import torch
from sklearn.metrics import f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

from common import EVAL_SETS, LABELS, MODELS, SEED, save, splits

CONFIGS = {
    "tiny": dict(repo="cointegrated/rubert-tiny2", lr=5e-5, batch=32, epochs=8),
    "base": dict(repo="ai-forever/ruBert-base", lr=3e-5, batch=32, epochs=4),
}
MAX_LEN = 128
DEV = "cuda" if torch.cuda.is_available() else "cpu"


def batches(texts, labels, tok, size, shuffle, rng=None):
    idx = np.arange(len(texts))
    if shuffle:
        rng.shuffle(idx)
    for i in range(0, len(idx), size):
        j = idx[i:i + size]
        enc = tok([texts[k] for k in j], truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt")
        y = torch.tensor([labels[k] for k in j]) if labels is not None else None
        yield {k: v.to(DEV) for k, v in enc.items()}, y


@torch.no_grad()
def predict(model, tok, texts, size=128) -> list[str]:
    model.eval()
    out = []
    for enc, _ in batches(list(texts), None, tok, size, False):
        with torch.autocast(DEV, dtype=torch.bfloat16, enabled=DEV == "cuda"):
            out += model(**enc).logits.argmax(-1).tolist()
    return [LABELS[i] for i in out]


def main(kind: str) -> None:
    cfg = CONFIGS[kind]
    torch.manual_seed(SEED)
    rng = np.random.default_rng(SEED)
    s = splits()
    tok = AutoTokenizer.from_pretrained(cfg["repo"])
    model = AutoModelForSequenceClassification.from_pretrained(
        cfg["repo"], num_labels=len(LABELS), id2label=dict(enumerate(LABELS)),
        label2id={l: i for i, l in enumerate(LABELS)}).to(DEV)
    x, y = list(s["train"]["text"]), [LABELS.index(l) for l in s["train"]["label"]]
    steps = cfg["epochs"] * ((len(x) + cfg["batch"] - 1) // cfg["batch"])
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=0.01)
    sched = get_linear_schedule_with_warmup(opt, int(0.06 * steps), steps)
    out_dir = MODELS / f"bert-{kind}"
    best, t0 = -1.0, time.time()
    for epoch in range(1, cfg["epochs"] + 1):
        model.train()
        for enc, yy in batches(x, y, tok, cfg["batch"], True, rng):
            with torch.autocast(DEV, dtype=torch.bfloat16, enabled=DEV == "cuda"):
                loss = torch.nn.functional.cross_entropy(model(**enc).logits.float(), yy.to(DEV))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step(); opt.zero_grad()
        f = f1_score(s["dev"]["label"], predict(model, tok, s["dev"]["text"]), labels=LABELS, average="macro")
        print(f"epoch {epoch}: dev macro-F1 {f:.3f} ({time.time() - t0:.0f} s)", flush=True)
        if f > best:
            best, best_epoch = f, epoch
            model.save_pretrained(out_dir); tok.save_pretrained(out_dir)
    train_s = time.time() - t0
    model = AutoModelForSequenceClassification.from_pretrained(out_dir).to(DEV)
    (out_dir / "labels.json").write_text(json.dumps(LABELS))
    for name in EVAL_SETS:
        if name in s:
            t = time.perf_counter()
            preds = predict(model, tok, s[name]["text"])
            ms = (time.perf_counter() - t) * 1000 / len(preds)
            save(f"bert-{kind}", name, s[name], preds,
                 {"repo": cfg["repo"], "best_epoch": best_epoch, "dev_macro_f1": best, "train_s": round(train_s),
                  "ms_per_sentence_gpu": ms})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tiny")
