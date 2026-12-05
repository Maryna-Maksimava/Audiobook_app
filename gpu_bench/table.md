# TTS candidates — web survey 2026-11-16

Web research only: nothing downloaded or measured. Ranking source: Artificial Analysis Speech Arena, open-weights board (blind listening votes, Elo), Nov 2026. Other review sites disagree on exact numbers, but the order at the top is consistent.
Target: Russian primary, English secondary. One RTX 3080 Ti, 12 GB (~10.4 GB free). Realtime or faster.
Licences: non-commercial is acceptable (study project, `docs/ARCHITECTURE.md` D11).

## 1. Open-weight models

"Fits 12 GB" = weights + runtime on the card as-is. Speed = vendor / third-party numbers, none on a 3080 Ti.

| Elo | Model | Size | Russian | Licence | Fits 12 GB | Speed reported elsewhere |
|---|---|---|---|---|---|---|
| 1277 | Fish **Drama 3** (Oct 2026) | 35B MoE (3B active) | 83 langs, RU tier not stated | Fish Community: free under $500k revenue, no hosted TTS service | ✗ int4 = 20.8 GB weights; a ComfyUI pack claims 8 GB by keeping experts in system RAM (slow, unverified) | RTF 0.28–0.32 on H200 at concurrency 8 |
| 1229 | Breeze TTS 2 | 3B | ✗ English + Chinese only | non-commercial | ✓ | ~4× realtime (unofficial) |
| 1183 | **Ming-3.0-tts** (Ant) | 0.5B | ✗ 7 langs, no RU | MIT | ✓ | — |
| 1104 | Fish **S2 Pro** | ~5B (4B + 0.4B) | ✓ tier 2 | Fish Research, non-commercial | ~10 GB bf16, needs quantising | RTF 0.195 on H200 |
| 1100 | Step-Audio-EditX | ~3B | listed, quality undocumented | code Apache-2.0, weights unclear | ✓ probably | — |
| 1093 | Voxtral TTS | 4B | ✗ | CC-BY-NC-4.0 | ✗ needs ≥ 16 GB | — |
| 1062 | NVIDIA Magpie-Multilingual | 357M | ✗ 12 langs, no RU | NVIDIA Open Model (commercial OK) | ✓ | fast |
| 1060 | Kokoro | 82M | ✗ | Apache-2.0 | ✓ runs on CPU | ≫ realtime |
| 1038 | **Higgs Audio v3** (Jun 2026) | 4B (~5B bf16) | ✓ top quality tier | Boson research / non-commercial | tight, needs 8-bit | RTF 0.147 on H100, concurrency 1 |
| 1020 | **Chatterbox Multilingual** | ~0.5B | ✓ (no stress marks yet) | MIT | ✓ ~3.5–5 GB | ~realtime vanilla; vLLM port is faster |
| not ranked | **Qwen3-TTS** 0.6B / 1.7B | 0.6 / 1.7B | ✓ RU WER 3.2 (ElevenLabs 3.9 on the same test) | Apache-2.0 | ✓ | 4090: 0.82× realtime with plain HF, 4.8× with `faster-qwen3-tts` (CUDA graphs) |
| not ranked | **CosyVoice3** | 0.5B | ✓ | Apache-2.0 | ✓ | RTF 0.5–0.7 on A5000 (≈ 3080 Ti class) |
| 915 | XTTS-v2 | 0.5B | ✓ | Coqui CPML, non-commercial | ✓ | ~realtime |
| not ranked | Silero v5, ESpeech (F5 RU fine-tune), Piper RU | small | ✓ native | Silero unconfirmed (one source says MIT, it used to be non-commercial); F5 weights CC-BY-NC | ✓ | Silero ≫ realtime on CPU |

## 2. Speed estimate on a 3080 Ti

Scaled from section 1, not measured. Assumes a 3080 Ti ≈ 0.5–0.6× a 4090 and ≈ 0.3× an H100 for these autoregressive models (they are limited by per-step overhead, not raw compute).
RTF = synth time / audio time; lower is faster, < 1 is faster than realtime.

| Model | Estimated RTF | Note |
|---|---|---|
| Qwen3-TTS 1.7B + `faster-qwen3-tts` | **~0.35–0.45** | plain HF transformers ~1.5–2, too slow. CUDA graphs are mandatory |
| Qwen3-TTS 0.6B + CUDA graphs | ~0.3 | |
| Chatterbox Multilingual | ~0.6–1.0 | vLLM port should bring it under 0.5 |
| CosyVoice3 | ~0.5–0.7 | |
| Higgs v3 4B, 8-bit | ~0.5–0.8? | uncertain; quantisation slows it |
| Fish S2 Pro, quantised | ~0.7–1.2? | borderline |
| Fish Drama 3 | ≫ 1 | runs with weights offloaded to system RAM; not realistic here |

## 3. Takeaways

- The top 3 by Elo are out: Drama 3 does not fit 12 GB; Breeze and Ming have no Russian.
- High-end and realistic on this card with Russian: **Qwen3-TTS 1.7B** (best documented Russian result, instruction-based emotion control) and **Higgs v3** (good Russian, 21 emotion tags, tight on 12 GB).
- Second tier: **Chatterbox Multilingual** (exaggeration knob), **CosyVoice3** (instruction control). **S2 Pro** as a quality reference.
- Fast class: Silero v5 or Piper RU. Kokoro has no Russian, so English reference only.
- Bench order: `PLAN.md` §8.

## Sources

- [Artificial Analysis open-weights arena](https://artificialanalysis.ai/text-to-speech/leaderboard/open-weights)
- Drama 3: [MarkTechPost](https://www.marktechpost.com/2026/10/14/fish-audio-drama-3-open-weight-tts-model/), [Fish blog](https://fish.audio/blog/fish-audio-drama-3/), [drama-3-int4 card](https://huggingface.co/fishaudio/drama-3-int4), [ComfyUI-Drama3 8 GB claim](https://comfyui-wiki.com/ru/news/2026-10-14-comfyui-drama3)
- [Fish S2 Pro card](https://huggingface.co/fishaudio/s2-pro)
- [Breeze TTS 2](https://alphasignal.ai/news/breezeblue-s-breeze-tts-2-clones-and-designs-voices-in-under-40ms)
- [Ming-3.0 languages](https://brunch.co.kr/@ainote/214)
- [Higgs Audio v3 card](https://huggingface.co/bosonai/higgs-audio-v3-tts-4b)
- [Voxtral TTS](https://mistral.ai/en/news/voxtral-tts)
- [Magpie card](https://huggingface.co/nvidia/magpie_tts_multilingual_357m)
- [Step-Audio-EditX](https://github.com/stepfun-ai/Step-Audio-EditX)
- Qwen3-TTS: [Russian WER](https://nahornyi.ai/en/news/qwen3-tts-1-7b-russian-voice), [faster-qwen3-tts](https://pypi.org/project/faster-qwen3-tts/)
- Chatterbox: [NVIDIA model card](https://docs.nvidia.com/ace-for-games/chatterbox-tts/nvigi-chatterbox-model-card.html), [clore guide](https://docs.clore.ai/guides/audio-and-voice/chatterbox-tts)
- [CosyVoice guide](https://soniqo.audio/ru/guides/cosyvoice)
- [Habr: open-source TTS for Russian](https://habr.com/ru/companies/raft/articles/991844/)
- [yaps.ai: local TTS 2026](https://www.yaps.ai/blog/best-local-tts-models)
