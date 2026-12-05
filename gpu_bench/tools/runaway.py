#!/usr/bin/env python3
"""runaway (audio_s > 2x chars/13) and too-short (< 0.4x) clips + stab_long. usage: runaway.py <name>"""
import json, sys, wave
import numpy as np
from pathlib import Path
d = Path(__file__).resolve().parent.parent / "store/out" / sys.argv[1]
for l in open(d / "results.jsonl"):
    r = json.loads(l)
    if r.get("error"): print("ERR", r["case"], r["error"][:100]); continue
    exp = r["chars"] / 13
    tag = "RUNAWAY" if r["audio_s"] > 2 * exp else "SHORT" if r["audio_s"] < 0.4 * exp else ""
    if tag or r["case"] == "stab_long":
        w = wave.open(str(d / f"{r['case']}.wav")); a = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
        t = a[-w.getframerate() // 2:]
        print(f"{tag or 'INFO':8} {r['case']:<20} chars={r['chars']} audio={r['audio_s']:.1f}s exp~{exp:.1f}s tailRMS={float(np.sqrt((t**2).mean())):.3f}")
