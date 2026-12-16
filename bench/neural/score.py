import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ[_v] = "1"
"""Score CoverHunter (ONNX, CPU, 1 thread, single process) on a split and save S[q, r] matrices.

usage: python -m bench.neural.score val            (the only split this lane may run)

Track-level variants (S is 80x80 over split_recordings(split) order, same format as bench/mkmatrix.py):
  chunk135     official eval: 135 s chunks, hop 135 s, score = max cosine over chunk pairs
  whole        one embedding from the whole track in one pass, cosine
  segW         W-second segment embeddings (hop W/2); score = mean of top-3 query-segment best matches
  framedtw     encoder frame outputs (~2.08 fps, 128-d) of the whole track; 20 s query windows (hop 10 s)
               aligned by subsequence DTW (cost 1-cos, bench.dsp._sdtw) into the reference; mean of top-3
Window protocol (PROTOCOL.md): three 30 s excerpts per recording at 25/50/75 % of its duration, each
encoded on its own, searched against full gallery tracks (own recording masked); W[q*3+k, r].
  win-seg30    excerpt embedding vs reference 30 s segment embeddings (hop 15 s), max cosine
  win-framedtw excerpt frame outputs vs reference whole-track frames, subsequence DTW
"""
import sys, time, json, hashlib
import numpy as np
from bench.data import split_recordings, decode, BENCH_HOME, SR
from bench.metrics import report, partner_index, pick_tau
from bench import dsp
from theme_finder import coverhunter as ch
from bench.neural import chunks

OUT = BENCH_HOME / "matrices"
SEG_W = (20, 30, 45, 60)
TOPK = 3


def cpu():
    return time.process_time()


def topk_mean(M, k=TOPK):
    """M (n_query_units, n_ref_units) similarity -> mean of the k best per-query-unit maxima."""
    b = np.sort(M.max(1))[::-1]
    return float(b[:k].mean())


def sdtw_sim(Q, R):
    return 1.0 - dsp._sdtw((1.0 - Q @ R.T).astype(np.float32))


def save(name, split, S, meta):
    OUT.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha1(json.dumps([name, split, meta.get("kw", {})], sort_keys=True).encode()).hexdigest()[:8]
    base = OUT / f"neural-coverhunter-{name}-{split}-{tag}"
    np.save(f"{base}.npy", S)
    (OUT / f"{base.name}.json").write_text(json.dumps(meta))
    return base


def window_metrics(W, songs, n_ex):
    """P@1, FPR, TPR for excerpt queries; tau from the partner-removed top-1 scores of these queries."""
    p = partner_index(songs)
    q_track = np.repeat(np.arange(len(songs)), n_ex)
    M = W.astype(np.float64).copy()
    M[np.arange(len(M)), q_track] = -np.inf
    part = p[q_track]
    pos, hit = M.max(1), M.argmax(1) == part
    Mn = M.copy(); Mn[np.arange(len(M)), part] = -np.inf
    neg = Mn.max(1)
    ranks = 1 + (M > M[np.arange(len(M)), part][:, None]).sum(1)
    tau = pick_tau(neg)
    return {"P@1": float(hit.mean()), "MAP": float(np.mean(1 / ranks)), "MR1": float(ranks.mean()),
            "tau": tau, "FPR": float(np.mean(neg >= tau)), "TPR": float(np.mean((pos >= tau) & hit)),
            "n_queries": int(len(M))}


