#!/usr/bin/env python3
"""Bench runner, stdlib only. See PLAN.md §5.

  bench.py list | du | env <model> | fetch <model> | run <model> [--suite S] [--gpu A|B] [--limit N]
  bench.py report | clean <model> | serve
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STORE = ROOT / "store"
BUDGET_GB = 30.0
MIN_FREE_GB = 4.0
GPU_MATCH = {"A": "3080 Ti", "B": "3080"}  # B = plain 3080 (not Ti)


def models() -> dict:
    return tomllib.loads((ROOT / "models.toml").read_text())


def env_vars(gpu: str | None = None) -> dict:
    e = dict(os.environ)
    e.update(HF_HOME=str(STORE / "hf"), TORCH_HOME=str(STORE / "torch"), UV_CACHE_DIR=str(STORE / "uv-cache"),
             XDG_CACHE_HOME=str(STORE / "cache"), MODELSCOPE_CACHE=str(STORE / "modelscope"),
             PYTHONPATH=str(ROOT), HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    if gpu:
        e["CUDA_VISIBLE_DEVICES"] = gpu_index(gpu)
    return e


def gpu_index(letter: str) -> str:
    out = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.splitlines()
    want = GPU_MATCH[letter]
    for line in out:  # "GPU 0: NVIDIA GeForce RTX 3080 Ti (UUID: GPU-...)"
        idx, rest = line.split(":", 1)
        name = rest.split("(UUID")[0].strip()
        is_ti = "Ti" in name
        if want in name and (letter == "A") == is_ti:
            return idx.split()[1]
    sys.exit(f"GPU {letter} ({want}) not found in nvidia-smi -L")


def du_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    out = subprocess.run(["du", "-sb", str(p)], capture_output=True, text=True).stdout
    return int(out.split()[0]) if out else 0


def cmd_du(_a=None) -> float:
    real = STORE.resolve()
    total = 0
    print(f"store -> {real}")
    for d in sorted(real.iterdir()) if real.exists() else []:
        b = du_bytes(d)
        total += b
        print(f"  {d.name:<12} {b / 1e9:7.2f} GB")
        if d.name in ("models", "venvs") and d.is_dir():
            for sub in sorted(d.iterdir()):
                print(f"    {sub.name:<28} {du_bytes(sub) / 1e9:7.2f} GB")
    total = du_bytes(real)  # whole tree once: hardlinks (uv cache <-> venvs) counted once
    free = shutil.disk_usage(real).free / 1e9
    print(f"  total (dedup) {total / 1e9:.2f} GB / budget {BUDGET_GB} GB, left {BUDGET_GB - total / 1e9:.2f} GB; fs free {free:.1f} GB")
    return total / 1e9


def check_space(need_gb: float) -> None:
    used = du_bytes(STORE.resolve()) / 1e9
    free = shutil.disk_usage(STORE.resolve()).free / 1e9
    if used + need_gb > BUDGET_GB or free - need_gb < MIN_FREE_GB:
        sys.exit(f"REFUSED: need {need_gb:.1f} GB, store {used:.1f}/{BUDGET_GB} GB, fs free {free:.1f} GB. clean something first")


def cmd_list(_a):
    for k, m in models().items():
        w = STORE / "models" / m.get("weights", k)
        o = STORE / "out" / k / "results.jsonl"
        print(f"{k:<28} env={m.get('env', k):<14} size~{m.get('size_gb', '?')}GB fetched={'y' if w.exists() and any(w.iterdir()) else 'n'} ran={'y' if o.exists() else 'n'}")


def cmd_env(a):
    m = models()[a.model]
    env = m.get("env", a.model)
    req = ROOT / "envs" / f"{env}.txt"
    vdir = STORE / "venvs" / env
    if not vdir.exists():
        check_space(6.0)
        subprocess.run(["uv", "venv", "-p", m.get("python", "3.12"), str(vdir)], check=True, env=env_vars())
    if req.exists():
        subprocess.run(["uv", "pip", "install", "-p", str(vdir / "bin/python"), "--link-mode=hardlink", "-r", str(req)],
                       check=True, env=env_vars())
    print(f"env {env}: {vdir} ({du_bytes(vdir) / 1e9:.2f} GB)")


def cmd_fetch(a):
    m = models()[a.model]
    check_space(float(m.get("size_gb", 5)))
    dst = STORE / "models" / m.get("weights", a.model)
    for repo in m.get("repos", []):
        sub = dst / repo.split("/")[-1]
        cmd = ["hf", "download", repo, "--local-dir", str(sub)]
        for inc in m.get("include", []):
            cmd += ["--include", inc]
        print(" ".join(cmd))
        subprocess.run(cmd, check=True, env=env_vars())
    print(f"{a.model}: {du_bytes(dst) / 1e9:.2f} GB in {dst}")


def cmd_run(a):
    m = models()[a.model]
    env = m.get("env", a.model)
    py = STORE / "venvs" / env / "bin/python"
    if m.get("system_python"):
        py = Path(sys.executable)
    cmd = [str(py), str(ROOT / m["adapter"]), "--name", a.model,
           "--model-dir", str(STORE / "models" / m.get("weights", a.model)), "--device", "cuda:0"]
    for k, v in m.get("opts", {}).items():
        cmd += ["--opt", f"{k}={v}"]
    if a.suite:
        cmd += ["--suite", a.suite]
    if a.limit:
        cmd += ["--limit", str(a.limit)]
    if a.cases:
        cmd += ["--cases", *a.cases]
    print(" ".join(cmd), flush=True)
    log = STORE / "out" / f"{a.model}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w") as lf:
        p = subprocess.Popen(cmd, env=env_vars(a.gpu), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            sys.stdout.write(line)
            lf.write(line)
        rc = p.wait()
    print(f"exit {rc}, log {log}")
    sys.exit(rc)


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def _f(x, n=2):
    return "—" if x is None else f"{x:.{n}f}"


def cmd_report(_a):
    outs = sorted(p for p in (STORE / "out").glob("*/results.jsonl"))
    raw = ROOT / "results" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    suites = ["latency", "unit", "emotion", "hard", "stability", "en"]
    lines = ["# Summary (generated by `bench.py report`)", "",
             "RTF = synth time / audio time (lower = faster, < 1 = faster than realtime). VRAM = torch peak allocated; smi = process total incl. CUDA context.", "",
             "| model | GPU | load s | ok/total | " + " | ".join(f"RTF {s} med/p95" for s in suites) +
             " | short sent. latency s | VRAM peak MB | smi peak MB | repeat-20 dur spread % |",
             "|" + "---|" * (8 + len(suites))]
    for p in outs:
        name = p.parent.name
        info = json.loads((p.parent / "info.json").read_text()) if (p.parent / "info.json").exists() else {}
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        shutil.copy(p, raw / f"{name}.jsonl")
        (raw / f"{name}.info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
        ok = [r for r in rows if not r.get("error") and r.get("rtf")]
        cells = []
        for s in suites:
            xs = [r["rtf"] for r in ok if r["suite"] == s]
            cells.append(f"{_f(statistics.median(xs))} / {_f(_pct(xs, .95))}" if xs else "—")
        lat = [r for r in ok if r["suite"] == "latency"]
        short = min(lat, key=lambda r: r["chars"])["synth_s"] if lat else None
        rep = [r["audio_s"] for r in ok if r["case"].startswith("stab_rep_")]
        spread = (max(rep) - min(rep)) / statistics.mean(rep) * 100 if len(rep) > 1 else None
        vram = max([r.get("vram_peak_mb") or 0 for r in rows] or [0]) or None
        gpu = info.get("gpu_name", "?").replace("NVIDIA GeForce ", "")
        lines.append(f"| {name} | {gpu} | {_f(info.get('load_s'), 1)} | {len(ok)}/{len(rows)} | " + " | ".join(cells) +
                     f" | {_f(short)} | {vram or '—'} | {info.get('smi_peak_mb') or '—'} | {_f(spread, 1)} |")
    lines += ["", "Per-model notes: `results/<model>.md`. Listen: `./bench.py serve` → http://127.0.0.1:8077", ""]
    (ROOT / "results" / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


def cmd_clean(a):
    m = models()[a.model]
    d = STORE / "models" / m.get("weights", a.model)
    if d.exists():
        b = du_bytes(d)
        shutil.rmtree(d)
        print(f"removed {d} ({b / 1e9:.2f} GB)")
    hub = STORE / "hf" / "hub"
    for repo in m.get("cache_repos", []):
        c = hub / ("models--" + repo.replace("/", "--"))
        if c.exists():
            shutil.rmtree(c)
            print(f"removed cache {c}")


def cmd_serve(a):
    cmd = ["uv", "run", "--with", "flask", "python", str(ROOT / "player" / "app.py"), "--port", str(a.port)]
    os.execvpe(cmd[0], cmd, env_vars())


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("list")
    sp.add_parser("du")
    sp.add_parser("report")
    for c in ("env", "fetch", "clean"):
        sp.add_parser(c).add_argument("model")
    r = sp.add_parser("run")
    r.add_argument("model")
    r.add_argument("--suite", default="")
    r.add_argument("--gpu", default="A", choices=["A", "B"])
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--cases", nargs="*")
    s = sp.add_parser("serve")
    s.add_argument("--port", type=int, default=8077)
    a = ap.parse_args()
    {"list": cmd_list, "du": cmd_du, "env": cmd_env, "fetch": cmd_fetch, "run": cmd_run,
     "report": cmd_report, "clean": cmd_clean, "serve": cmd_serve}[a.cmd](a)


if __name__ == "__main__":
    main()
