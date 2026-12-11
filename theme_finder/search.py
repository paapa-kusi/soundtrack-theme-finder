"""The single retrieval entry point shared by the HTTP API and the CLI benchmark.

search(index, request, config) never reads annotations, queries or family
labels. Its only inputs are the indexed audio features, the request and the
frozen config (thresholds calibrated offline by theme_finder.calibrate).
"""
from __future__ import annotations

import hashlib
import json
import math
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import coverhunter as ch
from . import features as F
from . import cohort as CO
from .index import Index
from .match import passage_match

CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "soundtrack" / "retrieval_config.json"

STATUS_TEXT = {
    "matched": "Found where this phrase comes back.",
    "no_reliable_match": "No reliable match in the searched tracks. Try widening the phrase or choosing another one.",
    "query_too_short_or_ambiguous": "This selection is too short or too uniform to search. Widen the phrase.",
    "invalid_query": "The selected span is outside this recording.",
    "indexing": "The library is still being prepared for search.",
    "not_indexed": "This recording is not in the search index.",
    "model_missing": "The matching model is not installed, so this recording cannot be searched yet. Run scripts/fetch_model.py once (see the README).",
    "unavailable": "This recording is unavailable, so it cannot be played or searched.",
    "index_empty": "The library is empty. Add rights-cleared recordings to the catalog to search.",
    "failed": "Search failed. This is a problem with the app, not with the phrase you chose.",
}


@dataclass
class SearchRequest:
    track_id: str
    start_sec: float
    end_sec: float
    max_results: int = 5
    include_duplicates: bool = False
    remove_track_ids: list = field(default_factory=list)  # benchmark: search a reduced catalog


def load_config(path: Path = CONFIG_PATH) -> dict:
    return json.loads(Path(path).read_text())


def config_hash(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]


def _result(status: str, req: SearchRequest | None, config: dict, index_version: str, **extra) -> dict:
    out = {"status": status, "message": STATUS_TEXT[status],
           "request": asdict(req) if req else None,
           "index_version": index_version, "config_hash": config_hash(config),
           "thresholds": {"tau_abs": None, "tau_strong": None},
           "searched": 0, "pending": [], "excluded": [], "unavailable": [],
           "matches": [], "candidates": [], "error_id": None, "progress": None, "reason": ""}
    out.update(extra)
    return out


def thresholds(config: dict, span_sec: float) -> tuple[float, float]:
    """(admission, strong) similarity thresholds for a query span, interpolated over the val-calibrated table."""
    t = np.array(config["tau_by_span"], dtype=float)
    return float(np.interp(span_sec, t[:, 0], t[:, 1])), float(np.interp(span_sec, t[:, 0], t[:, 2]))


