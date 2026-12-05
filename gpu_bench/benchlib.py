"""Shared adapter code. Runs inside each model's venv (needs numpy; torch optional).

Adapter contract: see PLAN.md §5. Usage at the bottom of every adapter:
    if __name__ == "__main__": run_cli(Model)
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
import traceback
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
STORE = ROOT / "store"

EMOTIONS = ["joy", "sadness", "surprise", "fear", "anger", "neutral"]

WARMUP_TEXT = {"ru": "Привет, это короткая проверка голоса.", "en": "Hello, this is a short voice check."}


@dataclass
class Result:
    wav: np.ndarray          # float32 mono, -1..1
    sr: int
    marks: list | None = None  # optional timings [(start_s, end_s, text), ...]
    ignored_style: list = field(default_factory=list)


class Adapter:
    name = "base"
    opts: dict = {}  # from models.toml `opts`, strings

    def info(self) -> dict:
        """licence, languages, params, sample_rate, emotion_control, timings, hf_repos, notes"""
        return {}

    def load(self, model_dir: Path, device: str) -> None:
        raise NotImplementedError

    def voices(self, lang: str) -> list[str]:
        return ["default"]

    def synth(self, text: str, lang: str, voice: str, style: dict) -> Result:
        raise NotImplementedError


# ---------- helpers usable by adapters ----------

def to_f32_mono(x) -> np.ndarray:
    try:
        import torch
        if isinstance(x, torch.Tensor):
            x = x.detach().float().cpu().numpy()
    except ImportError:
        pass
    x = np.asarray(x, dtype=np.float32)
    x = np.squeeze(x)
    if x.ndim == 2:  # (ch, n) or (n, ch)
        x = x.mean(axis=0 if x.shape[0] < x.shape[1] else 1)
    return x.astype(np.float32)


def style_keys_ignored(style: dict, used: set[str]) -> list[str]:
    return sorted(k for k in style if k not in used)


def write_wav(path: Path, wav: np.ndarray, sr: int) -> None:
    pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())


def _torch():
    try:
        import torch
        return torch if torch.cuda.is_available() else None
    except ImportError:
        return None


def _smi_mem_mb() -> int | None:
    """GPU memory of this process per nvidia-smi (includes CUDA context)."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10).stdout
        pid = os.getpid()
        for line in out.splitlines():
            p, m = [s.strip() for s in line.split(",")]
            if int(p) == pid:
                return int(m)
    except Exception:
        pass
    return None


def _sync(t):
    if t is not None:
        t.cuda.synchronize()


def load_cases(paths: list[str], suites: set[str] | None) -> list[dict]:
    cases = []
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            c = json.loads(line)
            if suites and c["suite"] not in suites:
                continue
            cases.append(c)
    return cases