def main(split):
    if split == "test":
        # frozen configurations only (PROTOCOL.md); matrices are written, metrics are computed later by bench.freeze
        # using the tau that was set on val. Requires an explicit opt-in so nobody scores test by accident.
        assert os.environ.get("FREEZE_TEST") == "1", "set FREEZE_TEST=1: test is scored once, with frozen configs"
    else:
        assert split == "val"
    recs = split_recordings(split)
    songs, ids = [r["song"] for r in recs], [r["id"] for r in recs]
    sess = ch.session(threads=1)
    n = len(recs)
    t_cqt = 0.0
    t_emb = {k: 0.0 for k in ["chunk135", "whole", "framedtw", "win-excerpt"] + [f"seg{w}" for w in SEG_W]}
    E135, Ewhole, Hfull, Eseg, Xe, Xh = [], [], [], {w: [] for w in SEG_W}, [], []
    mins = 0.0
    for i, r in enumerate(recs):
        y = decode(r["path"]); mins += len(y) / SR / 60
        t = cpu(); F = ch.model_input(y); t_cqt += cpu() - t
        t = cpu(); E135.append(chunks.embed_chunks(sess, F, 135, 135)[0]); t_emb["chunk135"] += cpu() - t
        t = cpu(); e, h = ch.run(sess, F[None]); t_emb["whole"] += cpu() - t
        Ewhole.append(e[0] / np.linalg.norm(e[0]))
        Hfull.append(h[0] / np.maximum(np.linalg.norm(h[0], axis=1, keepdims=True), 1e-9))
        t_emb["framedtw"] = t_emb["whole"]          # same pass gives both
        for w in SEG_W:
            t = cpu(); Eseg[w].append(chunks.embed_chunks(sess, F, w, w / 2)[0]); t_emb[f"seg{w}"] += cpu() - t
        # window-protocol excerpts: 30 s at 25/50/75 % of duration, cut from the waveform and encoded alone
        t = cpu()
        for frac in (0.25, 0.5, 0.75):
            c = int(frac * len(y)); a = max(0, c - 15 * SR); seg = y[a:a + 30 * SR]
            Fx = ch.model_input(seg)
            e, h = ch.run(sess, Fx[None])
            Xe.append(e[0] / np.linalg.norm(e[0]))
            Xh.append(h[0] / np.maximum(np.linalg.norm(h[0], axis=1, keepdims=True), 1e-9))
        t_emb["win-excerpt"] += cpu() - t
        print(f"[{i + 1}/{n}] {r['id']} {len(y) / SR:.0f}s chunks135={len(E135[-1])}", flush=True)

    base_meta = {"split": split, "songs": songs, "ids": ids, "audio_min": mins, "onnx": str(ch.ONNX),
                 "onnx_threads": 1, "cqt_cpu_s": t_cqt, "cqt_cpu_s_per_audio_min": t_cqt / mins}
    results = {}

    def finish(name, S, emb_cpu, search_cpu, kw):
        meta = dict(base_meta, method=f"neural-coverhunter-{name}", kw=kw,
                    embed_cpu_s=emb_cpu, search_cpu_s=search_cpu,
                    embed_cpu_s_per_audio_min=(t_cqt + emb_cpu) / mins,
                    search_cpu_s_per_audio_min=search_cpu / mins)
        p = save(name, split, S, meta)
        if split == "test":
            results[name] = {"file": f"{p}.npy"}; print(f"{name}: saved {p.name}", flush=True); return
        rep = report(S, songs)
        results[name] = {"report": rep, "embed_cpu_s_per_audio_min": meta["embed_cpu_s_per_audio_min"],
                         "search_cpu_s_per_audio_min": meta["search_cpu_s_per_audio_min"], "file": f"{p}.npy"}
        v = rep["val"]
        print(f"{name:14s} MAP {v['MAP']:.3f} MR1 {v['MR1']:.2f} P@1 {v['P@1']:.3f} P@10 {v['P@10']:.3f} "
              f"tau {rep['tau']:.4f} FPR {v['FPR']:.3f} TPR {v['TPR']:.3f} | embed {meta['embed_cpu_s_per_audio_min']:.2f} "
              f"search {meta['search_cpu_s_per_audio_min']:.3f} cpu-s/audio-min -> {p.name}", flush=True)

    def pairwise(name, fn, emb_cpu, kw):
        t = cpu(); S = np.full((n, n), -np.inf)
        for a in range(n):
            for b in range(n):
                if a != b:
                    S[a, b] = fn(a, b)
        finish(name, S, emb_cpu, cpu() - t, kw)

    pairwise("chunk135", lambda a, b: float((E135[a] @ E135[b].T).max()), t_emb["chunk135"], {"chunk_s": 135, "hop_s": 135})
    pairwise("whole", lambda a, b: float(Ewhole[a] @ Ewhole[b]), t_emb["whole"], {})
    for w in (SEG_W if split == "val" else ()):
        pairwise(f"seg{w}", lambda a, b, w=w: topk_mean(Eseg[w][a] @ Eseg[w][b].T), t_emb[f"seg{w}"],
                 {"win_s": w, "hop_s": w / 2, "topk": TOPK})
    win, hop = int(round(20 * ch.ENC_FPS)), int(round(10 * ch.ENC_FPS))
    pairwise("framedtw", lambda a, b: float(np.mean(sorted((sdtw_sim(q, Hfull[b]) for q in dsp.windows(Hfull[a], win, hop)),
                                                          reverse=True)[:TOPK])), t_emb["framedtw"],
             {"win_s": 20, "hop_s": 10, "topk": TOPK})

    # ---- window protocol
    wins = [("win-framedtw", lambda q, b: sdtw_sim(Xh[q], Hfull[b]), t_emb["win-excerpt"] + t_emb["whole"])]
    if split == "val":
        wins.insert(0, ("win-seg30", lambda q, b: float((Xe[q] @ Eseg[30][b].T).max()), t_emb["win-excerpt"] + t_emb["seg30"]))
    for name, fn, emb in wins:
        t = cpu(); W = np.full((3 * n, n), -np.inf)
        for q in range(3 * n):
            for b in range(n):
                if b != q // 3:
                    W[q, b] = fn(q, b)
        sc = cpu() - t
        m = window_metrics(W, songs, 3) if split == "val" else None
        meta = dict(base_meta, method=f"neural-coverhunter-{name}", kw={"excerpt_s": 30, "at": [0.25, 0.5, 0.75]},
                    rows="recording i excerpt k at row 3*i+k", embed_cpu_s=emb, search_cpu_s=sc,
                    search_cpu_s_per_query=sc / (3 * n), metrics=m)
        p = save(name, split, W, meta)
        results[name] = {"window": m, "search_cpu_s_per_query": sc / (3 * n), "file": f"{p}.npy"}
        if m is None:
            print(f"{name}: saved {p.name}", flush=True); continue
        print(f"{name:14s} P@1 {m['P@1']:.3f} MAP {m['MAP']:.3f} tau {m['tau']:.4f} FPR {m['FPR']:.3f} TPR {m['TPR']:.3f} "
              f"| search {sc / (3 * n):.3f} cpu-s/query -> {p.name}", flush=True)

    summary = {"split": split, "audio_min": mins, "cqt_cpu_s_per_audio_min": t_cqt / mins,
               "embed_cpu_s": t_emb, "results": results}
    (OUT / f"neural-coverhunter-{split}-summary.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "val")
