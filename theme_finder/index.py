"""On-disk feature index with per-track status: pending|indexing|indexed|unavailable|failed.

Features are cached by (content sha256, FEATURE_VERSION, sample rate, hop).
Duplicate groups are computed from the audio itself (identical PCM hash, or
near-identical whole-track features), never from family or match labels.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import features as F
from .provenance import check_entry, load_manifest
from .synth import SR, read_wav

NEAR_DUP_COS = 0.9
NEAR_DUP_DUR_TOL = 0.02


@dataclass
class TrackRecord:
    meta: dict
    status: str = "pending"
    reason: str = ""
    feats: dict | None = None
    peaks: list = field(default_factory=list)
    dup_group: str = ""


class Index:
    def __init__(self, manifest_path: Path, data_dir: Path, cache_dir: Path | None, delay: float = 0.0):
        self.manifest_path, self.data_dir = Path(manifest_path), Path(data_dir)
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.delay = delay
        self.lock = threading.Lock()
        self.tracks: dict[str, TrackRecord] = {}
        for e in load_manifest(self.manifest_path):
            self.tracks[e["track_id"]] = TrackRecord(meta=e, dup_group=e["track_id"])
        self.state = "empty" if not self.tracks else "pending"
        self.version = f"{F.FEATURE_VERSION}/sr{SR}/hop{F.HOP}"

    # ---- building -------------------------------------------------------
    def build(self) -> "Index":
        with self.lock:
            if self.tracks:
                self.state = "indexing"
        for tid, rec in self.tracks.items():
            with self.lock:
                rec.status = "indexing"
            if self.delay:
                time.sleep(self.delay)
            ok, reason = check_entry(rec.meta, self.data_dir)
            if not ok:
                with self.lock:
                    rec.status, rec.reason = "unavailable", reason
                continue
            try:
                feats, peaks = self._load_or_compute(rec.meta)
                with self.lock:
                    rec.feats, rec.peaks, rec.status = feats, peaks, "indexed"
            except Exception as exc:  # recorded per track; search reports it
                with self.lock:
                    rec.status, rec.reason = "failed", f"feature extraction failed: {exc}"
        self._assign_dup_groups()
        with self.lock:
            if self.tracks:
                self.state = "ready"
        return self

    def build_in_background(self) -> threading.Thread:
        th = threading.Thread(target=self.build, daemon=True)
        th.start()
        return th

    def _load_or_compute(self, meta: dict):
        key = f"{meta['content_sha256']}.{F.FEATURE_VERSION}.sr{SR}.hop{F.HOP}.npz"
        cpath = self.cache_dir / key if self.cache_dir else None
        if cpath and cpath.exists():
            z = np.load(cpath)
            return {k: z[k] for k in ("full", "upper", "active")}, z["peaks"].tolist()
        x = read_wav((self.data_dir / meta["audio_relpath"]).read_bytes())
        feats, peaks = F.features(x), F.peaks(x)
        if cpath:
            cpath.parent.mkdir(parents=True, exist_ok=True)
            tmp = cpath.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, peaks=np.array(peaks), **feats)
            tmp.replace(cpath)
        return feats, peaks

    def _assign_dup_groups(self) -> None:
        ready = [r for r in self.tracks.values() if r.status == "indexed"]
        parent = {r.meta["track_id"]: r.meta["track_id"] for r in ready}

        def find(a):
            while parent[a] != a:
                a = parent[a]
            return a

        for i, a in enumerate(ready):
            for b in ready[i + 1:]:
                if _is_duplicate(a, b):
                    parent[find(b.meta["track_id"])] = find(a.meta["track_id"])
        with self.lock:
            for r in ready:
                r.dup_group = find(r.meta["track_id"])

    # ---- reading --------------------------------------------------------
    def snapshot(self) -> dict:
        with self.lock:
            counts = {}
            for r in self.tracks.values():
                counts[r.status] = counts.get(r.status, 0) + 1
            done = sum(1 for r in self.tracks.values() if r.status in ("indexed", "unavailable", "failed"))
            return {"state": self.state, "total": len(self.tracks), "done": done, "counts": counts,
                    "index_version": self.version,
                    "tracks": {t: {"status": r.status, "reason": r.reason} for t, r in self.tracks.items()}}


def _is_duplicate(a: TrackRecord, b: TrackRecord) -> bool:
    if a.meta.get("pcm_sha256") and a.meta.get("pcm_sha256") == b.meta.get("pcm_sha256"):
        return True
    fa, fb = a.feats["full"], b.feats["full"]
    aa, ab = a.feats["active"], b.feats["active"]
    if abs(len(fa) - len(fb)) > NEAR_DUP_DUR_TOL * max(len(fa), len(fb)):
        return False
    best = -1.0
    for lag in range(-10, 11):
        x, y = fa[max(0, lag):], fb[max(0, -lag):]
        n = min(len(x), len(y))
        both = aa[max(0, lag):][:n] & ab[max(0, -lag):][:n]
        if both.sum() < 10:
            continue
        best = max(best, float(np.mean(np.sum(x[:n][both] * y[:n][both], axis=1))))
    return best >= NEAR_DUP_COS
