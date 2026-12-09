import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from theme_finder.align import subsequence_dtw
from theme_finder.index import Index
from theme_finder.library import RIGHTS
from theme_finder.provenance import check_entry
from theme_finder.search import SearchRequest, load_config, search
from theme_finder.synth import SR, pcm_to_wav, read_wav

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "dev"
CFG = load_config()


def _entry(tid: str, data: bytes) -> dict:
    return {"track_id": tid, "title": tid, "audio_relpath": f"audio/{tid}.wav", "duration_sec": round((len(data) - 44) / 2 / SR, 3),
            "content_sha256": hashlib.sha256(data).hexdigest(), "pcm_sha256": hashlib.sha256(data[44:]).hexdigest(),
            "source_tier": "generated_augmentation", "split": "dev_val", **RIGHTS}


def _catalog(tmp: Path, tracks: dict[str, bytes]) -> Index:
    (tmp / "audio").mkdir(parents=True, exist_ok=True)
    rows = []
    for tid, data in tracks.items():
        (tmp / "audio" / f"{tid}.wav").write_bytes(data)
        rows.append(_entry(tid, data))
    (tmp / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return Index(tmp / "manifest.jsonl", tmp, None)


def _wav(x: np.ndarray) -> bytes:
    return pcm_to_wav(np.round(np.clip(x, -1, 1) * 32767).astype("<i2"))


class DTWTests(unittest.TestCase):
    def test_normalisation_is_path_independent(self):
        # constant cost c: every legal path must give mean cost exactly c, whatever its steps.
        C = np.full((1, 20, 60), 0.3)
        self.assertAlmostEqual(subsequence_dtw(C).cost, 0.3, places=9)

    def test_recovers_planted_diagonal_with_tempo_change(self):
        rng = np.random.default_rng(0)
        C = rng.uniform(0.4, 0.6, size=(1, 20, 80))
        cols = 30 + np.round(np.arange(20) * 1.5).astype(int)  # target 1.5x longer
        C[0, np.arange(20), cols] = 0.0
        al = subsequence_dtw(C)
        self.assertLessEqual(abs(al.start - 30), 1)
        self.assertLessEqual(abs(al.end - cols[-1]), 1)


class ShiftedStretchedRecovery(unittest.TestCase):
    """R1 8.2.3: a known clip shifted by +3 semitones and sped up must be recovered."""

    def test_pitch_and_tempo_shift(self):
        piano = read_wav((DATA / "audio" / "lantern_piano.wav").read_bytes())
        filler = read_wav((DATA / "audio" / "ember_waltz.wav").read_bytes())[: 8 * SR]
        a, b = 2.857, 8.571
        seg = piano[int(a * SR): int(b * SR)]
        f = 2 ** (3 / 12)  # resampling raises pitch 3 semitones and shortens by f
        pos = np.arange(0, len(seg) - 1, f)
        shifted = np.interp(pos, np.arange(len(seg)), seg)
        target = np.concatenate([filler, shifted * 0.9, filler[: 3 * SR]])
        tmp = Path(tempfile.mkdtemp())
        try:
            idx = _catalog(tmp, {"query": _wav(piano), "target": _wav(target)}).build()
            r = search(idx, SearchRequest("query", a, b), CFG)
            c = r["candidates"][0]
            true0, true1 = 8.0, 8.0 + len(shifted) / SR
            inter = max(0, min(c["end_sec"], true1) - max(c["start_sec"], true0))
            iou = inter / (max(c["end_sec"], true1) - min(c["start_sec"], true0))
            self.assertEqual(c["transposition_semitones"], 3)
            self.assertGreaterEqual(iou, 0.7, c)
            self.assertEqual(r["status"], "matched")
        finally:
            shutil.rmtree(tmp)


class StatusTaxonomy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_empty_index(self):
        (self.tmp / "manifest.jsonl").write_text("")
        idx = Index(self.tmp / "manifest.jsonl", self.tmp, None).build()
        self.assertEqual(search(idx, SearchRequest("x", 0, 5), CFG)["status"], "index_empty")

    def test_in_progress_missing_failed_and_invalid(self):
        shutil.copytree(DATA, self.tmp / "d")
        d = self.tmp / "d"
        idx = Index(d / "manifest.jsonl", d, None)
        self.assertEqual(search(idx, SearchRequest("lantern_piano", 2.9, 8.6), CFG)["status"], "indexing")
        (d / "audio" / "ember_waltz.wav").unlink()
        idx.build()
        self.assertEqual(search(idx, SearchRequest("ember_waltz", 1, 6), CFG)["status"], "unavailable")
        self.assertEqual(search(idx, SearchRequest("nope", 1, 6), CFG)["status"], "not_indexed")
        self.assertEqual(search(idx, SearchRequest("lantern_piano", 9, 8), CFG)["status"], "invalid_query")
        self.assertEqual(search(idx, SearchRequest("lantern_piano", 3, 4), CFG)["status"], "query_too_short_or_ambiguous")
        failed = search(idx, SearchRequest("lantern_piano", 2.9, 8.6), CFG, fault="search")
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["error_id"])
        ok = search(idx, SearchRequest("lantern_piano", 2.9, 8.6), CFG)
        self.assertIn("ember_waltz", [u["track_id"] for u in ok["unavailable"]])

    def test_partial_index_publishes_nothing_until_duplicates_are_resolved(self):
        """V2 regression: mid-build, no default search may rank a copy (or anything) before publication."""
        import time
        idx = Index(DATA / "manifest.jsonl", DATA, self.tmp / "cache", delay=0.25)
        th = idx.build_in_background()
        snap = idx.snapshot()
        for _ in range(400):
            snap = idx.snapshot()
            if snap["state"] == "indexing" and snap["done"] >= 4:
                break
            time.sleep(0.02)
        req = SearchRequest("lantern_piano", 2.9, 8.6)
        mid = search(idx, req, CFG)
        self.assertEqual(snap["state"], "indexing")
        self.assertGreaterEqual(snap["done"], 4)
        self.assertFalse(snap["searchable"])
        self.assertEqual(mid["status"], "indexing")
        self.assertEqual(mid["candidates"], [])
        self.assertTrue(snap["tracks"]["lantern_piano"]["playable"])
        th.join(60)
        self.assertTrue(idx.snapshot()["searchable"])
        done = search(idx, req, CFG)
        self.assertEqual(done["matches"][0]["track_id"], "lantern_boss")
        self.assertFalse({"lantern_piano_rerelease", "lantern_piano_remaster"} & {c["track_id"] for c in done["candidates"]})

    def test_silence_is_not_searchable(self):
        idx = _catalog(self.tmp, {"quiet": _wav(np.zeros(10 * SR)), "other": (DATA / "audio" / "ember_waltz.wav").read_bytes()}).build()
        self.assertEqual(search(idx, SearchRequest("quiet", 1, 7), CFG)["status"], "query_too_short_or_ambiguous")


