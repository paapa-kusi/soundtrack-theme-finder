"""Paired bootstrap (resampling songs, both recordings of a song together) of the val MAP gap between
two score matrices over the same split order.  usage: python -m bench.neural.compare A.npy B.npy [n=10000]"""
import sys, json
import numpy as np
from bench.metrics import ranking_metrics

def rr(path):
    m = json.load(open(path[:-4] + ".json"))
    _, ranks = ranking_metrics(np.load(path), m["songs"])
    return 1.0 / ranks, m["songs"], m["ids"]

def main(a, b, n=10000, seed=0):
    ra, songs, ids_a = rr(a)
    rb, _, ids_b = rr(b)
    assert ids_a == ids_b, "matrices must share split_recordings order"
    us = sorted(set(songs)); idx = {s: [i for i, x in enumerate(songs) if x == s] for s in us}
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        pick = np.concatenate([idx[s] for s in rng.choice(us, len(us))])
        d.append(ra[pick].mean() - rb[pick].mean())
    d = np.array(d)
    return {"MAP_A": float(ra.mean()), "MAP_B": float(rb.mean()), "diff": float(ra.mean() - rb.mean()),
            "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))], "p_le_0": float(np.mean(d <= 0)),
            "queries_A_better": int((ra > rb).sum()), "queries_B_better": int((rb > ra).sum())}

if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2], *(int(x) for x in sys.argv[3:])), indent=1))
