# Status

Kind: handoff / status. State 2026-12-05: skeleton S1 + S2 run; S3 (`pipeline`) is next and waits for three choices.

## Ran

| Step | Result | Commit |
|---|---|---|
| S1 compose, gateway, three services | `/health` of each service answers through the gateway; one DB role per service, cross-schema read denied | `3d3087f` |
| S2 `library` upload | upload stored on the volume, wrong type → 415, other user sees no books, `book.uploaded` arrives in RabbitMQ with the trace id of the HTTP request | `a42992d` |

## Next, in order

| Step | Content |
|---|---|
| S3 | `pipeline`: consume `book.uploaded`, job table, worker protocol `claim / heartbeat / complete`, lease expiry, chunks |
| S4 | workers: `textprep` (simple split first), `tts` on GPU with Qwen3-TTS 1.7B (D20) |
| S5 | `auth`: guest sign-in, token check at the gateway |
| S6 | `web`: upload, library, player polling the manifest |
| S7 | end-to-end script, worker-kill test |

## Waits for the owner

Proposed for S3, 2026-12-05, not answered:

| Question | Options | Recommendation |
|---|---|---|
| How extracted text gets from `textprep` to `library` | a) inside the event (megabytes per book); b) worker writes `books/<id>/text.json`, the event carries the key, `library` reads the file | b) |
| How workers read and write files | a) shared volume in every worker (no worker on another PC); b) `GET / PUT /jobs/<id>/blob/<name>` on `pipeline`, valid while the worker holds the lease (audio bytes pass through `pipeline`) | b) |
| Who cuts chunks | a) `textprep`; b) `pipeline`, from the sentence counts reported by `extract`: 30 sentences, never across a chapter | b) |

## Hazards

- `X-User-Id` comes from the client until S5: any caller can read any user's book list. Do not expose port 8090 outside the PC.
- No TLS.
- TTS listening ranking not done (`gpu_bench/results/ratings.csv` has the header only). Model weights were deleted after the bench; `gpu_bench/bench.py fetch <model>` downloads them again.
- A change of `deploy/postgres/init.sh` takes effect only after `make wipe` (drops all data).
