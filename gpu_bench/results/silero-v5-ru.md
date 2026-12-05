# Silero TTS v5_2_ru (2026-11-16)

| item | value |
|---|---|
| Source | snakers4/silero-models, `https://models.silero.ai/models/tts/ru/v5_2_ru.pt` (145 MB, curl into store/models/silero/; no HF repo). README: v5_2_ru = minor fixes of v5, removes numpy/scipy deps |
| Licence | repo README: "All of the models are published under the main repo license (i.e. CC-NC-BY)"; repo badge: CC BY-NC 4.0 |
| Speakers (ru) | aidar, baya, kseniya, xenia, eugene. Chosen: **xenia** (female). Others not run |
| Text handling | model-internal automatic stress + homograph resolution (README: "Russian-only models support automated stress and homographs"); adapter passes put_accent=True, put_yo=True; sample rate 48000 |
| Emotion | none (no control); all emotion cases = plain text |
| Env | torch (cu128 build, CPU inference), venv deleted |
| Device | CPU (model.to("cpu"); bench still lists GPU name), 4 threads |

| metric | value |
|---|---|
| ok | 84/85 (en suite not run: ru only). Error: hard_latin_mix -> `AttributeError('NoneType' object has no attribute 'keys')` (Latin letters in text) |
| load s | 0.5 |
| RTF med / p95 | 0.028 / 0.031 (all suites .028-.029); short sentence 0.05 s |
| rep20 audio | 4.075 s every time (deterministic, no sampling) |

stab_long (1505 ch): single call fails "Model couldn't generate your text, probably it's too long" (limit ~1000 chars); adapter splits at sentence ends (<= 600 chars per call) and concatenates -> 92.0 s (16.4 ch/s), tail RMS 0.023, not truncated. Runaway (>2x chars/13) / too short: none.
Venv deleted; model file kept (145 MB).
