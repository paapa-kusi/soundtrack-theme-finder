"""Fail-closed rights checks for third-party real recordings (data/real) and existing compatibility."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from theme_finder.provenance import check_entry, load_manifest, validate

ROOT = Path(__file__).resolve().parent.parent
REAL = ROOT / "data" / "real"
DEV = ROOT / "data" / "dev"


def _real_entries():
    return {e["track_id"]: e for e in load_manifest(REAL / "manifest.jsonl")}


class RealRightsRules(unittest.TestCase):
    """Rules run against the checked manifest rows with a tiny stand-in audio file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "audio").mkdir()
        data = b"RIFF-stand-in"
        (self.dir / "audio" / "x.wav").write_bytes(data)
        self.entries = {}
        for tid, e in _real_entries().items():
            self.entries[tid] = dict(e, audio_relpath="audio/x.wav", content_sha256=hashlib.sha256(data).hexdigest())

    def tearDown(self):
        self.tmp.cleanup()

    def ok(self, e):
        return check_entry(e, self.dir)

    def test_checked_rows_pass_rules(self):
        self.assertEqual(set(self.entries), {"debra_air", "papalin_air", "debra_kanon"})
        for tid, e in self.entries.items():
            self.assertEqual(self.ok(e), (True, "ok"), tid)

    def test_cc_by_3_accepted_only_with_terms_and_transformations(self):
        e = self.entries["papalin_air"]
        self.assertEqual(e["recording_rights"], "CC-BY-3.0")
        self.assertFalse(self.ok({k: v for k, v in e.items() if k != "source_items"})[0])
        self.assertFalse(self.ok(dict(e, source_items=[{"url": "https://imslp.org/"}]))[0])
        self.assertFalse(self.ok(dict(e, transformations=" "))[0])
        self.assertFalse(self.ok(dict(e, recording_rights="CC-BY-SA-3.0"))[0])
        self.assertFalse(self.ok(dict(e, recording_rights="CC-BY-NC-3.0"))[0])

    def test_public_domain_composition_needs_territory_basis_and_arrangement(self):
        e = self.entries["debra_air"]
        self.assertFalse(self.ok({k: v for k, v in e.items() if k != "composition_public_domain"})[0])
        self.assertFalse(self.ok(dict(e, composition_public_domain={"territories": [], "basis": "old"}))[0])
        self.assertFalse(self.ok(dict(e, composition_public_domain={"territories": ["Mars"], "basis": "old"}))[0])
        self.assertFalse(self.ok(dict(e, composition_public_domain={"territories": ["worldwide"], "basis": ""}))[0])
        self.assertFalse(self.ok(dict(e, composition_public_domain="worldwide"))[0])
        self.assertFalse(self.ok({k: v for k, v in e.items() if k != "arrangement_rights"})[0])
        self.assertFalse(self.ok(dict(e, arrangement_rights="unknown"))[0])

    def test_public_domain_recording_or_arrangement_rejected(self):
        e = self.entries["debra_air"]
        self.assertFalse(self.ok(dict(e, recording_rights="public-domain"))[0])
        self.assertFalse(self.ok(dict(e, arrangement_rights="public-domain"))[0])

    def test_public_claims_need_worldwide_and_verified_status(self):
        e = self.entries["debra_kanon"]
        us_only = dict(e, composition_public_domain={"territories": ["US"], "basis": "pre-1931 publication"})
        self.assertFalse(self.ok(us_only)[0])  # public uses claimed, but PD only asserted for the US
        local_only = dict(us_only, allowed_uses=dict(e["allowed_uses"], redistribution=False, public_playback=False))
        self.assertEqual(self.ok(local_only), (True, "ok"))
        for status in (None, "pending", "unverified"):
            bad = dict(e, rights_status=status) if status else {k: v for k, v in e.items() if k != "rights_status"}
            self.assertFalse(self.ok(bad)[0], status)
        self.assertFalse(self.ok(dict(e, public_dedication_status="pending_owner_confirmation"))[0])

    def test_no_project_original_for_third_party_recording(self):
        e = self.entries["debra_air"]
        for k in ("composition_rights", "recording_rights", "arrangement_rights"):
            self.assertFalse(self.ok(dict(e, **{k: "project-original-local-demo"}))[0], k)

    def test_unknown_rights_and_bytes_rejected(self):
        e = self.entries["papalin_air"]
        self.assertFalse(self.ok(dict(e, recording_rights="unknown"))[0])
        self.assertFalse(self.ok(dict(e, content_sha256="0" * 64))[0])
        self.assertFalse(self.ok(dict(e, source_tier="streaming_rip"))[0])


class DevCompatibility(unittest.TestCase):
    def test_dev_library_still_validates(self):
        rep = validate(DEV / "manifest.jsonl", DEV)
        self.assertTrue(rep["ok"], rep)


class RealManifestShape(unittest.TestCase):
    def test_runtime_rows_hold_no_match_labels(self):
        for e in _real_entries().values():
            blob = json.dumps(e)
            for word in ("expected", "annotation", "family_id", "57.2", "73.8"):
                self.assertNotIn(word, blob, (e["track_id"], word))
        fp = _real_entries()["debra_air"]["featured_phrase"]
        self.assertEqual((fp["start_sec"], fp["end_sec"]), (9.5, 25.4))

    @unittest.skipUnless(all((REAL / "audio" / f"{t}.wav").is_file() for t in ("debra_air", "papalin_air", "debra_kanon")),
                         "prepared WAVs absent; run data/real/prepare.py")
    def test_prepared_audio_matches_manifest(self):
        rep = validate(REAL / "manifest.jsonl", REAL)
        self.assertTrue(rep["ok"], rep)


if __name__ == "__main__":
    unittest.main()
