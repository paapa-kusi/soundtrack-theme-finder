"""Local-alignment (Smith-Waterman style 'Qmax') on a thresholded cross-recurrence plot of CENS chroma.

Key invariance: all 12 circular chroma shifts are tried and the best score is kept.
The returned alignment end/start cells give the matched passage in both tracks (used by the app).
"""
from __future__ import annotations
import numpy as np
from numba import njit

@njit(cache=True, fastmath=True)
def _sw(R, gap):
    """Smith-Waterman on binary recurrence R (n x m). Steps (1,1),(1,2),(2,1). Returns best score and end cell."""
    n, m = R.shape
    H = np.zeros((n + 2, m + 2), dtype=np.float32)
    best = 0.0; bi = 0; bj = 0
    for i in range(n):
        for j in range(m):
            p = H[i + 1, j + 1]                    # (i-1,j-1)
            q = H[i, j + 1]                        # (i-2,j-1)
            r = H[i + 1, j]                        # (i-1,j-2)
            d = max(p, max(q, r))
            if R[i, j]:
                v = d + 1.0
            else:
                v = d - gap
                if v < 0.0: v = 0.0
            H[i + 2, j + 2] = v
            if v > best:
                best = v; bi = i; bj = j
    return best, bi, bj

def recurrence(S: np.ndarray, kappa: float = 0.1) -> np.ndarray:
    """cell is 1 if it is in the top-kappa of both its row and its column."""
    kr = max(1, int(round(kappa * S.shape[1])))
    kc = max(1, int(round(kappa * S.shape[0])))
    rt = np.partition(S, -kr, axis=1)[:, -kr][:, None]
    ct = np.partition(S, -kc, axis=0)[-kc, :][None, :]
    return (S >= rt) & (S >= ct)

def oti_shifts(Q: np.ndarray, Rf: np.ndarray, k: int = 12):
    """the k circular shifts of Q's mean chroma profile that best match Rf's (optimal transposition index)."""
    a, b = Q.mean(0), Rf.mean(0)
    c = np.array([np.dot(np.roll(a, s), b) for s in range(12)])
    return list(np.argsort(-c)[:k])

def qmax(Q: np.ndarray, Rf: np.ndarray, kappa: float = 0.1, gap: float = 0.5, n_shifts: int = 12):
    best = (0.0, 0, 0, 0)
    for s in oti_shifts(Q, Rf, n_shifts):
        S = np.roll(Q, s, axis=1) @ Rf.T
        sc, i, j = _sw(recurrence(S, kappa), np.float32(gap))
        if sc > best[0]:
            best = (float(sc), i, j, s)
    return best

def track_score(Q, Rf, kappa=0.1, gap=0.5, n_shifts=12):
    return qmax(Q, Rf, kappa, gap, n_shifts)[0]
