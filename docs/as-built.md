# As built: how the running code works

Kind: area doc. State 2026-12-05: skeleton steps S1 and S2 run (gateway, three services, upload, `book.uploaded` event). No workers, no sign-in, no web page yet.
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
    lib -->|"files"| vol[("volume blobs")]
    lib -.->|"publish book.uploaded"| mq{{"rabbitmq"}}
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

A service is created by `create_app("<name>", routers=[...], outbox=True|False)`. The factory gives every service the same four things: a DB connection pool, the trace id middleware, `/health`, and (with `outbox=True`) the event relay loop.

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
| `book.uploaded` | `library` | `book_id`, `owner_id`, `file_key`, `file_type` |

Consumer side (queue per service, `inbox` table for dedupe): tables exist, code not written (S3).

## 6. File storage

Files live in the Docker volume `blobs`, mounted in `library` at `/data/blobs` (D19). Code uses only `ab_common.storage.Storage`: `put(key, stream, max_bytes)`, `open(key)`, `delete(key)`, `delete_prefix(prefix)`. `put` writes `<name>.part` and renames it, so a reader never sees half a file.

| Key | Content |
|---|---|
| `books/<book_id>/source.<ext>` | the uploaded file |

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
| `pipeline` | `outbox`, `inbox` |

`library.book` is the skeleton version: `file_type` and `status` are text columns with a CHECK, not the reference tables of `DB.md` §3 (`DB.md` §7 point 2 is open).

## 8. Differences from the design

| `ARCHITECTURE.md` | Now | Until |
|---|---|---|
| HTTPS at the gateway | HTTP | hardening phase |
| gateway checks the token and sets `X-User-Id` | the client sends `X-User-Id` | S5 |
| rate limit at the gateway | none | hardening phase |
| object storage with an S3 API | Docker volume behind `ab_common.storage` | D19, no date |
