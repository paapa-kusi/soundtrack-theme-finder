import os
for _v in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS","NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""INST evaluation (instrumental versions of the same work). See bench/PROTOCOL.md Addendum A.

python -m bench.inst split            # writes bench/inst_split.json (families -> dev/test), once
python -m bench.inst score dev|test   # window matrices for engines: qmax, ch-slice  (test needs FREEZE_TEST=1)
python -m bench.inst report           # dev (+ test if present) metrics, fusion weight chosen on dev
"""
import sys, json, time, hashlib
import numpy as np
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from bench.data import BENCH_HOME
from bench import dsp, qmax
from bench.metrics import pick_tau
from theme_finder import coverhunter as ch
from theme_finder.audio import read_wav, to_16k
from theme_finder.match import passage_match

DATA = Path(__file__).resolve().parent.parent / "data" / "instrumental"
AUDIO = BENCH_HOME / "instrumental"
SPLIT = Path(__file__).with_name("inst_split.json")
OUT = BENCH_HOME / "matrices"
EXC_S = 15
ENG = ("qmax", "qmaxcqt", "ch")

def tracks():
    rows = [json.loads(l) for l in (DATA / "manifest.jsonl").read_text().splitlines() if l.strip()]
    return rows

def family_of(rows):
    return {r["track_id"]: (r.get("family") if r.get("role") == "member" else None) for r in rows}

def make_split(seed=20261212):
    rows = tracks(); fams = sorted({r["family"] for r in rows if r.get("role") == "member"})
    rng = np.random.default_rng(seed); perm = list(rng.permutation(fams))
    h = len(perm) // 2
    SPLIT.write_text(json.dumps({"seed": seed, "dev": sorted(perm[:h]), "test": sorted(perm[h:]),
                                 "distractors": "alternate dev/test by sorted track_id"}, indent=1))

def split_rows(name):
    s = json.loads(SPLIT.read_text()); rows = tracks()
    out = [r for r in rows if r.get("role") == "member" and r["family"] in s[name]]
    dis = sorted((r for r in rows if r.get("role") != "member"), key=lambda r: r["track_id"])
    out += dis[0::2] if name == "dev" else dis[1::2]
    return out

def wav16(r):
    return to_16k(read_wav((AUDIO / r["file"]).read_bytes()))

CACHE = BENCH_HOME / "instcache"
def feats(r):
    CACHE.mkdir(exist_ok=True, parents=True)
    f = CACHE / f"{r['sha256'][:16]}.npz"
    if f.exists():
        z = np.load(f); return z["cens"], z["frames"].astype(np.float32), z["cqtc"]
    y = wav16(r)
    from theme_finder import chroma as cc
    cens = dsp.cens(y); cqtc = cc.chroma(y)
    frames = ch.encode(ch.session(threads=1), y)
    np.savez(f, cens=cens, frames=frames.astype(np.float16), cqtc=cqtc)
    return cens, frames.astype(np.float32), cqtc

def _row(args):
    i, rows = args
    F = [feats(r) for r in rows]
    fps_c = 16000 / dsp.HOP / dsp.DEC
    from theme_finder import chroma as cc
    out = {e: np.full((3, len(rows)), -np.inf) for e in ENG}
    for k, frac in enumerate((0.25, 0.5, 0.75)):
        cn = len(F[i][0]); c = int(frac * cn); a = max(0, c - int(EXC_S / 2 * fps_c)); Qc = F[i][0][a:a + int(EXC_S * fps_c)]
        fn = len(F[i][1]); c = int(frac * fn); a = max(0, c - int(EXC_S / 2 * ch.ENC_FPS)); Qf = F[i][1][a:a + int(EXC_S * ch.ENC_FPS)]
        cq = len(F[i][2]); c = int(frac * cq); a = max(0, c - int(EXC_S / 2 * cc.FPS)); Qq = F[i][2][a:a + int(EXC_S * cc.FPS)]
        for j in range(len(rows)):
            if j != i:
                out["qmaxcqt"][k, j] = cc.qmax_match(Qq, F[j][2]).score
                out["qmax"][k, j] = qmax.track_score(Qc, F[j][0], 0.15, 0.5, 3)
                out["ch"][k, j] = passage_match(Qf, F[j][1], want_path=False).score
    return i, out

def score(name):
    if name == "test": assert os.environ.get("FREEZE_TEST") == "1"
    rows = split_rows(name)
    with ProcessPoolExecutor(10) as ex:
        list(ex.map(feats, rows))
        res = list(ex.map(_row, [(i, rows) for i in range(len(rows))]))
    for eng in ENG:
        W = np.zeros((3 * len(rows), len(rows)))
        for i, o in res: W[3 * i:3 * i + 3] = o[eng]
        np.save(OUT / f"inst-{eng}-{name}.npy", W)
    (OUT / f"inst-{name}.json").write_text(json.dumps({"ids": [r["track_id"] for r in rows], "fam": [r.get("family") if r.get("role") == "member" else None for r in rows]}))
    print("saved", name, len(rows), "recordings")

def metrics(W, fam, tau=None):
    n = len(fam); fam = np.array([f if f else f"__d{i}" for i, f in enumerate(fam)], dtype=object)
    q = np.repeat(np.arange(n), 3); M = W.astype(float).copy(); M[np.arange(len(M)), q] = -np.inf
    rel = np.array([[fam[j] == fam[q[r]] and j != q[r] for j in range(n)] for r in range(len(M))])
    has = rel.any(1)
    top = M.argmax(1); pos_score = M.max(1)
    p1 = float(np.mean(rel[np.arange(len(M)), top][has])) if has.any() else float("nan")
    aps = []
    for r in np.where(has)[0]:
        order = np.argsort(-M[r]); hit = rel[r][order]; ranks = np.where(hit)[0] + 1
        aps.append(float(np.mean(np.arange(1, len(ranks) + 1) / ranks)))
    # negatives: queries whose whole family is removed (distractor queries have no family anyway)
    Mn = np.where(rel, -np.inf, M); neg = Mn.max(1)
    if tau is None: tau = pick_tau(neg, 0.05)
    tpr = float(np.mean(((pos_score >= tau) & rel[np.arange(len(M)), top])[has]))
    return {"P@1": p1, "MAP": float(np.mean(aps)), "tau": tau, "FPR": float(np.mean(neg >= tau)), "TPR": tpr,
            "n_pos_q": int(has.sum()), "n_neg_q": int(len(neg))}, neg

def zfit(W, fam):
    _, neg = metrics(W, fam); return float(np.mean(neg)), float(np.std(neg))

def _own_family_mask(r, rows):
    """Cohort excerpts that come from the reference itself or its family (INST-dev only; they would be true partners)."""
    from theme_finder import cohort as CO
    fam = {x["track_id"]: (x.get("family") if x.get("role") == "member" else x["track_id"]) for x in tracks()}
    mine = fam[r["track_id"]]
    return np.array([fam.get(i.split("@")[0]) == mine for i in CO.ids()])

def chz(name, W, leave_family_out=False):
    """Shipped recipe (PROTOCOL.md Addendum B): frame-slice score z-normalised by each reference's cohort background at 15 s."""
    from theme_finder import cohort as CO
    rows = split_rows(name)
    bg = [CO.background(feats(r)[1], spans=(15,), exclude=_own_family_mask(r, rows) if leave_family_out and name == "dev" else None) for r in rows]
    return np.array([[CO.normalise(W[i, j], bg[j], EXC_S) if np.isfinite(W[i, j]) else -np.inf for j in range(W.shape[1])] for i in range(W.shape[0])])

