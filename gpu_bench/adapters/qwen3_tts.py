"""Qwen3-TTS (CustomVoice checkpoints: preset speakers + optional instruction).

opts (models.toml):
  repo     = sub-dir under the model dir (HF repo name), e.g. Qwen3-TTS-12Hz-1.7B-CustomVoice
  backend  = hf | faster      (faster = faster-qwen3-tts, CUDA graphs)
  speaker  = preset speaker name (default: first listed by the model)
  mode     = custom (default) | clone  (clone = Base checkpoint, generate_voice_clone from opts.ref, ICL with ref transcript)
  ref      = ru_ref (clone mode)
  max_seq_len = static KV cache length for faster backend (default 4096; library default 2048 truncated stab_long at 116.5 s)
  instruct = 1 | 0            (1.7B CustomVoice supports instruction control; 0.6B does not)

Verified against qwen-tts 0.1.1 / faster-qwen3-tts 0.3.2 source: both expose generate_custom_voice(text, speaker, language, instruct).
Presets (no Russian-native one): serena vivian uncle_fu ryan aiden ono_anna sohee eric dylan; default here = ryan.
"""
from pathlib import Path

import torch

from benchlib import Adapter, Result, run_cli
from adapters._ref import get_ref

LANG = {"ru": "Russian", "en": "English"}


class Model(Adapter):
    name = "qwen3-tts"

    def info(self):
        return dict(licence="Apache-2.0", languages=["zh", "en", "ja", "ko", "de", "fr", "ru", "pt", "es", "it"],
                    params=self.opts.get("repo", "?"), sample_rate=24000,
                    emotion_control="none (clone: emotion follows text + reference)" if self.opts.get("mode") == "clone" else ("instruct" if self.opts.get("instruct", "1") == "1" else "none"),
                    timings="none", backend=self.opts.get("backend", "hf"), speaker=getattr(self, "speaker", None))

    def load(self, model_dir: Path, device):
        path = str(model_dir / self.opts["repo"])
        backend = self.opts.get("backend", "hf")
        if backend == "faster":
            from faster_qwen3_tts import FasterQwen3TTS
            self.m = FasterQwen3TTS.from_pretrained(path, device=device, dtype=torch.bfloat16, max_seq_len=int(self.opts.get("max_seq_len", 4096)))
        else:
            from qwen_tts import Qwen3TTSModel
            kw = dict(device_map=device, dtype=torch.bfloat16)
            try:
                import flash_attn  # noqa: F401
                kw["attn_implementation"] = "flash_attention_2"
            except ImportError:
                kw["attn_implementation"] = "sdpa"
            self.m = Qwen3TTSModel.from_pretrained(path, **kw)
        if self.opts.get("mode") == "clone":
            r, self.ref_text = get_ref(self.opts)
            self.ref = str(r)
            self.speaker = "ref_" + self.opts.get("ref", "ru_ref")
            return
        inner = getattr(self.m, "model", self.m)  # faster wrapper keeps the Qwen3TTSModel in .model
        self.speakers = list(inner.get_supported_speakers() or [])
        want = self.opts.get("speaker", "ryan")  # no Russian-native preset; one fixed voice for all variants
        self.speaker = want if want in self.speakers else self.speakers[0]

    def voices(self, lang):
        return [self.speaker]

    def synth(self, text, lang, voice, style):
        if self.opts.get("mode") == "clone":
            wavs, sr = self.m.generate_voice_clone(text=text, language=LANG.get(lang, "Auto"), ref_audio=self.ref,
                                                   ref_text=self.ref_text, max_new_tokens=3500)
            w = wavs[0] if isinstance(wavs, (list, tuple)) else wavs
            return Result(w, int(sr), ignored_style=sorted(style))
        use_instr = self.opts.get("instruct", "1") == "1" and style.get("instruct")
        kw = dict(text=text, language=LANG.get(lang, "Auto"), speaker=voice, max_new_tokens=3500)
        if use_instr:
            kw["instruct"] = style["instruct"]
        wavs, sr = self.m.generate_custom_voice(**kw)
        w = wavs[0] if isinstance(wavs, (list, tuple)) else wavs
        used = {"instruct", "emotion"} if use_instr else set()
        return Result(w, int(sr), ignored_style=sorted(k for k in style if k not in used))


if __name__ == "__main__":
    run_cli(Model)
