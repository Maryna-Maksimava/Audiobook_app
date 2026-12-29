# As built: how the running code works

Kind: area doc. State 2026-12-30: skeleton steps S1–S4a run, with unit and integration tests in CI (§10): upload of an EPUB → `extract` worker → `annotate` worker (rules; book analysis, then chapters) → `library` serves the book and its chapters with `ETag` (D28); voices can be chosen, which queues the `synth` jobs (D27); the `tts` worker voices each sentence into an AAC file and the player answers carry the audio, sent by the gateway (§13). The real worker runs Qwen3-TTS 1.7B on the GPU of the dev PC as a host process (`make tts`, §13); CI and the test stack use the test adapter `tone`. The web app is served by the gateway (§15). Sign-in as a guest; the gateway takes the user from a signed token (§16); Google sign-in is built but off until a client id is set. Every Russian sentence gets an emotion label from a fine-tuned ruBert-base (§9, `docs/emotion.md`).
Design and reasons: `ARCHITECTURE.md`. What is next: `STATUS.md`.

One section per mechanism, with the names used in the code. Terms (outbox, lease, trace id, ...): `ARCHITECTURE.md` §2 "Terms used below".

## 1. What runs

`make up` starts 9 containers from `deploy/compose.yml`:

| Container | Image | Role |
|---|---|---|
| `gateway` | `audiobook-gateway` (nginx 1.29 + the built web app, `deploy/Dockerfile.web`) | the only published port (host `:8090`); forwards `/api/<service>/...`, sends audio files, serves the web app (§15) |
| `auth`, `library`, `pipeline` | `audiobook-svc` (one image, built from `deploy/Dockerfile.svc`; the command selects the service) | FastAPI services on port 8000, reachable only inside the `internal` network |
| `postgres` | PostgreSQL 17 | one database `audiobook`, schemas `auth`, `library`, `pipeline` |
| `rabbitmq` | RabbitMQ 4 | exchange `audiobook.events` |
| `extract`, `annotate` | `audiobook-svc` | workers: each is a loop that asks `pipeline` for jobs of its kind; no port |
| `migrate` | `audiobook-svc` | runs once at start, applies new SQL files, exits |
| `tts-test` | `audiobook-svc` | only with `--profile tts-test` (the second phase of `make test-int`): the `tts` worker with the test adapter `tone` (§13); the real worker runs on the host (D22, `make tts`, §13) |
| `tts` (host process) | `.venv-tts` (not Docker) | `make tts` on the PC with the GPU: the `tts` worker with the adapter `qwen3` (Qwen3-TTS 1.7B); it calls `pipeline` through the gateway and writes to `data/blobs` (D22, §13) |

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
    pipe -.->|"book.extracted, chapter.annotated, chunk.ready, ..."| mq
    mq -.->|"book.extracted, chapter.annotated, book.failed, chunk.ready"| lib
    ex["extract"] -->|"claim, heartbeat, complete, fail"| pipe
    an["annotate"] -->|"claim, heartbeat, complete, fail"| pipe
    ex -->|"read source, write raw.json"| vol
    an -->|"read raw.json, write context.json, text/n.json"| vol
    lib -->|"read text/n.json"| vol
    mig["migrate (one-shot)"] -->|"role migrator"| pg
```

Start order: `postgres` healthy → `migrate` finished → services. `make up` returns when each service answers `/health`.

## 2. Code layout

| Path | Holds |
|---|---|
| `libs/common/src/ab_common/` | code shared by services and workers: `app.py` (app factory), `config.py` (settings from environment), `log.py`, `events.py`, `storage.py`, `migrate.py`, `worker.py` (worker loop) |
| `services/<name>/src/ab_<name>/` | one Python package per service; `main.py` creates the app, other files hold its endpoints |
| `workers/textprep/src/ab_textprep/` | `extract.py` + `epub.py`, `pdf.py`, `docx.py` (worker `extract`), `annotate.py` (worker `annotate`) |
| `workers/tts/src/ab_tts/` | `worker.py` (worker `tts`, job kind `synth`), `adapters.py` (speech models behind one interface), `encode.py` (AAC files) |
| `web/` | the web app (Vue 3, TypeScript, Vite): `src/views/` one file per screen, `src/player/` the player, `src/api.ts` the calls (§15) |
| `tools/make_test_epub.py`, `make_test_docx.py`, `make_test_pdf.py` | write the small Russian test book (3 chapters, 80 sentences, dialogue) as EPUB, DOCX or PDF; `make_test_pdf.py --indent` uses first-line indents instead of space between paragraphs, `--scan` writes a PDF without text |
| `db/migrations/<schema>/NNNN_*.sql` | the schema of each service, as numbered SQL files |
| `deploy/` | `compose.yml`, `nginx/nginx.conf`, `postgres/init.sh`, `.env.example` |
| `tests/unit/`, `tests/integration/` | pytest tests (§10) |
| `.github/workflows/tests.yml` | CI: unit and integration tests on each push (§10) |

A service is created by `create_app("<name>", routers=[...], outbox=True|False)`. The factory gives every service a DB connection pool, the trace id middleware and `/health`. Options: `outbox=True` starts the event relay loop, `consume={topic: handler}` starts the event consumer, `tasks=[...]` starts background loops (the lease sweeper in `pipeline`).

## 3. Path of a request

1. The client calls `http://<host>:8090/api/library/books`.
2. nginx matches `/api/library/(.*)`, first asks `auth` whether the access token is valid (`auth_request`, §16), then forwards to `http://library:8000/books` with `X-User-Id` taken from the token and the header `X-Request-Id` set to a new random id. Values of both sent by the client are replaced. `/api/auth/*` and `/api/pipeline/*` are forwarded without the token check.
3. The service copies the id into its log context. Every log line of this request has it in the field `trace`. The response carries the same header.
4. If the request writes an event, the id is stored in the outbox row and sent as the message header `trace_id` (§5).
5. Audio: `library` answers `GET /audio/...` with the header `X-Accel-Redirect: /_blobs/<key>`. nginx then serves that file itself from its read-only mount of the storage directory (location `/_blobs/`, `internal`: a client cannot call it directly). Python never reads the audio, and Range requests (seeking) work (D14).

Log line format (JSON, one per line): `ts`, `lvl`, `svc`, `trace`, `log`, `msg`.

`GET /api/<service>/health` answers `{"service", "status", "db_role"}`; status 503 when the database does not answer.

## 4. Upload (`library`)

| Endpoint | Does |
|---|---|
| `POST /books` (multipart field `file`) | checks type and size, stores the file, inserts the book, writes the event; answers 201 with the book |
| `GET /books` | books of the calling user, newest first, each with `progress` (`ETag` over all books) |
| `GET /books/{id}` | one book with chapter summaries (D28); 404 also when it belongs to another user |
| `GET /books/{id}/chapters/{n}` | the sentences of one chapter (D28) |
| `GET /audio/{segment}?p=` | audio of one sentence, sent by the gateway (D14, §13) |
| `GET /voices?language=` | the voice catalogue (§13) |
| `GET /credits` | models the audio is made with, licence and attribution (D11) |
| `PUT /books/{id}/voices` | chooses the voices and starts synthesis, also the voice switch (D27, §13); `202` |
| `PUT /books/{id}/position` | `{segment_id, offset_ms}`: where the user stopped (§14); `204` |
| `POST /books/{id}/priority` | `{segment_id}`: voice this sentence first, event `segment.wanted` (§14); `202` |
| `DELETE /books/{id}` | deletes the book: rows (chapters and sentences go with it by `on delete cascade`), the event `book.deleted` in the same transaction, then the folder `books/<id>/` with all its files; `204`, or 404 also for another user's book |

