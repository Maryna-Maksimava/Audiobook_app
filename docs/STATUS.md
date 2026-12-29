# Status

Kind: handoff / status. State 2026-12-30: skeleton S1–S4a run (upload → `extract` → `analyse` → `annotate` per chapter → text in the manifest); screens drawn and `docs/web-api.md` written (C1, first part); tests and CI in place (T1); PDF and DOCX extracted; read API with `ETag` (D28); books can be deleted; OpenAPI 3.0 docs in `docs/api/`; voices can be chosen (S4b-1); `tts` worker with a test adapter (S4b-2); audio served to the player (S4b-3); web app with a browser test (S6-1 to S6-3); real voices: Qwen3-TTS 1.7B on the GPU as a host process (S4b-4); sign-in as a guest with tokens checked at the gateway, Google built but off (S5); emotion labels from a fine-tuned ruBert-base (ML-1); the hand-labelled book test set waits for the owner.

## Ran

| Step | Result | Commit |
|---|---|---|
| S1 compose, gateway, three services | `/health` of each service answers through the gateway; one DB role per service, cross-schema read denied | `3d3087f` |
| S2 `library` upload | upload stored on the volume, wrong type → 415, other user sees no books, `book.uploaded` arrives in RabbitMQ with the trace id of the HTTP request | `a42992d` |
| S3 `pipeline` queue + worker protocol | curl as worker: claim, heartbeat, complete, fail, lease expiry → requeue, 3rd attempt → `failed` + event (`as-built.md` §8) | `16cc0b6` |
| S4a `textprep` worker + manifest | test EPUB → 3 chapters, 80 sentences in the manifest, 4 `synth` jobs queued; broken EPUB → book `failed` (`as-built.md` §9) | `c1b61a9` |
| Split into `extract` + `annotate` workers (D25) | same test book: annotate jobs run chapter by chapter, chunks 29, 30, 9, 12; broken EPUB → `book.failed` | `68d3c02` |
| Book-level `analyse` + parallel `annotate` (D26) | same test book: `analyse` once, 3 `annotate` jobs queued together, chunk numbering per chapter | `3dc44b7` |
| Design session (D23), C1 first part | 13 screens on the design canvas (10 phone, 3 desktop, Russian); `docs/web-api.md`: screen → endpoint table, answer shapes, polling with `ETag`, list of missing backend pieces | `2463840` |
| T1 tests + CI | 44 unit tests (59 % line coverage of the shared lib, `pipeline`, workers) and 23 integration tests against a separate compose project pass locally; `.github/workflows/tests.yml` runs both on each push (`as-built.md` §10) | `75e6e44` |
| PDF + DOCX extraction, failure codes | the test book as EPUB, DOCX and PDF gives the same 3 chapters and 29 + 39 + 12 sentences; a scanned PDF fails with `no_text_layer`, a damaged file with `bad_file`, both after 1 attempt; `failure` on the book (`as-built.md` §9); 62 unit + 27 integration tests pass | `2cb1097` |
| Read API for the player (D28) | `GET /books/{id}` with chapter summaries and progress, `GET /books/{id}/chapters/{n}`, `book.version` as `ETag`, `304` on no change; `/manifest` deprecated; 62 unit + 33 integration tests pass (`as-built.md` §9) | `edbdb5e` |
| Delete a book | `DELETE /books/{id}`: rows, files and event `book.deleted` → `pipeline` cancels open jobs; 62 unit + 36 integration tests pass (`as-built.md` §4, §8) | `c4d0fb3` |
| OpenAPI 3.0 (NFR-10) | the three services serve a valid OpenAPI 3.0 document and Swagger UI at `/api/<service>/docs` through the gateway; `docs/api/*.json` written by `make openapi`, checked in CI; every endpoint has a tag, text and answer model; 70 unit + 40 integration tests pass (`as-built.md` §12) | `d6bb552` |
| PDF paragraphs from the page layout | CI run 50548261154 failed: on Linux (DejaVu Sans) the line-length rules gave 14 sentences instead of 12 in chapter 3; paragraphs now come from indents, gaps and font size; the test book in two layouts and two fonts gives exactly its source paragraphs; 74 unit + 40 integration tests pass, also in a Linux container (`as-built.md` §9) | `4256f99` |
| S4b-1 voices start synthesis (D27) | voice catalogue (`library/0007`), `GET /voices`, `GET /credits`, `PUT /books/{id}/voices` → `book.voices_set`; `pipeline` makes `synth` jobs only with voices, voice switch cancels and requeues from a sentence; 74 unit + 45 integration tests pass (`as-built.md` §13) | `d85a629` |
| S4b-2 `tts` worker | `workers/tts`: one AAC file per sentence, voice and emotion hint per sentence, runaway guard; test adapter `tone` in the test stack (`tts-test`); `make test-int` in two phases; 81 unit + 46 integration tests pass (`as-built.md` §13) | `3136466` |
| S4b-3 audio reaches the player | `library` stores `chunk.ready` / `chunk.failed` in `segment_audio`; progress, chapter durations and `audio` per sentence; `GET /audio/{segment}` → nginx `X-Accel-Redirect` with Range; voice switch keeps old audio; 81 unit + 50 integration tests pass (`as-built.md` §13) | `2d28ed4` |
| S6-1 position and "voice this first" | `PUT /books/{id}/position` (`library/0008`), `POST /books/{id}/priority` → `segment.wanted` → `pipeline` moves the chunk and the rest of its chapter to the front; 81 unit + 53 integration tests pass (`as-built.md` §14) | `fd29095` |
| S6-2 web app | `web/` (Vue 3, TypeScript): library, upload, text preview and voices, preparation, player with highlighting, chapter list, sleep timer, voice switch, failed book with delete, about; phone, tablet, desktop layouts; served by the gateway (D30); `make tts-test` for audio without the GPU; checked in a browser at 375/768/1280 px; 10 vitest + 55 integration tests pass (`as-built.md` §15) | `6576714` |
| S6-3 browser test, `/manifest` removed | `web/e2e/flow.spec.ts` (Playwright, Chromium, 1280 and 375 px) runs the whole path in a real browser as the last step of `make test-int` and in CI; `/manifest` removed (D28), its tests moved to the chapter calls; 81 unit + 55 integration + 4 browser tests pass (`as-built.md` §10, §15) | `2de96ad` |
| S4b-4 real voices (D31) | adapter `qwen3` (Qwen3-TTS 1.7B CustomVoice, `faster-qwen3-tts`, preset voices Райан and Серена, chosen by the owner); `make tts-env`, `make tts`, `make voice-samples`; samples served by `library` once their file exists (`library/0009`). On the RTX 3060: the test book's 80 sentences all voiced, 310 s of speech in 202 s, VRAM 5.0 GB; played in the web player. 82 unit + 56 integration + 4 browser tests pass (`as-built.md` §13) | `e69d8cc` |
| S5 sign-in (D32), S6-4 sign-in screen | `auth/0002` (users, identities, sessions); guest and Google sign-in, refresh with rotation, sign-out; JWT access token checked by the gateway (`auth_request`), which sets `X-User-Id`; web sign-in screen, session in memory + HttpOnly refresh cookie, sign-out on About. Google sign-in off until a client id is set. 88 unit + 63 integration + 6 browser tests pass (`as-built.md` §16) | `91383bc` |
| ML-1 emotion classifier (D33) | `ml/emotion`: CEDR (Apache-2.0), rule baseline 0.494, TF-IDF 0.669, rubert-tiny2 0.726, ruBert-base 0.791, Qwen3-4B zero-shot 0.619 macro-F1 on the CEDR test set; ruBert-base as ONNX in `annotate` (CPU, 23 ms per sentence), rules as fallback; labelling sheet tool. 101 unit + 63 integration + 6 browser tests pass (`docs/emotion.md`) | `02d5b48` |

