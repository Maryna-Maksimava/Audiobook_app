# gpu_bench — TTS model research plan

Purpose: measure candidate TTS models one by one on this PC and produce a comparison. Throwaway research code, not part of the product. Feeds `docs/PLAN.md` phase 1 and the open points in `docs/ARCHITECTURE.md`.

Readers: agents started in a separate session, with no other context. Read `docs/SUMMARY.md` "TTS models" first.

> **Priority (user, 2026-11-16): voice quality first.** Speed numbers are recorded but not optimised or compared now; use each model's best-quality setting that fits 12 GB. Weights are deleted after each model's run and re-downloaded when needed (fast link, little disk).

## 1. Questions to answer

| # | Question | Decides |
|---|---|---|
| Q1 | Which models speak Russian at all, under which licence, at what size | shortlist |
| Q2 | Speed (RTF = synth time / audio time), load time, VRAM per model | NFR-2 (≤ 0.5 standard, ≤ 1.0 expressive), GPU residency |
| Q3 | Latency of one short sentence on a warm model | seek / start path |
| Q4 | Sentence-by-sentence vs run vs whole paragraph: speed and audible difference | synthesis unit |
| Q5 | Which emotion control each model has, and whether it is audible in Russian | BA risk R1 |
| Q6 | Longest input that stays stable (no skipped / invented words) | cap of the synthesis unit |
| Q7 | Can the model return sentence or word timings | need for a forced-alignment step |

Agents measure and prepare listening material. **Agents do not judge audio quality**; a human rates it (§7).

## 2. Machine (checked 2026-11-16)

| Item | Value |
|---|---|
| GPU | **A**: RTX 3080 Ti 12 GB, ~1.6 GB used by the desktop (connected). **B**: RTX 3080 10 GB, connected later. The harness must work with one or both; never assume a `cuda:N` index, pick by name/UUID from `nvidia-smi` |
| Python | 3.12.3, `uv`, `hf` CLI, `ffmpeg` present. No system `torch`, no `espeak-ng` |
| Disk | `~/models` on `/` (ext4, no snapshots), 45 GB free (2026-11-16). `ws` (ZFS) is not used for heavy data |
| Existing models | `~/.cache/huggingface` holds two Qwen 27B GGUF LLMs (35 GB). Not TTS. Reusable for stage B (§10). **Do not touch**: no delete, move, re-download or cache cleanup |

## 3. Disk rules (hard)

- Budget: **30 GB for everything under `store/`**: env, package cache, weights, audio output. `bench.py du` reports it by part.
- All heavy data goes under one directory, `store/` = symlink `gpu_bench/store -> ~/models/audiobook_bench` (git-ignored). Nothing heavy anywhere else; set `HF_HOME`, `UV_CACHE_DIR`, `TORCH_HOME` into it.
- Before every download or env install: read the size from the model card / file list, run `./bench.py du`, refuse if the result would pass the budget or leave the filesystem under 4 GB free.
- Several models may stay on disk while within budget; `clean` the oldest before a fetch would pass it.
- The Python env with CUDA `torch` is expected to take 5–6 GB (unmeasured). Build it once.
- One venv per model family under `store/venvs/<env>` (requirements in `envs/<env>.txt`, built by `bench.py env`). `uv` cache and venvs are on the same filesystem with `--link-mode=hardlink`, so a shared `torch` is stored once. (Changed 2026-11-16: one shared env would deadlock on conflicting pins.)

## 4. Layout

```
gpu_bench/
  PLAN.md
  .gitignore            store/
  bench.py              runner, stdlib only
  benchlib.py           shared adapter code: CLI, timing, VRAM, wav writing
  models.toml           per model: adapter file, HF repo ids, expected size, licence
  adapters/<model>.py   one file per model, same interface
  cases/*.jsonl         fixed test inputs (committed)
  results/              committed: candidates.md, <model>.md, summary.md, ratings.csv
  store/                git-ignored: models/, venv/, uv-cache/, hf/, out/
```

## 5. One API

### Adapter (inside `adapters/<model>.py`)

