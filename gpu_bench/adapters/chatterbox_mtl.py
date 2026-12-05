"""Chatterbox Multilingual V3 (Resemble AI, MIT, 0.5B). Code from store/src/chatterbox (github master; PyPI 0.1.7 lacks the v3 loader).
Voice: zero-shot clone of opts.ref (ru_ref.wav) via audio_prompt_path, language_id='ru'.
Emotion: `exaggeration` knob (neutral .5; joy .8, surprise .9, anger 1.0, fear .8, sadness .35) + cfg_weight (.5 default; their guide:
lower cfg ~0.3 with higher exaggeration to offset faster pacing). Other sampling = library defaults (temperature 0.8, rep_pen 2.0, min_p .05, top_p 1.0).
No stress marks / text normaliser for Russian.
"""
import re
import sys
from pathlib import Path

import numpy as np
import torch

from benchlib import Adapter, Result, ROOT, run_cli
from adapters._ref import get_ref

sys.path.insert(0, str(ROOT / "store/src/chatterbox/src"))

EXAG = {"neutral": 0.5, "joy": 0.8, "surprise": 0.9, "anger": 1.0, "fear": 0.8, "sadness": 0.35}


class Model(Adapter):
    name = "chatterbox-mtl-v3"

    def info(self):
        return dict(licence="MIT", languages=["23 incl. ru, en"], params="0.5B", sample_rate=24000,
                    emotion_control="param (exaggeration 0.25-2, cfg_weight)", timings="none", emotion_map=EXAG,
                    voice_source=self.opts.get("ref", "ru_ref"), t3=self.opts.get("t3", "v3"))

    def load(self, model_dir: Path, device):
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        self.m = ChatterboxMultilingualTTS.from_local(model_dir / self.opts["repo"], device, t3_model=self.opts.get("t3", "v3"))
        r, _ = get_ref(self.opts)
        self.ref = str(r)

    def voices(self, lang):
        return ["ref_" + self.opts.get("ref", "ru_ref")]

    def synth(self, text, lang, voice, style):
        ex = EXAG.get(style.get("emotion"), 0.5)
        cfg = 0.5 if ex <= 0.6 else 0.3
        ign = sorted(k for k in style if k != "emotion")
        try:
            w = self.m.generate(text, language_id=lang, audio_prompt_path=self.ref, exaggeration=ex, cfg_weight=cfg)
        except torch.OutOfMemoryError:
            # long single call: s3gen vocoder OOM on 12 GB -> split at sentence ends, <= 400 chars per call, concatenate
            torch.cuda.empty_cache()
            parts, cur = [], ""
            for sent in re.split(r"(?<=[.!?])\s+", text):
                if cur and len(cur) + len(sent) > 400:
                    parts.append(cur); cur = ""
                cur = (cur + " " + sent).strip()
            parts.append(cur)
            ws = [self.m.generate(t, language_id=lang, audio_prompt_path=self.ref, exaggeration=ex, cfg_weight=cfg) for t in parts]
            w = torch.cat([x.reshape(1, -1) for x in ws], dim=1)
            ign.append("chunked_by_adapter_after_OOM")
        return Result(w, self.m.sr, ignored_style=ign)


if __name__ == "__main__":
    run_cli(Model)