class Provenance(unittest.TestCase):
    def test_rejects_unknown_rights_and_hash_mismatch(self):
        e = json.loads((DATA / "manifest.jsonl").read_text().splitlines()[0])
        self.assertEqual(check_entry(e, DATA), (True, "ok"))
        self.assertFalse(check_entry(dict(e, recording_rights="unknown"), DATA)[0])
        self.assertFalse(check_entry(dict(e, content_sha256="0" * 64), DATA)[0])
        self.assertFalse(check_entry(dict(e, allowed_uses=dict(e["allowed_uses"], local_demo_playback=False)), DATA)[0])
        # a pending public dedication must not be presented as public permission
        self.assertFalse(check_entry(dict(e, allowed_uses=dict(e["allowed_uses"], public_playback=True)), DATA)[0])
        self.assertFalse(check_entry(dict(e, audio_relpath="../../etc/passwd"), DATA)[0])
        self.assertFalse(check_entry({k: v for k, v in e.items() if k != "creator_recording"}, DATA)[0])


class Determinism(unittest.TestCase):
    def test_same_request_same_answer(self):
        idx = Index(DATA / "manifest.jsonl", DATA, None).build()
        a = search(idx, SearchRequest("lantern_piano", 2.857, 8.571), CFG)
        b = search(idx, SearchRequest("lantern_piano", 2.857, 8.571), CFG)
        a.pop("elapsed_ms"), b.pop("elapsed_ms")
        self.assertEqual(a, b)



class DevRegressions(unittest.TestCase):
    """B2 regressions from the V1 review, on the development library only."""

    @classmethod
    def setUpClass(cls):
        cls.idx = Index(DATA / "manifest.jsonl", DATA, None).build()

    def test_reverse_eligibility_collapses_copies_before_scoring(self):
        r = search(self.idx, SearchRequest("lantern_boss", 4.0, 8.0), CFG)
        elig = [c["track_id"] for c in r["candidates"]]
        self.assertIn("lantern_piano", elig)  # canonical original may match
        self.assertFalse({"lantern_piano_rerelease", "lantern_piano_remaster"} & set(elig))
        self.assertEqual(r["matches"][0]["track_id"], "lantern_piano")
        self.assertEqual(sorted(r["matches"][0]["duplicates"]), ["lantern_piano_remaster", "lantern_piano_rerelease"])

    def test_query_copies_never_eligible_and_arrangements_stay_searchable(self):
        for q in ("lantern_piano", "lantern_piano_remaster", "lantern_piano_rerelease"):
            r = search(self.idx, SearchRequest(q, 2.9, 8.6), CFG)
            elig = {c["track_id"] for c in r["candidates"]}
            self.assertFalse(elig & {"lantern_piano", "lantern_piano_remaster", "lantern_piano_rerelease"}, q)
            self.assertIn("lantern_boss", elig, q)

    def test_include_duplicates_opt_in_still_ranks_copies(self):
        r = search(self.idx, SearchRequest("lantern_boss", 4.0, 8.0, include_duplicates=True), CFG)
        self.assertTrue({"lantern_piano_rerelease", "lantern_piano_remaster"} <= {c["track_id"] for c in r["candidates"]})

    def test_mixed_intro_crop_rejects_decoy(self):
        r = search(self.idx, SearchRequest("lantern_piano", 0.0, 6.0), CFG)
        harbor = [c for c in r["candidates"] if c["track_id"] == "harbor_lookalike"]
        self.assertTrue(harbor and not harbor[0]["admitted"])
        self.assertNotIn("harbor_lookalike", [m["track_id"] for m in r["matches"]])


if __name__ == "__main__":
    unittest.main()
