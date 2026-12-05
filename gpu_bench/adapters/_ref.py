"""Reference-voice helper. opts.ref = 'ru_ref' (native Russian LibriVox clip, default) | 'qwen3_ryan_lat06' (old synthetic ref).
Returns (wav_path, transcript)."""
import json
from benchlib import ROOT


def get_ref(opts):
    name = opts.get("ref", "ru_ref")
    wav = ROOT / f"store/refs/{name}.wav"
    if name == "ru_ref":
        text = (ROOT / "store/refs/ru_ref.txt").read_text(encoding="utf-8").strip()
    else:
        text = next(json.loads(l)["text"] for l in open(ROOT / "cases/latency.jsonl") if '"lat_06"' in l)
    return wav, text
