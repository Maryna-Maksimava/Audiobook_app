# As built: how the running code works

Kind: area doc. State 2026-12-05: skeleton steps S1–S3 run (gateway, three services, upload, job queue with the worker protocol). The protocol was exercised with curl; no worker program, no sign-in, no web page yet.
Design and reasons: `ARCHITECTURE.md`. What is next: `STATUS.md`.

One section per mechanism, with the names used in the code. Terms (outbox, lease, trace id, ...): `ARCHITECTURE.md` §2 "Terms used below".

## 1. What runs

`make up` starts 7 containers from `deploy/compose.yml`:

| Container | Image | Role |
|---|---|---|
| `gateway` | nginx 1.29 | the only published port (host `:8090`); forwards `/api/<service>/...` |
| `auth`, `library`, `pipeline` | `audiobook-svc` (one image, built from `deploy/Dockerfile.svc`; the command selects the service) | FastAPI services on port 8000, reachable only inside the `internal` network |
| `postgres` | PostgreSQL 17 | one database `audiobook`, schemas `auth`, `library`, `pipeline` |
| `rabbitmq` | RabbitMQ 4 | exchange `audiobook.events` |
| `migrate` | `audiobook-svc` | runs once at start, applies new SQL files, exits |

```mermaid
flowchart LR
    c["curl / browser"] -->|"HTTP :8090"| gw["gateway (nginx)"]
    gw -->|"/api/auth/*"| auth
    gw -->|"/api/library/*"| lib["library"]
    gw -->|"/api/pipeline/*"| pipe["pipeline"]
    auth -->|"role auth_app"| pg[("postgres")]
    lib -->|"role library_app"| pg
    pipe -->|"role pipeline_app"| pg
    lib -->|"files"| vol[("data/blobs")]
    lib -.->|"book.uploaded"| mq{{"rabbitmq"}}
    mq -.->|"book.uploaded"| pipe
    pipe -.->|"book.extracted, chunk.ready, chunk.failed"| mq
    w["worker (curl for now)"] -->|"claim, heartbeat, complete, fail"| gw
    mig["migrate (one-shot)"] -->|"role migrator"| pg
```

Start order: `postgres` healthy → `migrate` finished → services. `make up` returns when each service answers `/health`.

## 2. Code layout

| Path | Holds |
|---|---|
| `libs/common/src/ab_common/` | code shared by the services: `app.py` (app factory), `config.py` (settings from environment), `log.py`, `events.py`, `storage.py`, `migrate.py` |
| `services/<name>/src/ab_<name>/` | one Python package per service; `main.py` creates the app, other files hold its endpoints |
| `db/migrations/<schema>/NNNN_*.sql` | the schema of each service, as numbered SQL files |
| `deploy/` | `compose.yml`, `nginx/nginx.conf`, `postgres/init.sh`, `.env.example` |

A service is created by `create_app("<name>", routers=[...], outbox=True|False)`. The factory gives every service a DB connection pool, the trace id middleware and `/health`. Options: `outbox=True` starts the event relay loop, `consume={topic: handler}` starts the event consumer, `tasks=[...]` starts background loops (the lease sweeper in `pipeline`).

## 3. Path of a request

1. The client calls `http://<host>:8090/api/library/books`.
2. nginx matches `/api/(auth|library|pipeline)/(.*)`, forwards to `http://library:8000/books`, and sets the header `X-Request-Id` to a new random id. A value sent by the client is replaced.
3. The service copies the id into its log context. Every log line of this request has it in the field `trace`. The response carries the same header.
4. If the request writes an event, the id is stored in the outbox row and sent as the message header `trace_id` (§5).

Log line format (JSON, one per line): `ts`, `lvl`, `svc`, `trace`, `log`, `msg`.

`GET /api/<service>/health` answers `{"service", "status", "db_role"}`; status 503 when the database does not answer.

## 4. Upload (`library`)

| Endpoint | Does |
|---|---|
| `POST /books` (multipart field `file`) | checks type and size, stores the file, inserts the book, writes the event; answers 201 with the book |
| `GET /books` | books of the calling user, newest first |
| `GET /books/{id}` | one book; 404 also when it belongs to another user |

The calling user is the header `X-User-Id` (a UUID). Until the sign-in step (S5) the client sends it itself and nobody verifies it.

