# Piper ru_RU (rhasspy/piper-voices, 2026-11-16)

Voices available for ru_RU: denis, dmitri, irina, ruslan. All are **medium** only (no "high"). Runtime: piper-tts 1.8.0 (GPL-3.0-or-later), onnx, CPU. Voices run: `piper-ru-denis`, `piper-ru-ruslan` (22050 Hz, voice-card defaults noise_scale .5, noise_w .333). Not run: dmitri (CC0, same family as denis), irina.

| voice | dataset licence (MODEL_CARD) | notes |
|---|---|---|
| denis medium | CC0 (OHF-Voice/voice-datasets) | newest family, finetuned from rdh (nl_BE) base, needs Piper >= 1.5 |
| ruslan medium | https://creativecommons.org/licenses/by-nc-sa/4.0/ (RUSLAN corpus) | finetuned from US English lessac |
| irina medium | Unknown (RHVoice) | not run |
| dmitri medium | CC0 | not run |

| metric | denis | ruslan |
|---|---|---|
| ok | 85/85 | 85/85 |
| load s | 0.24 | 0.26 |
| RTF med / p95 | 0.022 / 0.023 | 0.023 / 0.026 |
| short sentence | 0.04 s | 0.03 s |
| stab_long audio | 95.3 s (tail RMS 0.013) | 87.7 s (tail RMS 0.066) |
| rep20 audio | 4.33..4.54 s | 3.98..4.84 s |

en suite not run (ru voices). No emotion control (emotion cases = plain text). No stress marks / homograph handling (espeak-ng phonemes bundled in the wheel; no system espeak needed). Runaway / too-short clips: none. Weights kept (0.13 GB), venv 0.18 GB.
