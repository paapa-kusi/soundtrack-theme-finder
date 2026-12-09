"""Fail-closed rights and provenance validation for catalog entries."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ALLOWED_LICENSES = {"CC0-1.0", "CC-BY-3.0", "CC-BY-4.0", "project-original-local-demo", "public-domain"}
PUBLIC_LICENSES = {"CC0-1.0", "CC-BY-3.0", "CC-BY-4.0", "public-domain"}
ATTRIBUTION_LICENSES = {"CC-BY-3.0", "CC-BY-4.0"}
# Project-original rights can only describe material this project made itself, never a third-party recording.
PROJECT_ORIGINAL_TIERS = {"score_derived_render", "generated_augmentation"}
# A public-domain composition must say where it is public domain. Public uses need "worldwide".
PD_TERRITORIES = {"worldwide", "US", "EU", "UK"}
REQUIRED = ["track_id", "title", "audio_relpath", "content_sha256", "pcm_sha256", "source_tier",
            "source_url_or_origin", "creator_composition", "creator_recording", "composition_rights",
            "recording_rights", "synth_or_sample_rights", "allowed_uses", "attribution_text",
            "asset_version", "rights_verified_by", "rights_verified_at", "split"]
TIERS = {"independent_human_recording", "score_derived_render", "generated_augmentation"}


def load_manifest(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def check_entry(entry: dict, data_dir: Path) -> tuple[bool, str]:
    """Return (ok, reason). Any unknown or missing right rejects the asset."""
    missing = [k for k in REQUIRED if k not in entry or entry[k] in (None, "")]
    if missing:
        return False, f"manifest entry missing {', '.join(missing)}"
    if entry["source_tier"] not in TIERS:
        return False, f"unknown source tier {entry['source_tier']!r}"
    rights_keys = ["composition_rights", "recording_rights"] + (["arrangement_rights"] if "arrangement_rights" in entry else [])
    for k in rights_keys:
        if entry[k] not in ALLOWED_LICENSES:
            return False, f"{k} {entry[k]!r} is not an allowed license"
    ok, reason = _check_rights_basis(entry, rights_keys)
    if not ok:
        return False, reason
    uses = entry["allowed_uses"]
    for k in ("local_demo_playback", "eval"):  # what this local demo needs
        if uses.get(k) is not True:
            return False, f"allowed use {k!r} not granted"
    # Fail closed on overclaiming: public uses need a confirmed public license, not a pending one.
    public_ok = (entry.get("public_dedication_status", "confirmed") == "confirmed"
                 and all(entry[k] in PUBLIC_LICENSES for k in rights_keys)
                 and (entry["composition_rights"] != "public-domain"
                      or "worldwide" in entry["composition_public_domain"]["territories"])
                 and (entry["source_tier"] != "independent_human_recording" or entry.get("rights_status") == "verified"))
    for k in ("redistribution", "public_playback"):
        if uses.get(k) is True and not public_ok:
            return False, f"allowed use {k!r} claimed without a confirmed public license"
    rel = Path(entry["audio_relpath"])
    if rel.is_absolute() or ".." in rel.parts:
        return False, "audio path escapes the data directory"
    f = data_dir / rel
    if not f.is_file():
        return False, "audio file missing"
    data = f.read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["content_sha256"]:
        return False, "audio bytes do not match the manifest hash"
    return True, "ok"


def _check_rights_basis(entry: dict, rights_keys: list[str]) -> tuple[bool, str]:
    """Rights values that need more than a license id: project-original, public domain, attribution."""
    values = {entry[k] for k in rights_keys}
    if "project-original-local-demo" in values and entry["source_tier"] not in PROJECT_ORIGINAL_TIERS:
        return False, f"project-original rights declared for a {entry['source_tier']} asset"
    for k in rights_keys:
        if k != "composition_rights" and entry[k] == "public-domain":
            return False, f"{k} 'public-domain' has no supported verification basis"
    if entry["composition_rights"] == "public-domain":
        pd = entry.get("composition_public_domain")
        terr = pd.get("territories") if isinstance(pd, dict) else None
        if not (isinstance(terr, list) and terr and all(t in PD_TERRITORIES for t in terr)
                and isinstance(pd.get("basis"), str) and pd["basis"].strip()):
            return False, "public-domain composition needs a territory assertion and basis"
        if not entry.get("arrangement_rights"):
            return False, "public-domain composition needs arrangement_rights for the arrangement performed"
    if values & ATTRIBUTION_LICENSES:
        items = entry.get("source_items")
        if not (isinstance(items, list) and items
                and all(isinstance(i, dict) and i.get("url") and i.get("terms") for i in items)):
            return False, "attribution license needs source_items with url and terms"
        if not (isinstance(entry.get("transformations"), str) and entry["transformations"].strip()):
            return False, "attribution license needs the transformations applied to the source"
    return True, "ok"


def validate(manifest_path: Path, data_dir: Path) -> dict:
    """Validate every entry and flag audio files that have no manifest entry."""
    entries = load_manifest(manifest_path)
    results = {}
    for e in entries:
        ok, reason = check_entry(e, data_dir)
        results[e.get("track_id", "?")] = {"ok": ok, "reason": reason}
    listed = {Path(e.get("audio_relpath", "")).name for e in entries}
    unlisted = sorted(p.name for p in (data_dir / "audio").glob("*") if p.is_file() and p.name not in listed) \
        if (data_dir / "audio").is_dir() else []
    return {"entries": results, "unlisted_audio": unlisted,
            "ok": bool(entries) and all(r["ok"] for r in results.values()) and not unlisted}
