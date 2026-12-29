"""Emotion of each sentence for the `annotate` worker (BA US-07; docs/emotion.md).

The trained model is a fine-tuned Russian BERT exported to ONNX (`ml/emotion/export_onnx.py`): a folder
with `model.onnx`, `tokenizer.json`, `labels.json` and `inputs.json`. The worker runs it on the CPU with
onnxruntime and the tokenizers library, without PyTorch. Which folder: `EMOTION_MODEL_DIR` (in Docker
`/data/models/emotion/<EMOTION_MODEL>`, mounted from `data/models` on the host). When the folder is not
there (CI, a fresh install) the rule baseline (`emotion_rules.py`) labels the sentences instead, and the
`annotator` field of the text file says which one did.
"""
import json
import logging
import os
import pathlib

from . import emotion_rules

lg = logging.getLogger("annotate.emotion")
BATCH = 32
MAX_TOKENS = 128


class Rules:
    name = "rules"

    def __call__(self, texts: list[str]) -> list[str]:
        return [emotion_rules.classify(t) for t in texts]


class Onnx:
    def __init__(self, folder: pathlib.Path):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        self.name = folder.name
        self.labels = json.loads((folder / "labels.json").read_text())
        self.inputs = json.loads((folder / "inputs.json").read_text())
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = int(os.environ.get("EMOTION_THREADS", "2"))   # several annotate containers
        self.session = ort.InferenceSession(str(folder / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tok.enable_truncation(MAX_TOKENS)
        self.tok.enable_padding(pad_id=self.tok.token_to_id("[PAD]") or 0)

    def __call__(self, texts: list[str]) -> list[str]:
        out = []
        for i in range(0, len(texts), BATCH):
            enc = self.tok.encode_batch(texts[i:i + BATCH])
            feed = {"input_ids": [e.ids for e in enc], "attention_mask": [e.attention_mask for e in enc],
                    "token_type_ids": [e.type_ids for e in enc]}
            logits = self.session.run(None, {k: self.np.array(feed[k], dtype=self.np.int64) for k in self.inputs})[0]
            out += [self.labels[j] for j in logits.argmax(-1)]
        return out


def load(folder: str | None = None):
    """The ONNX model in `folder` (default: EMOTION_MODEL_DIR), else the rules."""
    folder = folder or os.environ.get("EMOTION_MODEL_DIR")
    if folder and (pathlib.Path(folder) / "model.onnx").exists():
        m = Onnx(pathlib.Path(folder))
        lg.info("emotion model %s (%s)", m.name, ", ".join(m.labels))
        return m
    lg.warning("no emotion model at %s; using the rule baseline", folder or "(EMOTION_MODEL_DIR not set)")
    return Rules()
