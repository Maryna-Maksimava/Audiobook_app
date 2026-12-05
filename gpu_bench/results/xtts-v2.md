# XTTS-v2 (2026-11-16)

| item | value |
|---|---|
| HF id | coqui/XTTS-v2 (config, model.pth, dvae.pth, mel_stats.pth, speakers_xtts.pth, vocab.json; 2.1 GB used) |
| Licence | Coqui Public Model License (HF card license_name `coqui-public-model-license`, license: other; non-commercial) |
| Code | `coqui-tts` 0.28.0 (idiap fork), torch 2.11.0+cu128, torchcodec 0.11.* (needed by the fork's import check; 0.17 wheel needs libnvrtc.so.13), `spacy[ja]` (needed by enable_text_splitting), six; venv 7.6 GB (deleted) |
| Voice | zero-shot clone of ru_ref (`get_conditioning_latents`), language "ru" |
| Settings | library defaults (temp .75, top_k 50, top_p .85, rep. penalty 10, length penalty 1), enable_text_splitting=True (first run without spacy: 7 long-text errors, fixed and rerun fully) |
| Emotion | none (follows reference clip); emotion cases = plain text |
| Ru text handling | none (no stress marks) |

| metric | value |
|---|---|
| ok | 90/90 |
| load s | 12.6 |
| VRAM | torch peak 2.0 GB, smi 2.75 GB |
| RTF med / p95 | 0.166 / 0.184 (latency .176, unit .154, emotion .175, hard .174, stability .158, en .169) |
| short sentence (21 ch) | 0.62 s |
| rep20 audio | 4.41..6.36 s |

stab_long (1505 ch): 104.8 s (14.4 ch/s), tail RMS 0.011 -> not truncated (text split into sentences internally). Runaway (>2x chars/13): hard_num_digits (51 ch -> 8.4 s), lat_09 (21 ch -> 3.6 s), unit_p2_s04 (11 ch -> 1.7 s). Weights + venv deleted after run.
