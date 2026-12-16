"""Reference-side score normalisation against a fixed impostor cohort.

Some references (long sustained or dense material) score high against almost any query. For reference R and span
length L the cohort gives that reference's background distribution: the passage scores of K fixed excerpts (cropped to
L seconds) against R. A candidate's normalised score is (s - mu_R(L)) / sd_R(L). The cohort is 93 excerpts of public
domain / Creative Commons recordings (data/cohort), so the same normalisation applies to the shipped gallery and to a
private two-file compare, and nothing is learned from the library or the query.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
from . import coverhunter as ch
from .match import passage_match

ROOT = Path(__file__).resolve().parent.parent
COHORT_ID = "cohort-inst-dev-v1"
SPANS = (8, 15, 30)
_COHORT = None


def load() -> np.ndarray:
    global _COHORT
    if _COHORT is None:
        f = ROOT / "data" / "cohort" / f"{COHORT_ID}.npz"
        if not f.is_file():
            raise FileNotFoundError(f"{f} is missing: it is built locally, run scripts/fetch_audio.py inst-dev then scripts/build_cohort.py")
        _COHORT = np.load(f)["frames"].astype(np.float32)
    return _COHORT


def ids() -> list[str]:
    return [str(x) for x in np.load(ROOT / "data" / "cohort" / f"{COHORT_ID}.npz")["ids"]]


def background(R: np.ndarray, spans=SPANS, exclude=None) -> dict:
    """{str(L): [mu, sd]} for reference frames R. `exclude` (bool mask over cohort excerpts) drops cohort excerpts that
    are true partners of R; only the INST-dev calibration needs it, because the cohort is made of INST-dev recordings."""
    C = load()
    if exclude is not None:
        C = C[~np.asarray(exclude)]
    out = {}
    for L in spans:
        n = int(round(L * ch.ENC_FPS)); a = (C.shape[1] - n) // 2
        s = np.array([passage_match(c[a:a + n], R, want_path=False).score for c in C])
        out[str(L)] = [float(s.mean()), float(s.std() + 1e-6)]
    return out


def normalise(score: float, bg: dict, span_sec: float) -> float:
    xs = sorted(int(k) for k in bg)
    mu = np.interp(span_sec, xs, [bg[str(x)][0] for x in xs])
    sd = np.interp(span_sec, xs, [bg[str(x)][1] for x in xs])
    return float((score - mu) / sd)
