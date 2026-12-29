# Architecture (draft v0)

Kind: area doc (design). State 2026-12-30: design agreed up to D33; code exists for part of it, see `as-built.md`. Inputs: `SUMMARY.md` (BA requirements), course requirements (Database, Microservices).
Related: `DB.md` (logical schema), `PLAN.md` (phases).

## 1. Honest framing

This app would run fine as one Python process + PostgreSQL + a GPU worker. The split below exists because:

- **Real reasons**: GPU synthesis is slow and must be a separate process (one per model); jobs must survive a worker crash; the worker may later run on another machine.
- **Course reasons**: at least 3 business services, own schema per service, gateway, broker, tracing.

Everything still runs on **one machine** with one `docker compose up`.

## 2. Components

### Ours (Python)

| Component | Kind | Owns | Does |
|---|---|---|---|
| `auth` | HTTP service | schema `auth` | Google + anonymous sign-in, issues tokens, answers "who is this request from" |
| `library` | HTTP service | schema `library` | upload, books, chapters, sentences, voices, settings, playback position, the book and chapter answers for the player |
| `pipeline` | HTTP service | schema `pipeline` | job queue + stage orchestration; later usage limits |
| `extract` | worker (CPU) | nothing | file → raw text: chapters of paragraphs, no interpretation |
| `annotate` | worker (CPU now; GPU when it uses an LLM, §12) | nothing | text analysis in two steps: `analyse` the book once (book context), then `annotate` each chapter (sentences with labels: dialogue, later speaker and emotion). Now a rules script |
| `tts` | worker (GPU) | nothing | annotated sentences → audio (AAC) + durations; one process per TTS model |
| `web` | static files, served by the gateway | nothing | Vue app in the browser; player, library, upload |

Workers are not servers. They ask `pipeline` for a job, do it, report the result. They have no DB access. Files: D21 (the diagram below still shows presigned URLs, the later variant).

### Off the shelf

| Component | What it is (basics) | Why here |
|---|---|---|
| **nginx** (gateway) | Reverse proxy: one public HTTPS port, forwards by URL path to the right service (`proxy_pass`). | Single entry point. Checks the token (`auth_request` → `auth`), limits request rate (`limit_req`), terminates TLS, serves the web files, sets the request id. Services behind it are not reachable from outside. |
| **PostgreSQL** | Relational DB. One instance, three schemas (namespaces), one DB role (login) per service with rights only on its schema. | State of every service + the job queue. |
| **RabbitMQ** (broker) | Message bus with persistent queues. Publisher sends an event to a topic, each subscribed service gets its own copy, redelivered until acknowledged. | Services tell each other what happened (`book.uploaded`, `chunk.ready`) without calling each other directly. |
| **Object storage** (S3 API) | Key → blob store over HTTP. Like a filesystem with an HTTP API and signed URLs. | Uploaded files, intermediate text, audio. Product (MinIO / Garage / other) decided later. |
| **Observability** (phase 6) | Prometheus = pulls counters from each service, stores time series. Grafana = dashboards. Loki = log collector. Jaeger = trace viewer. | Health, queue metrics (US-22), tracing requirement. Infra, not a business service. |

### Terms used below

| Term | Meaning |
|---|---|
| JWT | Signed token with user id and expiry inside. Verified by signature, no DB lookup. |
| `auth_request` | nginx feature: before forwarding a request it calls `auth`; on OK it adds `X-User-Id` header, else returns 401. |
| Presigned URL | Storage URL with a signature and expiry. Holder can GET or PUT that one object, no credentials. Lets workers and the player reach storage directly. |
| Lease | A claimed job has `lease_until`. Worker extends it by heartbeat. Expired lease → job returns to the queue. Same idea as a watchdog. |
| Outbox | Event is written as a row in the same DB transaction as the state change; a relay loop publishes rows to the broker. Prevents "committed but event lost". |
| Inbox | Table of already processed event ids. Broker may deliver twice; the consumer skips known ids. |
| Trace / correlation id | Id created at the gateway, passed in HTTP headers, event headers and the job row. All logs of one user action share it. |
| OpenAPI / AsyncAPI | Machine-readable spec (YAML) of an HTTP API / of broker events. Like an IDL. FastAPI generates OpenAPI from code. |
| Migration | Numbered SQL files applied in order; the applied version is stored in a table. Schema lives in Git. |
| PWA | A web site with a manifest + service worker so a phone can "install" it to the home screen. Still a web page. |
| Capacitor | Android app shell = WebView that loads the web app + bridge to native plugins (needed for Google sign-in). Should-level, late. |
| Docker Compose | One YAML listing all containers, networks, volumes. `docker compose up` starts everything. |

