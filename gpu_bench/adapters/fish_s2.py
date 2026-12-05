"""Fish Audio S2 Pro (fishaudio/s2-pro, Fish Audio Research License). Code: store/src/fish-speech (on sys.path).
Fit: official minimum 24 GB; here bf16 slow-AR LM (9.1 GB) on the GPU, codec (1.9 GB) on opts.codec_device (cpu), KV cache capped by env FISH_MAX_SEQ
(the clone's init_model is patched to apply it to model.config.max_seq_len; the checkpoint default 32768 tokens = ~4.8 GB cache). No quantisation.
Voice: zero-shot clone of ru_ref via ServeReferenceAudio (audio bytes + transcript). Sampling: SDK defaults (temperature 0.7, top_p 0.7, top_k 30, rep. penalty 1.2),
max_new_tokens 0 = model cap, chunk_length 200 (their default text chunking), normalize True (en/zh only).
Emotion: inline tags prepended to the text: joy [excited], sadness [sad], surprise [surprised], fear [scared], anger [angry]; neutral none.
"""
import os
import sys
from pathlib import Path

import numpy as np
import torch

from benchlib import Adapter, Result, ROOT, run_cli
from adapters._ref import get_ref

SRC = ROOT / "store/src/fish-speech"
sys.path.insert(0, str(SRC))
TAG = {"joy": "[excited]", "sadness": "[sad]", "surprise": "[surprised]", "fear": "[scared]", "anger": "[angry]"}


class Model(Adapter):
    name = "fish-s2-pro"

    def info(self):
        return dict(licence="Fish Audio Research License", languages=["80+ incl. ru (tier 2), en"], params="~4.4B LM (4B slow AR + 0.4B fast AR) + codec",
                    sample_rate=getattr(self, "sr", 44100), emotion_control="inline [tags] (free-form, 15000+)", timings="none",
                    emotion_map=TAG, quant="bf16", codec_device=self.opts.get("codec_device", "cpu"), max_seq=self.opts.get("max_seq"),
                    voice_source=self.opts.get("ref", "ru_ref"))

    def load(self, model_dir: Path, device):
        os.environ["FISH_MAX_SEQ"] = self.opts.get("max_seq", "4096")
        from fish_speech.inference_engine import TTSInferenceEngine
        from fish_speech.models.dac.inference import load_model as load_decoder_model
        from fish_speech.models.text2semantic.inference import launch_thread_safe_queue, resolve_codec_path
        ck = str(model_dir / self.opts["repo"])
        self.q = launch_thread_safe_queue(checkpoint_path=ck, device=device, precision=torch.bfloat16, compile=False)
        dev = self.opts.get("codec_device", "cpu")
        self.dec = load_decoder_model(config_name="modded_dac_vq", checkpoint_path=resolve_codec_path(ck, None), device=dev)
        self.eng = TTSInferenceEngine(llama_queue=self.q, decoder_model=self.dec, precision=(torch.float32 if dev == "cpu" else torch.bfloat16), compile=False, model_family="s2")
        self.eng.llm_device = torch.device(device)  # patched engine: LM on GPU, codec elsewhere
        self.sr = getattr(self.dec, "sample_rate", 44100)
        r, t = get_ref(self.opts)
        self.refs = [(r.read_bytes(), t)]

    def voices(self, lang):
        return ["ref_" + self.opts.get("ref", "ru_ref")]

    def synth(self, text, lang, voice, style):
        from fish_speech.utils.schema import ServeReferenceAudio, ServeTTSRequest
        tag = TAG.get(style.get("emotion"))
        req = ServeTTSRequest(text=(tag + " " + text) if tag else text, references=[ServeReferenceAudio(audio=a, text=t) for a, t in self.refs],
                              max_new_tokens=0, format="wav", seed=0)
        final = None
        for res in self.eng.inference(req):
            if res.code == "error":
                raise res.error
            if res.code == "final" and isinstance(res.audio, tuple):
                final = res.audio
        if final is None:
            raise RuntimeError("no audio")
        sr, wav = final
        return Result(np.asarray(wav, dtype=np.float32), int(sr), ignored_style=sorted(k for k in style if k != "emotion"))


if __name__ == "__main__":
    run_cli(Model)
