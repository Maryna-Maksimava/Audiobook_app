# Fish Audio S2 Pro (2026-11-16)

| item | value |
|---|---|
| HF id | fishaudio/s2-pro (not gated per API; 11.0 GB: 2 safetensors 9.1 GB bf16 + codec.pth 1.9 GB) |
| Licence | Fish Audio Research License (card: license_name fish-audio-research-license, "non-commercial use ONLY" checkbox; repo pyproject says "Fish Audio Community License") |
| Card | Slow AR 4B + Fast AR 0.4B, RVQ codec 10 codebooks ~21 Hz; Russian = Tier 2; 15,000+ free-form inline `[tag]`; no official quantisation; repo docs: S2-Pro "at least 24 GB" |
| Fit on 12 GB (no quantisation) | bf16 LM on GPU (torch peak 9.5 GB, smi 9.8 GB), **codec on CPU fp32** (does not fit with the LM), KV cache capped to 4096 tokens (checkpoint default 32768 = ~4.8 GB cache + 1 GB mask) |
| Code | github fishaudio/fish-speech in store/src/fish-speech, 3 local patches: env FISH_MAX_SEQ (llama.py config max_seq_len), engine `llm_device` (LM request device != codec device), adapter sets codec precision fp32 (bf16 autocast on CPU did not finish in 8 min) |
| Env | torch 2.8.0+cu128, transformers 5.19.0; descript-audio-codec conflicts on protobuf, installed by hand (envs/fish.txt header); venv deleted |
| Voice | zero-shot clone ru_ref (ServeReferenceAudio, bytes + transcript); seed 0 per call; SDK defaults temp .7, top_p .7, top_k 30, rep. penalty 1.2; max_new_tokens 0 (model cap), chunk_length 200 |
| Emotion | tag prefix: joy `[excited]`, sadness `[sad]`, surprise `[surprised]`, fear `[scared]`, anger `[angry]`, neutral none (fear tag is free-form, not in the card's common list) |
| Output sr | 44.1 kHz |

| metric | value |
|---|---|
| ok | 90/90, 0 errors |
| load s | 44.7 |
| RTF med / p95 | 2.52 / 4.59 (latency 2.35, unit 2.96, emotion 2.90, hard 2.46, stability 2.45, en 2.40) — slow because codec + reference encoding run on CPU every call |
| short sentence (21 ch) | 5.97 s |
| rep20 audio | 4.64 s all 20 (fixed seed -> identical) |

stab_long (1505 ch): 97.4 s (15.5 ch/s), tail RMS 0.004 (ends in silence) -> not truncated. Runaway / too-short clips: none. Weights + venv deleted after run.
