# audiobookapp

Self-hosted app: upload PDF / EPUB / DOCX → server pipeline → multi-voice, emotion-aware audiobook with a text-synced web player. Study project (BA thesis + Database and Microservices courses). Russian first, English second.

## Docs (read before code)
- `docs/SUMMARY.md` requirements (from the BA document), `docs/ARCHITECTURE.md` components, flows, decisions `D<n>` (§9), open points (§10), `docs/DB.md` logical schema, `docs/PLAN.md` phases.
- `gpu_bench/results/REPORT.md` measured TTS models; listening ranking not done.
- A decision is defined once in `ARCHITECTURE.md` §9; elsewhere cite `D<n>`.

## Layout
- `libs/common` (`ab_common`: app factory, config, log with trace id, migrate, events, storage), `services/{auth,library,pipeline}` (FastAPI), `workers/` (textprep, tts), `web/` (Vue), `db/migrations/<schema>/NNNN_*.sql`, `deploy/` (compose, nginx, postgres init).
- No ORM: psycopg 3 + raw SQL (D13). A service touches only its own schema; cross-service data goes by event (outbox → RabbitMQ → inbox).

## Run
- `make up` (build + start, waits for healthy), `make health`, `make logs`, `make wipe` (drops volumes; needed after a change of `deploy/postgres/init.sh`).
- Gateway on `:8090` (`GATEWAY_PORT` in `deploy/.env`); host ports 8080 and 5432 are taken on the dev PC.

## Working rules
- Commit eagerly, without asking: one commit per working step, after it was run. Git identity is repo-local (Maryna).
- PNGs and `docs.zip` are not committed (`.gitignore`).