The answer shapes are Pydantic models in `ab_library/schemas.py`, the same as `web-api.md` §4. Fields that need parts not written yet are there with an empty value: `voices` and `position` are `null`, the audio counts are 0, `audio` is `null`.

The calling user is the header `X-User-Id` (a UUID). Only the gateway sets it, from the access token (§16); a call without a token gets 401 from every endpoint that needs a user.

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
| `book.extracted` | `pipeline` | `book_id`, `title`, `language`, `chapters[]` = `title` |
| `chapter.annotated` | `pipeline` | `book_id`, `chapter`, `text_key`, `chunks[]` = `chapter`, `idx`, `first_sentence`, `sentence_count` |
| `chunk.ready` | `pipeline` | `book_id`, `chapter`, `idx`, `profile`, `segments[]` as reported by the worker |
| `chunk.failed` | `pipeline` | `book_id`, `chapter`, `idx`, `first_sentence`, `sentence_count`, `profile`, `error`, `code` |
| `segment.wanted` | `library` | `book_id`, `chapter`, `segment_position` (§14) |
| `book.voices_set` | `library` | `book_id`, `owner_id`, `language`, `profile` = `id`, `hash`, `model`, `params`; `from_segment` = `chapter`, `position` or null (§13) |
| `book.deleted` | `library` | `book_id`, `owner_id`; `pipeline` cancels the book's `queued` and `leased` jobs |
| `book.failed` | `pipeline` | `book_id`, `stage` (`extract`, `analyse` or `annotate`), `chapter`, `error`, `code` (§9 errors; `lease_expired` when the worker stopped answering), `attempts` |

Consumer (`events.consume`): each service has one durable queue `<service>.events`, bound to the event names it handles. Per message, in one transaction: insert the message id into `inbox`; if the id was new, run the handler. The ack goes to the broker after the commit. A second delivery of the same message finds the id and is skipped. A handler that raises puts the message back after 1 s; there is no dead-letter queue yet, so a message that always fails loops.

Consumers now: `pipeline` handles `book.uploaded`, `book.voices_set`, `book.deleted` and `segment.wanted`; `library` handles `book.extracted`, `chapter.annotated`, `book.failed`, `chunk.ready` and `chunk.failed`.

## 6. File storage

Files live in the host directory `data/blobs` (not in Git), mounted in `library` at `/data/blobs` (D19). A host directory, not a Docker volume, because the `tts` worker runs on the host (D22) and uses the same files (D21). The service containers run with the developer's user id so the files are not owned by root. Code uses only `ab_common.storage.Storage`: `put(key, stream, max_bytes)`, `open(key)`, `delete(key)`, `delete_prefix(prefix)`. `put` writes `<name>.part` and renames it, so a reader never sees half a file.

| Key | Content |
|---|---|
| `books/<book_id>/source.<ext>` | the uploaded file |
| `books/<book_id>/raw.json` | chapters of paragraphs (§9); written by `extract`, read by `annotate` |
| `books/<book_id>/text/<chapter>.json` | sentences with labels of one chapter (§9); written by `annotate`, read by `library` and later `tts` |
| `books/<book_id>/context.json` | book context (§9); written by `analyse`, read by every `annotate` job |

## 7. Database

- `deploy/postgres/init.sh` runs once, on an empty data volume. It creates the role `migrator`, and per service a schema and a role `<service>_app` with SELECT / INSERT / UPDATE / DELETE on the tables of that schema only. `library_app` reading `pipeline.outbox` gets `permission denied` (checked 2026-12-05).
- Each `<service>_app` role has `search_path` set to its schema, so the service SQL names tables without a prefix.
- `python -m ab_common.migrate db/migrations` applies files in name order, each in one transaction, and records them in `<schema>.schema_migrations`. A file that was applied is never edited; a change is a new file.
- SQL is written by hand, executed with psycopg 3 (D13).

Tables now:

| Schema | Tables |
|---|---|
| `auth` | `role`, `app_user`, `provider`, `identity`, `session`, view `v_user_masked`, `outbox` |
| `library` | `book`, `chapter`, `segment`, `tts_model`, `voice_class`, `voice`, `voice_language`, `render_profile`, `segment_audio`, `playback_position`, `outbox`, `inbox` |
| `pipeline` | `chunk`, `job`, `job_attempt`, `book_voice`, `outbox`, `inbox`; functions `claim_job`, `requeue_expired` |

The `library` tables are the skeleton version: `file_type`, `status`, `language`, `emotion` are text columns with a CHECK, not the reference tables of `DB.md` §3 (`DB.md` §7 point 2 is open). `segment.paragraph` is not in `DB.md` yet: the player needs it to lay sentences out as paragraphs. The voice tables (migration `library/0007`) follow `DB.md` §3 with real reference tables (`tts_model`, `voice_class`); additions: `voice.follows_emotion`, `book.emotions`, `book.profile_id` (the current profile), `created_at` on `render_profile` and `segment_audio`.

## 8. Job queue and worker protocol (`pipeline`)

A job is one row in `pipeline.job`. Workers are clients: they ask for work over HTTP, there is no connection from `pipeline` to a worker.

| Endpoint (under `/api/pipeline`) | Body | Answer |
|---|---|---|
| `POST /jobs/claim` | `worker` (name), `kinds[]`, `models[]`, `lease_s` (default 60) | 200 + job (`id`, `kind`, `book_id`, `attempts`, `lease_until`, `payload`), or 204 when nothing fits |
| `POST /jobs/{id}/heartbeat` | `worker`, `lease_s` | 200 + new `lease_until`; 409 = lease lost, the worker must stop |
| `POST /jobs/{id}/complete` | `worker`, `result` | 200; 409 = lease lost, result dropped; 422 = result has the wrong shape, job stays leased |
| `POST /jobs/{id}/fail` | `worker`, `error`, `code` (default `internal`), `retry` (default true) | 200 + new status (`queued` or `failed`) |
| `GET /jobs?book_id=` | | debug list |

Life of a job: `queued → leased → done`. When the user deletes the book, `book.deleted` turns its `queued` and `leased` jobs into `cancelled` (an open attempt is closed with outcome `cancelled`, migration `pipeline/0006`); a worker that holds one gets `409` on its next heartbeat or on `complete` and drops the result. From `leased` it goes back to `queued` when the worker reports a failure or stops sending heartbeats; the third failed attempt makes it `failed` (at once when the worker sent `retry: false`: the same input would fail the same way; the code is kept in `job.error_code`) and `pipeline` publishes `chunk.failed` (for `synth`) or `book.failed` (for `extract`, `analyse`, `annotate`; one failed chapter fails the book in this version).

