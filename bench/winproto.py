import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Window protocol for the DSP baselines: three 30 s excerpts per recording (25/50/75 % of its duration, cut from the
waveform and featurised alone) searched against every other full recording. Row 3*i+k = excerpt k of recording i.
usage: winproto.py qmax <split> kappa=.. gap=.. n_shifts=.."""
import sys, time, json, hashlib
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from bench.data import split_recordings, decode, BENCH_HOME
from bench import dsp, qmax
from bench.mkmatrix import _feat
from bench.metrics import window_metrics

SR = 16000

def _excerpt_feats(path):
    y = decode(path); out = []
    for frac in (0.25, 0.5, 0.75):
        c = int(frac * len(y)); a = max(0, c - 15 * SR)
        out.append(dsp.cens(y[a:a + 30 * SR]))
    return out

def _row(args):
    i, paths, kw = args
    t = time.process_time()
    ex = _excerpt_feats(paths[i])
    t_feat = time.process_time() - t
    t = time.process_time()
    rows = np.full((3, len(paths)), -np.inf)
    for k, X in enumerate(ex):
        for j, p in enumerate(paths):
            if j != i:
                rows[k, j] = qmax.track_score(X, _feat(p), **kw)
    return i, rows, t_feat, time.process_time() - t

if __name__ == "__main__":
    method, split = sys.argv[1:3]
    kw = {k: float(v) if "." in v else int(v) for k, v in (a.split("=") for a in sys.argv[3:])}
    recs = split_recordings(split); paths = [r["path"] for r in recs]; songs = [r["song"] for r in recs]
    t0 = time.time()
    with ProcessPoolExecutor(12) as ex:
        res = list(ex.map(_row, [(i, paths, kw) for i in range(len(paths))]))
    W = np.zeros((3 * len(paths), len(paths)))
    tf = ts = 0.0
    for i, rows, a, b in res:
        W[3 * i:3 * i + 3] = rows; tf += a; ts += b
    m = window_metrics(W, songs, 3)
    tag = hashlib.sha1(json.dumps([method, split, kw, "win"], sort_keys=True).encode()).hexdigest()[:8]
    out = BENCH_HOME / "matrices"
    np.save(out / f"win-{method}-{split}-{tag}.npy", W)
    (out / f"win-{method}-{split}-{tag}.json").write_text(json.dumps({"method": method, "split": split, "kw": kw, "songs": songs,
        "excerpt_feat_cpu_s": tf, "search_cpu_s": ts, "search_cpu_s_per_query": ts / len(W), "window": m}))
    print(tag, m, f"search {ts/len(W):.2f}s/query wall {time.time()-t0:.0f}s")
