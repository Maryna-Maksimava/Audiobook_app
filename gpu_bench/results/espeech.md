# ESpeech-TTS-1_RL-V2 (2026-11-16)

| item | value |
|---|---|
| HF id | ESpeech/ESpeech-TTS-1_RL-V2 (espeech_tts_rlv2.pt + vocab.txt, 2.7 GB). Other checkpoints in the org: RL-V1, SFT-95K, SFT-256K, podcaster (not run). Picked RL-V2 as the newest RL checkpoint |
| Licence | apache-2.0 (card). Code `f5-tts` pip package (MIT) |
| Arch | F5-TTS DiT (dim 1024, depth 22, heads 16), Russian only (card language: ru) |
| Preprocessing | per card: `ruaccent` (RUAccent, omograph_model_size turbo3.1, dictionary on) puts `+` stress marks on ref text and generated text; texts with "+" skipped. ruaccent models downloaded into store/models/espeech/ruaccent (deleted with `clean`) |
| Voice | zero-shot clone of ru_ref (card: ref <= 12 s; 9.1 s). nfe_step 32, cross_fade .15, speed 1.0, vocoder = f5-tts default (vocos 24 kHz), seed 0 per call |
| Emotion | none (follows reference + text) |
| Env | torch 2.11.0+cu128, f5-tts, ruaccent; venv 8.1 GB (deleted) |

| metric | value |
|---|---|
| ok | 85/85 (en suite not run: ru-only model) |
| load s | 13.1 (53 s cold incl. ruaccent download) |
| VRAM | torch peak 1.44 GB, smi 1.97 GB |
| RTF med / p95 | 0.336 / 0.520 (latency .266, unit .314, emotion .462, hard .434, stability .331) |
| short sentence (21 ch) | 1.24 s |
| rep20 audio | 4.10 s all 20 (fixed seed -> identical) |

stab_long (1505 ch): 92.0 s (16.4 ch/s), tail RMS 0.016 -> not truncated (F5 chunks text internally). Runaway / too-short clips: none. Weights + venv deleted after run.
