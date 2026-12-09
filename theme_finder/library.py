"""Original compositions for the development library, plus their manifest,
symbolic phrase annotations and benchmark queries.

Run `python3 -m theme_finder.library --out data/dev` to regenerate. Annotations
come straight from the score (label_provenance=original_symbolic_exact,
single-reviewed by the builder) and live in separate files that the runtime
search never reads.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from .synth import SR, SYNTH_VERSION, Score, pcm_to_wav

# Theme "Lantern" in C minor: (midi, beats). First half = 8 beats.
THEME = [(72, 1), (75, 1), (79, 1.5), (77, 0.5), (75, 1), (74, 1), (72, 2),
         (70, 1), (72, 1), (74, 1), (75, 1), (74, 2), (67, 2)]
# Lookalike "Harbor": same rhythm and same chords, different melody.
LOOKALIKE = [(79, 1), (77, 1), (75, 1.5), (72, 0.5), (80, 1), (79, 1), (75, 2),
             (77, 1), (74, 1), (72, 1), (71, 1), (74, 2), (79, 2)]
CHORDS = [[48, 55, 60, 63], [44, 51, 56, 60], [41, 48, 53, 56], [43, 50, 55, 59]]  # Cm Ab Fm G
BRIDGE = [(79, 2), (80, 1), (82, 1), (84, 2), (82, 2), (80, 1), (79, 1), (77, 2), (75, 4)]
BRIDGE_CHORDS = [[51, 55, 58], [46, 50, 53], [44, 48, 51], [46, 50, 53]]  # Eb Bb Ab Bb


def _melody(s: Score, start: float, notes, inst: str, shift: int = 0, vel: float = 1.0) -> None:
    b = start
    for m, d in notes:
        s.note(b, d, m + shift, inst, vel)
        b += d


def _pad(s: Score, start: float, chords, beats_each: float, inst: str, vel: float, shift: int = 0, every: float = 2) -> None:
    for i, ch in enumerate(chords):
        for k in np.arange(0, beats_each, every):
            s.chord(start + i * beats_each + k, every, [c + shift for c in ch], inst, vel)


def lantern_piano() -> tuple[Score, float]:
    s = Score(84, 42, seed=1)
    _pad(s, 0, [CHORDS[0]], 4, "piano", 0.3)
    for start in (4, 36):
        _melody(s, start, THEME, "piano")
        _pad(s, start, CHORDS, 4, "piano", 0.3)
    _melody(s, 20, BRIDGE, "piano")
    _pad(s, 20, BRIDGE_CHORDS, 4, "piano", 0.3)
    _pad(s, 52, [CHORDS[0]], 4, "piano", 0.3, every=4)
    return s, s.seconds(56) + 1.0


def lantern_boss() -> tuple[Score, float]:
    s = Score(120, 32, seed=2)
    sh = 6  # F# minor, six semitones from the piano version
    for b in range(60):
        s.drum(b, "kick", 0.55)
        s.drum(b, "hat", 1.0)
        s.drum(b + 0.5, "hat", 0.6)
    for b in np.arange(0, 60, 0.5):
        root = 30 + sh if b < 24 or b >= 40 else 38
        s.note(b, 0.45, root + 12, "bass", 0.45)
    s.chord(0, 8, [c + sh - 12 for c in CHORDS[0]][1:], "strings", 0.25)
    riff = [(78, 0.5), (78, 0.5), (85, 1), (83, 0.5), (81, 0.5), (80, 1)] * 4
    for start in (8, 40):
        _melody(s, start, THEME, "brass", sh)
        _pad(s, start, CHORDS, 4, "strings", 0.22, shift=sh - 12, every=4)
    _melody(s, 24, riff, "brass", 0, 0.9)
    _pad(s, 24, [[38, 45, 50], [40, 47, 52], [37, 44, 49], [38, 45, 50]], 4, "strings", 0.22, every=4)
    s.chord(56, 4, [c + sh - 12 for c in CHORDS[0]][1:], "strings", 0.3)
    return s, s.seconds(60) + 1.0


def harbor_lookalike() -> tuple[Score, float]:
    s = Score(84, 31, seed=3)
    _pad(s, 0, [CHORDS[0]], 4, "piano", 0.3)
    for start in (4, 20):
        _melody(s, start, LOOKALIKE, "piano")
        _pad(s, start, CHORDS, 4, "piano", 0.3)
    _pad(s, 36, [CHORDS[0]], 4, "piano", 0.3, every=4)
    return s, s.seconds(40) + 1.0


def ember_waltz() -> tuple[Score, float]:
    s = Score(132, 27, seed=4)
    mel = [(74, 1), (78, 1), (81, 1), (83, 2), (81, 1), (79, 1), (78, 1), (76, 1), (74, 3),
           (76, 1), (78, 1), (79, 1), (81, 2), (78, 1), (76, 3), (73, 3)]
    chords = [[50, 54, 57], [47, 50, 54], [43, 47, 50], [45, 49, 52],
              [50, 54, 57], [47, 50, 54], [40, 43, 47], [45, 49, 52]]
    for start in (3, 27):
        _melody(s, start, mel, "pluck")
        for i, ch in enumerate(chords):
            s.note(start + 3 * i, 1, ch[0] - 12, "bass", 0.5)
            s.chord(start + 3 * i + 1, 1, ch, "strings", 0.12)
            s.chord(start + 3 * i + 2, 1, ch, "strings", 0.12)
    s.chord(51, 3, chords[0], "strings", 0.2)
    return s, s.seconds(54) + 1.0


def clockwork_march() -> tuple[Score, float]:
    s = Score(100, 26, seed=5)
    mel = [(76, .5), (76, .5), (79, .5), (76, .5), (83, 1), (81, 1),
           (79, .5), (78, .5), (76, .5), (74, .5), (76, 2)]
    chords = [[40, 47, 52], [36, 43, 48], [38, 45, 50], [35, 42, 47]]
    for b in range(40):
        s.drum(b, "kick", 0.4 if b % 2 else 0.6)
    for r in range(4):
        start = 4 + 8 * r
        _melody(s, start, mel, "strings", 0, 0.9)
        for i, ch in enumerate(chords):
            s.chord(start + 2 * i, 1.8, ch, "pluck", 0.25)
    return s, s.seconds(40) + 1.0


RIGHTS = {
    "source_url_or_origin": f"original:soundtrack-theme-finder/{SYNTH_VERSION}",
    "creator_composition": "Soundtrack Theme Finder project (original composition in theme_finder/library.py)",
    "creator_recording": "Soundtrack Theme Finder project (deterministic numpy render, theme_finder/synth.py)",
    # What is granted today: original project material, used locally for this demo under docs/brief.md.
    "composition_rights": "project-original-local-demo",
    "recording_rights": "project-original-local-demo",
    "synth_or_sample_rights": "original-pure-dsp-no-samples",
    "rights_basis": "Original material written and rendered for this project; the build brief (docs/brief.md) authorizes original development material for the local demo.",
    # What is NOT granted yet: the intended public CC0-1.0 dedication needs Paapa's confirmation.
    "intended_public_license": "CC0-1.0",
    "public_dedication_status": "pending_owner_confirmation",
    "allowed_uses": {"local_demo_playback": True, "eval": True, "training": True, "derivatives": True,
                     "redistribution": False, "public_playback": False},
    "attribution_text": "Original demo composition and synthetic render by the Soundtrack Theme Finder project. Local demo use; public CC0-1.0 dedication pending owner confirmation.",
    "asset_version": "1.0.0",
    "rights_verified_by": "b1-slice (builder; self-authored original material, single review); public status corrected by b2-slice",
    "rights_verified_at": "2026-12-09",
}

# Catalog curation for the UI's opening selection: the first statement of each track's main melody,
# read from the score above. Retrieval never reads it (theme_finder/search.py has no access to it).
FEATURED = {
    "lantern_piano": (2.857, 8.571), "lantern_piano_rerelease": (2.857, 8.571), "lantern_piano_remaster": (2.907, 8.621),
    "lantern_boss": (4.0, 8.0), "harbor_lookalike": (2.857, 8.571), "ember_waltz": (1.364, 6.818), "clockwork_march": (2.4, 7.2),
}
FEATURED_BASIS = "first statement of the main melody, from the score (catalog curation for the opening selection; not used by search)"

# track_id, title, family, role, near-dup group, instrumentation note
TRACKS = [
    ("lantern_piano", "Lantern Walk (quiet piano)", "fam_lantern", "theme_arrangement", "ndg_lantern_piano", "piano, C minor, 84 BPM"),
    ("lantern_boss", "Lantern Siege (boss arrangement)", "fam_lantern", "theme_arrangement", "ndg_lantern_boss", "brass, strings, drums, F# minor, 120 BPM"),
    ("lantern_piano_rerelease", "Lantern Walk (re-release)", "fam_lantern", "exact_duplicate", "ndg_lantern_piano", "byte-identical copy of lantern_piano"),
    ("lantern_piano_remaster", "Lantern Walk (remaster)", "fam_lantern", "near_duplicate", "ndg_lantern_piano", "lantern_piano with gain, noise and 50 ms offset"),
    ("harbor_lookalike", "Harbor Lights", "fam_harbor", "lookalike_decoy", "ndg_harbor", "piano, same chords and rhythm as Lantern, different melody"),
    ("ember_waltz", "Ember Waltz", "fam_ember", "no_match", "ndg_ember", "music box, strings, D major, 3/4, 132 BPM"),
    ("clockwork_march", "Clockwork March", "fam_clockwork", "no_match", "ndg_clockwork", "strings, pluck, kick, E minor, 100 BPM"),
]

SPB_PIANO, SPB_BOSS = 60 / 84, 60 / 120
REMASTER_OFFSET = 0.05


def _span(beat0: float, beat1: float, spb: float, off: float = 0.0) -> tuple[float, float]:
    return round(beat0 * spb + off, 3), round(beat1 * spb + off, 3)


def annotations() -> list[dict]:
    rows = []
    piano_spans = [_span(4, 12, SPB_PIANO), _span(36, 44, SPB_PIANO)]
    for tid, off in (("lantern_piano", 0.0), ("lantern_piano_rerelease", 0.0), ("lantern_piano_remaster", REMASTER_OFFSET)):
        for k, (a, b) in enumerate(piano_spans):
            rows.append({"track_id": tid, "start_sec": round(a + off, 3), "end_sec": round(b + off, 3),
                         "occurrence_type": "reference_piano", "key_shift_semitones_from_ref": 0, "tempo_ratio_from_ref": 1.0})
    for a, b in (_span(8, 16, SPB_BOSS), _span(40, 48, SPB_BOSS)):
        rows.append({"track_id": "lantern_boss", "start_sec": a, "end_sec": b,
                     "occurrence_type": "reorchestrated_transposed_tempo", "key_shift_semitones_from_ref": 6,
                     "tempo_ratio_from_ref": round(84 / 120, 3)})
    for i, r in enumerate(rows):
        r.update({"span_id": f"sp_{i + 1:03d}", "family_id": "fam_lantern", "phrase": "lantern_theme_first_half",
                  "match_validity": "primary_valid", "label_provenance": "original_symbolic_exact",
                  "annotator_ids": ["score_grid_v1"], "review": "single-reviewed (builder); no second annotator"})
    return rows


def queries() -> list[dict]:
    p0, p1 = _span(4, 12, SPB_PIANO)
    return [
        {"query_id": "q01_piano_to_boss", "query_track_id": "lantern_piano", "start_sec": p0, "end_sec": p1,
         "expected_outcome": "match", "expected_track_ids": ["lantern_boss"],
         "difficulty_slices": ["key_shift_+6", "tempo_x1.43", "instrument_piano_to_brass"],
         "negative_trap_track_ids": ["harbor_lookalike"], "remove_track_ids": []},
        {"query_id": "q02_boss_to_piano", "query_track_id": "lantern_boss", "start_sec": 4.0, "end_sec": 8.0,
         "expected_outcome": "match", "expected_track_ids": ["lantern_piano", "lantern_piano_rerelease", "lantern_piano_remaster"],
         "difficulty_slices": ["key_shift_-6", "tempo_x0.70", "instrument_brass_to_piano", "drums_in_query"],
         "negative_trap_track_ids": ["harbor_lookalike"], "remove_track_ids": []},
        {"query_id": "q03_lookalike_true_removed", "query_track_id": "lantern_piano", "start_sec": p0, "end_sec": p1,
         "expected_outcome": "no_match", "expected_track_ids": [],
         "difficulty_slices": ["lookalike_decoy", "true_match_removed"],
         "negative_trap_track_ids": ["harbor_lookalike"], "remove_track_ids": ["lantern_boss"]},
        {"query_id": "q04_lookalike_query", "query_track_id": "harbor_lookalike", "start_sec": p0, "end_sec": p1,
         "expected_outcome": "no_match", "expected_track_ids": [],
         "difficulty_slices": ["lookalike_decoy", "shared_harmony_and_rhythm"],
         "negative_trap_track_ids": ["lantern_piano", "lantern_boss"], "remove_track_ids": []},
        {"query_id": "q05_waltz_no_match", "query_track_id": "ember_waltz", "start_sec": 1.364, "end_sec": 6.818,
         "expected_outcome": "no_match", "expected_track_ids": [], "difficulty_slices": ["no_match"],
         "negative_trap_track_ids": [], "remove_track_ids": []},
        {"query_id": "q06_march_no_match", "query_track_id": "clockwork_march", "start_sec": 2.4, "end_sec": 7.2,
         "expected_outcome": "no_match", "expected_track_ids": [], "difficulty_slices": ["no_match", "drums_in_query"],
         "negative_trap_track_ids": [], "remove_track_ids": []},
        {"query_id": "q07_bridge_only_in_duplicates", "query_track_id": "lantern_piano",
         "start_sec": round(20 * SPB_PIANO, 3), "end_sec": round(28 * SPB_PIANO, 3),
         "expected_outcome": "no_match", "expected_track_ids": [],
         "difficulty_slices": ["phrase_only_in_excluded_duplicates"],
         "negative_trap_track_ids": ["lantern_piano_rerelease", "lantern_piano_remaster"], "remove_track_ids": []},
        # B2 hard negative (V1 review counterexample): the former UI opening crop, 0-6 s, is mostly the
        # chord intro that Harbor Lights shares, plus the first half of the melody. Harbor must never be
        # admitted. Lantern Siege may be admitted but is not required, so abstaining also passes.
        {"query_id": "q08_mixed_intro_crop", "query_track_id": "lantern_piano", "start_sec": 0.0, "end_sec": 6.0,
         "expected_outcome": "no_false_accept", "expected_track_ids": ["lantern_boss"],
         "difficulty_slices": ["lookalike_decoy", "mixed_intro_and_theme", "former_default_selection"],
         "negative_trap_track_ids": ["harbor_lookalike"], "remove_track_ids": []},
    ]


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build(out: Path) -> None:
    (out / "audio").mkdir(parents=True, exist_ok=True)
    rendered: dict[str, bytes] = {}
    for fn in (lantern_piano, lantern_boss, harbor_lookalike, ember_waltz, clockwork_march):
        s, dur = fn()
        rendered[fn.__name__] = s.to_wav_bytes(dur)
    rendered["lantern_piano_rerelease"] = rendered["lantern_piano"]
    from .synth import read_wav
    x = read_wav(rendered["lantern_piano"])
    rng = np.random.default_rng(6)
    y = np.concatenate([np.zeros(int(REMASTER_OFFSET * SR)), x * 0.8]) + rng.standard_normal(len(x) + int(REMASTER_OFFSET * SR)) * 0.002
    rendered["lantern_piano_remaster"] = pcm_to_wav(np.round(np.clip(y, -1, 1) * 32767).astype("<i2"))

    manifest = []
    for tid, title, fam, role, ndg, inst in TRACKS:
        data = rendered[tid]
        (out / "audio" / f"{tid}.wav").write_bytes(data)
        pcm = data[44:]
        manifest.append({"track_id": tid, "title": title, "audio_relpath": f"audio/{tid}.wav",
                         "duration_sec": round(len(pcm) / 2 / SR, 3), "sample_rate_hz": SR,
                         "family_id": fam, "performer_or_pipeline_id": SYNTH_VERSION, "split": "dev_val",
                         "source_tier": "score_derived_render", "track_role": role, "instrumentation": inst,
                         "near_dup_group_id": ndg, "content_sha256": sha256(data), "pcm_sha256": sha256(pcm),
                         "featured_phrase": {"start_sec": FEATURED[tid][0], "end_sec": FEATURED[tid][1], "basis": FEATURED_BASIS},
                         **RIGHTS})
    _jsonl(out / "manifest.jsonl", manifest)
    _jsonl(out / "annotations.jsonl", annotations())
    _jsonl(out / "queries.jsonl", queries())


def _jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/dev")
    build(Path(ap.parse_args().out))
