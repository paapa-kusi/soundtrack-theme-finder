"""Classical DSP baseline: CENS chroma + key-transposition-invariant subsequence DTW.

Track score for query track Q against reference R: Q is cut into windows of W seconds; each window is
aligned with subsequence DTW (free start/end in R) under all 12 circular chroma shifts; the track score
is the mean of the best `topk` window similarities (similarity = 1 - normalised path cost).
"""
from __future__ import annotations
import numpy as np, librosa
from numba import njit

HOP = 512          # 32 ms at 16 kHz
DEC = 8            # -> 0.256 s per frame (3.9 fps)

def cens(y: np.ndarray, sr: int = 16000, dec: int = DEC) -> np.ndarray:
    """(T, 12) L2-normalised CENS chroma at ~3.9 fps from a CQT."""
    c = librosa.feature.chroma_cens(y=y, sr=sr, hop_length=HOP, fmin=librosa.note_to_hz("C2"),
                                    n_octaves=6, win_len_smooth=41)
    c = c[:, ::dec].T.astype(np.float32)
    n = np.linalg.norm(c, axis=1, keepdims=True)
    return c / np.maximum(n, 1e-6)

@njit(cache=True, fastmath=True)
def _sdtw(C):
    """Subsequence DTW over cost matrix C (n x m); returns min normalised cost on the last row."""
    n, m = C.shape
    INF = 1e9
    D = np.full((n, m), INF, dtype=np.float32)
    L = np.ones((n, m), dtype=np.float32)
    for j in range(m):
        D[0, j] = C[0, j]
    for i in range(1, n):
        for j in range(m):
            best = INF; bl = 1.0
            if j >= 1:
                v = D[i - 1, j - 1] + C[i, j]
                if v < best: best = v; bl = L[i - 1, j - 1] + 1
            if j >= 2:
                v = D[i - 1, j - 2] + C[i, j] + C[i, j - 1]
                if v < best: best = v; bl = L[i - 1, j - 2] + 2
            if i >= 2 and j >= 1:
                v = D[i - 2, j - 1] + C[i, j] + C[i - 1, j]
                if v < best: best = v; bl = L[i - 2, j - 1] + 2
            if j == 0 and i >= 1:
                v = D[i - 1, j] + C[i, j]  # allow vertical step only at the left edge
                if v < best: best = v; bl = L[i - 1, j] + 1
            D[i, j] = best; L[i, j] = bl
    out = INF
    for j in range(m):
        s = D[n - 1, j] / L[n - 1, j]
        if s < out: out = s
    return out

def window_score(Wq: np.ndarray, R: np.ndarray, shifts=range(12)) -> float:
    """best similarity of a query window (n,12) in reference R (m,12) over key shifts."""
    best = 1e9
    for s in shifts:
        C = (1.0 - np.roll(Wq, s, axis=1) @ R.T).astype(np.float32)
        best = min(best, _sdtw(C))
    return 1.0 - best

def windows(Q: np.ndarray, W: int, hop: int):
    return [Q[i:i + W] for i in range(0, max(1, len(Q) - W + 1), hop)]

def track_score(Q: np.ndarray, R: np.ndarray, win_s: float = 20.0, hop_s: float = 10.0, topk: int = 3) -> float:
    fps = 16000 / HOP / DEC
    W, hop = int(win_s * fps), int(hop_s * fps)
    sc = sorted((window_score(w, R) for w in windows(Q, W, hop)), reverse=True)
    return float(np.mean(sc[:topk]))
