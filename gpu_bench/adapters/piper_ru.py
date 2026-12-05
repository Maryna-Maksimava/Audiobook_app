"""Piper (piper-tts >= 1.3, onnx, CPU) ru_RU voices. opts: voice = path without extension under the model dir.
Defaults: noise_scale 0.5 / noise_w 0.333 from voice card (library defaults from the .onnx.json). No emotion control. en cases: raises (ru voice)."""
from pathlib import Path

import numpy as np

from benchlib import Adapter, Result, run_cli


class Model(Adapter):
    name = "piper-ru"

    def info(self):
        return dict(licence="per-voice dataset licence, see models.toml", languages=["ru"], sample_rate=22050, emotion_control="none",
                    timings="none", voice=self.opts["voice"], device="cpu")

    def load(self, model_dir: Path, device):
        from piper import PiperVoice
        p = model_dir / "piper-voices" / (self.opts["voice"] + ".onnx")
        self.v = PiperVoice.load(str(p), use_cuda=False)

    def voices(self, lang):
        return [self.opts["voice"].split("/")[-1]]

    def synth(self, text, lang, voice, style):
        if lang != "ru":
            raise ValueError("ru only")
        chunks = list(self.v.synthesize(text))
        a = np.concatenate([c.audio_float_array for c in chunks]) if chunks else np.zeros(1, np.float32)
        return Result(a, chunks[0].sample_rate, ignored_style=sorted(style))


if __name__ == "__main__":
    run_cli(Model)
