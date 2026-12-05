# Chatterbox Multilingual V3 (2026-11-16)

| item | value |
|---|---|
| HF id | ResembleAI/chatterbox (files ve.pt, t3_mtl23ls_v3.safetensors, s3gen.pt, grapheme_mtl_merged_expanded_v1.json, conds.pt; 3.2 GB used) |
| Licence | MIT (card). Card: V3 = 500M, 23+ languages incl. ru |
| Code | github resemble-ai/chatterbox master in store/src/chatterbox (PyPI chatterbox-tts 0.1.7 only loads v2); patched max_new_tokens 1000 -> 3000 in mtl_tts.py (hard-coded cap = ~40 s) |
| Env | torch 2.6.0+cu124, transformers 5.2.0 (upstream pins), venv 5.8 GB (deleted) |
| Voice | zero-shot clone of store/refs/ru_ref.wav (LibriVox, Valery Yakovlev), `language_id="ru"` |
| Emotion | `exaggeration`: neutral .5, joy .8, surprise .9, anger 1.0, fear .8, sadness .35; cfg_weight .5 (.3 when exaggeration > .6, per their guide). Other sampling = library defaults (temp .8, rep_pen 2.0, min_p .05) |
| Ru text handling | none (no stress marks) |

| metric | value |
|---|---|
| ok | 90/90 (first full run 89/90: stab_long CUDA OOM 1.24 GiB; stability suite rerun, merged into results.jsonl) |
| load s | 10.1 |
| VRAM | torch peak 4.9 GB normal; 9.9 GB / smi 10.5 GB during the failed stab_long run (3000-token sampling + s3gen) |
| RTF med / p95 | 0.352 / 0.400 (latency .343, unit .342, emotion .367, hard .354, stability .349, en .355) |
| short sentence (21 ch) | 1.0 s |
| rep20 audio | 4.48..5.04 s |

stab_long (1505 ch, single call): run 1 = OOM after sampling up to the 3000-token cap (runaway/never-ending generation); rerun = 43.0 s audio, ends in silence (tail RMS 0.000), expected ~116 s -> model stops early / skips text. Single-call limit of this model is far below 1500 chars (library cap was 40 s); adapter has a sentence-chunk fallback on OOM (not triggered in the rerun). Runaway clips (>2x chars/13): none in the 89 other cases.
Weights + venv deleted after run.
