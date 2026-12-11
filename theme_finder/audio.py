"""WAV helpers shared by the index, server and tests (22.05 kHz mono 16-bit PCM is the library format)."""
from __future__ import annotations
import io
import wave
import numpy as np

SR = 22050


def pcm_to_wav(pcm: np.ndarray, sr: int = SR) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(np.asarray(pcm, dtype="<i2").tobytes())
    return buf.getvalue()


def read_wav(data: bytes) -> np.ndarray:
    """22.05 kHz mono 16-bit WAV bytes -> float32 samples in [-1, 1]."""
    with wave.open(io.BytesIO(data), "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, SR):
            raise ValueError(f"expected 22050 Hz mono 16-bit WAV, got {w.getframerate()} Hz, {w.getnchannels()} ch, {8 * w.getsampwidth()} bit")
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def to_16k(x: np.ndarray) -> np.ndarray:
    """22.05 kHz -> 16 kHz for the encoder (exact ratio 320/441)."""
    from scipy.signal import resample_poly
    return resample_poly(x, 320, 441).astype(np.float32)