```python
from benchlib import Adapter, Result, run_cli

class Model(Adapter):
    name = "example"

    def info(self) -> dict:
        # licence, languages, params, sample_rate,
        # emotion_control: none | instruct | ref_clip | param,
        # timings: none | sentence | word
        ...

    def load(self, model_dir, device) -> None: ...

    def voices(self, lang) -> list[str]: ...

    def synth(self, text, lang, voice, style) -> Result:
        # Result(wav: float32 mono ndarray, sr: int, marks: list | None)
        ...

if __name__ == "__main__":
    run_cli(Model)
```

- `style` is a dict; every key optional: `emotion` (one of the 6 labels), `instruct` (free text), `ref_wav`, `exaggeration`, `speed`. The adapter uses what the model supports and lists ignored keys in the result line.
- No model-specific flags on the command line. Anything special lives inside the adapter.

### Process level (what `bench.py` calls)

```
store/venv/bin/python adapters/<model>.py --cases cases/x.jsonl --out store/out/<model>/ --device cuda:0
```

`--device` is chosen by `bench.py run --gpu A|B` (default A); `bench.py` maps the name to the current index and sets `CUDA_VISIBLE_DEVICES`.

`benchlib.run_cli` does: load (timed) → one warm-up call → for each case: synth (timed), write wav, append one JSON line to `results.jsonl` with `case, model, voice, chars, audio_s, synth_s, rtf, vram_peak_mb, gpu_name, ignored_style, error`. An exception in one case is recorded and the run continues.

### Runner

| Command | Does |
|---|---|
| `bench.py list` | models from `models.toml`, fetched or not |
| `bench.py du` | size of `store/` by part, free space, budget left |
| `bench.py fetch <model>` | size check, then `hf download` into `store/models/<model>/` |
| `bench.py run <model> [--suite S] [--gpu A\|B]` | runs the adapter over the case files on that GPU. With both GPUs: two `run`s of different models may go in parallel, one per GPU |
| `bench.py report` | merges all `results.jsonl` → `results/summary.md` and `store/out/listen.html` |
| `bench.py clean <model>` | deletes the weights, keeps audio and results |

## 6. Test cases (`cases/`, written once, same for every model)

Text: short excerpts of public-domain Russian fiction, plus a few written sentences. Each line: `id, suite, lang, text, style, group`.

| Suite | Content | Answers |
|---|---|---|
| `latency` | 10 Russian sentences, 5 to 40 words | Q2, Q3 |
| `unit` | 3 paragraphs (narration, dialogue with dashes, mixed), each prepared three ways: one call per sentence / per run of same-type sentences / whole paragraph. `group` joins the pieces for listening | Q4 |
| `emotion` | 6 labels × 3 sentences, through every control the model has; includes neutral wording so the effect comes from the control, not the text | Q5 |
| `hard` | digits vs written numbers, abbreviations, names, homographs (за́мок / замо́к), ё, question / exclamation, stress marks if the model accepts them | Q1 |
| `stability` | one ~1500-character paragraph in a single call; one sentence repeated 20× | Q6 |
| `en` | 5 English sentences | sanity |

## 7. Measurements

Automatic, per model:

- Results are per GPU: `summary.md` keeps separate RTF columns for A (3080 Ti) and B (3080) and a "fits 10 GB" flag from peak VRAM.
- Load time, peak VRAM (`torch.cuda.max_memory_allocated` and `nvidia-smi` for the process).
- RTF median and p95 per suite; latency of the shortest sentence, warm.
- Spread of audio duration over the 20 repeats.
- Optional, only if the budget allows (~0.5 GB): speech-to-text round trip with a small Whisper model, character error rate against the input. Flags skipped and invented words; it is not a quality score.

Human, after each model:

- `listen.html`: all clips grouped by case, models side by side, model names hidden by default.
- Ratings go to `results/ratings.csv`: naturalness 1–5, count of Russian pronunciation errors, emotion audible 0 / 1 / 2.

## 8. Candidates

Web survey 2026-11-16: `table.md` (Elo, Russian, licence, size, reported speed, 3080 Ti estimate). Licences: non-commercial is fine, this is a study project (`docs/ARCHITECTURE.md` D11); still record the licence name for attributions. Verify each line on the model card before download.

