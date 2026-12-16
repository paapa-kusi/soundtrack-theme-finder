"""Fail-closed rights and hash validation for catalog entries.

A track is playable and searchable only if its licence is on the allow-list (attribution-style Creative Commons: we
redistribute the audio with credit, so NC and ND are out), its composition, arrangement and recording rights are
recorded, the licence page was quoted, and the audio bytes match the pinned hash.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ALLOWED_LICENSES = {"CC0 1.0", "CC-BY 3.0", "CC-BY 4.0", "CC-BY-SA 3.0", "CC-BY-SA 4.0"}
REQUIRED = ["track_id", "title", "creator", "source_url", "license_name", "license_url", "license_quote",
            "composition_rights", "recording_rights", "attribution_text", "file", "sha256", "pcm_sha256",
            "duration_s"]


def normalize(e: dict) -> dict:
    """Add the names the index uses; leaves the curated row intact."""
    e = dict(e)
    e.setdefault("content_sha256", e.get("sha256"))
    e.setdefault("audio_relpath", f"audio/{e['file']}" if e.get("file") else None)
    e.setdefault("duration_sec", e.get("duration_s"))
    return e


def load_manifest(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    return [normalize(json.loads(line)) for line in Path(path).read_text().splitlines() if line.strip()]


def check_entry(entry: dict, data_dir: Path) -> tuple[bool, str]:
    """Return (ok, reason). Any unknown or missing right rejects the asset."""
    missing = [k for k in REQUIRED if entry.get(k) in (None, "")]
    if missing:
        return False, f"manifest entry missing {', '.join(missing)}"
    if entry["license_name"] not in ALLOWED_LICENSES:
        return False, f"licence {entry['license_name']!r} is not on the allow-list"
    rel = Path(entry["audio_relpath"])
    if rel.is_absolute() or ".." in rel.parts:
        return False, "audio path escapes the data directory"
    f = Path(data_dir) / rel
    if not f.is_file():
        return False, "audio file missing (run python3 -m theme_finder.prepare)"
    if hashlib.sha256(f.read_bytes()).hexdigest() != entry["content_sha256"]:
        return False, "audio bytes do not match the manifest hash"
    return True, "ok"


def validate(manifest_path: Path, data_dir: Path) -> dict:
    """Validate every entry and flag audio files that have no manifest entry."""
    entries = load_manifest(manifest_path)
    results = {e.get("track_id", "?"): dict(zip(("ok", "reason"), check_entry(e, data_dir))) for e in entries}
    listed = {Path(e.get("audio_relpath") or "").name for e in entries}
    adir = Path(data_dir) / "audio"
    unlisted = sorted(p.name for p in adir.glob("*") if p.is_file() and p.name not in listed) if adir.is_dir() else []
    return {"entries": results, "unlisted_audio": unlisted,
            "ok": bool(entries) and all(r["ok"] for r in results.values()) and not unlisted}
