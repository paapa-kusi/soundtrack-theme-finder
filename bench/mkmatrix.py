import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Build and cache a pairwise score matrix for a method on a split.  usage: mkmatrix.py <method> <split> [k=v ...]"""
import sys, time, json, hashlib
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from bench.data import split_recordings, decode, BENCH_HOME
from bench import dsp, qmax

OUT = BENCH_HOME / "matrices"

METHOD = 'dsp'
_F = {}
def _feat(path):
    """CENS features, cached on disk (computed once); returns array and records extraction time in a sidecar."""
    if path not in _F:
        import hashlib as h
        f = BENCH_HOME / "cache" / ("cens-" + h.sha1(str(path).encode()).hexdigest()[:16] + ".npy")
        if f.exists():
            _F[path] = np.load(f)
        else:
            t = time.process_time(); y = decode(path)
            X = dsp.cens(y); np.save(f, X)
            (f.with_suffix(".t")).write_text(str(time.process_time() - t))
            _F[path] = X
    return _F[path]

def _warm(p):
    _feat(p)

def _row(args):
    global METHOD
    qi, paths, kw, METHOD = args
    t = time.process_time()
    Q = _feat(paths[qi])
    row = np.full(len(paths), -np.inf)
    for j, p in enumerate(paths):
        if j != qi:
            row[j] = (qmax if METHOD == 'qmax' else dsp).track_score(Q, _feat(p), **kw)
    return qi, row, time.process_time() - t

def build(method, split, **kw):
    recs = split_recordings(split)
    paths = [r["path"] for r in recs]
    t0 = time.time()
    with ProcessPoolExecutor(12) as ex:
        list(ex.map(_warm, paths))
        t0 = time.time()
        res = list(ex.map(_row, [(i, paths, kw, method) for i in range(len(paths))]))
    S = np.zeros((len(paths), len(paths)))
    cpu = 0.0
    for qi, row, c in res:
        S[qi] = row; cpu += c
    mins = sum(len(decode(p)) for p in paths) / 16000 / 60
    meta = {"method": method, "split": split, "kw": kw, "wall_s": time.time() - t0, "cpu_s": cpu, "audio_min": mins,
            "cpu_s_per_audio_min": cpu / mins, "songs": [r["song"] for r in recs], "ids": [r["id"] for r in recs]}
    OUT.mkdir(exist_ok=True, parents=True)
    tag = hashlib.sha1(json.dumps([method, split, kw], sort_keys=True).encode()).hexdigest()[:8]
    np.save(OUT / f"{method}-{split}-{tag}.npy", S)
    (OUT / f"{method}-{split}-{tag}.json").write_text(json.dumps(meta))
    return S, meta, tag

if __name__ == "__main__":
    method, split = sys.argv[1:3]
    kw = {k: float(v) if "." in v else int(v) for k, v in (a.split("=") for a in sys.argv[3:])}
    S, meta, tag = build(method, split, **kw)
    from bench.metrics import ranking_metrics
    print(tag, ranking_metrics(S, meta["songs"])[0], f"wall {meta['wall_s']:.0f}s cpu/min {meta['cpu_s_per_audio_min']:.1f}")
