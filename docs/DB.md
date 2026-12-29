# Database — logical schema (draft v0)

Kind: area doc (design). State 2026-12-05: logical schema; SQL exists only for the skeleton tables (`as-built.md` §7).
Level: entities, keys, relations. Column lists are the minimum, types are indicative.
Related: `ARCHITECTURE.md`.

## 1. Layout

- One PostgreSQL instance, one database, **three schemas**: `auth`, `library`, `pipeline`.
- No foreign keys between schemas. A cross-schema reference is a plain `uuid` (e.g. `library.book.owner_id`).
- Personal data (e-mail, name, Google id) exists **only in `auth`**.

### Roles

| Role | Rights | Used by |
|---|---|---|
| `postgres` (superuser) | everything | first init only, never by the app |
| `migrator` | owns schemas, DDL | migration tool |
| `auth_app` | SELECT/INSERT/UPDATE/DELETE on `auth` | `auth` service |
| `library_app` | same on `library` | `library` service |
| `pipeline_app` | same on `pipeline` | `pipeline` service |
| `support_ro` | SELECT on masked views only | human reading data, dashboards |

## 2. Schema `auth`

```mermaid
erDiagram
    ROLE ||--o{ USER : has
    USER ||--o{ IDENTITY : "signs in with"
    PROVIDER ||--o{ IDENTITY : issues
    USER ||--o{ SESSION : opens

    ROLE {
        smallint id PK
        text code UK "user, admin"
    }
    USER {
        uuid id PK
        smallint role_id FK
        text display_name
        timestamptz created_at
        timestamptz deleted_at
    }
    PROVIDER {
        smallint id PK
        text code UK "google, later email"
    }
    IDENTITY {
        uuid id PK
        uuid user_id FK
        smallint provider_id FK
        text subject "id at the provider"
        text email
    }
    SESSION {
        uuid id PK
        uuid user_id FK
        text refresh_token_hash
        timestamptz expires_at
        timestamptz revoked_at
    }
```

- Guest = `USER` with no `IDENTITY` row. No separate flag (it would be derivable).
- In the migration (`auth/0002`) `USER` is the table `app_user`, because `user` is a reserved word in SQL; `SESSION` also has `created_at` and `refreshed_at`.
- Unique: `IDENTITY(provider_id, subject)`.
- Masking: view `v_user_masked` (`a***@gmail.com`), granted to `support_ro`.

## 3. Schema `library`

```mermaid
erDiagram
    LANGUAGE ||--o{ BOOK : "written in"
    FILE_TYPE ||--o{ BOOK : "uploaded as"
    BOOK_STATUS ||--o{ BOOK : "is in"
    VOICE ||--o{ BOOK : "narrator"
    BOOK ||--o{ CHAPTER : contains
    CHAPTER ||--o{ SEGMENT : contains
    EMOTION ||--o{ SEGMENT : labels
    SEGMENT ||--o{ SEGMENT_AUDIO : "rendered as"
    RENDER_PROFILE ||--o{ SEGMENT_AUDIO : "rendered with"
    VOICE ||--o{ RENDER_PROFILE : "spoken by"
    TTS_MODEL ||--o{ VOICE : provides
    VOICE_CLASS ||--o{ VOICE : groups
    VOICE ||--o{ VOICE_LANGUAGE : speaks
    LANGUAGE ||--o{ VOICE_LANGUAGE : "spoken by"
    BOOK ||--o| PLAYBACK_POSITION : "resume at"
    SEGMENT ||--o{ PLAYBACK_POSITION : "points to"
    VOICE ||--o{ USER_SETTINGS : "default"

    LANGUAGE {
        text code PK "ru, en"
        text name
    }
    FILE_TYPE {
        smallint id PK
        text code UK "pdf, epub, docx"
        text mime
    }
    BOOK_STATUS {
        smallint id PK
        text code UK "uploaded, extracting, ready, failed"
    }
    EMOTION {
        smallint id PK
        text code UK "6 classes"
    }
    TTS_MODEL {
        smallint id PK
        text code UK
        text licence
        text attribution
    }
    VOICE_CLASS {
        smallint id PK
        text code UK "standard, expressive"
    }
    VOICE {
        int id PK
        smallint model_id FK
        smallint class_id FK
        text code "id inside the model"
        text name
        text sample_key "5 s preview"
    }
    VOICE_LANGUAGE {
        int voice_id PK, FK
        text language_code PK, FK
    }
    BOOK {
        uuid id PK
        uuid owner_id "auth user, no FK"
        text title
        smallint file_type_id FK
        text file_key
        bigint file_size
        text language_code FK
        smallint status_id FK
        int narrator_voice_id FK
        int dialogue_voice_id FK "nullable"
        timestamptz created_at
    }
    CHAPTER {
        uuid id PK
        uuid book_id FK
        int position
        text title
    }
    SEGMENT {
        uuid id PK
        uuid chapter_id FK
        int position
        text content
        boolean is_dialogue
        smallint emotion_id FK "null until analysed"
    }
    RENDER_PROFILE {
        uuid id PK
        text hash UK "sha256 of canonical params"
        int voice_id FK
        jsonb params "opaque: tone, speed, emotion mapping, ..."
    }
    SEGMENT_AUDIO {
        uuid segment_id PK, FK
        uuid profile_id PK, FK
        text status "done, failed"
        text audio_key
        int duration_ms
    }
    PLAYBACK_POSITION {
        uuid book_id PK, FK
        uuid segment_id FK
        timestamptz updated_at
    }
    USER_SETTINGS {
        uuid user_id PK "auth user, no FK"
        int default_voice_id FK
        numeric playback_rate
    }
```

