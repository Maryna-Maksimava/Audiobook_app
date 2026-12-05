"""ESpeech-TTS-1_RL-V2 (ESpeech, F5-TTS DiT fine-tune for Russian, Apache-2.0 per card). Code: f5-tts pip (MIT).
Recommended preprocessing (model card app): ruaccent (RUAccent turbo3.1, dictionary on) puts '+' stress marks into ref and gen text (skipped if text already has '+').
Voice: zero-shot clone of ru_ref (card: ref <= 12 s). nfe_step 32, cross_fade 0.15, speed 1.0 (card app defaults), vocoder = f5-tts default (vocos 24 kHz), seed 0 per call.
Emotion: none (follows reference + text). en cases: model is Russian-only (run --suite excludes en).
"""
from pathlib import Path

import numpy as np
import torch

from benchlib import Adapter, Result, run_cli
from adapters._ref import get_ref

CFG = dict(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4)


class Model(Adapter):
    name = "espeech"

    def info(self):
        return dict(licence="apache-2.0 (model card)", languages=["ru"], params="F5-TTS base ~330M", sample_rate=24000,
                    emotion_control="none (ref clip)", timings="none", voice_source=self.opts.get("ref", "ru_ref"),
                    ckpt=self.opts.get("ckpt"), preprocessing="ruaccent turbo3.1 + dictionary", nfe_step=32)

    def load(self, model_dir: Path, device):
        from f5_tts.infer.utils_infer import load_model, load_vocoder
        from f5_tts.model import DiT
        from ruaccent import RUAccent
        d = model_dir / self.opts["repo"]
        self.model = load_model(DiT, CFG, str(d / self.opts["ckpt"]), vocab_file=str(d / "vocab.txt"))
        self.vocoder = load_vocoder()
        self.acc = RUAccent()
        self.acc.load(omograph_model_size="turbo3.1", use_dictionary=True, tiny_mode=False, workdir=str(model_dir / "ruaccent"))
        from f5_tts.infer.utils_infer import preprocess_ref_audio_text
        r, t = get_ref(self.opts)
        self.ref_audio, self.ref_text = preprocess_ref_audio_text(str(r), self._acc(t), show_info=lambda *a, **k: None)

    def _acc(self, t):
        return t if "+" in t else self.acc.process_all(t)

    def voices(self, lang):
        return ["ref_" + self.opts.get("ref", "ru_ref")]

    def synth(self, text, lang, voice, style):
        from f5_tts.infer.utils_infer import infer_process
        torch.manual_seed(0)
        wav, sr, _ = infer_process(self.ref_audio, self.ref_text, self._acc(text), self.model, self.vocoder,
                                   cross_fade_duration=0.15, nfe_step=32, speed=1.0, show_info=lambda *a, **k: None, progress=None)
        return Result(np.asarray(wav, dtype=np.float32), int(sr), ignored_style=sorted(style))


if __name__ == "__main__":
    run_cli(Model)
