# Kokoro-82M (2026-11-16) — English reference only

| item | value |
|---|---|
| HF id | hexgrad/Kokoro-82M (kokoro-v1_0.pth, config.json, voices/af_heart.pt; 0.33 GB used) |
| Licence | apache-2.0 (card) |
| Russian | not supported (card/lang codes have no ru); only `--suite en` run, ru cases not run |
| Env | `kokoro` 0.9.4 + misaki[en] + spacy model en_core_web_sm 3.8.0 (misaki tries to pip-install it at runtime and fails without a venv activation: installed by hand, in envs/kokoro.txt); torch cu128; no system espeak-ng (not needed for these 5 sentences) |
| Voice | af_heart (American English, female), speed 1.0. Emotion: none |

5/5 en cases ok. load 3.1 s, RTF med 0.0155 (first case 0.217 incl. first-call overhead; warm-up call with Russian text did nothing), audio 4.2-6.3 s per sentence. No truncation/runaway applicable (short sentences).
Weights + venv deleted after run.
