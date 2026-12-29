# Docs index

Kind: index. State 2026-12-30: 9 docs and the OpenAPI files.

| Question | Doc |
|---|---|
| What must the app do | [SUMMARY.md](SUMMARY.md): requirements, taken from the BA document |
| Which parts exist and why, decisions `D<n>`, open design points | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Which tables, keys, relations | [DB.md](DB.md) (logical schema; the SQL is in `db/migrations/`) |
| How the running code works: containers, request path, events, storage, DB roles | [as-built.md](as-built.md) |
| Which HTTP calls each screen of the web app makes, answer shapes, polling | [web-api.md](web-api.md) (beta contract, D23) |
| Exact request and answer schemas of each service (OpenAPI 3.0, made from the code) | [api/](api/): `auth.json`, `library.json`, `pipeline.json`; open in Swagger UI at `/api/<service>/docs` on a running stack |
| What runs today, what is next, what waits for a decision | [STATUS.md](STATUS.md) |
| Phases and their order | [PLAN.md](PLAN.md) |
| How the emotion of a sentence is found: data, the five methods compared, results, the book test set | [emotion.md](emotion.md) (study doc; generated table in `../ml/emotion/results/REPORT.md`) |
| Which TTS models were measured | [../gpu_bench/results/REPORT.md](../gpu_bench/results/REPORT.md) |

Rules for these docs:
- `ARCHITECTURE.md` = the design (target). `as-built.md` = what the code does now, with exact names. A difference between them is listed in `as-built.md` "Differences from the design".
- A decision is written once, in `ARCHITECTURE.md` §9; other docs cite `D<n>`.
- State and next steps only in `STATUS.md`.
- `as-built.md` is updated in the same commit as the code it describes.
- Diagrams: Mermaid in the doc; `diagrams/*.svg` for presentations. PNG exports are not in Git.
