import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""App thresholds from INST-dev only (PROTOCOL.md Addendum A/B).

For spans of 8, 15 and 30 s (3 excerpts per INST-dev recording, sliced from its whole-track frames exactly as the app
does), candidates are the other INST-dev recordings, scores are cohort-normalised, and the best score among candidates
outside the query's family is the negative. tau_abs = smallest value admitting <= 5 % of those negatives;
tau_strong = a value above all of them.   python -m bench.calibrate -> data/soundtrack/retrieval_config.json
"""
import json, datetime
import numpy as np
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from bench import inst
from bench.metrics import pick_tau
from theme_finder import coverhunter as ch, cohort as CO
from theme_finder.match import passage_match

SPANS = (8, 15, 30)

def _bg(a):
    H, mask = a   # own-family cohort excerpts are true partners in dev only (PROTOCOL.md Addendum C)
    return CO.background(H, exclude=mask)

def _task(args):
    i, L, Fs, bgs = args
    out = []
    for frac in (0.25, 0.5, 0.75):
        H = Fs[i]; c = int(frac * len(H)); a = max(0, c - int(L / 2 * ch.ENC_FPS)); Q = H[a:a + int(L * ch.ENC_FPS)]
        z = np.array([CO.normalise(passage_match(Q, Fs[j], want_path=False).score, bgs[j], L) if j != i else -np.inf for j in range(len(Fs))])
        out.append(z)
    return L, out

if __name__ == "__main__":
    rows = inst.split_rows("dev"); fam = [r.get("family") if r.get("role") == "member" else None for r in rows]
    Fs = [inst.feats(r)[1] for r in rows]
    with ProcessPoolExecutor(10) as ex:
        bgs = list(ex.map(_bg, [(F, inst._own_family_mask(r, rows)) for F, r in zip(Fs, rows)]))
        res = list(ex.map(_task, [(i, L, Fs, bgs) for L in SPANS for i in range(len(rows))]))
    table = []
    for L in SPANS:
        neg, pos = [], []
        k = 0
        for (l, o), i in zip(res, [i for _ in SPANS for i in range(len(rows))]):
            if l != L: continue
            for z in o:
                same = np.array([fam[i] is not None and fam[j] == fam[i] for j in range(len(rows))])
                neg.append(z[~same].max())
                if same.any(): pos.append(z[same].max())
        neg, pos = np.array(neg), np.array(pos)
        ta, ts = pick_tau(neg, 0.05), pick_tau(neg, 0.0)
        table.append([L, round(float(ta), 3), round(float(ts), 3)])
        print(f"span {L:>2}s  tau_abs {ta:.3f} tau_strong {ts:.3f}  INST-dev TPR@tau_abs {np.mean(pos >= ta):.3f} (n_pos={len(pos)}, n_neg={len(neg)})")
    cfg = {"engine": "coverhunter-frames+passage-dtw+cohort-z", "encoder_tag": ch.ENCODER_TAG, "cohort": CO.COHORT_ID,
           "tau_by_span": table, "min_query_sec": 8.0, "max_query_sec": 30.0,
           "min_active_fraction": 0.5, "min_variation": 0.01, "ratio_bounds": [0.5, 2.0],
           "calibration": {"split": "INST-dev (31 recordings, 93 excerpts per span)", "rule": "tau_abs: <=5% of partner-removed INST-dev queries admitted, own-family cohort excerpts excluded (Addendum C); tau_strong: above all of them (n=93, coarse)",
                           "made": datetime.date.today().isoformat(), "script": "bench/calibrate.py"}}
    Path("data/soundtrack/retrieval_config.json").write_text(json.dumps(cfg, indent=1))
