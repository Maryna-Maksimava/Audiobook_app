# Fun-CosyVoice3-0.5B-2512 (2026-11-16)

| item | value |
|---|---|
| HF id | FunAudioLLM/Fun-CosyVoice3-0.5B-2512 (9.75 GB incl. llm.pt + unused llm.rl.pt, 2 onnx tokenizers, flow.decoder fp32 onnx) |
| Licence | Apache-2.0. Languages on card: zh, en, ja, ko, de, es, fr, it, ru (+18 Chinese dialects) |
| Code | github FunAudioLLM/CosyVoice (HEAD at 2026-11-16, + Matcha-TTS submodule) in store/src/CosyVoice (8 MB, kept) |
| Env | python 3.10 (system), torch 2.3.1+cu121, transformers 4.51.3, onnxruntime-gpu 1.18.0, upstream pins minus deepspeed/gradio/tensorrt/tensorboard/grpc/fastapi (envs/cosyvoice.txt); venv 6.5 GB (deleted after run) |
| Install problems | none |
| Settings | upstream defaults: fp16 off, llm.pt (not llm.rl.pt), no TRT/vLLM, text_frontend on (wetext), sentence splitting inside the frontend (output = concatenated sentences) |
| Voice | needs a reference clip; fixed: store/refs/qwen3_ryan_lat06.wav (qwen3-1.7b-fast, speaker ryan, ~8 s) + transcript lat_06; zero-shot clone every call |
| Emotion | inference_instruct2 with "You are a helpful assistant. <phrase><|endofprompt|>". joy/sadness/anger = upstream-trained Chinese phrases (请非常开心/伤心/生气地说一句话。); fear/surprise = English free-form phrases (not in upstream trained list). neutral and all non-emotion cases = inference_zero_shot (no instruction). Case `instruct` text ignored |
| Timings (Q7) | none |

| metric | value |
|---|---|
| ok | 90/90, 0 errors |
| load s | 53.2 (cold, onnx sessions) |
| VRAM | torch peak 3.6 GB, smi peak 3.9 GB |
| RTF overall med / p95 | 0.606 / 0.923 |
| RTF per suite (med) | latency .534, unit .575, emotion .749, hard .615, stability .598, en .580 |
| short sentence (21 ch) | 2.33 s (RTF dominated by per-call frontend: reference tokenising/embedding every call; library logs model-only RTF ~0.42-0.44) |
| rep20 audio spread | 4.92..6.48 s |

Oddities: stab_long (1505 ch) -> 106.5 s (14.1 ch/s, plausible, not truncated by evidence: last-0.5 s RMS 0.043, sentence-split input so every sentence is synthesised). All 90 clips RMS >= 0.01, 9-25 ch/s except short ones (unit_p2_s04/s05 11 ch -> 1.3-1.6 s). No fear/surprise trained phrases: effect untested.
Weights + venv deleted after run.

## Rerun with native Russian reference (2026-11-16, variant `cosyvoice3`)
Old run (synthetic ryan ref) kept as `cosyvoice3-ryanref`. Ref = `store/refs/ru_ref.wav` (9.1 s, LibriVox, Valery Yakovlev, Tolstoy "Детство") + transcript ru_ref.txt (prompt `You are a helpful assistant.<|endofprompt|>` + transcript); emotion mapping unchanged.
90/90 ok, 0 errors. load 101 s (cold), RTF med 0.628 / p95 0.888 (latency .563, unit .572, emotion .677, hard .632, stability .640, en .550), short sentence 1.99 s, VRAM torch peak 3601 MB / smi 3842 MB.
stab_long 101.9 s (14.8 ch/s), tail RMS 0.017 -> not truncated. Runaway: hard_num_digits (51 ch -> 8.6 s). rep20 3.92..6.16 s.
