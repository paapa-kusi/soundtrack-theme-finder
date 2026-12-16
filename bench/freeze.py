"""Frozen evaluation: configs are pinned below; tau always comes from the val matrices; test is only read here.

usage: freeze.py val    -> val table (no test matrices are opened)
       freeze.py test   -> val + test table + paired bootstrap, written to bench/results/
"""
import sys, json, glob, subprocess, datetime
import numpy as np
from pathlib import Path
from bench.data import BENCH_HOME
from bench.metrics import report, ranking_metrics, window_metrics, pick_tau, top1_scores, partner_index

MAT = BENCH_HOME / "matrices"
# pinned: selection rule = highest val MAP per method (see PROTOCOL.md and bench/results/val-selection.md)
FULL = {  # name -> (file prefix, kw match)
    "DSP: CENS + subseq-DTW": ("dsp", {}),
    "DSP: CENS + Qmax (k=.15, gap=.5, OTI top-3)": ("qmax", {"kappa": 0.15, "gap": 0.5, "n_shifts": 3}),
    "DSP: CQT-chroma + Qmax (NumPy, shipped form)": ("qmaxcqt", {"kappa": 0.15, "gap": 0.5, "n_shifts": 3}),
    "CoverHunter ONNX, whole-track embedding": ("neural-coverhunter-whole", {}),
    "CoverHunter ONNX, 135 s chunks (official rule)": ("neural-coverhunter-chunk135", {}),
    "CoverHunter ONNX, frame-DTW (passage-capable)": ("neural-coverhunter-framedtw", {}),
}
WIN = {
    "DSP window: Qmax": ("win-qmax", {"kappa": 0.15, "gap": 0.5, "n_shifts": 3}),
    "CoverHunter window: frame-DTW": ("neural-coverhunter-win-framedtw", {}),
}

def find(prefix, kw, split):
    for f in sorted(glob.glob(str(MAT / f"{prefix}-{split}-*.json"))):
        m = json.load(open(f))
        if m.get("kw", {}) == kw or (not kw and not m.get("kw")) or (prefix.startswith("neural") and "win" not in prefix and not kw) \
           or (prefix.startswith("neural") and "win" in prefix):
            return f[:-5], m
    return None, None

def boot(S_by, songs, n=10000, seed=1):
    rng = np.random.default_rng(seed)
    uniq = sorted(set(songs)); idx = {s: [i for i, x in enumerate(songs) if x == s] for s in uniq}
    out = {}
    for name, S in S_by.items():
        _, r = ranking_metrics(S, songs)
        out[name] = 1.0 / r
    return out, idx, rng

def paired_ci(a, b, idx, rng, n=10000):
    """95% CI of mean(a)-mean(b), resampling songs."""
    keys = list(idx); d = []
    for _ in range(n):
        pick = rng.integers(0, len(keys), len(keys))
        ii = np.concatenate([idx[keys[k]] for k in pick])
        d.append(a[ii].mean() - b[ii].mean())
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))

def main(mode):
    rows, mats = [], {}
    for name, (pre, kw) in FULL.items():
        fv, mv = find(pre, kw, "val")
        if fv is None: print("MISSING val", name); continue
        Sv = np.load(fv + ".npy"); songs_v = mv["songs"]
        ft = mt = St = None
        if mode == "test":
            ft, mt = find(pre, kw, "test")
            if ft is None: print("MISSING test", name); continue
            St = np.load(ft + ".npy"); songs_t = mt["songs"]
        rep = report(Sv, songs_v, St, songs_t if St is not None else None)
        cost = mv.get("cpu_s_per_audio_min") or (mv.get("embed_cpu_s_per_audio_min", 0) + mv.get("search_cpu_s_per_audio_min", 0))
        rows.append({"method": name, "report": rep, "cpu_s_per_audio_min_val": cost, "val_file": Path(fv).name, "test_file": ft and Path(ft).name})
        if St is not None: mats[name] = (St, songs_t)
    wrows = []
    for name, (pre, kw) in WIN.items():
        fv, mv = find(pre, kw, "val")
        if fv is None: print("MISSING val", name); continue
        Wv = np.load(fv + ".npy"); sv = mv["songs"]
        v = window_metrics(Wv, sv, 3); tau = v["tau"]
        entry = {"method": name, "val": v, "val_file": Path(fv).name}
        if mode == "test":
            ft, mt = find(pre, kw, "test")
            if ft is None: print("MISSING test", name); continue
            entry["test"] = window_metrics(np.load(ft + ".npy"), mt["songs"], 3, tau=tau); entry["test_file"] = Path(ft).name
        wrows.append(entry)
    res = {"mode": mode, "full_track": rows, "window": wrows, "when": datetime.datetime.now().isoformat(timespec="seconds"),
           "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()}
    if mode == "test" and len(mats) >= 3:
        names = list(mats)
        songs = mats[names[0]][1]
        rr, idx, rng = boot({k: v[0] for k, v in mats.items()}, songs)
        base = "DSP: CENS + Qmax (k=.15, gap=.5, OTI top-3)"
        res["paired_bootstrap_vs_qmax"] = {k: paired_ci(rr[k], rr[base], idx, rng) + (float(rr[k].mean() - rr[base].mean()),)
                                           for k in rr if k != base}
    out = Path(__file__).parent / "results"; out.mkdir(exist_ok=True)
    (out / f"{mode}-results.json").write_text(json.dumps(res, indent=1))
    for r in rows:
        v = r["report"]["val"]; t = r["report"].get("test")
        line = f"{r['method'][:48]:48s} val MAP {v['MAP']:.3f} P@1 {v['P@1']:.3f} MR1 {v['MR1']:.2f} tau {r['report']['tau']:.4f} TPR {v['TPR']:.2f}"
        if t: line += f" | TEST MAP {t['MAP']:.3f} P@1 {t['P@1']:.3f} MR1 {t['MR1']:.2f} FPR {t['FPR']:.3f} TPR {t['TPR']:.3f} (n={t['n_queries']})"
        print(line)
    for w in wrows:
        print(w["method"], "val", {k: round(x, 3) for k, x in w["val"].items()}, "test", w.get("test"))
    if "paired_bootstrap_vs_qmax" in res: print(json.dumps(res["paired_bootstrap_vs_qmax"]))

if __name__ == "__main__":
    main(sys.argv[1])
