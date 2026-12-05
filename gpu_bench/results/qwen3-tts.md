# Qwen3-TTS (1.7B / 0.6B CustomVoice) — 2026-11-16

| item | value |
|---|---|
| HF ids | Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice, Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice (7.0 GB both) |
| Licence | Apache-2.0 |
| Env | torch 2.11.0+cu128, transformers 4.57.3, qwen-tts 0.1.1, faster-qwen3-tts 0.3.2, sdpa (no flash-attn); venv 7.6 GB (deleted after run, rebuild: `./bench.py env qwen3-1.7b-hf`) |
| Install problems | none; `bench.py env` needs a models.toml key, not the env name |
| Settings | bf16, library defaults (temperature 0.9, top_k 50, top_p 1.0, repetition_penalty 1.05, sampling on), non_streaming_mode default |
| Voice | no Russian-native preset. Presets: serena vivian uncle_fu ryan aiden ono_anna sohee eric dylan. Fixed: `ryan` (all variants). `language="Russian"` passed explicitly |
| Emotion | 1.7B: `instruct` text (cases' style.instruct passed as is). 0.6B: instruct ignored by the library (`tts_model_size` check) -> emotion cases are plain text |
| Timings (Q7) | none |
| Backend | faster-qwen3-tts (CUDA graphs). qwen3-1.7b-hf (plain HF) NOT run (user: speed does not matter) |

| variant | ok | load s | VRAM torch peak / smi peak MB | RTF med / p95 | short sent. (21 ch) |
|---|---|---|---|---|---|
| qwen3-1.7b-fast | 90/90 | 4.0 | 5021 / 6576 | 0.333 / 0.347 | 0.63 s |
| qwen3-0.6b-fast | 90/90 | 3.5 | 3089 / 4490 | 0.295 / 0.310 | 0.79 s |

RTF per suite (1.7B / 0.6B median): latency .332/.292, unit .328/.293, emotion .335/.307, hard .333/.295, stability .333/.294, en .331/.294.

Oddities (facts, not quality): chars/s outside ~9..25 (possible too-slow / runaway audio):
- 1.7B: en_03 78 ch -> 22.6 s; unit_p2_r01 130 ch -> 16.8 s; emo_sadness_1/3 slow (instruct).
- 0.6B: lat_04 73 ch -> 17.7 s; stab_rep_05 65 ch -> 12.0 s (rep20 spread 4.2..12.0 s); several others 8-10 s for 40-50 ch.
- stab_long (1505 ch): probably truncated by a cap, value 116.48 s (= 1398 steps at 12 Hz) for both variants. Not max_new_tokens (2048 = 170 s); likely faster-qwen3-tts max_seq_len=2048 static cache minus ~650 prompt tokens. Last-0.5 s RMS 0.043 (1.7B) / 0.028 (0.6B) = ends in speech, not silence. Rerun with max_seq_len raised in from_pretrained when re-fetched.
- 1.7B rep20 audio 4.4..6.3 s.
Wavs: all 90 per variant non-silent (RMS >= 0.01 on all but en_03 / lat_04 which are long low-RMS clips).
Weights deleted after run (re-download ~7 GB).

## Update 2026-11-16: ru_ref clone variant + stab_long cap fix
- `qwen3-1.7b-base-clone`: Qwen/Qwen3-TTS-12Hz-1.7B-Base (4.5 GB, Apache-2.0), faster-qwen3-tts `generate_voice_clone` (ICL: ref audio + transcript in context), ref `store/refs/ru_ref.wav` (+ru_ref.txt; LibriVox Valery Yakovlev, Tolstoy "Детство"), language "Russian", library sampling defaults, max_seq_len 4096, max_new_tokens 3500. Emotion: none (instruct unused; follows text + ref).
  90/90 ok, load 3.6 s, RTF med 0.388 / p95 0.411 (latency .384, unit .391, emotion .393, hard .384, stability .386, en .386), short sentence 0.94 s, VRAM torch peak 5311 MB / smi 7640 MB.
  stab_long 91.5 s (16.4 ch/s), tail RMS 0.008 = ends in silence, not capped. Runaway (>2x chars/13): unit_p2_s05 (11 ch -> 2.1 s). rep20 3.76..5.12 s.
- Cap fix: `max_seq_len` 4096 (was library default 2048) + max_new_tokens 3500 in the adapter. `qwen3-1.7b-fast` stability suite rerun: stab_long 131.7 s (was 116.48 s capped), tail RMS 0.024 (ends in speech; 131.7 s vs ~116 s expected at 13 ch/s, i.e. slow reading rather than truncation). Other suites of qwen3-1.7b-fast are from the first run (cap 2048; only stab_long was affected). 0.6B stab_long not rerun (still capped at 116.48 s).
- Runaway in qwen3-1.7b-fast: en_03 (78 ch -> 22.6 s), unit_p2_s05 (11 ch -> 1.8 s).
