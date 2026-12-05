# TTS bench report: Russian audiobook voices, 2026-11-16

Status: measurements done. **Quality ranking is not done: it needs human listening** (`./bench.py serve` → http://127.0.0.1:8077).
Machine: RTX 3080 Ti 12 GB (GPU A) only; RTX 3080 10 GB not connected yet. Numbers: `summary.md` (generated); per-model details in `results/<model>.md`; raw rows in `results/raw/`.
Priority (user): voice quality first. Speed only has to be good enough (< 1.0 = faster than realtime).

## 1. What ran

14 Russian runs + Kokoro (English only), 85–90 clips each (90 test texts, `cases/`), 0 errors except Silero 1 (Latin text).
The voice-cloning models all use the same native reference: LibriVox "Детство" (Tolstoy), male reader, 9.1 s (`store/refs/ru_ref.*`).
`*-ryanref` = earlier runs that cloned a synthetic Qwen English preset. Keep them for comparison only, not for judging.

| model | voice | emotion control | RTF median | VRAM peak (torch) | long text 1505 ch in one call | licence |
|---|---|---|---|---|---|---|
| qwen3-1.7b-fast | preset `ryan` (no RU preset) | **instruct text** | 0.33 | 5.3 GB | ok after cap fix (131.7 s) | Apache-2.0 |
| qwen3-1.7b-base-clone | ru_ref clone | none | 0.39 | 5.3 GB | ok (91.5 s) | Apache-2.0 |
| qwen3-0.6b-fast | preset `ryan` | none (ignores instruct) | 0.29 | 3.1 GB | capped (116.5 s, old run) | Apache-2.0 |
| higgs-v3-bf16 | ru_ref clone | **emotion tags** (21) | 0.49 | 9.1 GB | **fails**: 23 s, skips text | Boson Higgs TTS 3 Research and Non-Commercial |
| cosyvoice3 | ru_ref clone | **instruct** (joy/sad/anger trained; fear/surprise not) | 0.63 | 3.6 GB | ok (101.9 s) | Apache-2.0 |
| chatterbox-mtl-v3 | ru_ref clone | **exaggeration** knob | 0.35 | 4.9 GB | **fails**: 43 s, skips text | MIT |
| fish-s2-pro | ru_ref clone | **inline [tags]** | **2.5 (slower than realtime)** | 9.5 GB | ok (97.4 s) | Fish Audio Research License |
| xtts-v2 | ru_ref clone | none | 0.17 | 2.0 GB | ok (104.8 s) | Coqui Public Model License |
| espeech-rl-v2 | ru_ref clone (+ ruaccent stress) | none | 0.34 | 1.4 GB | ok (92.0 s) | apache-2.0 (card) |
| silero-v5-ru | `xenia` | none | 0.03 CPU | — | ok, split by sentence | CC-NC-BY |
| piper-ru-denis / ruslan | built-in | none | 0.02 CPU | — | ok | voice data: CC0 / CC BY-NC-SA 4.0 |
| kokoro-82m (en only) | `af_heart` | none | 0.02 | 0.7 GB | — | Apache-2.0 |
| step-audio-editx | — | — | not run: card says Russian not done | | | |

## 2. Answers to PLAN Q1–Q7 (measured part)

| Q | Answer |
|---|---|
| Q1 Russian + licence + size | All in the table speak Russian (except Kokoro, Step-Audio-EditX). Non-commercial is fine (D11). Biggest: Higgs, Fish (~9–10 GB VRAM); the rest are 1.4–5.3 GB |
| Q2 speed / VRAM | All GPU models except **Fish S2 Pro** are faster than realtime (RTF 0.17–0.63). Fish at 2.5 would need pre-generation. Fits together on 12 GB: e.g. Qwen 1.7B (5.3) + XTTS (2.0) + ESpeech (1.4); Higgs or Fish need the card alone |
| Q3 warm short-sentence latency | 0.6–1.2 s for most GPU models; CosyVoice3 2.0 s (re-encodes the ref every call, fixable by caching); Fish 6 s; CPU models < 0.1 s |
| Q4 sentence vs run vs paragraph | Audio produced for all three ways (`unit` suite). **Listen to decide.** Speed is about equal |
| Q5 emotion | Native control: Qwen3 1.7B (instruct), Higgs (tags), CosyVoice3 (instruct), Chatterbox (exaggeration), Fish (tags). Whether it is audible in Russian: **listen** (`emotion` suite, 6 labels × 3 sentences) |
| Q6 longest stable input | Higgs and Chatterbox skip text on a 1505-char single call: cap at paragraph / a few sentences. Qwen has occasional runaway clips (spread over 20 repeats of 1 sentence: 84–118 %, i.e. some repeats far too long); XTTS also runaway on 3 clips. **Sentence-level synthesis + duration sanity check (retry if audio_s > 2× expected) is needed for all of them** |
| Q7 timings | None of them return sentence or word timings. Sentence-level synthesis gives sentence timings for free; word level would need forced alignment |

Runaway clips (audio > 2× expected length): qwen3-1.7b-fast `en_03`, `unit_p2_s05`; qwen3-base-clone `unit_p2_s05`; cosyvoice3 `hard_num_digits`; xtts-v2 `hard_num_digits`, `lat_09`, `unit_p2_s04`.

## 3. How to listen

1. `./bench.py serve` → http://127.0.0.1:8077. Tabs = suites. Each card has text plus ▶ per model; paragraphs play clip by clip with the current sentence highlighted. **Blind** hides names behind shuffled labels; **Reveal** shows the mapping.
2. Suggested order: `unit` (whole paragraphs: overall naturalness) → `hard` (stress, numbers, ё, abbreviations) → `emotion` (only models with control) → `latency` (short sentences).
3. Write ratings into `results/ratings.csv`: `model,naturalness_1_5,ru_errors,emotion_0_2,notes`.

## 4. Proposal (before listening; listening overrides it)

- **Expressive class candidates**: Qwen3-1.7B (instruct emotion, fast, Apache) vs CosyVoice3 (instruct, clone) vs Higgs (tags, needs the whole 12 GB, sentence-level only).
- **Clone quality candidates** (same ref voice): qwen3-base-clone, cosyvoice3, higgs, chatterbox, fish, xtts, espeech. Same voice, so the comparison is direct.
- **Fast / neutral class**: Silero `xenia` or Piper on CPU; ESpeech or XTTS if a GPU class is acceptable.
- **Drop unless the listening says otherwise**: Fish S2 Pro (slower than realtime here), qwen3-0.6b (no emotion control, worst repeat spread).
- **Synthesis unit for the app**: sentence (Q6/Q7), possibly joined into runs of the same type if listening shows better prosody.

## 5. Open / not done

- Second GPU (3080 10 GB): rerun `latency` + `unit` on B for models ≤ 9.5 GB when connected (`bench.py run <m> --gpu B --suite latency,unit`).
- Qwen 0.6B `stab_long` still on the old cap.
- Weights deleted; `bench.py env|fetch <model>` rebuilds (envs pinned in `envs/`).
- Optional: ASR round-trip (character error rate) to flag skipped or invented words automatically; not done.