## 3. Component diagram

Presentation version (hand-written SVG, 16:9): `diagrams/architecture.svg`, export `diagrams/architecture.png`. The Mermaid diagram below is the working copy; keep both in step.

```mermaid
flowchart LR
    web["web app / PWA (Vue)"]

    subgraph edge[" "]
        gw["gateway (nginx)<br/>TLS, routing, auth check, rate limit"]
    end

    subgraph svc["business services (Python, FastAPI)"]
        auth["auth"]
        lib["library"]
        pipe["pipeline<br/>queue + orchestration"]
    end

    subgraph wrk["workers"]
        tp["extract, annotate (CPU)"]
        tts["tts (GPU)<br/>1 process per model"]
    end

    pg[("PostgreSQL<br/>schemas: auth / library / pipeline")]
    mq{{"RabbitMQ<br/>events"}}
    s3[("object storage<br/>files, text, audio")]

    web -->|HTTPS| gw
    gw -->|verify token| auth
    gw --> lib
    gw --> pipe
    gw -->|audio, range requests| s3

    auth --> pg
    lib --> pg
    pipe --> pg

    auth -.->|publish| mq
    lib <-.->|publish / consume| mq
    pipe <-.->|publish / consume| mq

    lib -->|store upload| s3
    tp -->|claim, heartbeat, complete| pipe
    tts -->|claim, heartbeat, complete| pipe
    tp -->|presigned GET/PUT| s3
    tts -->|presigned GET/PUT| s3
```

Solid = synchronous HTTP. Dotted = asynchronous event.

Rules:

- A service reads and writes **only its own schema**. Data from another service arrives by event and is copied if needed.
- Services do not call each other over HTTP, with one exception: gateway → `auth` token check.
- Workers talk only to `pipeline` and to storage (through presigned URLs given in the job).

## 4. Who owns what

| Data | Owner | Others learn it by |
|---|---|---|
| User, identity, session | `auth` | `X-User-Id` header; `user.deleted` event |
| Book, chapter, sentence text, emotion label, audio ref + duration, voice catalogue, settings, position | `library` | `book.uploaded`, `book.voice_changed`, `book.deleted` events |
| Chunk, job, attempt, worker registry, later usage counters | `pipeline` | `book.extracted`, `chunk.analysed`, `chunk.ready`, `chunk.failed` events |
| Files (upload, text artefacts, audio) | storage; keys recorded by `library` / `pipeline` | presigned URLs |

Sentence audio state lives in `library`, not `pipeline`: the player manifest is then one query in one schema (NFR-3).

## 5. Main flow: upload → first audio (UC-1)

```mermaid
sequenceDiagram
    autonumber
    actor U as user (web)
    participant G as gateway
    participant L as library
    participant S as storage
    participant Q as RabbitMQ
    participant P as pipeline
    participant T as textprep
    participant V as tts

    U->>G: upload file
    G->>L: forward + X-User-Id
    L->>S: store file
    L->>L: insert book + outbox row (one transaction)
    L-->>Q: book.uploaded
    Q-->>P: book.uploaded
    P->>P: enqueue job "extract"

    T->>P: claim job
    T->>S: get file, put text + sentences
    T->>P: complete
    P-->>Q: book.extracted
    Q-->>L: store chapters + sentences
    P->>P: split to chunks, enqueue "analyse" (chunk 0 first)

    T->>P: claim, label emotions, complete
    P-->>Q: chunk.analysed
    Q-->>L: store emotion labels
    P->>P: enqueue job "synth"

    V->>P: claim job
    V->>S: put audio per sentence
    V->>P: complete (durations)
    P-->>Q: chunk.ready
    Q-->>L: store audio refs + durations

    loop until chunk ready
        U->>G: GET manifest
        G->>L: forward
        L-->>U: sentences, ready ones have audio URL
    end
    U->>G: GET audio (range)
    G->>S: forward
```

