"""Passage matching on CoverHunter encoder frames: subsequence DTW with a traceback.

`passage_match(Q, R)` aligns the whole query frame block Q (n, 128) to the best contiguous passage of the reference
frames R (m, 128). The recurrence, costs and normalisation are the same as the numba kernel that produced the
benchmark numbers (bench/dsp.py `_sdtw`); tests/test_match.py checks that scores agree. Key invariance comes from the
encoder (trained with pitch-shift augmentation), so no key search is done here.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

INF = np.float32(1e9)


@dataclass
class Passage:
    score: float          # 1 - mean path cost, higher is better (benchmark scale)
    start: int            # reference frame where the aligned passage begins
    end: int              # reference frame where it ends (inclusive)
    path: list            # [(query frame, reference frame)], monotone


def passage_match(Q: np.ndarray, R: np.ndarray, want_path: bool = True) -> Passage:
    C = (1.0 - Q @ R.T).astype(np.float32)
    n, m = C.shape
    D = np.full((n, m), INF, dtype=np.float32)
    L = np.ones((n, m), dtype=np.float32)
    S = np.zeros((n, m), dtype=np.int32)          # reference frame where the best path into this cell began
    P = np.zeros((n, m), dtype=np.int8)           # 0 diag, 1 (1,2), 2 (2,1), 3 vertical (left edge only)
    D[0] = C[0]
    S[0] = np.arange(m)
    for i in range(1, n):
        cand = np.full((3, m), INF, dtype=np.float32)
        lens = np.zeros((3, m), dtype=np.float32)
        cand[0, 1:] = D[i - 1, :-1] + C[i, 1:]
        lens[0, 1:] = L[i - 1, :-1] + 1
        if m > 2:
            cand[1, 2:] = D[i - 1, :-2] + C[i, 2:] + C[i, 1:-1]
            lens[1, 2:] = L[i - 1, :-2] + 2
        if i >= 2:
            cand[2, 1:] = D[i - 2, :-1] + C[i, 1:] + C[i - 1, 1:]
            lens[2, 1:] = L[i - 2, :-1] + 2
        ch = np.argmin(cand, axis=0)                  # first minimum wins ties, as in the kernel
        cols = np.arange(m)
        D[i] = cand[ch, cols]
        L[i] = lens[ch, cols]
        P[i] = ch
        # left edge: only a vertical step is possible
        D[i, 0] = D[i - 1, 0] + C[i, 0]
        L[i, 0] = L[i - 1, 0] + 1
        P[i, 0] = 3
        prev = np.where(ch == 0, S[i - 1, np.maximum(cols - 1, 0)],
                        np.where(ch == 1, S[i - 1, np.maximum(cols - 2, 0)], S[max(i - 2, 0), np.maximum(cols - 1, 0)]))
        S[i] = prev
        S[i, 0] = S[i - 1, 0]
    last = D[n - 1] / L[n - 1]
    j = int(np.argmin(last))
    score = 1.0 - float(last[j])
    path = []
    if want_path:
        i = n - 1
        path.append((i, j))
        while i > 0:
            p = P[i, j]
            if p == 0:
                i, j = i - 1, j - 1
            elif p == 1:
                path.append((i, j - 1)); i, j = i - 1, j - 2
            elif p == 2:
                path.append((i - 1, j)); i, j = i - 2, j - 1
            else:
                i -= 1
            path.append((i, j))
        path.reverse()
        start = path[0][1]
    else:
        start = int(S[n - 1, int(np.argmin(last))])
    return Passage(score=score, start=int(start), end=int(np.argmin(last)), path=path)


def windows_score(Q: np.ndarray, R: np.ndarray, win: int, hop: int, topk: int = 3) -> float:
    """Whole-track score used in the benchmark: mean of the best `topk` window scores."""
    ws = [passage_match(Q[i:i + win], R, want_path=False).score for i in range(0, max(1, len(Q) - win + 1), hop)]
    return float(np.mean(sorted(ws, reverse=True)[:topk]))
