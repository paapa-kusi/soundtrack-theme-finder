"""Audio -> two-stream pitch-class features (numpy only, CPU).

Stream "full" covers 100-2100 Hz (melody plus accompaniment). Stream "upper"
covers 500-4200 Hz, which weights melody and upper voices over bass and pads
(R1 baseline B1, melody-weighted chroma fusion). Each frame is log-compressed,
lightly smoothed (3 frames), max-normalised, raised to GAMMA (the upper stream
is sharpened so its dominant pitch class, usually the melody note, dominates),
mean-centred across the 12 bins, centred on the track's own average profile
(removes fixed spectral/key bias) and L2-normalised,
so cosine similarity lies in [-1, 1]. Frames below an energy floor become zero
vectors (cost 0.5 against anything) so silence cannot fake a match.
"""
from __future__ import annotations

import numpy as np

from .synth import SR

FEATURE_VERSION = "pc2stream-v2"
N_FFT = 4096
HOP = 2205  # 10 frames per second at 22.05 kHz
FPS = SR / HOP
BANDS = {"full": (100.0, 2100.0), "upper": (500.0, 4200.0)}
SMOOTH = 3
GAMMA = {"full": 1.0, "upper": 6.0}
FLOOR_DB = -45.0
CENTER_TRACK = True


def _pc_matrix(lo: float, hi: float) -> np.ndarray:
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / SR)
    M = np.zeros((12, len(freqs)))
    ok = (freqs >= lo) & (freqs <= hi)
    midi = 69 + 12 * np.log2(np.maximum(freqs[ok], 1e-6) / 440.0)
    idx = np.nonzero(ok)[0]
    near = np.round(midi)
    weight = np.clip(1.0 - 2.0 * np.abs(midi - near), 0.0, 1.0)  # favour bins near a semitone centre
    M[(near.astype(int) % 12), idx] = weight
    return M


_MATS = {k: _pc_matrix(*v) for k, v in BANDS.items()}


def stft_mag(x: np.ndarray) -> np.ndarray:
    pad = np.concatenate([np.zeros(N_FFT // 2), x, np.zeros(N_FFT // 2)])
    n = 1 + max(0, (len(pad) - N_FFT) // HOP)
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    frames = pad[idx] * np.hanning(N_FFT)[None, :]
    return np.abs(np.fft.rfft(frames, axis=1))


def features(x: np.ndarray) -> dict[str, np.ndarray]:
    mag = stft_mag(x)
    energy = (mag ** 2).sum(axis=1)
    ref = energy.max() + 1e-12
    active = 10 * np.log10(energy / ref + 1e-12) > FLOOR_DB
    out = {"active": active.astype(np.bool_)}
    for name, M in _MATS.items():
        c = np.log1p(100.0 * (mag @ M.T) / (mag.max() + 1e-12))
        if SMOOTH > 1:
            k = np.ones(SMOOTH) / SMOOTH
            c = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, c)
        c = c / (c.max(axis=1, keepdims=True) + 1e-9)
        c = c ** GAMMA[name]
        c = c - c.mean(axis=1, keepdims=True)
        if CENTER_TRACK and active.any():
            c = c - c[active].mean(axis=0, keepdims=True)  # remove the track's fixed pitch-class profile
        norm = np.linalg.norm(c, axis=1, keepdims=True)
        c = np.where(norm > 1e-9, c / np.maximum(norm, 1e-9), 0.0)
        c[~active] = 0.0
        out[name] = c.astype(np.float32)
    return out


def peaks(x: np.ndarray, n: int = 800) -> list[float]:
    """Waveform overview for the UI: max |sample| in n equal blocks."""
    if len(x) == 0:
        return []
    blocks = np.array_split(np.abs(x), n)
    p = np.array([b.max() if len(b) else 0.0 for b in blocks])
    return [round(float(v), 3) for v in p / (p.max() + 1e-9)]
