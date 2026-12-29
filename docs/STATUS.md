# Status

Kind: handoff / status. State 2026-12-29: skeleton S1–S4a run (upload → `extract` → `analyse` → `annotate` per chapter → text in the manifest); screens drawn and `docs/web-api.md` written (C1, first part); tests and CI in place (T1); PDF and DOCX extracted; read API with `ETag` (D28); books can be deleted; OpenAPI 3.0 docs in `docs/api/`; voices can be chosen (S4b-1); `tts` worker with a test adapter (S4b-2); audio served to the player (S4b-3); web app with a browser test (S6-1 to S6-3); S4b-4 (`tts` worker on GPU) is next.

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

## Next, in order

| Step | Content |
|---|---|
| S4b-4 | real Qwen3-TTS 1.7B as a host process (D20, D22). Ready on the dev PC (2026-12-29): weights in the Hugging Face cache (`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`, revision `0c0e305`, checksums checked), GPU environment `.venv-tts` (CUDA 12.8 PyTorch 2.11, `qwen-tts` 0.1.1, `faster-qwen3-tts` 0.3.2, the worker packages); on the RTX 3060 12 GB it loads in 12 s, peaks at 5.0 GB VRAM, RTF 0.59 for Russian sentences. Still needs the voice choice (preset or clone) |
| S5 | `auth`: guest sign-in, token check at the gateway |
| S6-4 | web: sign-in screen (with S5) |
| S7 | end-to-end script, worker-kill test (add to `tests/integration/`) |
| T2 | coverage of the services measured inside the containers during `make test-int` (NFR-9: 70 %) |

## Waits for the owner

For S4b-4 (real voices on the GPU):
- Which voice for Russian: the preset voices (Райан, Серена: follow emotion hints, English accent) or a clone of the Russian reference reader `ru_ref` (native, no emotion control), or both in the catalogue. Final model: after the listening ranking (D20).

Answered 2026-12-29: the model may be downloaded if 20 GB is enough (it was already on the PC; GPU environment set up). Answered 2026-12-19: D27–D29 (API proposals of the design session).

## Hazards

- `X-User-Id` comes from the client until S5: any caller can read any user's book list, and any caller can claim jobs. Do not expose port 8090 outside the PC.
- No TLS.
- TTS listening ranking not done (`gpu_bench/results/ratings.csv` has the header only). Model weights were deleted after the bench; `gpu_bench/bench.py fetch <model>` downloads them again.
- A change of `deploy/postgres/init.sh` takes effect only after `make wipe` (drops all data, also `data/blobs`).
- PDF paragraphs come from the layout: columns, headers and footers are read as text (BA: out of scope); a PDF without bookmarks is one chapter; across a page break a paragraph whose last line is nearly full and not followed by dialogue is joined with the next one.
- Later stage, not planned in steps: LLM annotator and character voices, `ARCHITECTURE.md` §12.
- On the dev stack (`make up`) no `tts` worker runs yet: `synth` jobs stay `queued` until the real worker exists (S4b-4). The test worker `tts-test` makes tones, not speech.
- A worker in the middle of a job when its book is deleted may still write its one output file into `books/<id>/` after the folder was removed; nothing sweeps such orphan folders yet.
