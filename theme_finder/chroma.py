"""CENS-style chroma from the same CQT the encoder uses, and Qmax local alignment (NumPy).

`chroma(y16k)` folds the 96-bin CQT (12 bins per octave from 32 Hz) to 12 pitch classes, then applies the CENS steps
(L1 normalise, quantise, smooth with a ~1.3 s Hann window, L2 normalise) at ~4.2 frames per second.
`qmax_match(Q, R)` is Smith-Waterman on the thresholded cross-recurrence plot with 12 key shifts tried
(or the best few by global-profile correlation), returning score, passage start/end and the best shift.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.signal import get_window
from . import coverhunter as ch

FPS = ch.CQT_FPS / 6   # 6-frame decimation after smoothing


def chroma(y16k: np.ndarray) -> np.ndarray:
    db = ch.cqt(y16k)                                   # (T, 96) dB re max
    mag = 10.0 ** (db / 20.0)
    c = mag.reshape(len(mag), 8, 12).sum(axis=1)        # fold octaves
    c = c / np.maximum(c.sum(axis=1, keepdims=True), 1e-9)
    q = sum((c > t).astype(np.float32) for t in (0.05, 0.1, 0.2, 0.4)) / 4.0   # CENS quantisation
    win = get_window("hann", 33)
    win /= win.sum()
    s = np.stack([np.convolve(q[:, k], win, mode="same") for k in range(12)], axis=1)[::6]
    return (s / np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-6)).astype(np.float32)


@dataclass
class QPassage:
    score: float
    start: int      # reference frame where the aligned passage begins
    end: int
    shift: int      # semitones to add to the query to match the passage (0..11)


def _recurrence(S: np.ndarray, kappa: float) -> np.ndarray:
    kr = max(1, int(round(kappa * S.shape[1])))
    kc = max(1, int(round(kappa * S.shape[0])))
    rt = np.partition(S, -kr, axis=1)[:, -kr][:, None]
    ct = np.partition(S, -kc, axis=0)[-kc, :][None, :]
    return (S >= rt) & (S >= ct)


def _sw(R: np.ndarray, gap: float):
    """Smith-Waterman; steps (1,1),(1,2),(2,1). Returns best score and the (query, ref) cell where it ends."""
    n, m = R.shape
    H = np.zeros((n + 2, m + 2), dtype=np.float32)
    B = np.zeros((n + 2, m + 2), dtype=np.int32)       # reference column where the best path into the cell started
    B[:] = np.arange(m + 2)[None, :]
    best, bi, bj = 0.0, 0, 0
    cols = np.arange(m)
    for i in range(n):
        p, q, r = H[i + 1, 1:m + 1], H[i, 1:m + 1], H[i + 1, 0:m]      # (i-1,j-1) (i-2,j-1) (i-1,j-2)
        d = np.maximum(np.maximum(p, q), r)
        pick = np.where((p >= q) & (p >= r), 0, np.where(q >= r, 1, 2))
        bprev = np.where(pick == 0, B[i + 1, 1:m + 1], np.where(pick == 1, B[i, 1:m + 1], B[i + 1, 0:m]))
        v = np.where(R[i], d + 1.0, np.maximum(d - gap, 0.0))
        H[i + 2, 2:m + 2] = v
        B[i + 2, 2:m + 2] = np.where(d > 0, bprev, cols + 2)
        j = int(np.argmax(v))
        if v[j] > best:
            best, bi, bj = float(v[j]), i, j
    return best, bi, bj, int(B[bi + 2, bj + 2]) - 2


def qmax_match(Q: np.ndarray, R: np.ndarray, kappa: float = 0.15, gap: float = 0.5, n_shifts: int = 3) -> QPassage:
    a, b = Q.mean(0), R.mean(0)
    order = np.argsort(-np.array([np.dot(np.roll(a, s), b) for s in range(12)]))[:n_shifts]
    best = QPassage(0.0, 0, 0, 0)
    for s in order:
        sc, _, bj, start = _sw(_recurrence(np.roll(Q, int(s), axis=1) @ R.T, kappa), np.float32(gap))
        if sc > best.score:
            best = QPassage(sc, max(start, 0), bj, int(s))
    return best
