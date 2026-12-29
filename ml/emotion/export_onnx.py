"""Export a fine-tuned BERT (data/models/emotion/bert-<kind>/) to ONNX for the `annotate` worker:
data/models/emotion/bert-<kind>-onnx/{model.onnx, tokenizer.json, labels.json}. The worker then needs only
onnxruntime and tokenizers (small wheels), not PyTorch. The export is checked: ONNX and PyTorch must give
the same label on the CEDR test sentences, and the CPU speed is measured."""
import json
import shutil
import sys
import time

import numpy as np
import onnxruntime as ort
import torch
from tokenizers import Tokenizer
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from common import MODELS, splits


def main(kind: str) -> None:
    src, dst = MODELS / f"bert-{kind}", MODELS / f"bert-{kind}-onnx"
    dst.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForSequenceClassification.from_pretrained(src).eval()
    enc = tok(["пример", "ещё один пример предложения"], padding=True, return_tensors="pt")
    names = [k for k in ("input_ids", "attention_mask", "token_type_ids") if k in enc]
    torch.onnx.export(model, tuple(enc[k] for k in names), str(dst / "model.onnx"), input_names=names,
                      output_names=["logits"], dynamic_axes={**{k: {0: "batch", 1: "seq"} for k in names},
                                                             "logits": {0: "batch"}},
                      opset_version=17, dynamo=False)
    tok.backend_tokenizer.save(str(dst / "tokenizer.json"))
    shutil.copy(src / "labels.json", dst / "labels.json")
    (dst / "inputs.json").write_text(json.dumps(names))

    texts = list(splits()["cedr_test"]["text"])
    sess = ort.InferenceSession(str(dst / "model.onnx"), providers=["CPUExecutionProvider"])
    t = Tokenizer.from_file(str(dst / "tokenizer.json"))
    t.enable_truncation(128)
    t.enable_padding(pad_id=t.token_to_id("[PAD]") or 0)
    agree, t0 = 0, time.perf_counter()
    for i in range(0, len(texts), 32):
        batch = texts[i:i + 32]
        e = t.encode_batch(batch)
        feed = {"input_ids": np.array([x.ids for x in e], dtype=np.int64),
                "attention_mask": np.array([x.attention_mask for x in e], dtype=np.int64),
                "token_type_ids": np.array([x.type_ids for x in e], dtype=np.int64)}
        onnx_pred = sess.run(None, {k: feed[k] for k in names})[0].argmax(-1)
        with torch.no_grad():
            pt = model(**tok(batch, truncation=True, max_length=128, padding=True, return_tensors="pt")).logits.argmax(-1).numpy()
        agree += int((onnx_pred == pt).sum())
    secs = time.perf_counter() - t0
    size = (dst / "model.onnx").stat().st_size / 1e6
    print(f"bert-{kind}: ONNX {size:.0f} MB, same label as PyTorch on {agree}/{len(texts)} sentences; "
          f"ONNX + PyTorch CPU together {secs * 1000 / len(texts):.1f} ms/sentence")
    t0 = time.perf_counter()
    for i in range(0, len(texts), 32):
        e = t.encode_batch(texts[i:i + 32])
        feed = {"input_ids": np.array([x.ids for x in e], dtype=np.int64),
                "attention_mask": np.array([x.attention_mask for x in e], dtype=np.int64),
                "token_type_ids": np.array([x.type_ids for x in e], dtype=np.int64)}
        sess.run(None, {k: feed[k] for k in names})
    ms = (time.perf_counter() - t0) * 1000 / len(texts)
    print(f"bert-{kind}: ONNX alone on CPU {ms:.2f} ms/sentence (batches of 32)")
    (dst / "export.json").write_text(json.dumps({"agree": agree, "n": len(texts), "onnx_mb": round(size),
                                                 "cpu_ms_per_sentence": round(ms, 2)}))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "base")