def run_cli(model_cls) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", nargs="+", default=sorted(str(p) for p in (ROOT / "cases").glob("*.jsonl")))
    ap.add_argument("--suite", default="", help="comma list; empty = all")
    ap.add_argument("--out", default=None)
    ap.add_argument("--device", default="cuda:0")
    ap.add_argument("--voice", default=None)
    ap.add_argument("--model-dir", default=None)
    ap.add_argument("--name", default=None, help="result name (models.toml key); default = adapter name")
    ap.add_argument("--opt", action="append", default=[], help="adapter option k=v (from models.toml `opts`)")
    ap.add_argument("--limit", type=int, default=0, help="max cases (smoke test)")
    a = ap.parse_args()

    m = model_cls()
    m.opts = dict(o.split("=", 1) for o in a.opt)
    name = a.name or m.name
    out = Path(a.out) if a.out else STORE / "out" / name
    out.mkdir(parents=True, exist_ok=True)
    model_dir = Path(a.model_dir) if a.model_dir else STORE / "models" / name
    suites = set(s for s in a.suite.split(",") if s) or None
    cases = load_cases(a.cases, suites)
    if a.limit:
        cases = cases[: a.limit]
    t = _torch()
    gpu_name = t.cuda.get_device_name(0) if t else "cpu"
    if str(m.info().get("device", "")).startswith("cpu"):
        gpu_name, t = "cpu", None
    partial = bool(suites or a.limit or a.cases != ap.get_default("cases"))

    t0 = time.perf_counter()
    m.load(model_dir, a.device)
    _sync(t)
    load_s = time.perf_counter() - t0
    vram_after_load = t.cuda.memory_allocated() // 2**20 if t else None

    voices = {lang: (a.voice or m.voices(lang)[0]) for lang in ("ru", "en")}
    t0 = time.perf_counter()
    try:
        m.synth(WARMUP_TEXT["ru"], "ru", voices["ru"], {})
        warm_err = None
    except Exception as e:
        warm_err = repr(e)[:300]
    _sync(t)
    warm_s = time.perf_counter() - t0

    info = dict(m.info())
    info.update(name=name, opts=m.opts, gpu_name=gpu_name, load_s=round(load_s, 2), warmup_s=round(warm_s, 2),
                warmup_error=warm_err, vram_after_load_mb=vram_after_load, voices=voices,
                smi_mb_after_load=_smi_mem_mb(), started=time.strftime("%Y-%m-%d %H:%M:%S"))
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{name}] loaded in {load_s:.1f}s, warmup {warm_s:.1f}s, {len(cases)} cases on {gpu_name}", flush=True)

    rows = []
    smi_peak = 0
    res_path = out / ("results.partial.jsonl" if partial else "results.jsonl")
    with open(res_path, "w", encoding="utf-8") as f:
        for i, c in enumerate(cases):
            lang = c.get("lang", "ru")
            style = c.get("style") or {}
            row = dict(case=c["id"], suite=c["suite"], group=c.get("group"), model=name,
                       voice=voices[lang], lang=lang, chars=len(c["text"]), gpu_name=gpu_name)
            if t:
                t.cuda.reset_peak_memory_stats()
            try:
                t0 = time.perf_counter()
                r = m.synth(c["text"], lang, voices[lang], style)
                _sync(t)
                dt = time.perf_counter() - t0
                wav = to_f32_mono(r.wav)
                audio_s = len(wav) / r.sr
                write_wav(out / f"{c['id']}.wav", wav, r.sr)
                row.update(audio_s=round(audio_s, 3), synth_s=round(dt, 3),
                           rtf=round(dt / audio_s, 4) if audio_s > 0 else None,
                           sr=r.sr, ignored_style=r.ignored_style, marks=r.marks, error=None)
            except Exception as e:
                row.update(audio_s=None, synth_s=None, rtf=None, error=repr(e)[:500])
                traceback.print_exc()
            if t:
                row["vram_peak_mb"] = t.cuda.max_memory_allocated() // 2**20
            if i % 10 == 0:
                s = _smi_mem_mb()
                if s:
                    smi_peak = max(smi_peak, s)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            rows.append(row)
            print(f"  {c['id']:<22} rtf={row.get('rtf')} audio={row.get('audio_s')} err={row['error'] and row['error'][:80]}", flush=True)

    if partial:  # merge into the full results by case id; untouched cases keep their old rows
        old = out / "results.jsonl"
        merged = {}
        if old.exists():
            for l in old.read_text(encoding="utf-8").splitlines():
                if l.strip():
                    r = json.loads(l); merged[r["case"]] = r
        merged.update({r["case"]: r for r in rows})
        old.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in merged.values()), encoding="utf-8")
        res_path.unlink()
        rows = list(merged.values())
    ok = [r for r in rows if r["error"] is None and r["rtf"]]
    info.update(cases=len(rows), errors=len(rows) - len(ok), smi_peak_mb=smi_peak or None,
                rtf_median=round(statistics.median([r["rtf"] for r in ok]), 4) if ok else None,
                finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{name}] done: {len(ok)}/{len(rows)} ok, median rtf {info['rtf_median']}", flush=True)