def key_shift(qf: dict, tf: dict, path: list, hop: float) -> tuple[int, float]:
    """Semitones to add to the query so it matches the passage, from the pitch-class features along the DTW path.

    Returns (shift 0..11, margin of the best shift over the runner-up in mean cosine)."""
    pairs = path[:: max(1, len(path) // 40)]
    qa, ta = qf["full"], tf["full"]
    score = np.zeros(12)
    n = 0
    for qi, ti in pairs:
        a = int(round(qi * hop * F.FPS)); b = int(round(ti * hop * F.FPS))
        if 0 <= a < len(qa) and 0 <= b < len(ta) and qf["active"][a] and tf["active"][b]:
            score += np.array([float(np.dot(np.roll(qa[a], k), ta[b])) for k in range(12)])
            n += 1
    if n == 0:
        return 0, 0.0
    score /= n
    order = np.argsort(-score)
    return int(order[0]), float(score[order[0]] - score[order[1]])


def _fmt_shift(k: int) -> int:
    return k - 12 if k > 6 else k


def search(index: Index, req: SearchRequest, config: dict, fault: str | None = None) -> dict:
    t0 = time.perf_counter()
    try:
        if fault == "search":
            raise RuntimeError("injected internal failure (fault injection enabled)")
        out = _search(index, req, config)
    except Exception as exc:
        out = _result("failed", req, config, getattr(index, "version", "?"),
                      error_id=uuid.uuid4().hex[:8], reason=f"{type(exc).__name__}: {exc}")
    out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return out


def _search(index: Index, req: SearchRequest, config: dict) -> dict:
    snap = index.snapshot()
    ver = snap["index_version"]
    if snap["total"] == 0:
        return _result("index_empty", req, config, ver)
    with index.lock:
        records = dict(index.tracks)
    q = records.get(req.track_id)
    if q is None:
        return _result("not_indexed", req, config, ver, reason="unknown track id")
    if q.status == "unavailable":
        return _result("unavailable", req, config, ver, reason=q.reason)
    if q.status in ("pending", "indexing"):
        return _result("indexing", req, config, ver, progress={"done": snap["done"], "total": snap["total"]})
    if q.status == "needs_model":
        return _result("model_missing", req, config, ver, reason=q.reason)
    if q.status != "indexed":
        return _result("not_indexed", req, config, ver, reason=q.reason)

    dur = q.meta["duration_sec"]
    s, e = float(req.start_sec), float(req.end_sec)
    if not (math.isfinite(s) and math.isfinite(e)) or s < 0 or e > dur + 1e-6 or s >= e:
        return _result("invalid_query", req, config, ver, reason=f"span must satisfy 0 <= start < end <= {dur}")
    span = e - s
    if span < config["min_query_sec"]:
        return _result("query_too_short_or_ambiguous", req, config, ver, reason=f"span {span:.2f}s shorter than {config['min_query_sec']}s")
    if span > config["max_query_sec"]:
        return _result("query_too_short_or_ambiguous", req, config, ver, reason=f"span {span:.2f}s longer than {config['max_query_sec']}s")
    f0, f1 = int(round(s * F.FPS)), int(round(e * F.FPS))
    qf = {k: q.feats[k][f0:f1] for k in ("full", "upper", "active")}
    active = float(np.mean(qf["active"])) if len(qf["active"]) else 0.0
    full = qf["full"]
    variation = float(np.mean(1.0 - np.sum(full[1:] * full[:-1], axis=1))) if len(full) > 1 else 0.0
    info = {"active_fraction": round(active, 3), "variation": round(variation, 4)}
    if active < config["min_active_fraction"] or variation < config["min_variation"]:
        return _result("query_too_short_or_ambiguous", req, config, ver, query_info=info,
                       reason="selection is mostly silent or a single sustained sound")
    tau_abs, tau_strong = thresholds(config, span)
    n0, n1 = int(round(s * ch.ENC_FPS)), int(round(e * ch.ENC_FPS))
    if q.frames is None or n1 - n0 < 4:
        return _result("model_missing" if q.frames is None else "query_too_short_or_ambiguous", req, config, ver, query_info=info)
    Q = q.frames[n0:n1]

    excluded, pending, unavailable, eligible = [], [], [], []
    for tid, r in records.items():
        if tid == req.track_id:
            excluded.append({"track_id": tid, "why": "query recording"})
        elif tid in req.remove_track_ids:
            excluded.append({"track_id": tid, "why": "removed from catalog for this benchmark query"})
        elif r.status in ("pending", "indexing"):
            pending.append(tid)
        elif r.status != "indexed":
            unavailable.append({"track_id": tid, "why": r.reason})
        elif not req.include_duplicates and r.dup_group == q.dup_group:
            excluded.append({"track_id": tid, "why": "duplicate or near-duplicate of the query recording"})
        elif not req.include_duplicates and r.dup_group != tid:
            # Collapse every other duplicate group to its canonical recording before scoring, so re-releases and
            # remasters never enter the eligible ranking. Distinct arrangements are their own groups.
            excluded.append({"track_id": tid, "why": f"duplicate or near-duplicate of {r.dup_group}; searched once as {r.dup_group}",
                             "canonical": r.dup_group})
        else:
            eligible.append(r)

    cands = []
    hop = 1.0 / ch.ENC_FPS
    for r in eligible:
        pm = passage_match(Q, r.frames)
        z = CO.normalise(pm.score, r.bg, span)
        t0, t1 = pm.start * hop, (pm.end + 1) * hop
        shift, shift_margin = key_shift(q.feats, r.feats, [(n0 + a, b) for a, b in pm.path], hop)
        qlen, tlen = e - s, max(t1 - t0, 1e-6)
        step = max(1, len(pm.path) // 24)
        path = [[round((n0 + a) * hop, 2), round(b * hop, 2)] for a, b in pm.path[::step]]
        cands.append({"track_id": r.meta["track_id"], "title": r.meta["title"],
                      "start_sec": round(t0, 2), "end_sec": round(t1, 2),
                      "similarity": round(z, 3), "raw_similarity": round(pm.score, 4),
                      "transposition_semitones": shift, "key_shift_semitones": _fmt_shift(shift),
                      "key_shift_margin": round(shift_margin, 4),
                      "tempo_ratio": round(qlen / tlen, 3), "alignment_ratio": round(tlen / qlen, 3),
                      "path": path, "attribution": r.meta.get("attribution_text", ""), "dup_group": r.dup_group})
    cands.sort(key=lambda c: (-c["similarity"], c["track_id"]))
    lo, hi = config["ratio_bounds"]
    for i, c in enumerate(cands):
        c["rank"] = i + 1
        fails = []
        if c["similarity"] < tau_abs:
            fails.append("similarity below admission threshold")
        if not lo <= c["alignment_ratio"] <= hi:
            fails.append("implausible tempo change")
        c["gate_failures"] = fails
        c["admitted"] = not fails
        c["strength"] = ("strong" if c["similarity"] >= tau_strong else "possible") if c["admitted"] else "below_threshold"
    copies: dict[str, list] = {}
    for e in excluded:
        if "canonical" in e:
            copies.setdefault(e["canonical"], []).append(e["track_id"])
    matches, seen = [], {}
    for c in cands:  # one playable row per duplicate group; copies are listed, never ranked
        if not c["admitted"]:
            continue
        if c["dup_group"] in seen:  # only reachable with include_duplicates
            seen[c["dup_group"]]["duplicates"].append(c["track_id"])
            continue
        row = dict(c, duplicates=list(copies.get(c["track_id"], [])))
        seen[c["dup_group"]] = row
        matches.append(row)
    matches = matches[: req.max_results]
    status = "matched" if matches else "no_reliable_match"
    return _result(status, req, config, ver, searched=len(eligible), pending=sorted(pending), excluded=excluded,
                   unavailable=unavailable, matches=matches, candidates=cands, query_info=info,
                   catalog=snap["total"], thresholds={"tau_abs": round(tau_abs, 4), "tau_strong": round(tau_strong, 4)})


def comparable(result: dict) -> dict:
    """The result without wall-clock fields, for shared-path identity checks."""
    return {k: v for k, v in result.items() if k not in ("elapsed_ms", "error_id")}
