"""Listening player: autodiscovers store/out/<model>/{info.json,results.jsonl,*.wav} and cases/*.jsonl.

Run: ./bench.py serve   (or: uv run --with flask python player/app.py --port 8077)
"""
import argparse
import json
from pathlib import Path

from flask import Flask, abort, jsonify, send_file, send_from_directory

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "store" / "out"
CASES = ROOT / "cases"
app = Flask(__name__, static_folder=None)


def read_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("//")]


@app.get("/api/data")
def data():
    cases = []
    for p in sorted(CASES.glob("*.jsonl")):
        cases += read_jsonl(p)
    models = {}
    for d in sorted(OUT.iterdir()) if OUT.exists() else []:
        rj = d / "results.jsonl"
        if not d.is_dir() or d.name == "dummy" or not rj.exists():
            continue
        info = json.loads((d / "info.json").read_text()) if (d / "info.json").exists() else {}
        rows = {r["case"]: {k: r.get(k) for k in ("rtf", "audio_s", "synth_s", "error")}
                for r in read_jsonl(rj) if (d / f"{r['case']}.wav").exists()}
        if rows:
            models[d.name] = dict(info={k: info.get(k) for k in ("licence", "gpu_name", "load_s", "rtf_median",
                                                                   "emotion_control", "voices", "backend")},
                                  clips=rows)
    return jsonify(cases=cases, models=models)


@app.get("/audio/<model>/<case>.wav")
def audio(model, case):
    p = (OUT / model / f"{case}.wav").resolve()
    if not str(p).startswith(str(OUT.resolve())) or not p.exists():
        abort(404)
    return send_file(p, mimetype="audio/wav", conditional=True)


@app.get("/")
def index():
    return send_from_directory(Path(__file__).parent, "index.html")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8077)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    app.run(host=a.host, port=a.port, debug=False, threaded=True)