Scope (user, 2026-11-16): bench **every model that speaks Russian and fits one GPU** (A, 12 GB; quantised is fine). When B is connected: rerun `latency` + `unit` on B for every model with peak VRAM ≤ ~9.5 GB. Order:

| # | Class | Model | Notes |
|---|---|---|---|
| 1 | expressive | **Qwen3-TTS 1.7B**, then 0.6B | Apache-2.0, RU WER 3.2, instruction control. Use `faster-qwen3-tts` (CUDA graphs); also measure plain HF generate once |
| 2 | expressive | **Higgs Audio v3 4B** | RU top tier, 21 emotion tags; ~10 GB bf16, 8-bit to fit |
| 3 | expressive | **CosyVoice3 0.5B** | Apache-2.0, instruction control |
| 4 | expressive | Chatterbox Multilingual | MIT, no RU stress marks; exaggeration knob |
| 5 | expressive | Fish S2 Pro (~5B) | RU tier 2; quantise to fit |
| 6 | expressive | Step-Audio-EditX (~3B) | RU listed, quality undocumented; emotion editing |
| 7 | expressive | XTTS-v2 | known RU baseline |
| 8 | expressive | ESpeech (F5-TTS RU fine-tune) | RU-trained |
| 9 | fast | Silero v5 RU | stress / homograph handling, CPU |
| 10 | fast | Piper RU voices | CPU |
| ref | fast | Kokoro-82M | no RU: English reference only |
| out | | Fish Drama 3 (int4 20.8 GB), Voxtral (no RU, ≥16 GB), Breeze TTS 2, Ming-3.0, Magpie (no RU) | do not fit one GPU or no Russian |

A model that does not fit 12 GB even quantised: record it in `results/<model>.md` and skip.

## 9. Tasks (in order; one model per GPU at a time, the disk budget is shared)

| # | Task | Done when |
|---|---|---|
| T0 | Preflight: record `nvidia-smi`, free space, `hf auth whoami`; create layout and `.gitignore` | `results/machine.md` exists |
| T1 | Harness without GPU deps: `benchlib.py`, `bench.py`, `cases/`, a `dummy` adapter (sine tone) | `bench.py run dummy && bench.py report` produce `summary.md` and `listen.html` |
| T2 | Web part done 2026-11-16 (`table.md`); per model, at fetch time, confirm on the card: per candidate the HF id, Russian yes/no, licence text, size on disk, dependencies, required `torch`, emotion control, timings | shortlist picked 2026-11-16 (§8), start with Qwen3-TTS |
| T3 | Environment: one venv in `store/venv`, one pinned `torch` | `torch.cuda.is_available()` is true; env size recorded in `results/machine.md` |
| T4…n | Per shortlisted model: `fetch` → adapter → `run` all suites → `report` → `results/<model>.md` (numbers, install problems, what the controls did) → `clean` | results committed, weights removed |
| Tz | `results/summary.md`: comparison table and answers to Q1–Q7; proposal for fast model, expressive model, synthesis unit, what fits in 12 GB together | user review |

## 10. Stage B, later, separate go-ahead

Emotion tagger comparison (small Russian classifiers vs a local LLM over a paragraph). The LLM weights are already in `~/.cache/huggingface`; 27B at Q4 is larger than 12 GB VRAM, so it runs partly on CPU. Not planned in detail here.

## 11. Open, for the user

1. ~~Where `store/` lives~~ decided 2026-11-16: `~/models/audiobook_bench` on `/`, 30 GB budget.

## 12. Rules for agents

- Write only inside `gpu_bench/`. No `sudo`, no system packages, no push.
- Never download before the size check. Never delete anything outside `store/`. Do not touch existing models on the PC (`~/.cache/huggingface` etc.); set `HF_HOME` to `store/hf` so nothing lands there.
- Stuck on one model's install for more than ~30 minutes: write what failed in `results/<model>.md`, go to the next.
- Copy licence names exactly from the model card. Do not state that a model "sounds good".
- Report failures and skipped steps plainly in the results files.
