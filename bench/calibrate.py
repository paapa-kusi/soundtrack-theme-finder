import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Writes the app's retrieval config from VAL only: for query spans of 8, 15 and 30 s (excerpts centred at 25/50/75 %
of each val recording, sliced from whole-track frames exactly as the app does), the partner-removed top-1 scores give
  tau_abs    = smallest threshold with <= 5 % of those negatives admitted   (shown as 'possible')
  tau_strong = a threshold above every one of those negatives               (shown as 'strong')
usage: python -m bench.calibrate  ->  data/soundtrack/retrieval_config.json
"""
import json, time, datetime
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from bench.data import split_recordings, BENCH_HOME
from bench.winslice import frames_for
from bench.metrics import partner_index, pick_tau
from theme_finder import coverhunter as ch
from theme_finder.match import passage_match

SPANS = (8, 15, 30)

def _task(args):
    i, L, paths, partner = args
    H = [frames_for(p) for p in paths]
    out = []
    for frac in (0.25, 0.5, 0.75):
        c = int(frac * len(H[i])); a = max(0, c - int(L / 2 * ch.ENC_FPS)); b = a + int(L * ch.ENC_FPS)
        Q = H[i][a:b]
        best_pos, best_neg = -1.0, -1.0
        for j in range(len(paths)):
            if j == i: continue
            s = passage_match(Q, H[j], want_path=False).score
            if j == partner[i]: best_pos = s
            else: best_neg = max(best_neg, s)
        out.append((best_pos, best_neg))
    return L, out

if __name__ == "__main__":
    recs = split_recordings("val"); paths = [r["path"] for r in recs]; songs = [r["song"] for r in recs]
    partner = partner_index(songs)
    with ProcessPoolExecutor(10) as ex:
        res = list(ex.map(_task, [(i, L, paths, partner) for L in SPANS for i in range(len(paths))]))
    table = []
    for L in SPANS:
        neg = np.array([n for l, o in res if l == L for _, n in o]); pos = np.array([p for l, o in res if l == L for p, _ in o])
        ta, ts = pick_tau(neg, 0.05), pick_tau(neg, 0.0)
        table.append([L, round(ta, 4), round(ts, 4)])
        print(f"span {L:>2}s  tau_abs {ta:.4f} tau_strong {ts:.4f}  val partner-found-above-tau_abs {np.mean(pos >= ta):.3f}  above-strong {np.mean(pos >= ts):.3f} (n={len(neg)})")
    cfg = {"engine": "coverhunter-frames+passage-dtw", "encoder_tag": ch.ENCODER_TAG,
           "tau_by_span": table, "min_query_sec": 8.0, "max_query_sec": 30.0,
           "min_active_fraction": 0.5, "min_variation": 0.01, "ratio_bounds": [0.5, 2.0],
           "calibration": {"split": "val (Covers80, 40 songs / 80 recordings)", "rule": "tau_abs: <=5% of partner-removed val queries admitted; tau_strong: above all of them",
                           "queries_per_span": 240, "made": datetime.date.today().isoformat(), "script": "bench/calibrate.py"}}
    Path("data/soundtrack/retrieval_config.json").write_text(json.dumps(cfg, indent=1))