- Claim = SQL function `claim_job`: picks the first queued row by `priority, created_at` with `FOR UPDATE SKIP LOCKED`, so two workers asking at the same moment get different jobs. It sets the lease and writes a `job_attempt` row.
- Lease expiry = SQL function `requeue_expired`, called by the sweeper loop in `pipeline` every 2 s. A killed worker loses nothing: its job returns to the queue when the lease runs out (NFR-6).
- `job_attempt` keeps one row per try (`done`, `failed`, `expired`): the history for speed statistics.
- `complete` runs in one transaction: job → `done`, attempt closed, follow-up jobs inserted, event written to the outbox.

What follows a finished job (`jobs.py`, `AFTER`):

| Kind | Worker reports | `pipeline` then |
|---|---|---|
| `extract` | `raw_key`, `title`, `language`, `chapters[]` = `{title, paragraphs: n}` | publishes `book.extracted`; inserts the `analyse` job |
| `analyse` | `context_key` | inserts one `annotate` job per chapter, all at once |
| `annotate` | `text_key`, `sentences` (count), `context_delta` | cuts the chapter into chunks of 30 sentences (`idx` = number of the chunk inside the chapter); inserts one `synth` job per chunk only if the voices are already set (`book_voice`, D27); publishes `chapter.annotated` |
| `synth` | `segments[]` (audio key and duration per sentence) | publishes `chunk.ready` |

Job priority follows the book: `chapter × 1000 + idx`, lower first, for `annotate` and `synth` alike. Chapters finish annotation in any order; synthesis still takes the earliest queued text first.

Job payload for `synth`: `text_key` (the chapter file), `idx`, `chapter`, `first_sentence`, `sentence_count`, `language`, `profile`. `job.model_code` (from `profile.model`) selects which `tts` worker may claim it; a job without a model fits any worker of that kind. When the jobs are made: §13.

```mermaid
sequenceDiagram
    participant L as library
    participant Q as rabbitmq
    participant P as pipeline
    participant W as workers

    L-->>Q: book.uploaded
    Q-->>P: book.uploaded
    P->>P: insert job extract
    W->>P: claim (kinds: extract)
    P-->>W: job + payload (file_key, raw_key)
    loop while working
        W->>P: heartbeat
    end
    W->>P: complete (chapter titles)
    P-->>Q: book.extracted
    W->>P: claim (kinds: analyse)
    W->>P: complete (context_key)
    P->>P: one annotate job per chapter
    par each chapter
        W->>P: claim (kinds: annotate)
        W->>P: complete (sentence count)
        P->>P: chunks + synth jobs, one transaction
        P-->>Q: chapter.annotated
    end
    W->>P: claim (kinds: synth)
    W->>P: complete (segments)
    P-->>Q: chunk.ready
```

Worker side: `ab_common.worker.Worker(name, {kind: function})`. The loop claims a job, runs the function, sends a heartbeat every third of the lease from a second thread, then calls `complete`; an exception in the function becomes `fail`. `extract` and `annotate` use it; `tts` will.

Checked 2026-12-05 with curl as the worker: wrong kind → 204; complete by another worker → 409; chapters of 45 and 10 sentences → chunks 30, 15, 10; a job claimed 3 times without heartbeat → `failed`, `chunk.failed` published; heartbeat extends the lease; all events carry the trace id of the upload request.

## 9. Text preparation and the reader's answers

Two worker types prepare the text (D25). Both live in `workers/textprep`, run as separate containers.

### `extract`: file → raw text

Job kind `extract`, one per book (`ab_textprep/extract.py`).

1. Reads the uploaded file from storage and picks the reader for its type (`READERS` in `extract.py`). All three readers return the same shape: title, language, chapters of paragraphs.
2. The reader finds the chapters in the structure of the file only (BA: no guessing from the text):

