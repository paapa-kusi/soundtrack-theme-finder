"""Transposition-aware constrained subsequence DTW (numpy, vectorised over the
12 pitch-class shifts and all target frames).

Step set (query frames, target frames): (1,1) weight 1, (2,1) weight 2,
(1,2) weight 1. Every path from query row 0 to row N-1 then carries total
weight exactly N, so D[N-1, m] / N is the mean per-query-frame cost whatever
mix of steps was taken. The step set bounds the local tempo ratio to
[0.5, 2.0] and forbids unbounded horizontal or vertical stalls (R1 FM5).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Alignment:
    cost: float              # mean cost per query frame, in [0, 1]
    shift: int               # semitones added to the query (0..11) to match the target
    start: int               # target start frame (inclusive)
    end: int                 # target end frame (inclusive)
    path: list[tuple[int, int]]  # (query frame, target frame), monotone


def subsequence_dtw(C: np.ndarray) -> Alignment:
    K, N, M = C.shape
    if N < 2 or M < 2:
        raise ValueError("query or target too short to align")
    D = np.full((K, N, M), np.inf)
    P = np.zeros((K, N, M), dtype=np.int8)
    D[:, 0, :] = C[:, 0, :]
    inf = np.full((K, M), np.inf)
    for n in range(1, N):
        a = inf.copy()
        a[:, 1:] = D[:, n - 1, :-1] + C[:, n, 1:]
        b = inf.copy()
        if n >= 2:
            b[:, 1:] = D[:, n - 2, :-1] + 2.0 * C[:, n, 1:]
        c = inf.copy()
        c[:, 2:] = D[:, n - 1, :-2] + C[:, n, 2:]
        stack = np.stack([a, b, c])
        choice = np.argmin(stack, axis=0)
        P[:, n, :] = choice
        D[:, n, :] = np.take_along_axis(stack, choice[None], axis=0)[0]
    last = D[:, N - 1, :] / N
    k, m = np.unravel_index(np.argmin(last), last.shape)
    path = [(N - 1, int(m))]
    n = N - 1
    while n > 0:
        step = P[k, n, m]
        if step == 0:
            n, m = n - 1, m - 1
        elif step == 1:
            n, m = n - 2, m - 1
        else:
            n, m = n - 1, m - 2
        path.append((int(n), int(m)))
    path.reverse()
    return Alignment(cost=float(last[k, path[-1][1]]), shift=int(k), start=path[0][1], end=path[-1][1], path=path)


TEMPO_GRID = np.exp(np.linspace(np.log(0.5), np.log(2.0), 25))  # target length / query length


def fused_similarity(q: dict, t: dict, alpha: float, shifts=range(12)) -> np.ndarray:
    """S[k, n, m] = fused cosine between shifted query frame n and target frame m."""
    S = None
    for name, w in (("full", 1.0 - alpha), ("upper", alpha)):
        if w == 0:
            continue
        Qs = np.stack([np.roll(q[name], k, axis=1) for k in shifts])
        part = w * np.einsum("knp,mp->knm", Qs, t[name], optimize=True)
        S = part if S is None else S + part
    return S


def rigid_search(q: dict, t: dict, alpha: float) -> tuple[float, float, int, int]:
    """Best (similarity, tempo ratio, shift, start frame) over a global tempo grid.

    Each placement maps every target frame on a straight line to exactly one
    query frame, so unrelated material cannot assemble a good score by
    cherry-picking frames (the failure raw 12-shift DTW showed on this corpus).
    Similarity = mean fused cosine mapped to [0, 1].
    """
    S = fused_similarity(q, t, alpha)
    N, M = S.shape[1], S.shape[2]
    best = (-1.0, 1.0, 0, 0)
    for r in TEMPO_GRID:
        L = int(round(N * r))
        if L < 2 or L > M:
            continue
        rows = np.round(np.arange(L) * (N - 1) / (L - 1)).astype(int)[:, None]
        cols = np.arange(L)[:, None] + np.arange(M - L + 1)[None, :]
        diag = S[:, rows, cols].mean(axis=1)  # (12, M-L+1)
        k, m0 = np.unravel_index(np.argmax(diag), diag.shape)
        sim = (1.0 + float(diag[k, m0])) / 2.0
        if sim > best[0]:
            best = (sim, float(r), int(k), int(m0))
    return best


def banded_dtw(q: dict, t: dict, alpha: float, shift: int, ratio: float, m0: int, band: int = 6) -> Alignment:
    """Constrained subsequence DTW around the rigid placement (Sakoe-Chiba style band)."""
    C = (1.0 - fused_similarity(q, t, alpha, [shift])) / 2.0
    N, M = C.shape[1], C.shape[2]
    centre = m0 + np.arange(N) * ratio
    mask = np.abs(np.arange(M)[None, :] - centre[:, None]) > band
    C = np.where(mask[None], np.inf, C)
    al = subsequence_dtw(C)
    al.shift = shift
    return al
