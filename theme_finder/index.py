"""On-disk feature index with per-track status: pending|indexing|indexed|unavailable|failed.

Publication is atomic. While the index is being prepared, every published record
stays pending/indexing, so search reports "indexing" and never ranks a partly
prepared catalog. Features are computed into private records, duplicate groups
are assigned over the whole prepared set, and only then is the complete record
map swapped in under the lock together with state "ready". Preparation progress
(``prep``) and playability (``playable``) are tracked separately for status and
playback, so a recording whose source audio checked out can play before search
is available.

Features are cached by (content sha256, FEATURE_VERSION, sample rate, hop).
Duplicate groups are computed from the audio itself (identical PCM hash, or
near-identical whole-track features), never from family or match labels.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import features as F
from .provenance import check_entry, load_manifest
from . import coverhunter as ch
from . import cohort as CO
from .audio import SR, read_wav, to_16k

NEAR_DUP_COS = 0.9
NEAR_DUP_DUR_TOL = 0.02


@dataclass
class TrackRecord:
    meta: dict
    status: str = "pending"
    reason: str = ""
    feats: dict | None = None
    bg: dict | None = None             # cohort background per span length {str(L): [mu, sd]}
    frames: np.ndarray | None = None   # encoder frames (T, 128) at ch.ENC_FPS; None until the model has seen the audio
    peaks: list = field(default_factory=list)
    dup_group: str = ""
    prep: str = "pending"      # pending|indexing|prepared|indexed|unavailable|failed (progress only)
    playable: bool = False     # source audio passed its provenance/hash check


class Index:
    def __init__(self, manifest_path: Path, data_dir: Path, cache_dir: Path | None, delay: float = 0.0,
                 frames_dir: Path | None = None):
        self.manifest_path, self.data_dir = Path(manifest_path), Path(data_dir)
        # read-only frames shipped next to the library (derived from its audio); the model is then not needed to search it
        self.frames_dir = Path(frames_dir) if frames_dir else self.data_dir / "frames"
        self._sess = None
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.delay = delay
        self.lock = threading.Lock()
        self.tracks: dict[str, TrackRecord] = {}
        for e in load_manifest(self.manifest_path):
            self.tracks[e["track_id"]] = TrackRecord(meta=e, dup_group=e["track_id"])
        self.state = "empty" if not self.tracks else "pending"
        self.phase = "features" if self.tracks else "ready"
        self.version = f"{ch.ENCODER_TAG}/{F.FEATURE_VERSION}/sr{SR}"

    # ---- building -------------------------------------------------------
    def build(self) -> "Index":
        with self.lock:
            if self.tracks:
                self.state = "indexing"
                for rec in self.tracks.values():
                    rec.status = "indexing"  # published status: not searchable until publication
            visible = dict(self.tracks)
        staged: dict[str, TrackRecord] = {}
        for tid, rec in visible.items():
            with self.lock:
                rec.prep = "indexing"
            if self.delay:
                time.sleep(self.delay)
            new = TrackRecord(meta=rec.meta, dup_group=tid)
            ok, reason = check_entry(rec.meta, self.data_dir)
            if not ok:
                new.status = new.prep = "unavailable"
                new.reason = reason
                with self.lock:
                    rec.prep, rec.reason = "unavailable", reason
                staged[tid] = new
                continue
            with self.lock:
                rec.playable = new.playable = True
            try:
                feats, peaks, frames = self._load_or_compute(rec.meta)
                new.feats, new.peaks, new.frames = feats, peaks, frames
                if frames is not None:
                    new.bg = self._background(rec.meta, frames)
                if frames is None:
                    new.status = new.prep = "needs_model"
                    new.reason = "the matching model is not installed (run scripts/fetch_model.py once)"
                else:
                    new.status = new.prep = "indexed"
                with self.lock:
                    rec.peaks, rec.prep = peaks, ("prepared" if frames is not None else "needs_model")
                    rec.reason = new.reason
            except Exception as exc:  # recorded per track; search reports it
                new.status = new.prep = "failed"
                new.reason = f"feature extraction failed: {exc}"
                with self.lock:
                    rec.prep, rec.reason = "failed", new.reason
            staged[tid] = new
        with self.lock:
            self.phase = "duplicates"
        _assign_dup_groups(list(staged.values()))
        with self.lock:  # one swap: records, duplicate groups and readiness become visible together
            self.tracks = staged
            self.phase = "ready"
            if self.tracks:
                self.state = "ready"
        return self

    def build_in_background(self) -> threading.Thread:
        th = threading.Thread(target=self.build, daemon=True)
        th.start()
        return th

    def _session(self):
        if self._sess is None and ch.available():
            self._sess = ch.session(threads=2)
        return self._sess

    def _frames(self, meta: dict, x22: np.ndarray):
        key = f"{meta['content_sha256']}.{ch.ENCODER_TAG}.frames.npy"
        for d in (self.frames_dir, self.cache_dir):
            if d and (Path(d) / key).exists():
                return np.load(Path(d) / key).astype(np.float32)
        sess = self._session()
        if sess is None:
            return None
        H = ch.encode(sess, to_16k(x22)).astype(np.float16).astype(np.float32)   # same values whether computed now or read back from the cache
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_dir / (key + ".tmp.npy")
            np.save(tmp, H.astype(np.float16)); tmp.replace(self.cache_dir / key)
        return H

    def _background(self, meta: dict, frames: np.ndarray) -> dict:
        key = f"{meta['content_sha256']}.{ch.ENCODER_TAG}.{CO.COHORT_ID}.bg.json"
        for d in (self.frames_dir, self.cache_dir):
            if d and (Path(d) / key).exists():
                return json.loads((Path(d) / key).read_text())
        bg = CO.background(frames)
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / key).write_text(json.dumps(bg))
        return bg

    def _load_or_compute(self, meta: dict):
        key = f"{meta['content_sha256']}.{F.FEATURE_VERSION}.sr{SR}.hop{F.HOP}.npz"
        cpath = self.cache_dir / key if self.cache_dir else None
        x = read_wav((self.data_dir / meta["audio_relpath"]).read_bytes())
        if cpath and cpath.exists():
            z = np.load(cpath)
            feats, peaks = {k: z[k] for k in ("full", "upper", "active")}, z["peaks"].tolist()
        else:
            feats, peaks = F.features(x), F.peaks(x)
            if cpath:
                cpath.parent.mkdir(parents=True, exist_ok=True)
                tmp = cpath.with_suffix(".tmp.npz")
                np.savez_compressed(tmp, peaks=np.array(peaks), **feats)
                tmp.replace(cpath)
        return feats, peaks, self._frames(meta, x)

    # ---- reading --------------------------------------------------------
    def snapshot(self) -> dict:
        """Progress view. ``searchable`` is true only once the complete index is published."""
        with self.lock:
            counts = {}
            for r in self.tracks.values():
                counts[r.prep] = counts.get(r.prep, 0) + 1
            done = sum(1 for r in self.tracks.values() if r.prep in ("prepared", "indexed", "unavailable", "failed"))
            return {"state": self.state, "searchable": self.state == "ready", "phase": self.phase,
                    "total": len(self.tracks), "done": done, "counts": counts,
                    "index_version": self.version,
                    "tracks": {t: {"status": r.prep, "searchable": r.status == "indexed", "playable": r.playable,
                                   "reason": r.reason} for t, r in self.tracks.items()}}


def _assign_dup_groups(records: list[TrackRecord]) -> None:
    """Union-find over the complete prepared set; records are private until publication."""
    ready = [r for r in records if r.status == "indexed"]
    parent = {r.meta["track_id"]: r.meta["track_id"] for r in ready}

    def find(a):
        while parent[a] != a:
            a = parent[a]
        return a

    for i, a in enumerate(ready):
        for b in ready[i + 1:]:
            if _is_duplicate(a, b):
                parent[find(b.meta["track_id"])] = find(a.meta["track_id"])
    for r in ready:
        r.dup_group = find(r.meta["track_id"])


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
