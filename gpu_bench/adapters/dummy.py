"""Sine-tone adapter: harness test, no GPU."""
import time
import numpy as np
from benchlib import Adapter, Result, run_cli, style_keys_ignored


class Model(Adapter):
    name = "dummy"

    def info(self):
        return dict(licence="n/a", languages=["ru", "en"], params="0", sample_rate=16000,
                    emotion_control="none", timings="none")

    def load(self, model_dir, device):
        time.sleep(0.2)

    def synth(self, text, lang, voice, style):
        sr = 16000
        dur = 0.06 * len(text)
        t = np.arange(int(sr * dur)) / sr
        time.sleep(dur * 0.01)
        return Result(0.2 * np.sin(2 * np.pi * 220 * t).astype(np.float32), sr,
                      ignored_style=style_keys_ignored(style, set()))


if __name__ == "__main__":
    run_cli(Model)
