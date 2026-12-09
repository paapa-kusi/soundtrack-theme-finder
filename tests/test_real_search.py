"""Real-recording search checks for the M2 R2 operating point (data/real/retrieval_config.json).

The query windows and score-derived repeat spans below are M1's frozen development labels
(.crew/evidence/real-pair/frozen_eval_spec.json). They live only in this test; search() never sees them.
Air/Canon are development demonstration cases seen during method choice, not a blind test.

Raw predictions: STF_RAW_OUT=<file.jsonl> python3 -m unittest tests.test_real_search
writes every full search() result (direct and true-partner-removed) for the 12 M1 windows.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from theme_finder.index import Index
from theme_finder.search import SearchRequest, comparable, load_config, search

ROOT = Path(__file__).resolve().parent.parent
REAL = ROOT / "data" / "real"
REAL_CONFIG = REAL / "retrieval_config.json"
DEV = ROOT / "data" / "dev"

# Score-derived repeat spans (both statements of each repeated phrase), per recording.
ANN = {
    "debra_air": {"A_m1_2": [(1.5, 17.4), (49.5, 65.4)], "A_m2_3": [(9.5, 25.4), (57.4, 73.3)],
                  "A_m1_3": [(1.5, 25.4), (49.5, 73.3)], "B_m8_10": [(97.3, 121.3), (193.5, 217.5)]},
    "papalin_air": {"A_m1_2": [(1.7, 17.7), (49.7, 65.7)], "A_m2_3": [(9.7, 25.7), (57.7, 73.7)],
                    "A_m1_3": [(1.7, 25.7), (49.7, 73.7)], "B_m8_10": [(97.7, 121.7), (193.7, 217.7)]},
}
# (id, query track, start, end, expected track, target phrase, expected R2 outcome from M2 report 4.3)
QUERIES = [
    ("Q1", "debra_air", 1.5, 17.4, "papalin_air", "A_m1_2", "wrong_onset_admit"),
    ("Q2", "debra_air", 9.5, 25.4, "papalin_air", "A_m2_3", "localized"),
    ("Q3", "debra_air", 1.5, 25.4, "papalin_air", "A_m1_3", "abstain"),
    ("Q4", "debra_air", 97.3, 121.3, "papalin_air", "B_m8_10", "localized"),
    ("Q5", "papalin_air", 1.7, 17.7, "debra_air", "A_m1_2", "guard_reject"),
    ("Q6", "papalin_air", 9.7, 25.7, "debra_air", "A_m2_3", "localized"),
    ("Q7", "papalin_air", 1.7, 25.7, "debra_air", "A_m1_3", "localized"),
    ("Q8", "papalin_air", 97.7, 121.7, "debra_air", "B_m8_10", "localized"),
    ("Q9", "debra_kanon", 2.4, 18.4, None, None, "abstain"),
    ("Q10", "debra_kanon", 18.4, 34.4, None, None, "abstain"),
    ("Q11", "debra_kanon", 48.0, 64.0, None, None, "abstain"),
    ("Q12", "debra_kanon", 96.0, 120.0, None, None, "abstain"),
]
ONSET_TOL, IOU_MIN = 1.5, 0.5


def iou(a0, a1, b0, b1):
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    union = max(a1, b1) - min(a0, b0)
    return inter / union if union > 0 else 0.0


def classify(res, expected_track, phrase):
    """Outcome label for one direct query, from the raw result and the test-only spans."""
    if res["status"] == "query_too_short_or_ambiguous":
        return "guard_reject", None
    if res["status"] != "matched":
        return "abstain", None
    top = res["matches"][0]
    if expected_track is None or top["track_id"] != expected_track:
        return "false_accept", None
    best = max(((abs(top["start_sec"] - a0), iou(top["start_sec"], top["end_sec"], a0, a1))
                for a0, a1 in ANN[expected_track][phrase]), key=lambda x: (x[1], -x[0]))
    ok = best[0] <= ONSET_TOL and best[1] >= IOU_MIN
    return ("localized" if ok else "wrong_onset_admit"), {"onset_err": round(best[0], 2), "iou": round(best[1], 3)}


def run_m1_windows(index, cfg):
    """All 12 direct M1 windows plus the 8 Air windows with the true partner removed."""
    rows = []
    for qid, tid, s, e, exp, ph, want in QUERIES:
        res = search(index, SearchRequest(tid, s, e), cfg)
        got, geo = classify(res, exp, ph)
        rows.append({"query_id": qid, "kind": "direct", "expected": want, "outcome": got, "geo": geo, "result": comparable(res)})
        if exp:
            loo = search(index, SearchRequest(tid, s, e, remove_track_ids=[exp]), cfg)
            rows.append({"query_id": qid + "_LOO", "kind": "true_partner_removed", "expected": "abstain",
                         "outcome": "abstain" if loo["status"] != "matched" else "false_accept", "geo": None,
                         "result": comparable(loo)})
    return rows


class GuardIsOptional(unittest.TestCase):
    """Configs without min_melodic_movement keep the earlier behaviour and output byte for byte."""

    def test_dev_config_output_unchanged_when_guard_absent_or_zero(self):
        idx = Index(DEV / "manifest.jsonl", DEV, None).build()
        base = load_config(DEV / "retrieval_config.json")
        self.assertNotIn("min_melodic_movement", base)
        zero = dict(base, min_melodic_movement=0.0)
        for tid, s, e in (("lantern_piano", 2.857, 8.571), ("lantern_piano", 0.0, 6.0), ("ember_waltz", 0.0, 6.0)):
            a, b = comparable(search(idx, SearchRequest(tid, s, e), base)), comparable(search(idx, SearchRequest(tid, s, e), zero))
            a.pop("config_hash"); b.pop("config_hash")
            self.assertEqual(a, b)
            self.assertNotIn("melodic_movement", a.get("query_info") or {})


@unittest.skipUnless(all((REAL / "audio" / f"{t}.wav").exists() for t in ("debra_air", "papalin_air", "debra_kanon")),
                     "real WAVs not prepared (python3 data/real/prepare.py)")
class RealR2OperatingPoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.index = Index(REAL / "manifest.jsonl", REAL, Path(cls.tmp.name)).build()
        cls.cfg = load_config(REAL_CONFIG)
        cls.rows = run_m1_windows(cls.index, cls.cfg)
        out = os.environ.get("STF_RAW_OUT")
        if out:
            Path(out).write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in cls.rows))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_literal_r2_config(self):
        c = self.cfg
        self.assertEqual((c["tau_abs"], c["tau_strong"], c["min_melodic_movement"], c["tau_margin"]), (0.7471, 0.818, 6.0, 0.0))

    def test_each_window_matches_m2_report(self):
        for r in self.rows:
            self.assertEqual(r["outcome"], r["expected"], r["query_id"])

    def test_counts_are_distinct(self):
        direct = [r for r in self.rows if r["kind"] == "direct" and r["query_id"] in {f"Q{i}" for i in range(1, 9)}]
        negatives = [r for r in self.rows if r["kind"] == "true_partner_removed" or r["query_id"] in ("Q9", "Q10", "Q11", "Q12")]
        self.assertEqual(sum(r["outcome"] == "localized" for r in direct), 5)
        self.assertEqual(sum(r["outcome"] == "wrong_onset_admit" for r in direct), 1)
        self.assertEqual(len(negatives), 12)
        self.assertEqual(sum(r["outcome"] == "false_accept" for r in negatives), 0)

    def test_default_phrase_lands_on_papalin_repeat(self):
        q2 = next(r for r in self.rows if r["query_id"] == "Q2")["result"]
        top = q2["matches"][0]
        self.assertEqual((q2["status"], top["track_id"], top["strength"]), ("matched", "papalin_air", "possible"))
        self.assertLessEqual(abs(top["start_sec"] - 57.7), ONSET_TOL)

    def test_short_opening_guard_reason(self):
        q5 = next(r for r in self.rows if r["query_id"] == "Q5")["result"]
        self.assertLess(q5["query_info"]["melodic_movement"], 6.0)
        self.assertEqual(q5["matches"], [])


if __name__ == "__main__":
    unittest.main()
