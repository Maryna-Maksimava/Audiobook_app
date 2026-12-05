# Status

Kind: handoff / status. State 2026-12-05: skeleton S1–S4a run (upload → `extract` → `analyse` → `annotate` per chapter → text in the manifest); S4b (`tts` worker on GPU) is next.

## Ran

| Step | Result | Commit |
|---|---|---|
| S1 compose, gateway, three services | `/health` of each service answers through the gateway; one DB role per service, cross-schema read denied | `3d3087f` |
| S2 `library` upload | upload stored on the volume, wrong type → 415, other user sees no books, `book.uploaded` arrives in RabbitMQ with the trace id of the HTTP request | `a42992d` |
| S3 `pipeline` queue + worker protocol | curl as worker: claim, heartbeat, complete, fail, lease expiry → requeue, 3rd attempt → `failed` + event (`as-built.md` §8) | `16cc0b6` |
| S4a `textprep` worker + manifest | test EPUB → 3 chapters, 80 sentences in the manifest, 4 `synth` jobs queued; broken EPUB → book `failed` (`as-built.md` §9) | `c1b61a9` |
| Split into `extract` + `annotate` workers (D25) | same test book: annotate jobs run chapter by chapter, chunks 29, 30, 9, 12; broken EPUB → `book.failed` | `68d3c02` |
| Book-level `analyse` + parallel `annotate` (D26) | same test book: `analyse` once, 3 `annotate` jobs queued together, chunk numbering per chapter | this commit |

## Next, in order

| Step | Content |
|---|---|
| S4b | `workers/tts`: host process, Qwen3-TTS 1.7B (D20, D22), audio per sentence in AAC; `library` consumes `chunk.ready`; render profile table (D15) |
| C1 | for the design session (D23): `docs/web-api.md` (screens → endpoints, manifest shape, polling), a seed book with audio |
| S5 | `auth`: guest sign-in, token check at the gateway |
| S6 | `web`: separate design session (D23) |
| S7 | end-to-end script, worker-kill test |

## Waits for the owner

Nothing. Answered 2026-12-05: D21–D24.

## Hazards

- `X-User-Id` comes from the client until S5: any caller can read any user's book list, and any caller can claim jobs. Do not expose port 8090 outside the PC.
- No TLS.
- TTS listening ranking not done (`gpu_bench/results/ratings.csv` has the header only). Model weights were deleted after the bench; `gpu_bench/bench.py fetch <model>` downloads them again.
- A change of `deploy/postgres/init.sh` takes effect only after `make wipe` (drops all data, also `data/blobs`).
- PDF and DOCX uploads are accepted, then fail in `extract` after 3 attempts (extraction not written).
- Later stage, not planned in steps: LLM annotator and character voices, `ARCHITECTURE.md` §12.
- `synth` jobs pile up as `queued` until the `tts` worker exists.
