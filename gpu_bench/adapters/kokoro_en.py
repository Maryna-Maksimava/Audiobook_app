"""Kokoro-82M (hexgrad, apache-2.0). English only: run `--suite en`. Voice af_heart (American English, female). CPU/GPU, 24 kHz. No emotion control, no Russian (ru cases raise)."""
from pathlib import Path

import numpy as np
import torch

from benchlib import Adapter, Result, run_cli


class Model(Adapter):
    name = "kokoro-82m"

    def info(self):
        return dict(licence="apache-2.0", languages=["en (+ others, no ru)"], params="82M", sample_rate=24000, emotion_control="none", timings="none",
                    voice=self.opts.get("voice", "af_heart"))

    def load(self, model_dir: Path, device):
        from kokoro import KModel, KPipeline
        d = model_dir / self.opts["repo"]
        self.model = KModel(repo_id="hexgrad/Kokoro-82M", config=str(d / "config.json"), model=str(d / "kokoro-v1_0.pth")).to(device).eval()
        self.pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", model=self.model)
        self.voice_file = str(d / "voices" / (self.opts.get("voice", "af_heart") + ".pt"))

    def voices(self, lang):
        return [self.opts.get("voice", "af_heart")]

    def synth(self, text, lang, voice, style):
        if lang != "en":
            raise ValueError("English only")
        parts = [a.detach().cpu().numpy() if hasattr(a, "detach") else np.asarray(a) for _, _, a in self.pipe(text, voice=self.voice_file, speed=1.0)]
        return Result(np.concatenate(parts), 24000, ignored_style=sorted(style))


if __name__ == "__main__":
    run_cli(Model)