## Next, in order

| Step | Content |
|---|---|
| ML-2 | book test set: the owner picks 3–5 public-domain Russian books and labels the sheet (`make emotion-sheet`, `docs/emotion.md` §5); then `make emotion-train` reports all methods on it and D33 is confirmed or changed |
| S7 | end-to-end script, worker-kill test (add to `tests/integration/`) |
| T2 | coverage of the services measured inside the containers during `make test-int` (NFR-9: 70 %) |

## Waits for the owner

- Optional: a Google OAuth client id (Google Cloud console, type "Web application", origin `http://localhost:8090`) in `deploy/.env` as `AUTH_GOOGLE_CLIENT_ID` turns Google sign-in on. Without it the app offers guest sign-in only.
- For ML-2: which public-domain Russian books to take for the test set (3–5 books or stories; I can fetch them once you name a source), then label the sheet, 200–300 sentences, about an hour. CEDR licence: the dataset card and its repository say Apache-2.0 (checked 2026-12-30); its texts come from LiveJournal, Lenta.ru and Twitter. Confirm that this is fine for the thesis.

Answered 2026-12-29: the preset voices for Russian (D31). The model may be downloaded if 20 GB is enough (it was already on the PC; GPU environment set up). Answered 2026-12-19: D27–D29 (API proposals of the design session).

## Hazards

- `/api/pipeline/*` takes no token: any caller who reaches the port can claim jobs and read job payloads. Plain HTTP: tokens and the refresh cookie travel unencrypted. Do not expose port 8090 outside the PC until the hardening phase (HTTPS, worker token).
- No TLS.
- TTS listening ranking not done (`gpu_bench/results/ratings.csv` has the header only). Model weights were deleted after the bench; `gpu_bench/bench.py fetch <model>` downloads them again.
- A change of `deploy/postgres/init.sh` takes effect only after `make wipe` (drops all data, also `data/blobs`).
- PDF paragraphs come from the layout: columns, headers and footers are read as text (BA: out of scope); a PDF without bookmarks is one chapter; across a page break a paragraph whose last line is nearly full and not followed by dialogue is joined with the next one.
- Later stage, not planned in steps: LLM annotator and character voices, `ARCHITECTURE.md` §12.
- On the dev stack `synth` jobs are done only while `make tts` runs (real model, GPU) or `make tts-test` (tones). Never both: they take the same jobs. The real worker takes the first chunk about a minute longer (CUDA graph capture).
- A worker in the middle of a job when its book is deleted may still write its one output file into `books/<id>/` after the folder was removed; nothing sweeps such orphan folders yet.