- Segment = one sentence. Text facts (`SEGMENT`) are written once; render facts (`SEGMENT_AUDIO`) change on voice switch, so they are a separate table. No row = not generated yet.
- Render profile (`ARCHITECTURE.md` D15): one row per distinct set of synthesis settings. `hash` covers `voice_id` + `params`; `params` is read only by the `tts` worker, so a new setting needs no schema change. Voice switch = other profile; audio of the old profile stays as a cache. `voice_id` stays a column for the FK and the language check.
- Unique: `CHAPTER(book_id, position)`, `SEGMENT(chapter_id, position)`, `VOICE(model_id, code)`.
- `SEGMENT` has no `book_id` (it follows from `chapter_id`; a copy would break 3NF).
- Reference tables (seed scripts): `LANGUAGE`, `FILE_TYPE`, `BOOK_STATUS`, `EMOTION`, `TTS_MODEL`, `VOICE_CLASS`, `VOICE`, `VOICE_LANGUAGE`.

## 4. Schema `pipeline`

```mermaid
erDiagram
    JOB_KIND ||--o{ JOB : types
    JOB_STATUS ||--o{ JOB : "is in"
    CHUNK ||--o{ JOB : "worked by"
    JOB ||--o{ JOB_ATTEMPT : "tried in"
    WORKER ||--o{ JOB_ATTEMPT : runs
    WORKER ||--o{ WORKER_CAPABILITY : offers
    JOB_KIND ||--o{ WORKER_CAPABILITY : "can do"

    JOB_KIND {
        smallint id PK
        text code UK "extract, analyse, synth"
    }
    JOB_STATUS {
        smallint id PK
        text code UK "queued, leased, done, failed, cancelled"
    }
    CHUNK {
        uuid id PK
        uuid book_id "library book, no FK"
        int seq
        int sentence_count
    }
    JOB {
        uuid id PK
        smallint kind_id FK
        smallint status_id FK
        uuid book_id "no FK"
        uuid owner_id "auth user, no FK"
        uuid chunk_id FK "null for extract"
        int priority
        smallint attempts
        timestamptz lease_until
        text model_code "synth only"
        text voice_code "synth only"
        text input_key
        text output_key
        text trace_id
        timestamptz created_at
    }
    JOB_ATTEMPT {
        uuid id PK
        uuid job_id FK
        uuid worker_id FK
        timestamptz started_at
        timestamptz finished_at
        text outcome "done, failed, expired"
        text error
    }
    WORKER {
        uuid id PK
        text name
        uuid owner_id "null = shared"
        timestamptz last_seen
    }
    WORKER_CAPABILITY {
        uuid worker_id PK, FK
        smallint kind_id PK, FK
        text model_code PK "'' when not synth"
    }
```

- `JOB` = current state (the queue). `JOB_ATTEMPT` = history; source for speed statistics (RTF per model) and later usage counters.
- Unique: `CHUNK(book_id, seq)`.
- Later (D5): `USAGE_LEDGER`, `PLAN`, limits. Not designed yet.

## 5. Technical tables (each schema that publishes or consumes events)

| Table | Columns | Purpose |
|---|---|---|
| `outbox` | id, topic, payload, created_at, published_at | events waiting to be sent to RabbitMQ |
| `inbox` | event_id PK, processed_at | dedupe of received events |

## 6. Planned for the high grade (designed with the DDL, phase 2)

| Item | Candidates |
|---|---|
| Indexes | partial index on `JOB(priority, created_at)` where status = queued; `SEGMENT(chapter_id, position)`; `BOOK(owner_id)` |
| Views | `v_book_progress` (sentences done / total), `v_queue_depth`, `v_user_masked` |
| Triggers | outbox row on book insert / status change; book status rollup; audit of deletes |
| Functions | `claim_job(worker, kinds)`, `requeue_expired()`, `switch_voice(book, voice, from_segment)` |
| Masking | `v_user_masked` + column grants; no e-mail outside `auth`; no e-mail in logs |

## 7. Open

1. Closed 2026-12-05: `SEGMENT_AUDIO` key = `(segment_id, profile_id)`. Still open: canonical form of `params` (key order, defaults) and when old renders are deleted.
2. Status columns: reference table (draft, shows up as a справочник) or PostgreSQL enum / CHECK.
3. `JOB.model_code` / `voice_code` are text copies of `library` reference data; with render profiles the job also carries the profile hash + `params`. Accept as a cross-service copy, or give `pipeline` its own model table.
5. `SEGMENT.paragraph` (paragraph number inside the chapter) exists in the skeleton SQL for the text layout in the player; add it to §3 with the full DDL.
4. `PLAYBACK_POSITION` keyed by book only, valid while a book has exactly one owner (no sharing).
