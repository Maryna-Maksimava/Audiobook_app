"""Higgs Audio v3 TTS 4B via the multimodalart transformers trust_remote_code port (plain python sampling loop, no CUDA graphs).

opts: repo (LM dir), codec (codec dir, under the model dir), quant = bf16 | int8 (bitsandbytes 8-bit on the Qwen3 backbone).
Voice: the model has no preset speakers; without a reference it invents a voice per call. One fixed voice = reference clip
store/refs/qwen3_ryan_lat06.wav (qwen3-1.7b-fast output for latency lat_06, speaker ryan) + its transcript.
Emotion: native tags `<|emotion:X|>` at sentence start. joy->elation, sadness, surprise, fear, anger; neutral -> no tag.
Sampling: temperature 0.8, top_k 50 (model card recommendation); max_new_tokens 4096 (card says 1024 for short; long cases need more).
"""
import json
from pathlib import Path

import torch

from benchlib import Adapter, Result, ROOT, run_cli
from adapters._ref import get_ref

TAG = {"joy": "elation", "sadness": "sadness", "surprise": "surprise", "fear": "fear", "anger": "anger", "neutral": None}


class Model(Adapter):
    name = "higgs-v3"

    def info(self):
        return dict(licence="Boson Higgs TTS 3 Research and Non-Commercial License", languages=["100+ incl. ru, en"],
                    params="4.65B", sample_rate=24000, emotion_control="tags (<|emotion:X|>, 21 emotions + style/prosody/sfx tags)",
                    timings="none", quant=self.opts.get("quant", "bf16"), voice_source=self.opts.get("ref", "ru_ref"),
                    sampling="temperature 0.8, top_k 50, max_new_tokens 4096")

    def load(self, model_dir: Path, device):
        from transformers import AutoModelForCausalLM, AutoTokenizer
        path = str(model_dir / self.opts["repo"])
        self.tok = AutoTokenizer.from_pretrained(path)
        kw = dict(trust_remote_code=True, dtype=torch.bfloat16)
        if self.opts.get("quant") == "int8":
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=["audio_head", "audio_embedding"])
            kw["device_map"] = {"": device}
            self.m = AutoModelForCausalLM.from_pretrained(path, **kw).eval()
        else:
            self.m = AutoModelForCausalLM.from_pretrained(path, **kw).to(device).eval()
        self.m.config.audio_tokenizer_id = str(model_dir / self.opts["codec"])  # local codec, no hub access
        import soundfile as sf
        ref, self.ref_text = get_ref(self.opts)
        a, self.ref_sr = sf.read(str(ref), dtype="float32")
        self.ref = torch.from_numpy(a if a.ndim == 1 else a.mean(1))
        self.m.get_audio_codec()  # load codec now (counted in load time)

    def voices(self, lang):
        return ["ref_" + self.opts.get("ref", "ru_ref")]

    def synth(self, text, lang, voice, style):
        tag = TAG.get(style.get("emotion"))
        t = f"<|emotion:{tag}|>{text}" if tag else text
        wav = self.m.generate_speech(t, self.tok, reference_audio=self.ref, reference_sample_rate=self.ref_sr,
                                     reference_text=self.ref_text, max_new_tokens=4096, temperature=0.8, top_k=50)
        return Result(wav, 24000, ignored_style=sorted(k for k in style if k != "emotion"))


if __name__ == "__main__":
    run_cli(Model)
