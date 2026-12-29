# audiobookapp

Self-hosted app: upload PDF / EPUB / DOCX → server pipeline → multi-voice, emotion-aware audiobook with a text-synced web player. Study project (BA thesis + Database and Microservices courses). Russian first, English second.

## Docs (read before code)
- Index: `docs/README.md`. Design: `docs/ARCHITECTURE.md` (decisions `D<n>` in §9, open points §10), `docs/DB.md`. Running code: `docs/as-built.md`. State + next step + open owner questions: `docs/STATUS.md`.
- `gpu_bench/results/REPORT.md` measured TTS models.

## Docs are part of each step
- Readers are people who study the system (thesis, course reports), not only agents: explain a mechanism in plain sentences, name the files and tables, add a Mermaid diagram where parts talk to each other.
- Every code step updates `docs/as-built.md` (how it works now) and `docs/STATUS.md` (ran / next) in the same commit; a new decision goes to `ARCHITECTURE.md` §9; a new doc gets a row in `docs/README.md`.
- Use the `write-doc` skill before writing or restructuring a doc (kind + dated state line, one owner doc per fact, sentence rules).

## Layout
- `libs/common` (`ab_common`: app factory, config, log with trace id, migrate, events, storage), `services/{auth,library,pipeline}` (FastAPI), `workers/textprep` (two worker programs: `extract`, `annotate`), `workers/tts` (worker `tts`; adapters `qwen3` on the GPU, `tone` for tests), `web/` (Vue 3 + Vite; built into the gateway image), `ml/emotion` (emotion classifier study, own env `.venv-ml`, `make emotion-train`; models land in `data/models/emotion`), `db/migrations/<schema>/NNNN_*.sql`, `deploy/` (compose, nginx, postgres init).
- No ORM: psycopg 3 + raw SQL (D13). A service touches only its own schema; cross-service data goes by event (outbox → RabbitMQ → inbox).

## Run
- `make up` (build + start, waits for healthy), `make health`, `make logs`, `make wipe` (drops volumes; needed after a change of `deploy/postgres/init.sh`).
- Web: real speech: `make tts` runs the Qwen3 worker on this PC's GPU (host process, `make tts-env` and `make voice-samples` once); `make tts-test` starts the test speech worker on the dev stack instead (tones; `make tts-test-stop`); `cd web && npm run dev` serves the app on :5173 against the dev stack.
- Tests: `make test` (unit, nothing running), `make test-web` (vitest + type check), `make test-int` (own compose project `abtest` on :8091, removed after; `KEEP=1` keeps it; ends with the browser test `make e2e`, needs `cd web && npm ci && npx playwright install chromium` once), `make cov`, `make openapi` (rewrite `docs/api/*.json` after an API change; CI fails if stale). CI: `.github/workflows/tests.yml`.
- Files: `data/blobs/` on the host (not in Git), shared by `library` and the workers.
- Gateway on `:8090` (`GATEWAY_PORT` in `deploy/.env`); host ports 8080 and 5432 are taken on the dev PC.
- Sign-in: `deploy/.env` needs `AUTH_JWT_SECRET` (32+ characters); Google sign-in stays off until `AUTH_GOOGLE_CLIENT_ID` is set there. Tests sign in as guests (`tests/integration/conftest.py`, `guest()`).

## Working rules
- Commit eagerly, without asking: one commit per working step, after it was run. Git identity is repo-local (Maryna).
- PNGs and `docs.zip` are not committed (`.gitignore`).
- Remote `origin` = `git@github.com:Maryna-Maksimava/Audiobook_app.git`, branch `master`. This repo pushes with the key `~/.ssh/id_work` (GitHub account Maryna-Maksimava), set in the repo-local `core.sshCommand`; a new clone needs `git config core.sshCommand "ssh -i ~/.ssh/id_work -o IdentitiesOnly=yes"`.