Job kinds (D25; the diagram above still shows the earlier two-worker flow, the current one is in `as-built.md` §8–9): `extract` = file → raw text, once per book. `analyse` = raw text → book context, once per book. `annotate` = raw text + context → sentences + labels, one job per chapter, chapters in parallel. `synth` = sentences → audio, one job per chunk.

## 6. Job life cycle

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> leased: worker claims
    leased --> done: complete
    leased --> queued: fail or lease expired, attempts < 3
    leased --> failed: attempts = 3
    queued --> cancelled: voice switch / book deleted
    done --> [*]
    failed --> [*]
    cancelled --> [*]
```

- Queue = table in `pipeline` schema. Claim = `SELECT ... FOR UPDATE SKIP LOCKED` ordered by priority. No job is lost on worker kill (NFR-6) because the row stays and the lease expires.
- "Click on a sentence not generated yet" = raise priority of that chunk's job.
- "Voice switch" = cancel queued synth jobs after the current sentence, enqueue new ones.
- Broker carries events only. The queue is not in the broker because a broker cannot reorder or cancel queued messages.

## 7. Deployment (demo setup)

```mermaid
flowchart TB
    phone["phone / browser"]

    subgraph host["one PC with GPU: docker compose"]
        subgraph pub["network: edge"]
            gw["nginx :443<br/>+ web static files"]
        end
        subgraph int["network: internal (not published)"]
            auth["auth"]
            lib["library"]
            pipe["pipeline"]
            tp["extract, annotate"]
            tts["tts-&lt;model&gt; (GPU)"]
            pg[("postgres<br/>volume: pgdata")]
            mq{{"rabbitmq<br/>volume: mqdata"}}
            s3[("object storage<br/>volume: blobs")]
            obs["prometheus, grafana, loki, jaeger<br/>(phase 6)"]
        end
    end

    phone -->|"HTTPS, LAN or tunnel"| gw
    gw --> auth
    gw --> lib
    gw --> pipe
    gw --> s3
