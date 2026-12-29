"""Zero-shot LLM: Qwen3-4B-Instruct-2507 (Apache-2.0), no training. The sentence goes into a short prompt
that lists the six labels; instead of free generation the answer is read from the model's next-token
scores, restricted to the first token of each label word, so the answer is always one of the six.
Needs about 8 GB of GPU memory (bfloat16)."""
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from common import EVAL_SETS, LABELS, save, splits

REPO = "Qwen/Qwen3-4B-Instruct-2507"
SYSTEM = "You label the emotion of single sentences from Russian books and posts."
PROMPT = ("Sentence: «{text}»\n\nWhich emotion does this sentence express? Answer with exactly one word: "
          "joy, sadness, surprise, fear, anger, or neutral (no clear emotion).")


@torch.no_grad()
def main() -> None:
    tok = AutoTokenizer.from_pretrained(REPO)
    tok.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(REPO, dtype=torch.bfloat16, device_map="cuda").eval()
    first = [tok.encode(l, add_special_tokens=False)[0] for l in LABELS]
    assert len(set(first)) == len(LABELS), "label words must start with different tokens"
    s = splits()
    for name in EVAL_SETS:
        if name not in s:
            continue
        texts, preds, t0 = list(s[name]["text"]), [], time.perf_counter()
        for i in range(0, len(texts), 32):
            chats = [tok.apply_chat_template([{"role": "system", "content": SYSTEM},
                                              {"role": "user", "content": PROMPT.format(text=t)}],
                                             tokenize=False, add_generation_prompt=True) for t in texts[i:i + 32]]
            enc = tok(chats, return_tensors="pt", padding=True).to("cuda")
            logits = model(**enc).logits[:, -1, first]
            preds += [LABELS[j] for j in logits.argmax(-1).tolist()]
        ms = (time.perf_counter() - t0) * 1000 / len(texts)
        save("llm-zeroshot", name, s[name], preds, {"repo": REPO, "ms_per_sentence_gpu": ms,
                                                    "vram_peak_gb": torch.cuda.max_memory_allocated() / 1e9})


if __name__ == "__main__":
    main()
