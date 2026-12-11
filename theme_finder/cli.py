"""CLI. Every search goes through theme_finder.search.search, the same function the HTTP API calls.

  python3 -m theme_finder.cli validate
  python3 -m theme_finder.cli search --track little_town_snes --start 0 --end 16.4
  python3 -m theme_finder.cli eval --out runs/gallery        # annotated pairs, partner-removed and lookalike controls
  python3 -m theme_finder.cli freeze-frames                  # copy cached encoder frames next to the library
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
import time
from pathlib import Path

from . import coverhunter as ch
from .index import Index
from .provenance import validate
from .search import CONFIG_PATH, SearchRequest, comparable, config_hash, load_config, search

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "soundtrack"
CACHE = ROOT / ".cache" / "index"


def build_index(data: Path = DATA, cache: Path | None = CACHE) -> Index:
    return Index(data / "manifest.jsonl", data, cache).build()


def _rows(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def _brief(r: dict) -> dict:
    m = r["matches"][0] if r["matches"] else None
    c = r["candidates"][0] if r["candidates"] else None
    return {"status": r["status"], "top_admitted": m and {k: m[k] for k in (
        "track_id", "start_sec", "end_sec", "similarity", "strength", "key_shift_semitones", "tempo_ratio")},
            "top_candidate": c and {k: c[k] for k in ("track_id", "start_sec", "end_sec", "similarity")},
            "thresholds": r["thresholds"], "reason": r["reason"]}


def hit_span(m: dict | None, pair: dict, tol: float = 1.0) -> bool:
    """track is right and the returned start is within `tol` s of the annotated span or one of its alternates."""
    if not m or m["track_id"] != pair["target_track_id"]:
        return False
    spans = [(pair["target_start_s"], pair["target_end_s"])] + [(a["start_s"], a["end_s"]) for a in pair.get("alternate_target_spans", [])]
    return any(abs(m["start_sec"] - a) <= tol or (a - tol <= m["start_sec"] <= b) for a, b in spans)


def cmd_validate(a) -> int:
    rep = validate(DATA / "manifest.jsonl", DATA)
    print(json.dumps(rep, indent=1))
    return 0 if rep["ok"] else 1


def cmd_search(a) -> int:
    idx = build_index()
    cfg = load_config(Path(a.config) if a.config else CONFIG_PATH)
    res = search(idx, SearchRequest(a.track, a.start, a.end), cfg)
    print(json.dumps(_brief(res) if not a.full else res, indent=1))
    return 0


def cmd_eval(a) -> int:
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    idx = build_index(); cfg = load_config(Path(a.config) if a.config else CONFIG_PATH)
    pairs = _rows(DATA / "pairs.jsonl"); man = {e["track_id"]: e for e in _rows(DATA / "manifest.jsonl")}
    rows = []
    for p in pairs:  # 1) annotated recurrence
        t = time.perf_counter()
        r = search(idx, SearchRequest(p["query_track_id"], p["query_start_s"], p["query_end_s"]), cfg)
        m = r["matches"][0] if r["matches"] else None
        rows.append({"kind": "positive", "id": p["pair_id"], "evidence": p["evidence_strength"], "hit": hit_span(m, p),
                     "track_hit": bool(m and m["track_id"] == p["target_track_id"]),
                     "family_hit": bool(m and man[m["track_id"]]["group"] == p["group"]), "ms": round((time.perf_counter() - t) * 1000), **_brief(r)})
        # 2) same query with every same-family track removed: must abstain
        fam = [k for k, v in man.items() if v["group"] == man[p["query_track_id"]]["group"] and k != p["query_track_id"]]
        r2 = search(idx, SearchRequest(p["query_track_id"], p["query_start_s"], p["query_end_s"], remove_track_ids=fam), cfg)
        rows.append({"kind": "family_removed", "id": p["pair_id"], "false_accept": r2["status"] == "matched", **_brief(r2)})
    for tid, v in man.items():  # 3) lookalike tracks have no partner in the library: any admitted match is a false accept
        if v["role"] != "lookalike":
            continue
        dur = v["duration_s"]
        for frac in (0.25, 0.5, 0.75):
            c = frac * dur; s, e = max(0.0, c - 7.5), min(dur, c + 7.5)
            r3 = search(idx, SearchRequest(tid, s, e), cfg)
            rows.append({"kind": "lookalike_query", "id": f"{tid}@{frac}", "span": [round(s, 2), round(e, 2)],
                         "false_accept": r3["status"] == "matched", **_brief(r3)})
    (out / "raw-predictions.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    pos = [r for r in rows if r["kind"] == "positive"]
    neg = [r for r in rows if r["kind"] != "positive"]
    summary = {"config_hash": config_hash(cfg), "index_version": idx.version, "host": platform.processor() or platform.machine(),
               "positives": len(pos), "family_hits": sum(r["family_hit"] for r in pos), "track_hits": sum(r["track_hit"] for r in pos), "span_hits": sum(r["hit"] for r in pos),
               "negatives": len(neg), "false_accepts": sum(r["false_accept"] for r in neg),
               "median_search_ms": sorted(r["ms"] for r in pos)[len(pos) // 2]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    for r in rows:
        flag = "ok " if (r.get("hit") or (r["kind"] != "positive" and not r.get("false_accept"))) else "MISS"
        print(flag, r["kind"], r["id"], r["status"], json.dumps(r["top_admitted"] or r["top_candidate"]))
    return 0


def cmd_freeze_frames(a) -> int:
    dst = DATA / "frames"; dst.mkdir(exist_ok=True)
    n = 0
    for f in list(CACHE.glob(f"*.{ch.ENCODER_TAG}.frames.npy")) + list(CACHE.glob(f"*.{ch.ENCODER_TAG}.*.bg.json")):
        shutil.copyfile(f, dst / f.name); n += 1
    print(f"copied {n} frame files to {dst}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="theme_finder.cli")
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    s = sub.add_parser("search"); s.add_argument("--track", required=True)
    s.add_argument("--start", type=float, required=True); s.add_argument("--end", type=float, required=True); s.add_argument("--full", action="store_true")
    e = sub.add_parser("eval"); e.add_argument("--out", default="runs/gallery")
    sub.add_parser("freeze-frames")
    a = ap.parse_args(argv)
    return {"validate": cmd_validate, "search": cmd_search, "eval": cmd_eval, "freeze-frames": cmd_freeze_frames}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
