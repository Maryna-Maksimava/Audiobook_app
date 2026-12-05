#!/usr/bin/env python3
"""Digest of a bench run: per-suite RTF, wav sanity (dur, RMS), chars/s. usage: digest.py <name>"""
import json, sys, statistics as st, wave
import numpy as np
from pathlib import Path
n = sys.argv[1]; d = Path(__file__).resolve().parent.parent / "store/out" / n
rows = [json.loads(l) for l in open(d / "results.jsonl")]
info = json.load(open(d / "info.json"))
ok = [r for r in rows if not r.get("error")]
print(n, "ok", len(ok), "/", len(rows), "load_s", info.get("load_s"), "voice", info.get("voices", {}).get("ru"),
      "vram_load", info.get("vram_after_load_mb"), "smi_peak", info.get("smi_peak_mb"), "vram_peak", max([r.get("vram_peak_mb") or 0 for r in rows]))
for r in rows:
    if r.get("error"): print("ERR", r["case"], r["error"][:120])
for s in sorted({r["suite"] for r in rows}):
    x = [r["rtf"] for r in ok if r["suite"] == s]
    if x: print(f"  {s:<10} n={len(x):2} rtf med {st.median(x):.3f} p95 {sorted(x)[int(.95*(len(x)-1))]:.3f}")
lat = [r for r in ok if r["suite"] == "latency"]
if lat: m = min(lat, key=lambda r: r["chars"]); print("  short-sent latency", m["synth_s"], "s", m["chars"], "chars")
x = [r["rtf"] for r in ok]; print(f"  overall rtf med {st.median(x):.3f} p95 {sorted(x)[int(.95*(len(x)-1))]:.3f}")
bad = []
for r in ok:
    w = wave.open(str(d / f"{r['case']}.wav")); a = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
    rms = float(np.sqrt((a ** 2).mean())) if len(a) else 0; cps = r["chars"] / max(r["audio_s"], 1e-3)
    if rms < 0.01 or not 5 <= cps <= 30: bad.append((r["case"], round(rms, 3), round(cps, 1), r["audio_s"]))
print("  suspicious (rms<.01 or chars/s outside 5..30):", bad)
rep = [r["audio_s"] for r in ok if r["case"].startswith("stab_rep")]
if rep: print("  rep20 audio_s min/max", min(rep), max(rep))
for r in ok:
    if r["case"].startswith("stab_long"): print("  stab_long", r["chars"], "chars ->", r["audio_s"], "s")

for r in ok:
    if r["case"].startswith("stab_long"):
        w = wave.open(str(d / f"{r['case']}.wav")); a = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
        print("  stab_long last-0.5s rms", round(float(np.sqrt((a[-w.getframerate() // 2:] ** 2).mean())), 4), "chars/s", round(r["chars"] / r["audio_s"], 1))
