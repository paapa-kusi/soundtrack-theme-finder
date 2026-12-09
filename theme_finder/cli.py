"""CLI benchmark and tools. Every search goes through theme_finder.search.search.

  python3 -m theme_finder.cli validate
  python3 -m theme_finder.cli search --track lantern_piano --start 2.857 --end 8.571
  python3 -m theme_finder.cli calibrate           # offline; writes thresholds into the config
  python3 -m theme_finder.cli predict --out artifacts/vertical-slice/predictions.jsonl
  python3 -m theme_finder.cli bench --out artifacts/vertical-slice/latency.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

from . import features as F
from .index import Index
from .provenance import validate
from .search import CONFIG_PATH, SearchRequest, config_hash, load_config, search

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "dev"


def _rows(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def build_index(data: Path = DATA, cache: Path | None = ROOT / ".cache" / "index") -> Index:
    return Index(data / "manifest.jsonl", data, cache).build()


def run_queries(index: Index, config: dict, queries: list[dict]) -> list[dict]:
    out = []
    for q in queries:
        req = SearchRequest(q["query_track_id"], q["start_sec"], q["end_sec"], remove_track_ids=q.get("remove_track_ids", []))
        out.append({"query_id": q["query_id"], "result": search(index, req, config)})
    return out


def iou(a0, a1, b0, b1) -> float:
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    union = max(a1, b1) - min(a0, b0)
    return inter / union if union > 0 else 0.0


def score(preds: list[dict], queries: list[dict], annotations: list[dict]) -> dict:
    """Offline scoring only. Joint track + span (IoU >= 0.5) and 1 s onset gate."""
    qmap = {q["query_id"]: q for q in queries}
    per, hits1, hits3, n_match, fa, n_neg, admitted = [], 0, 0, 0, 0, 0, 0
    for p in preds:
        q, r = qmap[p["query_id"]], p["result"]
        spans = [a for a in annotations if a["track_id"] in q["expected_track_ids"]]

        def ok(c):
            return any(c["track_id"] == a["track_id"] and iou(c["start_sec"], c["end_sec"], a["start_sec"], a["end_sec"]) >= 0.5 for a in spans)

        def onset(c):
            errs = [abs(c["start_sec"] - a["start_sec"]) for a in spans if a["track_id"] == c["track_id"]]
            return min(errs) if errs else None

        m = r["matches"]
        admitted += bool(m)
        row = {"query_id": q["query_id"], "expected": q["expected_outcome"], "status": r["status"],
               "first_admitted": m[0]["track_id"] if m else None,
               "first_onset_error_s": round(onset(m[0]), 3) if m and onset(m[0]) is not None else None,
               "first_iou": round(max([iou(m[0]["start_sec"], m[0]["end_sec"], a["start_sec"], a["end_sec"]) for a in spans if a["track_id"] == m[0]["track_id"]] or [0.0]), 3) if m else None,
               "eligible_ranks": {c["track_id"]: c["rank"] for c in r["candidates"]},
               "expected_eligible_ranks": [c["rank"] for c in r["candidates"] if c["track_id"] in q["expected_track_ids"]]}
        if q["expected_outcome"] == "no_false_accept":  # admitting nothing or only an expected track passes
            n_neg += 1
            fa += any(c["track_id"] not in q["expected_track_ids"] for c in m)
            row["pass"] = r["status"] in ("matched", "no_reliable_match") and all(c["track_id"] in q["expected_track_ids"] for c in m)
        elif q["expected_outcome"] == "match":
            n_match += 1
            hits1 += bool(m and ok(m[0]))
            hits3 += any(ok(c) for c in m[:3])
            row["pass"] = bool(m and ok(m[0]) and row["first_onset_error_s"] is not None and row["first_onset_error_s"] <= 1.0)
        else:
            n_neg += 1
            fa += bool(m)
            row["pass"] = r["status"] == "no_reliable_match"
        per.append(row)
    return {"passage_hit_at_1": f"{hits1}/{n_match}", "passage_hit_at_3": f"{hits3}/{n_match}",
            "false_accepts": f"{fa}/{n_neg}", "coverage_admitted": f"{admitted}/{len(preds)}",
            "all_pass": all(r["pass"] for r in per), "per_query": per,
            "label_note": "Labels are symbolic (from the score) and single-reviewed by the builder; tiny development set, case-level evidence only."}


def cmd_validate(a) -> int:
    rep = validate(Path(a.data) / "manifest.jsonl", Path(a.data))
    print(json.dumps(rep, indent=1))
    return 0 if rep["ok"] else 2


def cmd_search(a) -> int:
    idx = build_index(Path(a.data))
    req = SearchRequest(a.track, a.start, a.end, include_duplicates=a.include_duplicates)
    print(json.dumps(search(idx, req, load_config(Path(a.config))), indent=1))
    return 0


def cmd_calibrate(a) -> int:
    cfgp = Path(a.config)
    cfg = load_config(cfgp)
    probe = dict(cfg, tau_abs=-1.0, tau_margin=-1.0, tau_strong=2.0)
    queries = _rows(Path(a.data) / "queries.jsonl")
    preds = run_queries(build_index(Path(a.data)), probe, queries)
    pos, neg = [], []
    for p, q in zip(preds, queries):
        for c in p["result"]["candidates"]:
            if c["track_id"] not in q["expected_track_ids"]:
                neg.append(c["similarity"])
            elif q["expected_outcome"] == "match":  # partial crops are not positives
                pos.append(c["similarity"])
    lo, hi = max(neg), min(pos)
    if hi <= lo:
        print(f"calibration failed: positives ({hi}) do not separate from negatives ({lo})", file=sys.stderr)
        return 3
    cfg["tau_abs"] = round((lo + hi) / 2, 4)
    cfg["tau_strong"] = round(hi, 4)
    cfg["tau_margin"] = 0.0
    cfg["calibration"] = {"method": "midpoint between the highest non-matching and lowest matching candidate similarity",
                          "queries": len(queries), "positive_candidates": len(pos), "negative_candidates": len(neg),
                          "min_positive": hi, "max_negative": lo, "feature_version": F.FEATURE_VERSION,
                          "note": f"Calibrated on the same {len(queries)} development queries it is checked against. Not a held-out estimate. "
                                  f"Gap between max negative and min positive is {round(hi - lo, 4)}."}
    cfgp.write_text(json.dumps(cfg, indent=1) + "\n")
    print(json.dumps(cfg["calibration"], indent=1))
    return 0


def cmd_predict(a) -> int:
    data = Path(a.data)
    cfg = load_config(Path(a.config))
    queries = _rows(data / "queries.jsonl")
    preds = run_queries(build_index(data), cfg, queries)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(p, sort_keys=True) + "\n" for p in preds))
    summary = score(preds, queries, _rows(data / "annotations.jsonl"))
    summary.update({"config": cfg, "config_hash": config_hash(cfg), "index_version": preds[0]["result"]["index_version"],
                    "predictions": str(out)})
    Path(a.summary or out.with_name("scores.json")).write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: summary[k] for k in ("passage_hit_at_1", "passage_hit_at_3", "false_accepts", "all_pass")}))
    return 0 if summary["all_pass"] else 1


def _pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 2)


def cmd_bench(a) -> int:
    data = Path(a.data)
    cfg = load_config(Path(a.config))
    queries = _rows(data / "queries.jsonl")
    cold_build, cold_first = [], []
    for _ in range(a.cold):
        tmp = Path(tempfile.mkdtemp(prefix="stf-cold-"))
        try:
            t0 = time.perf_counter()
            idx = Index(data / "manifest.jsonl", data, tmp).build()
            t1 = time.perf_counter()
            q = queries[0]
            search(idx, SearchRequest(q["query_track_id"], q["start_sec"], q["end_sec"]), cfg)
            t2 = time.perf_counter()
            cold_build.append((t1 - t0) * 1000)
            cold_first.append((t2 - t0) * 1000)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    idx = build_index(data)
    warm = []
    for i in range(a.warm):
        q = queries[i % len(queries)]
        r = search(idx, SearchRequest(q["query_track_id"], q["start_sec"], q["end_sec"], remove_track_ids=q.get("remove_track_ids", [])), cfg)
        warm.append(r["elapsed_ms"])
    rep = {"host": {"machine": platform.machine(), "processor": platform.processor(), "platform": platform.platform(),
                    "python": platform.python_version(), "cpu_count": os.cpu_count()},
           "catalog_tracks": len(idx.tracks), "feature_version": F.FEATURE_VERSION,
           "cold": {"what": "fresh empty feature cache: decode + features for all tracks, then first search",
                    "n": len(cold_first), "index_build_ms_p50": _pct(cold_build, 50), "index_build_ms_p95": _pct(cold_build, 95),
                    "build_plus_first_search_ms_p50": _pct(cold_first, 50), "build_plus_first_search_ms_p95": _pct(cold_first, 95)},
           "warm": {"what": f"features in memory, search() only, cycling the {len(queries)} dev queries",
                    "n": len(warm), "search_ms_p50": _pct(warm, 50), "search_ms_p95": _pct(warm, 95)}}
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps(rep, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="theme_finder")
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--config", default=str(CONFIG_PATH))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    s = sub.add_parser("search")
    s.add_argument("--track", required=True)
    s.add_argument("--start", type=float, required=True)
    s.add_argument("--end", type=float, required=True)
    s.add_argument("--include-duplicates", action="store_true")
    sub.add_parser("calibrate")
    p = sub.add_parser("predict")
    p.add_argument("--out", required=True)
    p.add_argument("--summary", default=None)
    b = sub.add_parser("bench")
    b.add_argument("--cold", type=int, default=5)
    b.add_argument("--warm", type=int, default=70)
    b.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    return {"validate": cmd_validate, "search": cmd_search, "calibrate": cmd_calibrate,
            "predict": cmd_predict, "bench": cmd_bench}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
