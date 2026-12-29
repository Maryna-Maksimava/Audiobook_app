"""Speech models behind one small interface, the same shape as `gpu_bench/adapters` (D18).

An adapter turns one sentence into samples: `synth(text, language, voice, instruct) -> (samples, rate)`.
`instruct` is a short English instruction for models that follow one (Qwen3-TTS 1.7B), or None.

`qwen3` is the real model: Qwen3-TTS 1.7B CustomVoice (D20) on the GPU, run on the host (D22, `make tts`).
It needs the GPU environment `.venv-tts` (`make tts-env`: CUDA PyTorch, `qwen-tts`, `faster-qwen3-tts`), so
its imports happen only when it is chosen. Backend `faster-qwen3-tts` (CUDA graphs), as measured in
`gpu_bench` (`qwen3-1.7b-fast`).

`tone` is a test adapter: a quiet tone whose length follows the text, a different pitch per voice. It lets
the whole path (job, audio file, library, player) run in CI and on a PC without a GPU. It is started only
in the test stack (`deploy/compose.yml`, profile `tts-test`).
"""
import logging
import math
import os
import time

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


class Qwen3(Adapter):
    """Qwen3-TTS 1.7B CustomVoice: preset voices (`ryan`, `serena`, …) and an English instruction for the
    emotion. The weights come from the Hugging Face cache (`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`) or from
    `TTS_MODEL_DIR`; nothing is downloaded at run time unless `TTS_ALLOW_DOWNLOAD=1`."""
    name = "qwen3"
    REPO = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
    LANGUAGE = {"ru": "Russian", "en": "English"}
    TOKENS_PER_S = 12           # the 12 Hz codec: 12 audio tokens per second of speech
    CAP_S_PER_CHAR = 0.25       # stop a clip a bit past the runaway limit of the worker (0.09 s x 2.5)

    def __init__(self):
        import torch
        from faster_qwen3_tts import FasterQwen3TTS

        lg = logging.getLogger("tts.qwen3")
        path = os.environ.get("TTS_MODEL_DIR") or self._cached()
        t = time.time()
        self.model = FasterQwen3TTS.from_pretrained(path, device=os.environ.get("TTS_DEVICE", "cuda"),
                                                    dtype=torch.bfloat16, max_seq_len=4096)
        speakers = getattr(self.model, "model", self.model).get_supported_speakers() or []
        self.speakers = {str(v).lower() for v in speakers}
        lg.info("Qwen3-TTS loaded from %s in %.1f s; voices %s", path, time.time() - t, sorted(self.speakers))

    def _cached(self) -> str:
        from huggingface_hub import snapshot_download
        allow = os.environ.get("TTS_ALLOW_DOWNLOAD") == "1"
        return snapshot_download(self.REPO, local_files_only=not allow)

    def max_tokens(self, text: str) -> int:
        return int(self.TOKENS_PER_S * (3 + self.CAP_S_PER_CHAR * len(text)))

    def synth(self, text, language, voice, instruct):
        if voice not in self.speakers:
            raise ValueError(f"qwen3: no voice {voice!r}")
        kw = dict(text=text, language=self.LANGUAGE.get(language, "Auto"), speaker=voice,
                  max_new_tokens=min(3500, self.max_tokens(text)))
        if instruct:
            kw["instruct"] = instruct
        wavs, rate = self.model.generate_custom_voice(**kw)
        w = wavs[0] if isinstance(wavs, (list, tuple)) else wavs
        if hasattr(w, "detach"):
            w = w.detach().float().cpu().numpy()
        return np.asarray(w, dtype=np.float32).reshape(-1), int(rate)


ADAPTERS = {"tone": Tone, "qwen3": Qwen3}


def load(name: str | None = None) -> Adapter:
    name = name or os.environ.get("TTS_ADAPTER", "tone")
    try:
        return ADAPTERS[name]()
    except KeyError:
        raise SystemExit(f"unknown TTS_ADAPTER {name!r}; known: {', '.join(ADAPTERS)}")