Checks, in order: extension is `pdf`, `epub` or `docx` (else 415); the first bytes match the type, `%PDF-` or the ZIP signature (else 415); size ≤ 100 MB (else 413). On any failure nothing stays on disk and no row is written.

```mermaid
sequenceDiagram
    actor U as client
    participant G as gateway
    participant L as library
    participant V as volume blobs
    participant D as postgres (schema library)
    participant Q as rabbitmq

    U->>G: POST /api/library/books (file)
    G->>L: POST /books + X-Request-Id
    L->>V: write books/<id>/source.<ext>
    L->>D: one transaction: insert book, insert outbox row
    L-->>U: 201 book
    loop relay, every 0.5 s when idle
        L->>D: read unpublished outbox rows
        L->>Q: publish book.uploaded
        L->>D: set published_at
    end
```

## 5. Events

A service never publishes to RabbitMQ from a request handler. It writes a row into its own `outbox` table in the same transaction as the data change (`events.emit`). The relay loop (`events.relay`, one per service process) publishes the rows. If the service stops between the commit and the publish, the row is still there and is published after restart.

| Item | Value |
|---|---|
| Exchange | `audiobook.events`, type topic, durable |
| Routing key | the event name, e.g. `book.uploaded` |
| Message id | the outbox row id; the consumer uses it to skip a second delivery |
| Headers | `trace_id` |
| Body | JSON |
| Delivery | at least once: a row is marked published after the broker confirmed the message; a crash in between sends it again |

Event catalogue (grows per step):

| Event | Publisher | Body |
|---|---|---|
| `book.uploaded` | `library` | `book_id`, `owner_id`, `file_key`, `file_type`; later `profile` (render profile, D15) |
| `book.extracted` | `pipeline` | `book_id`, `text_key`, `chunks[]` = `seq`, `chapter`, `first_sentence`, `sentence_count` |
| `chunk.ready` | `pipeline` | `book_id`, `seq`, `chapter`, `profile`, `segments[]` as reported by the worker |
| `chunk.failed` | `pipeline` | `book_id`, `seq`, `chapter`, `first_sentence`, `sentence_count`, `profile`, `error` |
| `book.extract_failed` | `pipeline` | `book_id`, `error` |

Consumer (`events.consume`): each service has one durable queue `<service>.events`, bound to the event names it handles. Per message, in one transaction: insert the message id into `inbox`; if the id was new, run the handler. The ack goes to the broker after the commit. A second delivery of the same message finds the id and is skipped. A handler that raises puts the message back after 1 s; there is no dead-letter queue yet, so a message that always fails loops.

Consumers now: `pipeline` handles `book.uploaded`. Nobody handles the `pipeline` events yet (S4a: `library`).

## 6. File storage

Files live in the host directory `data/blobs` (not in Git), mounted in `library` at `/data/blobs` (D19). A host directory, not a Docker volume, because the `tts` worker runs on the host (D22) and uses the same files (D21). The service containers run with the developer's user id so the files are not owned by root. Code uses only `ab_common.storage.Storage`: `put(key, stream, max_bytes)`, `open(key)`, `delete(key)`, `delete_prefix(prefix)`. `put` writes `<name>.part` and renames it, so a reader never sees half a file.

| Key | Content |
|---|---|
| `books/<book_id>/source.<ext>` | the uploaded file |
| `books/<book_id>/text.json` | extracted chapters and sentences; written by `textprep` (S4a), the key is fixed by `pipeline` in the job |

## 7. Database

- `deploy/postgres/init.sh` runs once, on an empty data volume. It creates the role `migrator`, and per service a schema and a role `<service>_app` with SELECT / INSERT / UPDATE / DELETE on the tables of that schema only. `library_app` reading `pipeline.outbox` gets `permission denied` (checked 2026-12-05).
- Each `<service>_app` role has `search_path` set to its schema, so the service SQL names tables without a prefix.
- `python -m ab_common.migrate db/migrations` applies files in name order, each in one transaction, and records them in `<schema>.schema_migrations`. A file that was applied is never edited; a change is a new file.
- SQL is written by hand, executed with psycopg 3 (D13).

Tables now:

| Schema | Tables |
|---|---|
| `auth` | `outbox` |
| `library` | `book`, `outbox`, `inbox` |
| `pipeline` | `chunk`, `job`, `job_attempt`, `outbox`, `inbox`; functions `claim_job`, `requeue_expired` |

