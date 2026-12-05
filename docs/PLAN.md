# Plan (draft v0)

Kind: plan. State 2026-12-05: phase 3 (skeleton) in work; current step in `STATUS.md`.

Order (changed 2026-12-05, `ARCHITECTURE.md` D17, D18): design → spikes → skeleton → contracts + DDL → real workers → features → hardening.
Rule: the system runs end to end from the skeleton; later phases replace simple parts, they do not add layers.
Phases 2 and 3 below run in the order 3, 2. Phase 1: speed measured (`gpu_bench/results/REPORT.md`), listening ranking not done.

| # | Phase | Output | Course item covered |
|---|---|---|---|
| 0 | **Architecture + DB design** (done) | `ARCHITECTURE.md`, `DB.md`, this plan; reviewed and agreed | architecture diagram, decomposition rationale, deployment diagram, logical DB schema |
| 1 | Spikes (throwaway scripts) | measured speed (RTF) + Russian quality per TTS model; sentence splitter choice; extraction libraries + their licences | BA risks R1, R9 |
| 2 | Contracts + DDL | OpenAPI per service, AsyncAPI for events; migrations, roles, seed scripts, data dictionary; indexes, views, triggers, functions | contracts; DDL in Git, 3NF, roles, seeds, high-grade DB items |
| 3 | Walking skeleton | compose: gateway, `auth` (guest only), `library` upload, `pipeline` queue, `extract` (EPUB) and rules `annotate` workers, real GPU `tts` worker (one model), web player polling the manifest | 3 services, gateway, broker, health endpoints, correlation id |
| 4 | Real workers | `extract`: PDF, DOCX; `annotate`: emotion classifier; `tts`: fast model, then expressive | BA Must stories US-02..10 |
| 5 | Features | sentence highlight + click to seek, prioritise, voice switch, resume, Google sign-in | BA US-01, 11, 13..17 |
| 6 | Hardening | worker-kill test, load test of manifest, access-control tests, rate limit, tracing + dashboards, CI, coverage | fault tolerance, tracing; BA NFR-3, 4, 6, 9, 10 |
| later | Extras | LLM annotator with character voices (`ARCHITECTURE.md` §12); e-mail sign-in; usage limits in `pipeline`; desktop worker; Android wrapper / PWA | — |

## Phase 0 checklist

- [ ] Agree components and ownership (`ARCHITECTURE.md` §2–4)
- [ ] Agree main flow and job life cycle (§5–6)
- [ ] Agree logical schema (`DB.md` §2–4), close its open points
- [ ] Close `ARCHITECTURE.md` §10 points 2–5
- [ ] Export diagrams to images for the course reports
- [ ] `git init`, first commit

## Not in the plan until asked

Protocol details (endpoints, event payloads), framework choices inside services, CI layout.
