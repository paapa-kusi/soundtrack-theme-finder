import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Shipped recipe on Covers80 windows: stored win-slice matrices (bench.winslice) z-normalised with each reference's
cohort background at 30 s. tau is the shipped INST-dev threshold at 30 s (data/soundtrack/retrieval_config.json),
never a Covers80 value (PROTOCOL.md Addendum B/C).   python -m bench.winslice_z val|test   (test needs FREEZE_TEST=1)"""
import sys, json
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from bench.data import split_recordings, BENCH_HOME
from bench.winslice import frames_for
from bench.metrics import window_metrics
from theme_finder import cohort as CO

def _bg(p):
    return CO.background(frames_for(p), spans=(30,))

if __name__ == "__main__":
    split = sys.argv[1]
    if split == "test": assert os.environ.get("FREEZE_TEST") == "1"
    recs = split_recordings(split); paths = [r["path"] for r in recs]; songs = [r["song"] for r in recs]
    W = np.load(BENCH_HOME / "matrices" / f"win-slice-{split}.npy")
    with ProcessPoolExecutor(10) as ex: bg = list(ex.map(_bg, paths))
    Z = np.array([[CO.normalise(W[i, j], bg[j], 30) if np.isfinite(W[i, j]) else -np.inf for j in range(W.shape[1])] for i in range(W.shape[0])])
    tau = [r for r in json.load(open("data/soundtrack/retrieval_config.json"))["tau_by_span"] if r[0] == 30][0][1]
    res = {"split": split, "recipe": "win-slice + cohort z (30 s)", "tau_source": "INST-dev, retrieval_config.json", "z": window_metrics(Z, songs, 3, tau=tau),
           "raw_same_matrix": window_metrics(W, songs, 3)}
    out = f"bench/results/win-slice-z-{split}.json"; json.dump(res, open(out, "w"), indent=1); print(json.dumps(res, indent=1))
