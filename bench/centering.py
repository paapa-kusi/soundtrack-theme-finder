import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Val-only: does removing the common component of encoder frames reduce 'hub' false matches?
variants: none | corpus (subtract the mean frame of all val frames, renormalise) | track (subtract each track's own mean)
usage: python -m bench.centering val <variant>
"""
import sys, json, time
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from bench.data import split_recordings, BENCH_HOME
from bench.winslice import frames_for
from bench.metrics import window_metrics
from theme_finder import coverhunter as ch
from theme_finder.match import passage_match

def prep(H, variant, mu):
    if variant == "corpus": H = H - mu
    elif variant == "track": H = H - H.mean(0, keepdims=True)
    return H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-9)

def _row(args):
    i, paths, variant, mu = args
    H = [prep(frames_for(p), variant, mu) for p in paths]
    out = np.full((3, len(paths)), -np.inf)
    for k, frac in enumerate((0.25, 0.5, 0.75)):
        c = int(frac * len(H[i])); a = max(0, c - int(15 * ch.ENC_FPS)); Q = H[i][a:a + int(30 * ch.ENC_FPS)]
        for j in range(len(paths)):
            if j != i: out[k, j] = passage_match(Q, H[j], want_path=False).score
    return i, out

if __name__ == "__main__":
    split, variant = sys.argv[1:3]
    recs = split_recordings(split); paths = [r["path"] for r in recs]; songs = [r["song"] for r in recs]
    mu = None
    if variant == "corpus":
        allf = np.concatenate([frames_for(p) for p in paths]); mu = allf.mean(0, keepdims=True)
        np.save(BENCH_HOME / "matrices" / f"corpus-mean-{split}.npy", mu)
    with ProcessPoolExecutor(10) as ex:
        res = list(ex.map(_row, [(i, paths, variant, mu) for i in range(len(paths))]))
    W = np.zeros((3 * len(paths), len(paths)))
    for i, rows in res: W[3 * i:3 * i + 3] = rows
    np.save(BENCH_HOME / "matrices" / f"win-slice-{variant}-{split}.npy", W)
    m = window_metrics(W, songs, 3)
    print(variant, {k: round(v, 3) for k, v in m.items()})