def report():
    out = {}
    for name in ("dev", "test"):
        if not (OUT / f"inst-qmax-{name}.npy").exists(): continue
        meta = json.loads((OUT / f"inst-{name}.json").read_text()); fam = meta["fam"]
        out[name] = {e: np.load(OUT / f"inst-{e}-{name}.npy") for e in ENG} | {"fam": fam}
        out[name]["chz_asfirstrun"] = chz(name, out[name]["ch"])                      # Addendum B as pinned (leaky dev tau)
        out[name]["chz"] = chz(name, out[name]["ch"], leave_family_out=True)          # Addendum C correction
    fam = out["dev"]["fam"]
    zs = {e: zfit(out["dev"][e], fam) for e in ENG}
    def fused(W, w):  # w weights the shipped-form chroma engine (qmaxcqt)
        return (1 - w) * (W["ch"] - zs["ch"][0]) / zs["ch"][1] + w * (W["qmaxcqt"] - zs["qmaxcqt"][0]) / zs["qmaxcqt"][1]
    best = (-1, 0)
    res = {"dev": {}}
    for w in (0, .25, .5, .75, 1.0):
        m, _ = metrics(fused(out["dev"], w), fam); res["dev"][f"fusion w_qmax={w}"] = m
        if m["MAP"] > best[0]: best = (m["MAP"], w)
    for e in ENG + ("chz_asfirstrun", "chz"): res["dev"][e], _ = metrics(out["dev"][e], fam)
    res["chosen_w_qmax"] = best[1]
    if "test" in out:
        ft = out["test"]["fam"]; res["test"] = {}
        for label, Wt, Wd in [(e, out["test"][e], out["dev"][e]) for e in ENG + ("chz_asfirstrun", "chz")] + \
                             [(f"fusion w_qmaxcqt={best[1]}", fused(out["test"], best[1]), fused(out["dev"], best[1]))]:
            tau = metrics(Wd, fam)[0]["tau"]; res["test"][label], _ = metrics(Wt, ft, tau)
    Path(__file__).with_name("results").joinpath("inst-results.json").write_text(json.dumps(res, indent=1))
    for split in ("dev", "test"):
        for k, v in res.get(split, {}).items(): print(split, k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items()})

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "split": make_split()
    elif cmd == "score": score(sys.argv[2])
    elif cmd == "report": report()
