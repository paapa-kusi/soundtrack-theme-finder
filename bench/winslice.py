import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Shipped-code window protocol: encode every recording once with theme_finder.coverhunter (whole track, cached),
then search 30 s excerpts *sliced from the query track's own frames* against every other track's frames with
theme_finder.match.passage_match. Row 3*i+k = excerpt k (25/50/75 % of duration) of recording i.

usage: python -m bench.winslice <val|test>
"""
import sys, time, json, hashlib
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from bench.data import split_recordings, decode, BENCH_HOME
from theme_finder import coverhunter as ch
from theme_finder.match import passage_match

FR = BENCH_HOME / "frames"

def frames_for(path):
    f = FR / (hashlib.sha1(str(path).encode()).hexdigest()[:16] + ".npy")
    if f.exists():
        return np.load(f).astype(np.float32)
    FR.mkdir(parents=True, exist_ok=True)
    sess = ch.session(threads=1)
    t = time.process_time()
    H = ch.encode(sess, decode(path))
    np.save(f, H.astype(np.float16))
    f.with_suffix(".t").write_text(str(time.process_time() - t))
    return H.astype(np.float16).astype(np.float32)

def _row(args):
    i, paths = args
    H = [frames_for(p) for p in paths]
    n = len(H[i]); out = np.full((3, len(paths)), -np.inf); t = time.process_time()
    for k, frac in enumerate((0.25, 0.5, 0.75)):
        c = int(frac * n); a = max(0, c - int(15 * ch.ENC_FPS)); b = a + int(30 * ch.ENC_FPS)
        Q = H[i][a:b]
        for j in range(len(paths)):
            if j != i:
                out[k, j] = passage_match(Q, H[j], want_path=False).score
    return i, out, time.process_time() - t

if __name__ == "__main__":
    split = sys.argv[1]
    if split == "test":
        assert os.environ.get("FREEZE_TEST") == "1"
    recs = split_recordings(split); paths = [r["path"] for r in recs]; songs = [r["song"] for r in recs]
    t0 = time.time()
    with ProcessPoolExecutor(10) as ex:
        list(ex.map(frames_for, paths))
        enc_wall = time.time() - t0
        res = list(ex.map(_row, [(i, paths) for i in range(len(paths))]))
    W = np.zeros((3 * len(paths), len(paths))); sc = 0.0
    for i, rows, c in res:
        W[3 * i:3 * i + 3] = rows; sc += c
    enc_cpu = sum(float((FR / (hashlib.sha1(str(p).encode()).hexdigest()[:16] + ".t")).read_text()) for p in paths)
    mins = sum(len(decode(p)) for p in paths) / 16000 / 60
    out = BENCH_HOME / "matrices"
    np.save(out / f"win-slice-{split}.npy", W)
    meta = {"method": "win-slice", "split": split, "songs": songs, "encode_cpu_s_per_audio_min": enc_cpu / mins,
            "search_cpu_s_per_query": sc / len(W), "kw": {"excerpt_s": 30, "at": [0.25, 0.5, 0.75]}}
    (out / f"win-slice-{split}.json").write_text(json.dumps(meta))
    if split == "val":
        from bench.metrics import window_metrics
        print(window_metrics(W, songs, 3), meta["search_cpu_s_per_query"], meta["encode_cpu_s_per_audio_min"])
    else:
        print("saved test window matrix")
