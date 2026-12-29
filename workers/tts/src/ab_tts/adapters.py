"""Speech models behind one small interface, the same shape as `gpu_bench/adapters` (D18).

An adapter turns one sentence into samples: `synth(text, language, voice, instruct) -> (samples, rate)`.
`instruct` is a short English instruction for models that follow one (Qwen3-TTS 1.7B), or None.

`tone` is a test adapter: a quiet tone whose length follows the text, a different pitch per voice. It lets
the whole path (job, audio file, library, player) run in CI and on a PC without a GPU. It is started only
in the test stack (`deploy/compose.yml`, profile `tts-test`); the running system uses a real model (S4b-4).
"""
import math
import os

import numpy as np


class Adapter:
    name = "?"

    def synth(self, text: str, language: str, voice: str, instruct: str | None) -> tuple[np.ndarray, int]:
        raise NotImplementedError


class Tone(Adapter):
    name = "tone"
    RATE = 24_000
    PITCH = {"ryan": 220.0, "serena": 330.0}

    def synth(self, text, language, voice, instruct):
        if "[[fail]]" in text:                  # test hook: a sentence the model cannot read
            raise RuntimeError("tone: cannot read this sentence")
        seconds = min(8.0, max(0.4, 0.06 * len(text)))
        if "[[runaway]]" in text:               # test hook: a clip far longer than its text
            seconds = 60.0
        t = np.arange(int(seconds * self.RATE), dtype=np.float32) / self.RATE
        f = self.PITCH.get(voice, 270.0) * (1.1 if instruct else 1.0)
        fade = np.minimum(1.0, np.minimum(t, seconds - t) / 0.02)
        return (0.2 * np.sin(2 * math.pi * f * t) * fade).astype(np.float32), self.RATE


ADAPTERS = {"tone": Tone}


def load(name: str | None = None) -> Adapter:
    name = name or os.environ.get("TTS_ADAPTER", "tone")
    try:
        return ADAPTERS[name]()
    except KeyError:
        raise SystemExit(f"unknown TTS_ADAPTER {name!r}; known: {', '.join(ADAPTERS)}")
