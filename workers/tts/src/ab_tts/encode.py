"""Samples -> AAC in an MP4 container (.m4a), with PyAV (FFmpeg in the wheel, no system install).

AAC because every browser plays it in <audio> and it is ~8x smaller than WAV at speech quality (ARCHITECTURE
§storage). Mono, 64 kbit/s, the sample rate of the model (24 kHz for Qwen3-TTS).
"""
import io
import os
import tempfile

import av
import numpy as np

BITRATE = 64_000


def to_m4a(samples: np.ndarray, sample_rate: int) -> tuple[bytes, int]:
    """float samples in [-1, 1], mono -> (.m4a bytes, duration in ms)."""
    pcm = np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0)
    if pcm.size == 0:
        raise ValueError("no audio")
    # faststart: the index goes before the audio, so a player can start before the whole file arrived.
    # FFmpeg rewrites the file for that, which needs a real file, not memory.
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "a.m4a")
        with av.open(path, mode="w", format="mp4", options={"movflags": "+faststart"}) as out:
            stream = out.add_stream("aac", rate=sample_rate, layout="mono")
            stream.codec_context.bit_rate = BITRATE
            frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="flt", layout="mono")
            frame.sample_rate = sample_rate
            for packet in stream.encode(frame):
                out.mux(packet)
            for packet in stream.encode(None):      # flush the encoder
                out.mux(packet)
        with open(path, "rb") as f:
            data = f.read()
    return data, round(1000 * pcm.size / sample_rate)


def duration_ms(data: bytes) -> int:
    """Length of an audio file, read back from the container (for tests and checks)."""
    with av.open(io.BytesIO(data)) as f:
        s = f.streams.audio[0]
        return round(1000 * float(s.duration * s.time_base)) if s.duration else round(f.duration / 1000)