| Type | Reader | Chapters from | Library |
|---|---|---|---|
| EPUB | `epub.py` | one file of the reading order (spine) = one chapter; titles from the navigation document (EPUB 3) or the NCX file (EPUB 2) | standard library |
| PDF | `pdf.py` | top level of the outline (bookmarks): pages from one bookmark to the next; pages before the first bookmark are a chapter of their own; no bookmarks = one chapter | `pypdf` (BSD-3) |
| DOCX | `docx.py` | paragraphs with an outline level (Word's "Heading 1" style has level 0, also through `basedOn`) or a style named "heading N"; the highest level used starts the chapters | standard library |

3. A PDF stores lines at positions, not paragraphs. `pdf.layout_paragraphs` joins them back from the page layout (pypdf reports the position and font size of each piece of text):
   - it first finds the left edge of the text (the leftmost position used by more than one line) and the usual distance between lines;
   - a new paragraph starts before a line that is indented from the left edge, that has a clearly larger gap above it (1.3 × the usual distance), or whose font size differs (a heading), and after a short indented line (a one-line paragraph or a centred heading);
   - the line length is a weak signal (a line ending a sentence much shorter than a full line); it is used only when the text marks paragraphs neither by indents nor by space, and across a page break, where there is no gap to see; there, a line that opens with a dash after a finished sentence also starts a paragraph (dialogue);
   - a word split by a hyphen at a line end is joined, a line that is only a number (page number) is dropped. If pypdf reports no positions, `pdf.paragraphs` uses the line-length and dash rules on the plain text.

   The first version used only line lengths and dashes. CI on Linux showed why that is not enough: with DejaVu Sans instead of Arial the lines wrap at other words, a nearly full last line merged two paragraphs and a wrapped `— до первого снега.` split one. The test book is now checked in both common layouts (space between paragraphs, A5 11 pt; first-line indents, A4 12 pt) and with both fonts. Headers, footers, columns and footnotes are not handled (BA: out of scope). A PDF with fewer than 20 letters of text is a scan: error `no_text_layer` (no OCR, BA US-02).
4. Language: from the file metadata if it is `ru` or `en`, else by counting Cyrillic against Latin letters.
5. Writes `books/<id>/raw.json` and reports title, language and the chapter titles.

Errors (`errors.py`) carry a code that reaches the user (web-api.md §4 `failure`) and say whether a second try can help:

| Exception | `code` | Tried again |
|---|---|---|
| `BadFile`: damaged file, not what the extension says, password-protected PDF, no text at all | `bad_file` | no |
| `NoTextLayer`: PDF without text | `no_text_layer` | no |
| `NotSupported`: no reader for the type | `type_not_supported` | no |
| any other exception (a bug, a passing fault) | `internal` | yes, up to 3 attempts |

The test book exists in all three formats (`tools/make_test_epub.py`, `make_test_docx.py`, `make_test_pdf.py`); each gives the same 3 chapters and 29 + 39 + 12 sentences (checked 2026-12-19).

```json
{"version": 1, "title": "До первого снега", "language": "ru",
 "chapters": [{"title": "Письмо", "paragraphs": ["Письмо", "Почтальон пришёл в четверг, …"]}]}
```

### `annotate` worker: text analysis in two job kinds

One worker program (`ab_textprep/annotate.py`) handles both kinds (D26). Sentences and dialogue are found by rules (`rules-1`); the emotion of each sentence by a trained model (`emotion.py`, D33).

`analyse`, one job per book, queued after `extract`. It writes the book context `books/<id>/context.json`: what holds for the whole book and every chapter job needs. Now that is the language and an empty character list; the later LLM version puts the characters and their traits here (`ARCHITECTURE.md` §12).

```json
{"version": 1, "analyser": "rules-1", "title": "До первого снега", "language": "ru", "characters": []}
```

`annotate`, one job per chapter. `pipeline` queues all chapters when `analyse` is done; the jobs do not depend on each other, so several `annotate` workers can take chapters at the same time. Job priority = chapter number × 1000, so earlier chapters are taken first.

1. Reads the context and the chapter's paragraphs from `raw.json`.
2. Splits each paragraph into sentences with the library `razdel` (rule-based, made for Russian, MIT licence).
3. Dialogue flag: Russian = the paragraph starts with a dash, then every sentence of that paragraph is flagged (the narrator's remark inside the line is flagged too); English = the sentence starts with a quote mark.
4. Emotion (Russian chapters only): every sentence gets one of joy, sadness, surprise, fear, anger, neutral. The model is a fine-tuned ruBert-base exported to ONNX, run on the CPU with onnxruntime (`emotion.py`); its folder is `data/models/emotion/<EMOTION_MODEL>` on the host, mounted read-only (default `bert-base-onnx`, made by `make emotion-train`). Without it the rule baseline (`emotion_rules.py`) labels the sentences. How the model was chosen and how well it works: `docs/emotion.md`.
5. Writes `books/<id>/text/<chapter>.json`, reports the sentence count and `context_delta` (additions to the context found in this chapter; always `null` now, and nothing merges it yet).

```json
{"version": 1, "chapter": 1, "annotator": "rules-1+emotion:bert-base-onnx",
 "sentences": [{"text": "Руки у неё дрожали.", "paragraph": 3, "is_dialogue": false, "speaker": null, "emotion": "fear"}]}
```

`speaker` is in the format and always `null`: nothing fills it yet. `library` stores `emotion` with the sentence; the player shows it, and the `tts` worker turns it into a hint for voices that follow one (§13).

### What `library` stores

| Event | `library` does |
|---|---|
| `book.extracted` | inserts the `chapter` rows (titles), sets `book.status = 'ready'` and `book.language` |
| `chapter.annotated` | reads `text/<chapter>.json`, inserts the `segment` rows, sets `chapter.text_ready` |
| `book.failed` | sets `book.status = 'failed'` and `failure_stage`, `failure_code`, `failure_attempts`; the book answers carry them as `failure` |

Each runs in the transaction that records the event in `inbox`.

Book status: `uploaded` → `ready` (chapter list known; sentences and audio arrive later) or `failed`.

### Reading the book: book, chapter, `ETag` (D28)

The player reads a book in two calls: `GET /books/{id}` (the book, `progress` and one summary per chapter: title, first line, sentence count, `text_ready`) and `GET /books/{id}/chapters/{n}` (the sentences of one chapter). Both send an `ETag` header `W/"<book id>.<version>"`. `book.version` (migration `library/0006`) is raised by one in the same transaction as every change the reader sees: `book.extracted`, each `chapter.annotated`, `book.failed`, `book.voices_set`, each `chunk.ready` and `chunk.failed`. The web app polls with `If-None-Match`; while nothing changed, `library` answers `304` with no body after one indexed read of `book`. `GET /books` sends an `ETag` made from the ids and versions of all the user's books. Saving the playback position (§14) does not raise `book.version`, so the chapter answers stay cached while the user listens; the two book answers add the time of the saved position to their `ETag` instead.

```mermaid
sequenceDiagram
    participant W as web app
    participant L as library
    participant DB as library schema
    W->>L: GET /books/{id}/chapters/1 (If-None-Match: W/"id.4")
    L->>DB: select version from book
    alt version is still 4
        L-->>W: 304, no body
    else changed (a chapter annotated, later audio)
        L->>DB: chapter + segments
        L-->>W: 200 + ETag W/"id.5"
    end
```

Checked 2026-12-19 (`tests/integration/test_read_api.py`): the test book has version ≥ 4 when ready, 3 chapter summaries with 29, 39, 12 sentences and first lines, chapter 1 with 39 sentences in order, 304 on the same `ETag`, 200 after a change, 404 for another user and for a chapter that does not exist.

### The manifest (removed)

Until 2026-12-29 `GET /books/{id}/manifest` sent the whole book in one answer: 14 kB for 80 sentences, so about 1 MB for a 300-page book, again on every poll. D28 replaced it with the two calls above; it was removed when the web app (§15) started to use them.

Checked 2026-12-05: `tools/make_test_epub.py` book → 3 chapters, 29 + 39 + 12 sentences, chunks 29, 30 + 9, 12, 4 `synth` jobs queued (run with 3 `annotate` containers; the book is too small to show chapters on different workers); a ZIP without EPUB content → book `failed` (since 2026-12-19 after 1 attempt, code `bad_file`).

## 10. Tests and CI

Two kinds of tests, both with pytest (`tests/`, settings in the root `pyproject.toml`, dev dependency group).

| Kind | Folder | Needs | Command |
|---|---|---|---|
| Unit | `tests/unit/` | nothing running; temporary directories and a fake HTTP transport | `make test` (`make cov` adds line coverage) |
| Integration | `tests/integration/` | the whole stack, called over HTTP through the gateway | `make test-int` |

What they check:

| File | Checks |
|---|---|
| `unit/test_storage.py` | atomic write leaves no `.part` file; the 100 MB limit leaves nothing behind; keys that leave the blob directory are refused; `delete_prefix` |
| `unit/test_epub.py` | EPUB 3 titles from the navigation document, EPUB 2 titles from the NCX file, reading order, skipped non-text spine items, title fallback (heading, then number), paragraph joining |
| `unit/test_emotion_rules.py` | the rule baseline on typical sentences, negation, "?!"; the worker falls back to rules without a model; with the trained model installed (skipped elsewhere) it labels joy, sadness, neutral sentences (`docs/emotion.md`) |
| `unit/test_textprep.py` | language guess; dialogue flag (Russian dash paragraph, English quote); the three handlers `extract`, `analyse`, `annotate` on the test book as EPUB, DOCX and PDF give 29, 39, 12 sentences; damaged files → `BadFile`, scan → `NoTextLayer`, unknown type → `NotSupported` |
| `unit/test_pdf_docx.py` | PDF lines back to paragraphs from the layout (indents with long last lines, space between paragraphs, a wrapped dash, heading, hyphen, page break) and in the plain-text fallback; the test book in both layouts gives exactly its source paragraphs; chapters from bookmarks or one chapter; DOCX headings by style name, `basedOn`, direct outline level, no headings = one chapter |
| `unit/test_pipeline_rules.py` | chunks of 30 cover every sentence once; job priority follows the book |
| `unit/test_worker.py` | `ab_common.worker`: claim, complete with the result, an exception becomes `fail` with its `code` and `retry` (text cut to 500 characters), heartbeat runs during a long job and notices a lost lease |
| `unit/test_log.py` | one JSON line with service and trace id; exception text; Cyrillic not escaped |
| `integration/test_health.py` | the three routes of the gateway, `/health` with the DB role of each service, request id replaced by the gateway |
| `integration/test_upload.py` | 415 for a wrong extension or wrong first bytes, 413 above 100 MB, nothing stored after a refusal; another user sees no book and gets 404 (NFR-4, NFR-5) |
| `integration/test_delete.py` | delete of a prepared book: `204`, then 404 on the book and its chapters, the files folder is gone, `synth` jobs `cancelled`; delete right after upload leaves no open job; another user gets 404 |
| `unit/test_openapi.py` | 3.1 → 3.0 rewrite rules; the three documents are valid OpenAPI 3.0, every operation has a tag and a text; `docs/api/` matches the code (§12) |
| `integration/test_read_api.py` | D28 read side: full answer shape on upload, book with chapter summaries and progress, one chapter, `ETag` → `304` and a new `ETag` after a change, list `ETag`, 404 for another user |
| `integration/test_flow.py` | the test book as EPUB, DOCX and PDF goes upload → events → `extract` → `analyse` → `annotate` → book and chapter answers with 3 chapters and the expected sentences; no `synth` job until the voices are set, then 4 in reading order; a broken EPUB, a damaged DOCX and a scanned PDF end as `failed` after 1 attempt with `failure` = stage + code |
| `unit/test_tts.py` | `tts` worker: AAC encoding, voice and emotion hint per sentence, runaway rule, one file per sentence, bad sentences fail alone (§13) |
| `web/src/**/*.test.ts` (vitest, `make test-web`) | web app: status texts and links per book state, Russian plurals, clock; the player's timeline (time ↔ sentence, ready part, skipping failed sentences) (§15) |
| `web/e2e/flow.spec.ts` (Playwright, Chromium; `make e2e`, last step of `make test-int`) | the web app in a real browser at 1280 and 375 px, against the test stack with `tts-test`: upload → text preview → voice → play; the highlight moves on by itself, → and space work, the position is saved on pause and a reload opens the same sentence, the library offers to continue; a scanned PDF → failed screen → delete (§15) |
| `unit/test_auth_tokens.py`, `integration/test_auth.py` | access and refresh tokens, Google ID token check; guest sign-in, rotation, sign-out, the gateway taking the user from the token only (§16) |
| `integration/test_web.py` | the gateway serves the web app: `index.html` for the app's paths, hashed assets cached, unknown `/api/` paths still 404 (§15) |
| `integration/test_position.py` | playback position saved and returned; `ETag` rules; priority change after `segment.wanted` (§14) |
| `integration/test_audio.py` | marked `tts`, second phase: the test book is voiced by `tts-test`, one file per sentence; progress and chapter answers carry the audio; the file through the gateway with Range, owner check, `/_blobs/` internal; a voice switch keeps old audio before it; a failed sentence is marked (§13) |
| `integration/test_voices.py` | catalogue and credits; choosing voices queues synthesis; voice switch from a sentence and back; voices set before annotation finished; refused choices (`422`, `409`, `404`) |
| `integration/test_worker_protocol.py` | the test acts as a `tts` worker on the queued `synth` jobs: claim, heartbeat, complete by another worker → 409, wrong result → 422 and the job stays leased, third failure → `failed`, `retry: false` → `failed` at once, expired lease → back in the queue with one more attempt, two claims never return the same job |

`make test-int` does not touch the dev stack. It runs in two phases: first the tests that act as a worker themselves or check queued jobs, with no `tts` worker running; then it starts `tts-test` and runs the tests marked `tts` (`pytest -m tts`), which need audio to be made, and the browser test of the web app (`make e2e`, Playwright). Without Playwright installed in `web/` the browser test is skipped with a note; CI installs it. It starts a second compose project, `abtest`, on port 8091 (`TEST_PORT`) with its own database and broker volumes and its own blob directory `data/test-blobs` (the compose file reads the host directory from `BLOB_HOST_DIR`, default `../data/blobs`). After the tests it removes the project and its volumes; `KEEP=1` leaves it running. On a failure it prints the last log lines of the services and workers.

```mermaid
flowchart LR
    push["git push / pull request"] --> unit["job unit<br/>uv sync, make cov"]
    unit --> int["job integration<br/>make test-int"]
    int --> build["docker compose build<br/>project abtest"]
    build --> run["stack up, healthy"]
    run --> tests["pytest tests/integration<br/>through the gateway :8091"]
    tests --> down["compose down -v"]
```

CI: `.github/workflows/tests.yml` runs on every push to `master`, on pull requests and by hand. Job `unit`, then job `integration`, both on `ubuntu-latest` with `uv`. The `tts` worker is not tested in CI: the runners have no GPU. Nothing is deployed by CI: the system is installed by its owner with `make up` (`ARCHITECTURE.md` §7).

Coverage: the unit tests cover 59 % of the lines of `ab_common`, `ab_pipeline`, `ab_library`, `ab_textprep` (2026-12-19). The endpoints and event handlers that need the database are run by the integration tests inside the containers, where coverage is not measured yet (NFR-9 asks for 70 % on pipeline and API).

## 11. Differences from the design

| `ARCHITECTURE.md` | Now | Until |
|---|---|---|
| HTTPS at the gateway | HTTP | hardening phase |
| Google sign-in | built (`POST /google`), off until `AUTH_GOOGLE_CLIENT_ID` is set in `deploy/.env` | owner creates the OAuth client |
| refresh cookie only over HTTPS (`Secure`) | sent over plain HTTP; `AUTH_COOKIE_SECURE=1` turns it on | hardening phase (HTTPS) |
| rate limit at the gateway | none | hardening phase |
| object storage with an S3 API, workers use presigned URLs | host directory behind `ab_common.storage`, shared by services and workers | D19, D21, no date |
| book title | file name; the title inside the EPUB is in `book.extracted` but not used | no date |
| chapter heading | also stored as the first sentence of the chapter (it will be read aloud) | decide with the player |
| workers identify themselves to `pipeline` with a token | any caller of `/api/pipeline/jobs/*` is accepted (the gateway does not check tokens there) | hardening phase |

## 12. API documentation (OpenAPI 3.0)

Each service describes its HTTP API in an OpenAPI 3.0 document, made from the code: routes, the Pydantic models of requests and answers (`ab_library/schemas.py`, the models in `ab_pipeline/jobs.py`), docstrings and the `description` and `tags` given to `create_app` in each `main.py`. Nobody writes the document by hand, so it cannot drift from the code.

| Where | What |
|---|---|
| `http://localhost:8090/api/<service>/docs` | Swagger UI of a running service, with "Try it out" |
| `/api/<service>/openapi.json` | the document the page reads |
| `docs/api/<service>.json` | the same document in Git, for readers without a running stack; written by `make openapi` |

FastAPI writes OpenAPI 3.1. `ab_common/openapi.py` rewrites the few 3.1 forms into 3.0 (`anyOf` with `null` → `nullable: true`, `const` → `enum`, and a few more, listed in the module), and every service serves the rewritten document. The gateway serves a service under `/api/<service>/` and cuts that prefix off; uvicorn runs with `--root-path /api/<service>` (`deploy/compose.yml`) so the docs page asks for the right URL, and the document lists `/api/<service>` as its server.

Checks: `tests/unit/test_openapi.py` validates the three documents with `openapi-spec-validator`, requires a tag and a text on every operation, and compares `docs/api/` with the code; CI runs `tools/export_openapi.py --check` before the unit tests, so a changed endpoint without `make openapi` fails the build. `tests/integration/test_health.py` opens `/openapi.json` and `/docs` of each service through the gateway.

## 13. Voices and synthesis (S4b)

### Choosing the voices starts synthesis (D27)

The catalogue lives in `library` (migration `library/0007`): `tts_model` (what a `tts` worker can run, with licence and attribution), `voice` (a voice inside a model, its class and whether it follows emotion hints) and `voice_language`. It is seeded with the two preset voices of Qwen3-TTS 1.7B that are used for now: Райан (`ryan`) and Серена (`serena`), both expressive, both speak Russian with an accent (D20). `GET /voices` lists them.

`PUT /books/{id}/voices` (`ab_library/voices.py`) takes `narrator`, `dialogue` (or null), `emotions` and `from_segment`. It refuses an unknown voice, a voice that does not speak the book's language, and two voices of different models (`422`; one chunk is voiced by one worker), and a book whose text is not extracted yet or that failed (`409`). Then, in one transaction, it

1. builds the render profile params `{model, narrator, dialogue, emotions}` (voice codes), and their hash = sha256 of the canonical JSON (D15); finds the `render_profile` row with that hash or inserts one;
2. stores the voices and `profile_id` on the book and raises `book.version`;
3. writes the event `book.voices_set`.

`pipeline` (`on_book_voices_set` in `jobs.py`) keeps the current profile of each book in `book_voice`. From `from_segment` on, or for the whole book when it is null:

- queued `synth` jobs of another profile are `cancelled`; a job that is already running finishes, and its audio stays as a cache (D15);
- every chunk that has no queued, running or finished job in the new profile gets a new job.

Chunks before `from_segment` keep their jobs, so the part already listened to is not voiced again. A chapter annotated after the voices were set gets its jobs in `after_annotate`, because `book_voice` exists by then. The two orders (voices first, or text first) end in the same jobs.

```mermaid
sequenceDiagram
    participant W as web app
    participant L as library
    participant P as pipeline
    participant T as tts worker
    W->>L: PUT /books/{id}/voices
    L->>L: render_profile, book.profile_id, outbox: book.voices_set
    L-->>W: 202 + book
    L-)P: book.voices_set
    P->>P: book_voice; cancel old queued synth jobs from from_segment; new jobs
    T->>P: claim (synth, model qwen3-tts-1.7b)
```

Checked 2026-12-29 (`tests/integration/test_voices.py`): no `synth` job before the voices are set; 4 after; the same voices again change nothing; a switch from sentence 5 of chapter 1 cancels 3 queued jobs and queues 3, chapter 0 keeps its job; switching back for the whole book cancels the 3 new ones and queues 3 again; voices set while the chapters are still being annotated give the same 4 jobs.

### The `tts` worker (`workers/tts`)

`python -m ab_tts.worker` is a worker like `extract` and `annotate` (`ab_common.worker`): it claims `synth` jobs for the model codes in `TTS_MODELS` (default `qwen3-tts-1.7b`), so a worker only gets jobs of a model it has. One job is one chunk: up to 30 sentences of one chapter. The worker voices them **one sentence at a time**: the benchmark showed that long inputs make models skip or repeat text, and one file per sentence gives the player the sentence timings without alignment (`gpu_bench/results/REPORT.md` §2, Q6 and Q7).

For each sentence:

1. Voice: the dialogue voice of the profile for a sentence with `is_dialogue`, else the narrator.
2. Emotion hint: when the profile has `emotions` and the sentence a label other than neutral, an English instruction (`INSTRUCT` in `worker.py`, the form Qwen3-TTS 1.7B follows). Labels are always empty until the emotion classifier exists, so all sentences are read neutrally now.
3. The adapter makes the samples (`adapters.py`, same shape as `gpu_bench/adapters`, D18).
4. A clip longer than 2.5 × the time the text needs at a slow pace (0.09 s per character, at least 1.5 s) is a "runaway" (the model goes on making sound; seen with Qwen in the benchmark). A runaway or an error is tried once more; then the sentence is reported as failed and the chunk goes on. Only when no sentence of the chunk could be voiced does the job fail and go back to the queue.
5. `encode.py` writes AAC, mono, 64 kbit/s, in an MP4 container (`.m4a`) with PyAV, which brings its own FFmpeg. The index of the file is put first (faststart), so a player can start before the whole file has arrived. Key: `books/<book>/audio/<first 16 characters of the profile hash>/<chapter>-<position>.m4a`.

The result is `{"segments": [{"position", "audio_key", "duration_ms"}, …]}`, a failed sentence as `{"position", "failed": true, "error"}`; `pipeline` passes it on in `chunk.ready`.

Adapters (`TTS_ADAPTER`):

- `qwen3` is the real model, Qwen3-TTS 1.7B CustomVoice (D20) with the preset voices `ryan` and `serena`. They speak Russian with an English accent; the owner chose them over a clone of the Russian reference reader because they follow the emotion hints (D31). The backend is `faster-qwen3-tts`, which captures CUDA graphs on the first sentence (about a minute) and is fast after that. Generation is capped at 12 audio tokens per second × (3 s + 0.25 s per character), a little past the runaway limit of the worker, so a runaway clip stops early instead of running for minutes. The weights are read from the Hugging Face cache (`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`) or `TTS_MODEL_DIR`; nothing is downloaded unless `TTS_ALLOW_DOWNLOAD=1`.
- `tone` (test) writes a quiet tone as long as the text would take, a different pitch per voice. It runs in the test stack only, so CI and a PC without a GPU can go through the whole path; it claims jobs of the seeded model `qwen3-tts-1.7b` in its place.

**Running the real worker** (D22: Docker on the dev PC has no NVIDIA runtime, so the worker is a host process):

```mermaid
flowchart LR
    subgraph host["dev PC (Windows, RTX 3060)"]
        W["make tts<br/>ab_tts.worker, adapter qwen3<br/>.venv-tts: CUDA PyTorch"]
        B[("data/blobs")]
        HF[("Hugging Face cache<br/>Qwen3-TTS weights")]
    end
    subgraph docker["Docker: dev stack"]
        G["gateway :8090"] --> P["pipeline"]
        L["library"]
    end
    HF --> W
    W -- "claim, heartbeat, complete<br/>/api/pipeline/jobs/*" --> G
    W -- "one .m4a per sentence" --> B
    B -. "same folder, mounted" .- L
```

1. `make tts-env` once: a separate environment `.venv-tts` (about 5 GB, not in Git) with CUDA 12.8 PyTorch, `qwen-tts`, `faster-qwen3-tts` and the worker packages. It is separate from the workspace `.venv`, so the services and tests stay small.
2. `make voice-samples` once: the 5 s sample of each voice for the voice picker (`ab_tts/samples.py`, the same Russian sentence for every voice, `voices/<model>/<voice>.m4a`). `library/0009` stores these keys; `GET /voices` gives a `sample_url` only for a voice whose file exists, so a fresh install without the GPU shows no play buttons instead of broken ones.
3. `make tts` while books should be voiced: the worker claims `synth` jobs through the gateway (`PIPELINE_URL=http://localhost:8090/api/pipeline`) and writes to `data/blobs`, the folder the containers mount.

Checked 2026-12-29: `tests/unit/test_tts.py` (encoding round trip, voice and hint per sentence, runaway rule, one file per sentence, a failing and a runaway sentence fail alone, a chunk with no voiced sentence fails); `tests/integration/test_audio.py` with `tts-test`: the 4 jobs of the test book end `done` after one attempt, with 80 `.m4a` files; `tests/integration/test_voices.py`: a sample is offered and served once its file exists, and not before.

Checked 2026-12-29 with the real model on the dev PC (RTX 3060 12 GB, `make tts` against the dev stack): the test book, 80 sentences with narrator Райан and dialogue voice Серена, all 80 voiced, none failed or runaway; 310 s of speech in 202 s of work (the first chunk 97 s, including about a minute of CUDA graph capture; then about 1.8 × faster than real time); about 48 ms of speech per character; the longest clip 10.1 s; VRAM peak 5.0 GB. The web player plays the book with the highlight following. Samples: 6.6 s and 5.8 s.

### Audio reaches the player

`library` (`ab_library/audio.py`) consumes `chunk.ready`: for every sentence of the chunk it upserts a `segment_audio` row (`segment`, `profile`, `done`, `audio_key`, `duration_ms`), or `failed` for a sentence the worker could not voice; then it raises `book.version`. `chunk.failed` (the whole chunk failed 3 times) marks all its sentences `failed` in that profile; a file that already exists is kept.

Which audio a sentence plays: the file in the book's current profile; if there is none, the newest file of any profile. So after a voice switch the part before the switch keeps the old voice, and a sentence keeps playing its old audio until the new one exists (D15). `failed` = synthesis failed in the current profile and no file exists. The same rule gives:

- `progress.segments_ready` / `segments_failed` of the book and of each chapter, and the chapter `duration_ms` once every sentence has audio;
- `audio` = `{url, duration_ms}` per sentence in `GET /books/{id}/chapters/{n}`. The URL carries the profile (`/api/library/audio/<segment>?p=<profile>`): the file behind it never changes, so the answer says `Cache-Control: immutable` and the browser keeps it.

```mermaid
sequenceDiagram
    participant T as tts worker
    participant P as pipeline
    participant L as library
    participant W as web app
    participant N as gateway (nginx)
    T->>T: one .m4a per sentence into data/blobs
    T->>P: complete {segments}
    P-)L: chunk.ready
    L->>L: segment_audio rows, book.version + 1
    W->>L: GET /books/{id}/chapters/1 (If-None-Match)
    L-->>W: 200, audio.url per sentence
    W->>N: GET /api/library/audio/{segment}?p=… (Range)
    N->>L: same request
    L-->>N: X-Accel-Redirect: /_blobs/books/…/0001-00003.m4a
    N-->>W: 206, bytes of the file
```

Checked 2026-12-29 (`tests/integration/test_audio.py`, with `tts-test`): all 80 sentences of the test book get audio, chapter durations are the sums of the sentence durations; the audio comes through the gateway as `audio/mp4` with `immutable`, a Range request gives `206`, another user gets 404, `/_blobs/` cannot be called from outside; after a switch to Серена from chapter 1, chapter 2 gets new audio and chapter 0 keeps the old; a sentence the model cannot read is `failed`, the others of its chunk have audio.

## 14. Playback position and "voice this first" (S6)

**Position** (BA US-10). `PUT /books/{id}/position` with `{segment_id, offset_ms}` upserts one row per book in `playback_position` (migration `library/0008`; key = book, as a book has one owner, `DB.md` §6 point 4). It refuses a sentence of another book (`422`). The book answers carry `position` = `{chapter, segment_id, offset_ms, updated_at}`; the library's "Продолжить" card shows the book with the latest `updated_at`. The web player saves the position on pause, every 10 s while playing, and when the page is hidden (a `keepalive` request, so it is sent even when the tab closes).

**Voice this first.** When the user clicks a sentence without audio, or "озвучить раньше" in the chapter list, the web app calls `POST /books/{id}/priority` with that sentence. `library` checks the sentence is in the caller's book and writes `segment.wanted` (`book_id`, `chapter`, `segment_position`). `pipeline` (`on_segment_wanted` in `jobs.py`) finds the chunk with that sentence and gives its queued `synth` job, and the queued jobs of the following chunks of the same chapter, priorities below every other queued job of the book: `min - 1000 + (idx - wanted idx)`. So they are claimed next, in reading order, and a later click wins over an earlier one. A job already running is left alone; a chapter not annotated yet has no jobs, and nothing changes. Priorities are global, so in a system with several users this also puts the book before other users' books; acceptable for a self-hosted install with one owner.

Checked 2026-12-29 (`tests/integration/test_position.py`): the position is saved and returned in both book answers, changes the book's `ETag` but not the chapter's; a sentence of another book is refused, another user gets 404; with 4 queued jobs at priorities 0, 1000, 1001, 2000, a click in the second chunk of chapter 1 moves that chunk to −1000; a click on the first sentence of chapter 1 then puts both chunks of the chapter first, in order (−2000, −1999).

## 15. Web app (S6)

The web app is in `web/`: Vue 3 with TypeScript, built with Vite. It has one view per screen of the design canvas (`web-api.md` §2) and talks to `library` only, through the gateway. `deploy/Dockerfile.web` builds it (stage 1, Node) and copies the static files into the nginx image of the gateway (stage 2); `make up` builds it like the services. nginx answers every path that is not `/api/…` with `index.html`, so a screen's address (`/books/<id>`) can be reloaded or bookmarked; files under `/assets/` have a content hash in their name and are cached for good, `index.html` is checked on every load. Fonts (Inter, Literata, with Cyrillic) are bundled, so the app makes no request outside the server.

| Screen | Route | File |
|---|---|---|
| Library | `/` | `views/LibraryView.vue` |
| New book: file | `/new` | `views/UploadView.vue` |
| New book: text preview and voices | `/books/:id/setup` | `views/SetupView.vue` |
| Preparation | `/books/:id/progress` | `views/ProgressView.vue` |
| Player (with the chapter list, sleep timer and voice switch sheets) | `/books/:id` | `views/PlayerView.vue`, `components/ChapterList.vue`, `SleepSheet.vue`, `VoiceSheet.vue` |
| Failed book | `/books/:id/failed` | `views/FailedView.vue` |
| About | `/about` | `views/AboutView.vue` |

**Who the user is.** Every screen except sign-in and About needs a session (`src/router.ts`). The access token is kept in memory (`src/auth.ts`) and sent as `Authorization: Bearer`; after a reload the refresh cookie brings a new one. On a 401 the app renews the token once and repeats the request; if that fails too, it opens the sign-in screen and comes back afterwards (§16).

**Which screen a book opens.** `src/format.ts` turns the book answer into a state: `failed` → failed screen; no language yet (text not extracted) or no voices (D27) → setup; voices chosen but no audio yet → preparation; otherwise the player. The same function gives the status line on the library card ("Озвучено 64% · можно слушать").

**Polling** (`src/poll.ts`, `web-api.md` §6): the library every 5 s while a book is not finished, setup every 2 s until the chapters are known, preparation and player every 3 s while something has no audio. Polling stops while the tab is hidden. `src/api.ts` keeps the last answer and its `ETag` per address and sends `If-None-Match`, so an unchanged book costs a `304`.

**The player** (`src/player/engine.ts`, `timeline.ts`). Every sentence is its own audio file (§13), so the player plays a list of short files:

1. It opens the book at the saved position (§14), or at the chapter picked in the list.
2. The audio of the current sentence and the next three is fetched with `fetch()` and played from a blob URL. An `<audio>` element cannot send the access token, and fetching ahead removes the pause between sentences.
3. When a file ends, the next sentence starts; failed sentences are skipped; at the end of a chapter the next chapter is loaded.
4. A sentence without audio yet: the player shows "готовится", asks for it with `POST /priority` (§14) and starts it as soon as a poll brings its audio.
5. The chapter's time bar is the sentences' durations one after another; a sentence without audio counts with an estimate from its length (the book's own pace, or 70 ms per character). The light part of the bar is the audio that can play without a gap.
6. The position is saved on pause, every 10 s while playing and when the page is hidden.

Keys: space = play/pause (anywhere but a text field), ← → = previous / next sentence; the time bar is a slider (← → move 10 s). Speed (0.75–2×) is kept in the browser. The sleep timer (15–60 minutes or to the end of the chapter, optional fade-out in the last minute) runs in the browser. Lock-screen and headset buttons work through the Media Session API.

```mermaid
sequenceDiagram
    participant U as user
    participant P as player (browser)
    participant G as gateway
    participant L as library
    U->>P: open /books/{id}
    P->>G: GET /api/library/books/{id}, /chapters/{n}
    G->>L: same
    L-->>P: book (position), sentences with audio.url
    U->>P: play
    P->>G: fetch audio.url (current + 3 ahead)
    G-->>P: m4a (X-Accel-Redirect, §13)
    P->>P: play blob, highlight sentence, next on end
    P->>G: PUT …/position (pause, every 10 s)
    U->>P: click a sentence without audio
    P->>G: POST …/priority
    loop every 3 s
        P->>G: GET …/chapters/{n} (If-None-Match)
    end
    P->>P: audio arrived: play
```

**Layouts** (NFR-8, thesis item 4): phone below 700 px (bottom sheet for chapters, round upload button), tablet 700–1099 px (two-column book grid, drop zone, wider text), desktop from 1100 px (chapter sidebar in the player, three-column grid). Sheets are native `<dialog>` elements: focus stays inside, Esc closes them.

**Real speech.** `make tts` runs the real worker on the PC with the GPU (§13). **Trying it without the GPU.** `make tts-test` starts the test worker on the dev stack: new books are voiced as tones, so the player has real files and timings. `make tts-test-stop` stops it; otherwise every new book gets tones. Run only one of the two: both claim the same jobs.

Checked 2026-12-29 in a browser on the dev stack with `tts-test`, at 375, 768 and 1280 px: upload of the test EPUB, chapter preview, choice of narrator and dialogue voice, start; playback with the highlight following the sentences, ← →, speed, space; the position saved and the book reopened at it; voice switch from the current sentence; sleep timer; a scanned PDF opens the failed screen, delete removes it. `make test-web`: 10 tests; `tests/integration/test_web.py`; the same path runs automatically as the browser test `web/e2e/flow.spec.ts` (§10).

## 16. Sign-in (S5)

`auth` signs users in and the gateway checks every call to `library` against it. The browser never says who it is; it shows a token that `auth` signed.

**Tables** (`auth/0002`, `DB.md` §2): `app_user` (`user` is reserved in SQL), `identity` (a Google account of a user; a guest has none), `session` (one per signed-in browser), reference tables `role` and `provider`, and the view `v_user_masked` for support (`a***@gmail.com`).

**Two tokens** (`services/auth/src/ab_auth/tokens.py`, D32):

- The **access token** is a JWT signed with HS256 and the secret `AUTH_JWT_SECRET` from `deploy/.env`. It holds the user id, whether the user is a guest, and an expiry 15 minutes ahead. The web app keeps it in memory only and sends it as `Authorization: Bearer`.
- The **refresh token** is `<session id>.<secret>` in a cookie `ab_refresh`: HttpOnly (scripts cannot read it), `SameSite=Strict`, sent only to `/api/auth`, valid 30 days. The database keeps a SHA-256 of the secret. Every refresh gives the cookie a new secret (rotation); if an old secret comes back, someone has a copy of the cookie, and the session is closed for both.

**Endpoints** (`routes.py`, `docs/web-api.md` §3): `POST /guest` (new user, no identity), `POST /google` (checks Google's ID token, `google.py`; a guest who signs in with Google keeps the user id and the books), `POST /refresh`, `POST /logout`, `GET /me`, `GET /config` (whether Google sign-in is on), and `GET /verify` for the gateway.

**The check at the gateway** (`deploy/nginx/nginx.conf`):

```mermaid
sequenceDiagram
    participant B as browser
    participant G as gateway (nginx)
    participant A as auth
    participant L as library
    B->>A: POST /api/auth/guest
    A-->>B: access token (JSON) + refresh cookie
    B->>G: GET /api/library/books, Authorization: Bearer …
    G->>A: GET /verify (subrequest, same headers, no body)
    A-->>G: 204, X-User-Id: <user>
    G->>L: GET /books, X-User-Id: <user> (the client's own value replaced)
    L-->>B: the user's books
    Note over B,G: 15 min later the token has expired
    B->>G: GET /api/library/books (old token)
    G->>A: GET /verify
    A-->>G: 401
    G-->>B: 401
    B->>A: POST /api/auth/refresh (cookie)
    A-->>B: new access token + cookie with a new secret
```

`/verify` checks only the signature and the expiry, with no database, so the check is cheap. A request with no token at all passes with no `X-User-Id`: public calls (voices, credits, docs) work, and the others answer 401 in `library` (`books.py`, `_user`). nginx drops a header whose value is empty, so a client cannot slip its own `X-User-Id` through.

**Web app.** `src/views/SignInView.vue` is the sign-in screen of the canvas: the Google button (drawn by Google Identity Services, only when `/config` gives a client id) and "Попробовать без входа". About shows who is signed in and has "Выйти"; a guest is warned first that there is no way back to the books after signing out.

Checked 2026-12-29: `tests/unit/test_auth_tokens.py` (token round trip, expiry, wrong secret, other algorithm, refresh token format and hash, Google ID token check with a local RSA key: audience, issuer, expiry, signature); `tests/integration/test_auth.py` (guest sign-in and cookie flags, refresh rotation, a replayed old cookie closes the session, sign-out, a spoofed `X-User-Id` without a token gets 401, another user's token plus the owner's id gets 404, broken tokens get 401, public calls need no token, Google off without a client id); all other integration tests sign in as guests; the browser test signs in as a guest and signs out. The integration test found that the closing of a replayed session was rolled back together with the 401; fixed by answering after the commit.

