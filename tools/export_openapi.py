#!/usr/bin/env python3
"""Write the OpenAPI 3.0 document of each service to docs/api/<service>.json.

usage: uv run python tools/export_openapi.py          write the files
       uv run python tools/export_openapi.py --check  exit 1 if a file differs from the code (CI)

The document is built from the code (routes, Pydantic models, docstrings) without starting the service:
no database or broker is needed. It is the same document the service serves at /openapi.json.
"""
import importlib
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "api"
SERVICES = {"auth": "ab_auth.main", "library": "ab_library.main", "pipeline": "ab_pipeline.main"}


def documents() -> dict[str, str]:
    os.environ.setdefault("DB_DSN", "postgresql://unused")    # config.load needs it; nothing connects
    out = {}
    for name, module in SERVICES.items():
        app = importlib.import_module(module).app
        out[name] = json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"
    return out


def main(check: bool) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    stale = []
    for name, text in documents().items():
        path = OUT / f"{name}.json"
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path.relative_to(ROOT).as_posix())
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(path.relative_to(ROOT).as_posix())
    if stale:
        print("out of date, run `make openapi`: " + ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
