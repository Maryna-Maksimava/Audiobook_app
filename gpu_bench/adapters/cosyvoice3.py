"""Fun-CosyVoice3-0.5B-2512 (Apache-2.0). Code: store/src/CosyVoice (github FunAudioLLM/CosyVoice) on sys.path.

Voice: model needs a reference clip; fixed = store/refs/qwen3_ryan_lat06.wav (qwen3-1.7b-fast, speaker ryan) + transcript (lat_06).
Modes: no emotion / neutral -> inference_zero_shot (prompt = 'You are a helpful assistant.<|endofprompt|>' + ref transcript).
emotion cases -> inference_instruct2 with 'You are a helpful assistant. <instruction><|endofprompt|>'. Instruction phrases trained
upstream (cosyvoice/utils/common.py instruct_list): happy / sad / angry (Chinese form used verbatim). fear, surprise have no trained
phrase -> English free-form instruction (untested by upstream). Defaults: fp16 off, llm.pt, no TRT/vLLM, text_frontend on (wetext).
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

from benchlib import Adapter, Result, ROOT, run_cli
from adapters._ref import get_ref

SRC = ROOT / "store/src/CosyVoice"
sys.path[:0] = [str(SRC), str(SRC / "third_party/Matcha-TTS")]

PFX = "You are a helpful assistant."
EMO = {"joy": "请非常开心地说一句话。", "sadness": "请非常伤心地说一句话。", "anger": "请非常生气地说一句话。",
       "fear": "Please say a sentence in a very frightened, trembling voice.",
       "surprise": "Please say a sentence in a very surprised, astonished voice."}


class Model(Adapter):
    name = "cosyvoice3"

    def info(self):
        return dict(licence="Apache-2.0", languages=["zh", "en", "ja", "ko", "de", "es", "fr", "it", "ru"], params="0.5B LLM + flow DiT + HiFT",
                    sample_rate=getattr(self, "sr", 24000), emotion_control="instruct (instruct2 mode; trained: happy/sad/angry, loud/soft, speed, dialects)",
                    timings="none", voice_source=self.opts.get("ref", "ru_ref"), emotion_map=EMO)

    def load(self, model_dir: Path, device):
        from cosyvoice.cli.cosyvoice import CosyVoice3
        self.m = CosyVoice3(str(model_dir / self.opts["repo"]), load_trt=False, load_vllm=False, fp16=False)
        self.sr = self.m.sample_rate
        r, self.ref_text = get_ref(self.opts)
        self.ref = str(r)

    def voices(self, lang):
        return ["ref_" + self.opts.get("ref", "ru_ref")]

    def synth(self, text, lang, voice, style):
        emo = style.get("emotion")
        if emo in EMO:
            gen = self.m.inference_instruct2(text, f"{PFX} {EMO[emo]}<|endofprompt|>", self.ref, stream=False)
        else:
            gen = self.m.inference_zero_shot(text, f"{PFX}<|endofprompt|>{self.ref_text}", self.ref, stream=False)
        parts = [o["tts_speech"].squeeze(0).float().cpu().numpy() for o in gen]
        return Result(np.concatenate(parts) if parts else np.zeros(1, np.float32), self.sr,
                      ignored_style=sorted(k for k in style if k != "emotion"))


if __name__ == "__main__":
    run_cli(Model)
