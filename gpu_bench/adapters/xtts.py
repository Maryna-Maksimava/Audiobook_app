"""XTTS-v2 (coqui/XTTS-v2, Coqui Public Model License 1.0.0) via the maintained `coqui-tts` fork (idiap).
Voice: zero-shot clone of ru_ref (get_conditioning_latents). language "ru". Sampling: library defaults (temperature 0.75, top_k 50, top_p 0.85,
repetition_penalty 10, length_penalty 1), enable_text_splitting=True (model limit ~182 chars/segment for ru). No emotion control (follows ref). 24 kHz.
"""
from pathlib import Path

import numpy as np
import torch

from benchlib import Adapter, Result, run_cli
from adapters._ref import get_ref


class Model(Adapter):
    name = "xtts-v2"

    def info(self):
        return dict(licence="Coqui Public Model License 1.0.0 (coqui-public-model-license, non-commercial)", languages=["17 incl. ru, en"], params="~470M",
                    sample_rate=24000, emotion_control="none (ref clip)", timings="none", voice_source=self.opts.get("ref", "ru_ref"))

    def load(self, model_dir: Path, device):
        from TTS.tts.configs.xtts_config import XttsConfig
        from TTS.tts.models.xtts import Xtts
        d = model_dir / "XTTS-v2"
        cfg = XttsConfig()
        cfg.load_json(str(d / "config.json"))
        self.m = Xtts.init_from_config(cfg)
        self.m.load_checkpoint(cfg, checkpoint_dir=str(d), use_deepspeed=False)
        self.m.to(device).eval()
        r, _ = get_ref(self.opts)
        self.lat, self.spk = self.m.get_conditioning_latents(audio_path=[str(r)])

    def voices(self, lang):
        return ["ref_" + self.opts.get("ref", "ru_ref")]

    def synth(self, text, lang, voice, style):
        out = self.m.inference(text, lang, self.lat, self.spk, enable_text_splitting=True)
        return Result(np.asarray(out["wav"], dtype=np.float32), 24000, ignored_style=sorted(style))


if __name__ == "__main__":
    run_cli(Model)