```

Only the gateway publishes a port. Later option (not now): a `tts` worker on the user's own PC connects outbound through the gateway with a per-user worker token; same binary, same job protocol.

## 8. Course requirement → where it is covered

| Requirement | Covered by |
|---|---|
| ≥ 3 business services | `auth`, `library`, `pipeline` (+ 3 worker types) |
| Decomposition rationale | §1, §4 |
| Contracts OpenAPI / AsyncAPI | phase 2: one OpenAPI file per service, one AsyncAPI file for events |
| Own DB or schema per service | one schema + one DB role per service |
| Health endpoints, logs with correlation id | every service: `/health`; trace id in every log line |
| Gateway: routing, auth, rate limit | nginx: `proxy_pass`, `auth_request`, `limit_req` |
| Broker | RabbitMQ, events only |
| Fault tolerance patterns | lease + heartbeat, retry 3× then `failed`, outbox, inbox, timeout on gateway → auth |
| Tracing | OpenTelemetry → Jaeger (nginx: `ngx_otel_module`); trace id stored in the job row so worker work joins the trace |

## 9. Decided

| # | Decision |
|---|---|
| D1 | Python + FastAPI for services and workers; Vue for web |
| D2 | PostgreSQL only; job queue is a table |
| D3 | RabbitMQ for events only |
| D4 | Orchestrator + queue = one service `pipeline` |
| D5 | Usage limits later, as a module inside `pipeline` |
| D6 | Auth MVP = Google + anonymous guest; e-mail later |
| D7 | Monitoring = off-the-shelf tools, not our service |
| D8 | User-run desktop worker later; job protocol must not block it (pull over HTTP, presigned URLs) |
| D9 | Gateway = nginx (static config, 3 routes; no need for container auto-discovery) |
| D10 | The BA document is frozen. Differences are recorded in §11 |
| D11 | Study project, not a production service: non-commercial model licences are acceptable. Licence names are still recorded and shown as attributions |
| D12 | Reference hardware: RTX 3080 Ti 12 GB + RTX 3080 10 GB (both attached, 2026-12-05). One `tts` worker per model, pinned to one GPU; e.g. expressive on the 3080 Ti, second model on the 3080 |
| D13 | DB access = psycopg 3 + raw SQL, numbered `.sql` migrations per schema. No ORM (functions, triggers, views stay visible) |
| D14 | Player audio = gateway route; `library` checks ownership and answers `X-Accel-Redirect`. No presigned URL in the manifest |
| D15 | Rendered audio is keyed by `(segment, render profile)`. Render profile = hash of the canonical settings (voice, later tone, speed, emotion mapping, ...); opaque to everything except the `tts` worker. Old renders stay as a cache. Schema: `DB.md` §3 |
| D16 | Monorepo, uv workspace: `services/{auth,library,pipeline}`, `workers/{textprep,tts}`, `libs/common`, `web/`, `deploy/`, `db/migrations/<schema>/` |
| D17 | Order: walking skeleton before contracts + full DDL (`PLAN.md`). Skeleton DB = only the tables the flow touches |
| D18 | No fake `tts`: the skeleton runs a real GPU worker built on the `gpu_bench/adapters` interface. `textprep` starts simple (plain split), real extraction later |
| D19 | Storage for now = one Docker volume (`blobs`), no S3 server. Code reaches it only through `ab_common.storage` (`put / open / delete`), nginx serves audio from it (D14), workers get and put blobs over HTTP through job URLs given by `pipeline` (keeps D8). S3 backend can be added behind the same interface |
| D20 | First `tts` worker model = Qwen3-TTS 1.7B (instruct emotion, RTF 0.33, 5.3 GB; `gpu_bench/results/qwen3-tts.md`). No Russian preset voice: accepted for the skeleton. Final model choice waits for the listening ranking |
| D21 | Workers reach files through the same `ab_common.storage` class as the services; now it is a shared directory (`data/blobs` on the host). Replaces the "job URLs over HTTP" part of D19. A worker on another PC (D8) needs a second backend of that class (HTTP or S3), not a change of worker code |
| D22 | The first `tts` worker runs as a host process (uv venv), not as a container: Docker on the dev PC has no NVIDIA runtime. It calls `pipeline` through the gateway |
| D23 | The Vue app in `web/` is written by a separate design session (UX, appearance). The HTTP API is beta until then: it may change, no versioning yet |
| D24 | Large results travel as files: a worker writes the file (`books/<id>/text.json`), the event carries the key, the consumer reads the file. `pipeline` cuts chunks (30 sentences, never across a chapter) from the sentence counts in the `extract` result |
| D25 | Three worker types, one per stage: `extract` (file → raw text), `annotate` (raw text → sentences + labels), `tts` (annotated text → audio). `annotate` is a rules script now; its job contract is made for an LLM annotator later (§12). Replaces the single `textprep` worker and the per-chunk `analyse` job |
| D26 | Annotation has two job kinds, both done by the `annotate` worker (owner, 2026-12-05). `analyse`, once per book: produces the book context (characters and their traits = the shared part of the prompt). `annotate`, once per chapter, all chapters queued together and independent of each other: uses the context, may report additions to it (`context_delta`, e.g. a new character). Replaces the chained per-chapter jobs with a state file of the first D25 version |
| D27 | Synthesis starts only after the user sets the voices: `PUT /books/{id}/voices` → event `book.voices_set` (`book_id`, `profile`, `from_segment`); `pipeline` creates `synth` jobs when it has both the chunks and a profile. The same event is the voice switch (US-11): queued jobs of the old profile from `from_segment` on are cancelled, the rest requeued. Render profile leaves `book.uploaded` (owner, 2026-12-19; `web-api.md` §5) |
| D28 | The player reads the book in two calls, `GET /books/{id}` (book + chapter summaries) and `GET /books/{id}/chapters/{n}` (one chapter with audio), polled with `ETag` from a counter `book.version`. `/manifest` is removed when the web app uses them (owner, 2026-12-19; `web-api.md` §6) |
| D29 | The sign-in screen offers a guest button next to Google sign-in (D6) (owner, 2026-12-19) |
| D30 | The web app is built into the gateway image (`deploy/Dockerfile.web`) and served by nginx; no separate web server. The player fetches each sentence's audio with `fetch()` and plays it from a blob URL, because an `<audio>` element cannot send the user header or token; this also lets it fetch the next sentences ahead (S6, `as-built.md` §15) |
| D31 | Russian is read by the Qwen3-TTS preset voices (Райан narrator, Серена dialogue): they follow emotion hints; their English accent is accepted. A clone of the Russian reference reader (native, no emotion control) is not offered for now. Chosen by the owner 2026-12-29 |
| D32 | Tokens (S5): access token = JWT, HS256 with one server secret, 15 min, kept in browser memory; refresh token = random secret in an HttpOnly `SameSite=Strict` cookie for `/api/auth`, 30 days, rotated on every use, a replayed old one closes the session. The gateway checks the access token with `auth_request` → `auth /verify` (signature and expiry, no DB) before `library` only; no token passes without `X-User-Id` (public calls). `pipeline` stays outside the check until a worker token exists |
| D33 | Emotion labels: a fine-tuned ruBert-base (CEDR, macro-F1 0.791 vs. 0.494 for the rule baseline, `docs/emotion.md`) runs inside `annotate` as ONNX on the CPU (onnxruntime, no PyTorch in the image); the model folder is mounted from `data/models`, the rule baseline is the fallback. The zero-shot LLM is not used: weaker (0.619) and it would need the GPU the speech model uses. Final check on the hand-labelled book set |

## 10. Open (not blocking the diagrams)

1. Closed 2026-12-05: D19.
4. Voice catalogue in `library` (current draft); `pipeline` gets model + voice in the event.
5. Guest → Google upgrade: keep the same user id and attach the identity.
6–8. Closed 2026-12-19: D27, D28, D29.

## 11. Differences from the BA document

| BA document | Here | Why |
|---|---|---|
| Google sign-in only | Google + anonymous guest; e-mail later | D6 |
| At least 2 backend services | 3 services + 2 workers | Microservices course |
| Self-hosted only, no public service | same for the demo; job protocol allows a user-run worker later | D8 |

## 12. Later: LLM annotation and character voices (not started)

Idea (owner, 2026-12-05): a small LLM prepares the text instead of the rules script. It splits the text into units for synthesis, marks who speaks each line, and keeps a list of the characters of the book, so each character can get its own voice.

What is already in place for it (D25, D26):

| Piece | Now | With the LLM annotator |
|---|---|---|
| worker type `annotate` | rules script | same job kinds, other worker program; may run on the second GPU |
| job `analyse`, once per book → `books/<id>/context.json` | language, empty `characters` list | "analysis 0": the LLM reads the book and writes the characters with their traits; this file is the shared part of the prompt of every chapter job |
| job `annotate`, one per chapter, all queued together | sentence split, dialogue flag | per chapter with the shared context; chapters run in parallel on as many workers as exist |
| `context_delta` in the `annotate` result | `null` | additions found in a chapter (a new character, a new trait) |
| `speaker`, `emotion` fields in `text/<chapter>.json` | `null` | filled |
| `annotator` / `analyser` field in the files | `rules-1` | model name + prompt version, so results can be compared |

To design when this starts:

| Question | Note |
|---|---|
| Which model, on which GPU, next to the `tts` model | 3080 Ti holds Qwen3-TTS 1.7B (5.3 GB); the 3080 10 GB is free |
| Character tables in `library` (character, alias, voice per character) and the event that carries them | `DB.md` has only narrator and dialogue voice per book; BA scope lists per-character voices as out of scope |
| Who merges `context_delta` into the context, and what happens to chapters annotated with the older context | options: a merge job after each chapter; re-annotate affected chapters; or accept. Chapters run in parallel, so two chapters can report the same new character |
| How much of the book `analyse` reads before the first chapter may start | the whole book delays the first audio (NFR-1: 30 s); alternative: first chapters only, the rest arrives as deltas |
| Fallback when the LLM output is not valid | the rules annotator for that chapter |
| Relation to the emotion classifier (BA US-07, US-21) | the classifier comparison (rules, TF-IDF, RuBERT, LLM) can run inside `annotate`; the BA metric stays macro-F1 on the hand-labelled set |
| Synthesis unit | now sentence; the LLM may propose longer units (`gpu_bench/results/REPORT.md` Q4, Q6) |
