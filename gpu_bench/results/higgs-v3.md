# Higgs Audio v3 TTS 4B (2026-11-16)

| item | value |
|---|---|
| HF ids | bosonai/higgs-tts-3-4b (official; `higgs-audio-v3-tts-4b` is the old name, redirects) ; used: multimodalart/higgs-audio-v3-tts-4b-transformers (same weights, third-party `trust_remote_code` 391-line modeling file, reviewed: pure torch, no network/exec) + bosonai/higgs-audio-v2-tokenizer (codec, fp32) |
| Licence | Boson Higgs TTS 3 Research and Non-Commercial License (Creator Use Grant for monetised content with attribution) |
| Params / quant | 4.65B BF16. **bf16, no quantisation**: fits (torch peak 9.1 GB, smi peak 10.0 GB incl. context on the 12 GB card). int8 variant `higgs-v3-8bit` entry exists, NOT needed/run |
| Env | torch 2.11.0+cu128, transformers >=5.5 (envs/higgs.txt), venv ~7.5 GB (shares torch via uv-cache); weights 10.1 GB. No flash-attn. Plain python sampling loop (no CUDA graphs) |
| Install problems | torchaudio.load needs torchcodec -> adapter uses soundfile. LOAD REPORT says `audio_head.weight` MISSING (tied to audio_embedding by the port); output is non-garbage, durations plausible |
| Settings | temperature 0.8, top_k 50 (card recommendation), max_new_tokens 4096 |
| Voice | no presets; fixed zero-shot clone of store/refs/qwen3_ryan_lat06.wav (qwen3-1.7b-fast, speaker ryan, ~8 s) + transcript (lat_06). Without ref the voice is random per call |
| Emotion | native tag prefix `<|emotion:X|>`: joy->elation, sadness->sadness, surprise->surprise, fear->fear, anger->anger, neutral->no tag. Other tags available (style whispering/shouting/singing, prosody, sfx) unused. `instruct` ignored |
| Timings (Q7) | none |

| metric | value |
|---|---|
| ok | 90/90, 0 errors |
| load s | 19.2 cold (first run), 4.2 warm page cache |
| RTF overall med / p95 | 0.495 / 0.557 |
| RTF per suite (med) | latency .490, unit .488, emotion .510, hard .516, stability .489, en .496 |
| short sentence (21 ch) | 0.95 s |
| rep20 audio spread | 4.36..5.40 s |

Oddities: stab_long (1505 ch) -> 23.56 s audio only (63.9 chars/s, expected ~110 s): model stopped early, text skipped; last-0.5 s RMS 0.003 (ended in silence, so EOS, not a token cap). hard_num_digits 6.0 s for 51 ch (8.5 ch/s, slow). All other clips 9-25 chars/s, RMS >= 0.01.
Weights + venv deleted after run.

## Rerun with native Russian reference (2026-11-16, variant `higgs-v3-bf16`)
Old run (synthetic ryan ref) kept as `higgs-v3-bf16-ryanref`. Ref now `store/refs/ru_ref.wav` (9.1 s, LibriVox, Valery Yakovlev, Tolstoy "Детство"; transcript store/refs/ru_ref.txt; details store/refs/ru_ref.md), opts `ref = "ru_ref"`.
90/90 ok, 0 errors. load 9.1 s, RTF med 0.494 / p95 0.563 (latency .469, unit .473, emotion .548, hard .488, stability .485, en .508), short sentence 1.01 s, VRAM torch peak 9074 MB / smi 9704 MB.
stab_long (1505 ch): 22.96 s only (exp ~116 s), last-0.5 s RMS 0.067 (ends in speech, unlike ryanref run RMS 0.003) -> stops early / skips most of the text; same as before, not a token cap (max_new_tokens 4096). No runaway clips (audio > 2x chars/13). rep20 audio 3.64..5.40 s.
