# Web API: screens → endpoints

Kind: contract (beta, D23). State 2026-12-19: screens drawn in the design session; 4 of the endpoints below exist, the rest are the proposal for S5 (auth) and the backend part of S6 (web). Three points wait for the owner (§8).

This doc says which HTTP calls the web app (`web/`, Vue) makes on each screen and what the answers look like. How the existing endpoints work inside: `as-built.md` §4, §9. Tables behind them: `DB.md` §2, §3.

The screens are on the design canvas [Audiobook app — design](https://claude.ai/artifact/QbNEgNENHJwmAytDZKJCaJ) (private to the owner): 10 phone screens and 3 desktop pages, Russian copy.

## 1. Conventions

| Item | Rule |
|---|---|
| Base path | `/api/<service>/…` through the gateway (`as-built.md` §3). The web app calls `auth` and `library` only, never `pipeline` |
| Who is calling | now: header `X-User-Id` sent by the client. After S5: header `Authorization: Bearer <access token>`; the gateway checks it (`auth_request`) and sets `X-User-Id` itself |
| Ids | UUID strings. Chapters are addressed by `position` (0, 1, …) inside the book |
| Times | durations in milliseconds (`duration_ms`), timestamps in ISO 8601 UTC |
| Errors | FastAPI shape `{"detail": "…"}` with the HTTP status; 404 also for another user's book (no hint that it exists) |
| Polling | plain GET repeated on a timer; answers carry `ETag`, the client sends `If-None-Match` and gets `304` when nothing changed (§6) |
| Versioning | none while beta (D23): the shapes may still change |

Marks used below: **exists** = in the code now; **change** = exists, gets fields; **new** = not written.

## 2. Screens and the calls they make

| Screen (canvas artboard) | Calls | State |
|---|---|---|
| Sign-in (`SignIn`) | `POST /api/auth/google`, `POST /api/auth/guest` | new |
| Library (`Library`, `DesktopLibrary`) | `GET /api/library/books` (poll while a book is not finished) | change |
| New book (`Upload`, `DesktopNewBook`) | `POST /api/library/books`, then `GET /api/library/books/{id}` for the chapter preview, `GET /api/library/voices`, voice sample audio, `PUT /api/library/books/{id}/voices` on "Начать озвучивание" | exists + new |
| Preparation (`Progress`) | `GET /api/library/books/{id}` (poll) | change |
| Player (`Main`, `DesktopPlayer`) | `GET /api/library/books/{id}`, `GET /api/library/books/{id}/chapters/{n}` (poll while the chapter has sentences without audio), audio per sentence, `PUT …/position`, `POST …/priority` on a click on a sentence without audio | new |
| Chapter list (`Chapters`) | data from `GET /books/{id}`; "озвучить раньше" = `POST …/priority` with the first sentence of the chapter | new |
| Sleep timer (`SleepTimer`) | none: the timer runs in the browser | — |
| Voice switch (`VoiceSwitch`) | `GET /api/library/voices?language=`, `PUT /api/library/books/{id}/voices` with `from_segment` | new |
| Failed book (`BookFailed`) | `GET /api/library/books/{id}` (field `failure`), `DELETE /api/library/books/{id}` | change + new |
| About (`About`) | `GET /api/auth/me`, `POST /api/auth/logout`, `GET /api/library/credits` | new |

```mermaid
flowchart LR
    subgraph screens["web app"]
        si["Sign-in"]
        lib["Library"]
        nb["New book"]
        pr["Preparation"]
        pl["Player + chapter list"]
        vs["Voice switch"]
        ab["About"]
    end
    subgraph authsvc["auth"]
        a1["POST /google, /guest, /refresh, /logout<br/>GET /me"]
    end
    subgraph libsvc["library"]
        b1["GET /books, POST /books"]
        b2["GET /books/{id}"]
        b3["GET /books/{id}/chapters/{n}"]
        b4["PUT /books/{id}/voices"]
        b5["POST /books/{id}/priority<br/>PUT /books/{id}/position"]
        b6["GET /voices, /credits<br/>GET /audio/…"]
    end
    si --> a1
    ab --> a1
    lib --> b1
    nb --> b1
    nb --> b2
    nb --> b4
    pr --> b2
    pl --> b2
    pl --> b3
    pl --> b5
    pl --> b6
    vs --> b4
    vs --> b6
```

## 3. `auth` (S5)

| Endpoint | Body | Answer | State |
|---|---|---|---|
| `POST /google` | `id_token` (from Google Identity Services in the browser) | `200 {access_token, expires_in, user}` + refresh token in an `HttpOnly` cookie | new |
| `POST /guest` | — | same as `/google`; the user has no identity row (`DB.md` §2) | new |
| `POST /refresh` | refresh cookie | new `access_token`; the old refresh token is revoked (rotation) | new |
| `POST /logout` | refresh cookie | `204`; session revoked, cookie cleared | new |
| `GET /me` | — | `{id, display_name, email, provider}`; `email` and `provider` are `null` for a guest | new |

`user` = the `GET /me` shape. Guest → Google upgrade keeps the user id (`ARCHITECTURE.md` §10 point 5). The sign-in screen on the canvas shows only the Google button; a guest button ("Попробовать без входа") is still to be drawn.

## 4. `library`

### Books

| Endpoint | Does | State |
|---|---|---|
| `POST /books` (multipart `file`) | stores the file, starts text extraction; `201` + book | exists |
| `GET /books` | the caller's books, newest first, with progress (below) | change |
| `GET /books/{id}` | one book with chapter summaries, voices, position, failure | change |
| `GET /books/{id}/chapters/{n}` | the sentences of chapter `n` with audio | new |
| `GET /books/{id}/manifest` | the whole book in one answer (`as-built.md` §9) | exists; removed when the web app uses the two calls above |
| `PUT /books/{id}/voices` | sets the voices; starts or restarts synthesis (§5) | new |
| `POST /books/{id}/priority` | `{segment_id}`: synthesise from this sentence first | new |
| `PUT /books/{id}/position` | `{segment_id, offset_ms}`: where the user stopped | new |
| `DELETE /books/{id}` | deletes the file, text, audio and rows; `204` | new |

Book in `GET /books` and `GET /books/{id}`:

```json
{"id": "…", "title": "Дом у реки", "file_type": "epub", "file_size": 2516582,
 "language": "ru", "status": "ready", "created_at": "2026-12-19T10:02:11Z",
 "progress": {"chapters": 12, "chapters_annotated": 12,
              "segments": 4310, "segments_ready": 2758, "segments_failed": 3},
 "voices": {"narrator": "vera", "dialogue": "oleg", "emotions": true},
 "position": {"chapter": 2, "segment_id": "…", "offset_ms": 0},
 "failure": null}
```

`GET /books/{id}` adds the chapter summaries; the desktop "Что будет прочитано" list uses `first_line`:

```json
"chapters": [{"position": 2, "title": "Переправа", "first_line": "К вечеру ветер стих, …",
              "text_ready": true, "segments": 41, "segments_ready": 41, "segments_failed": 0,
              "duration_ms": 1660000}]
```

How the screens read these fields:

| Shown | Rule |
|---|---|
| "В очереди" | `status = uploaded` |
| "Озвучено 64% · можно слушать" | `status = ready`, `segments_ready / segments` < 1, `segments_ready > 0` |
| "Готова к прослушиванию" | `segments_ready + segments_failed = segments` and all chapters annotated |
| "Не удалось извлечь текст" | `status = failed`; text from `failure` |
| chapter ring, "3 предложения пропущены" | per chapter `segments_ready`, `segments_failed` |
| voice picker not yet answered | `voices = null` (§5) |

`failure` = `{"stage": "extract", "code": "no_text_layer", "attempts": 3}` or `null`. The web app maps `code` to the Russian text; codes: `no_text_layer`, `bad_file`, `type_not_supported`, `internal`.

Chapter in `GET /books/{id}/chapters/{n}`:

```json
{"position": 2, "title": "Переправа", "text_ready": true,
 "segments": [{"id": "…", "position": 4, "paragraph": 1,
               "text": "— Кто их забрал? — спросила она у темноты.",
               "is_dialogue": true, "emotion": "fear",
               "audio": {"url": "/api/library/audio/…", "duration_ms": 2410}, "failed": false}]}
```

`audio` is `null` while the sentence waits for synthesis. `failed: true` = 3 attempts failed; the player skips it and shows the notice. `emotion` uses the codes `neutral, joy, sadness, surprise, fear, anger` (`null` until labelled); the web app shows the Russian word.

### Audio

`GET /audio/{segment_id}` (D14): `library` checks that the sentence belongs to the caller's book and answers with `X-Accel-Redirect` to the internal nginx location of the file; nginx sends it with range support. Format AAC (`audio/mp4`). The profile of the book's current voices is used; `?profile=` selects an older render (voice switch keeps old audio, D15).

### Voices and credits

| Endpoint | Answer | State |
|---|---|---|
| `GET /voices?language=ru` | `[{id, name, class, languages[], emotions, sample_url}]`; `class` = `standard` (fast) or `expressive`; `emotions` = whether the voice follows emotion hints | new |
| `GET /voices/{id}/sample` | 5 s AAC sample (US-08) | new |
| `GET /credits` | `[{name, role, licence, attribution}]` from `TTS_MODEL` (D11) | new |
| `GET /settings`, `PUT /settings` | `{default_voice, playback_rate}` (`DB.md` §3 `USER_SETTINGS`) | new |

A voice that does not speak the book's language is still listed, with its `languages`; the voice-switch sheet disables it and shows the warning. `PUT /books/{id}/voices` refuses it with `422`.

## 5. Voices start synthesis (proposal)

Today the render profile travels in `book.uploaded`, so synthesis would start before the user picked a voice. The new-book screen asks for the voice after the file: the file is uploaded as soon as it is chosen (extraction and the chapter preview start at once), and "Начать озвучивание" sends the voices.

`PUT /books/{id}/voices`:

```json
{"narrator": "vera", "dialogue": "oleg", "emotions": true, "from_segment": null}
```

- First call: `library` stores the voices, computes the render profile (D15) and writes the event `book.voices_set` (`book_id`, `profile`, `from_segment`). `pipeline` creates `synth` jobs only after it has both the chapter's chunks and a profile.
- Later call (voice switch, US-11): same event with `from_segment` = the current sentence. `pipeline` cancels queued `synth` jobs of the old profile from that sentence on (a running job finishes) and queues the rest with the new one. Audio already made stays (D15).
- Answer `202` with the book.

The same event serves the first choice and the switch, so `pipeline` has one code path.

## 6. Polling

No push channel (BA: the client polls). Timers:

| Screen | Request | Every | Stops when |
|---|---|---|---|
| Library | `GET /books` | 5 s | no book is `uploaded` or partly voiced |
| Preparation, new book | `GET /books/{id}` | 3 s | the book is fully voiced or failed |
| Player | `GET /books/{id}/chapters/{n}` for the open chapter | 3 s | every sentence of the chapter has `audio` or `failed` |
| all | — | — | the tab is hidden (`visibilitychange`) |

`ETag` = book id + a counter `book.version` that `library` raises in every transaction that changes the book (new chapter, new segments, new audio, status). A poll with an unchanged counter costs one indexed read and a `304`. This replaces sending the whole manifest (about 1 MB for a 300-page book, `as-built.md` §9) on every poll.

```mermaid
sequenceDiagram
    actor U as user
    participant W as web app
    participant L as library
    participant P as pipeline

    U->>W: open the book
    W->>L: GET /books/{id}
    L-->>W: 200 + ETag v41 (chapters, progress)
    W->>L: GET /books/{id}/chapters/2
    L-->>W: 200 (sentences, audio for the ready ones)
    U->>W: click a sentence without audio
    W->>L: POST /books/{id}/priority {segment_id}
    L-->>P: event segment.wanted
    P->>P: raise the priority of that chunk
    loop every 3 s
        W->>L: GET /books/{id}/chapters/2 (If-None-Match v41)
        L-->>W: 304, or 200 with new audio
    end
    W->>L: GET /audio/{segment_id} (Range)
    L-->>W: X-Accel-Redirect → file
```

`POST /priority` answers `202`; `library` writes the event `segment.wanted` (`book_id`, `chapter`, `segment_position`); `pipeline` gives the chunk with that sentence, and the chunks after it in the chapter, the lowest priority numbers of the book. The player shows "готовится" on that sentence until `audio` arrives (BA: ≤ 2 s target when the audio exists).

## 7. What the backend lacks for these screens

| Needed by | Missing | Where |
|---|---|---|
| all | sign-in, token check at the gateway | `auth`, nginx; S5 |
| Player, Preparation | audio per sentence, `chunk.ready` consumed by `library` | `tts` worker, `library`; S4b |
| New book, Voice switch | voice catalogue with samples; `book.voices_set`; synth jobs wait for a profile; cancel and requeue on switch | `library`, `pipeline`; §5 |
| Library, Preparation, Chapter list | progress counts per book and chapter; `book.version` + ETag | `library` |
| Player | `GET /books/{id}/chapters/{n}`; `GET /audio/{id}` with `X-Accel-Redirect` | `library`, nginx |
| Player, Chapter list | `segment.wanted` → priority change | `library`, `pipeline` |
| Player | playback position | `library` (`PLAYBACK_POSITION`) |
| Failed book | failure `stage` + `code` from the workers, stored on the book | workers, `pipeline` (`book.failed`), `library` |
| Failed book | `DELETE /books/{id}`, event `book.deleted` → `pipeline` cancels jobs, files removed | `library`, `pipeline` |
| Player | `emotion` filled | emotion classifier (US-07) |
| About | `GET /credits` from `TTS_MODEL` | `library` |
| New book | PDF and DOCX extraction | `extract` worker |

## 8. Waits for the owner

| Question | Proposal |
|---|---|
| Synthesis starts only after `PUT /books/{id}/voices` (§5) | yes; one event for first choice and switch |
| Split the manifest into `GET /books/{id}` + `GET …/chapters/{n}`, with `ETag` (§6) | yes; remove `/manifest` when the web app uses them |
| Guest button on the sign-in screen (D6) | add "Попробовать без входа" under the Google button |

When answered, each becomes a decision in `ARCHITECTURE.md` §9 and this doc loses its "proposal" marks.
