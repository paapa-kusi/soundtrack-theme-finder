"""Metrics from a pairwise similarity matrix S[q, r] (higher = more similar) over one split.

Gallery = the split's recordings; query excludes itself. Exactly one relevant item per query (partner).
"""
from __future__ import annotations
import numpy as np

def partner_index(songs):
    idx = {}
    for i, s in enumerate(songs):
        idx.setdefault(s, []).append(i)
    return np.array([[j for j in idx[s] if j != i][0] for i, s in enumerate(songs)])

def _masked(S):
    M = S.astype(np.float64).copy()
    np.fill_diagonal(M, -np.inf)
    return M

def ranking_metrics(S, songs):
    M, p = _masked(S), partner_index(songs)
    n = len(M)
    ranks = np.array([1 + np.sum(M[i] > M[i, p[i]]) for i in range(n)])
    return {"MAP": float(np.mean(1.0 / ranks)), "MR1": float(ranks.mean()), "P@1": float(np.mean(ranks == 1)),
            "P@10": float(np.mean(ranks <= 10)), "n_queries": int(n)}, ranks

def top1_scores(S, songs):
    """(positive top-1 score, partner-removed top-1 score, top1-is-partner) per query."""
    M, p = _masked(S), partner_index(songs)
    pos = M.max(1)
    hit = M.argmax(1) == p
    Mn = M.copy()
    Mn[np.arange(len(M)), p] = -np.inf
    neg = Mn.max(1)
    return pos, neg, hit

def pick_tau(neg_val, target_fpr=0.05):
    """smallest tau with FPR(neg_val >= tau) <= target (set on val only)."""
    s = np.sort(neg_val)[::-1]
    k = int(np.floor(target_fpr * len(s)))      # number of negatives allowed above tau
    return float(np.nextafter(s[k], np.inf)) if k < len(s) else float(s[-1])

def operating_point(S, songs, tau):
    pos, neg, hit = top1_scores(S, songs)
    return {"tau": tau, "FPR": float(np.mean(neg >= tau)), "TPR": float(np.mean((pos >= tau) & hit)),
            "n_neg": int(len(neg))}

def report(S_val, songs_val, S_test=None, songs_test=None, target_fpr=0.05):
    r = {"val": ranking_metrics(S_val, songs_val)[0]}
    _, neg_v, _ = top1_scores(S_val, songs_val)
    tau = pick_tau(neg_v, target_fpr)
    r["tau"] = tau
    r["val"].update(operating_point(S_val, songs_val, tau))
    if S_test is not None:
        r["test"] = ranking_metrics(S_test, songs_test)[0]
        r["test"].update(operating_point(S_test, songs_test, tau))
    return r


def window_metrics(W, songs, n_ex, tau=None):
    """P@1, FPR, TPR for excerpt queries; tau from the partner-removed top-1 scores of these queries."""
    p = partner_index(songs)
    q_track = np.repeat(np.arange(len(songs)), n_ex)
    M = W.astype(np.float64).copy()
    M[np.arange(len(M)), q_track] = -np.inf
    part = p[q_track]
    pos, hit = M.max(1), M.argmax(1) == part
    Mn = M.copy(); Mn[np.arange(len(M)), part] = -np.inf
    neg = Mn.max(1)
    ranks = 1 + (M > M[np.arange(len(M)), part][:, None]).sum(1)
    tau = pick_tau(neg) if tau is None else tau
    return {"P@1": float(hit.mean()), "MAP": float(np.mean(1 / ranks)), "MR1": float(ranks.mean()),
            "tau": tau, "FPR": float(np.mean(neg >= tau)), "TPR": float(np.mean((pos >= tau) & hit)),
            "n_queries": int(len(M))}