`library.book` is the skeleton version: `file_type` and `status` are text columns with a CHECK, not the reference tables of `DB.md` §3 (`DB.md` §7 point 2 is open).

## 8. Job queue and worker protocol (`pipeline`)

A job is one row in `pipeline.job`. Workers are clients: they ask for work over HTTP, there is no connection from `pipeline` to a worker.

| Endpoint (under `/api/pipeline`) | Body | Answer |
|---|---|---|
| `POST /jobs/claim` | `worker` (name), `kinds[]`, `models[]`, `lease_s` (default 60) | 200 + job (`id`, `kind`, `book_id`, `attempts`, `lease_until`, `payload`), or 204 when nothing fits |
| `POST /jobs/{id}/heartbeat` | `worker`, `lease_s` | 200 + new `lease_until`; 409 = lease lost, the worker must stop |
| `POST /jobs/{id}/complete` | `worker`, `result` | 200; 409 = lease lost, result dropped; 422 = result has the wrong shape, job stays leased |
| `POST /jobs/{id}/fail` | `worker`, `error` | 200 + new status (`queued` or `failed`) |
| `GET /jobs?book_id=` | | debug list |

Life of a job: `queued → leased → done`. From `leased` it goes back to `queued` when the worker reports a failure or stops sending heartbeats; the third failed attempt makes it `failed` and `pipeline` publishes `chunk.failed` (or `book.extract_failed`).

- Claim = SQL function `claim_job`: picks the first queued row by `priority, created_at` with `FOR UPDATE SKIP LOCKED`, so two workers asking at the same moment get different jobs. It sets the lease and writes a `job_attempt` row.
- Lease expiry = SQL function `requeue_expired`, called by the sweeper loop in `pipeline` every 2 s. A killed worker loses nothing: its job returns to the queue when the lease runs out (NFR-6).
- `job_attempt` keeps one row per try (`done`, `failed`, `expired`): the history for speed statistics.
- `complete` runs in one transaction: job → `done`, attempt closed, follow-up jobs inserted, event written to the outbox.

What follows a finished job (`jobs.py`, `AFTER`):

| Kind | Worker reports | `pipeline` then |
|---|---|---|
| `extract` | `text_key`, `chapters[]` = `{sentences: n}` | cuts chunks of 30 sentences, never across a chapter; inserts one `synth` job per chunk with `priority = seq`; publishes `book.extracted` |
| `synth` | `segments[]` (audio key and duration per sentence) | publishes `chunk.ready` |

Job payload for `synth`: `text_key`, `seq`, `chapter`, `first_sentence`, `sentence_count`, `profile`. `job.model_code` (from `profile.model`) selects which `tts` worker may claim it; a job without a model fits any worker of that kind.

```mermaid
sequenceDiagram
    participant L as library
    participant Q as rabbitmq
    participant P as pipeline
    participant W as worker

    L-->>Q: book.uploaded
    Q-->>P: book.uploaded
    P->>P: insert job extract
    W->>P: claim (kinds: extract)
    P-->>W: job + payload (file_key, text_key)
    loop while working
        W->>P: heartbeat
    end
    W->>P: complete (chapters)
    P->>P: chunks + synth jobs, one transaction
    P-->>Q: book.extracted
    W->>P: claim (kinds: synth)
    W->>P: complete (segments)
    P-->>Q: chunk.ready
```

Checked 2026-12-05 with curl as the worker: wrong kind → 204; complete by another worker → 409; chapters of 45 and 10 sentences → chunks 30, 15, 10; a job claimed 3 times without heartbeat → `failed`, `chunk.failed` published; heartbeat extends the lease; all events carry the trace id of the upload request.

## 9. Differences from the design

| `ARCHITECTURE.md` | Now | Until |
|---|---|---|
| HTTPS at the gateway | HTTP | hardening phase |
| gateway checks the token and sets `X-User-Id` | the client sends `X-User-Id` | S5 |
| rate limit at the gateway | none | hardening phase |
| object storage with an S3 API, workers use presigned URLs | host directory behind `ab_common.storage`, shared by services and workers | D19, D21, no date |
| job kinds `extract`, `analyse`, `synth` | `analyse` (emotion labels) is skipped: `synth` is queued right after `extract` | emotion classifier exists |
| workers identify themselves to `pipeline` with a token | any caller of `/api/pipeline/jobs/*` is accepted | S5 or hardening |
