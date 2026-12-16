"""Score normalisation that uses only the gallery's own score matrix (no labels)."""
import numpy as np

def symz(S):
    """row- then column-z-normalise, symmetrise. Removes 'hub' reference tracks and easy queries."""
    n = len(S); m = ~np.eye(n, dtype=bool)
    X = np.where(m, S, np.nan)
    Z = (X - np.nanmean(X, 1, keepdims=True)) / np.nanstd(X, 1, keepdims=True)
    Zc = (Z - np.nanmean(Z, 0, keepdims=True)) / np.nanstd(Z, 0, keepdims=True)
    return np.where(m, (Z + Z.T) / 2 * 0.5 + (Zc + Zc.T) / 2 * 0.5, -np.inf)
