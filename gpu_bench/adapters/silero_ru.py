"""Silero TTS v5_2_ru (snakers4/silero-models). CPU inference, torch.package model.
opts: file (store/models/silero/<file>), speaker (aidar baya kseniya xenia eugene; chosen: xenia, female), sr (8000|24000|48000).
Automatic stress + homograph handling is built into v5 ru (README: 'Russian-only models support automated stress and homographs'); put_accent/put_yo = True.
Emotion: none (no control). SSML not used. Licence: CC-NC-BY (repo README).
"""
import re
from pathlib import Path

import numpy as np

import torch

from benchlib import Adapter, Result, run_cli


class Model(Adapter):
    name = "silero-v5-ru"

    def info(self):
        return dict(licence="CC-NC-BY (silero-models README)", languages=["ru"], params="~145 MB .pt", sample_rate=int(self.opts.get("sr", 48000)),
                    emotion_control="none", timings="none", speaker=self.opts.get("speaker", "xenia"), device="cpu",
                    notes="v5_2_ru; automatic stress/homographs, put_accent=True put_yo=True")

    def load(self, model_dir: Path, device):
        torch.set_num_threads(4)
        imp = torch.package.PackageImporter(str(model_dir / self.opts["file"]))
        self.m = imp.load_pickle("tts_models", "model")
        self.m.to("cpu")

    def voices(self, lang):
        return [self.opts.get("speaker", "xenia")]

    def synth(self, text, lang, voice, style):
        if lang != "ru":
            raise ValueError("ru only")
        sr = int(self.opts.get("sr", 48000))
        kw = dict(speaker=voice, sample_rate=sr, put_accent=True, put_yo=True)
        try:
            a = self.m.apply_tts(text=text, **kw)
            ign = sorted(style)
        except Exception as e:
            if "too long" not in str(e):
                raise
            # model limit (~1000 chars): split at sentence ends, pack <= 600 chars, concatenate
            parts, cur = [], ""
            for sent in re.split(r"(?<=[.!?])\s+", text):
                if cur and len(cur) + len(sent) > 600:
                    parts.append(cur); cur = ""
                cur = (cur + " " + sent).strip()
            parts.append(cur)
            a = torch.cat([self.m.apply_tts(text=t, **kw) for t in parts])
            ign = sorted(style) + ["chunked_by_adapter"]
        return Result(a, sr, ignored_style=ign)


if __name__ == "__main__":
    run_cli(Model)
