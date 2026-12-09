# Development library: rights and dataset card

| Field | Value |
|---|---|
| Composition | Original. Every note is in `theme_finder/library.py`, written for this project by the B1 builder agent (claude-sonnet-5-5) on 2026-12-09. No existing melody was transcribed or adapted. |
| Recording | Deterministic numpy synthesis (`theme_finder/synth.py`, `stf-synth-1`). No samples, SoundFonts, loops or third-party recordings. |
| Synthesis inputs | None beyond the code. Instruments are additive sine partials with envelopes; drums are a pitch-swept sine and differenced noise. |
| License | CC0-1.0 for composition and recording, intended by the project. Paapa should confirm this dedication before any public release. |
| Allowed uses | training, eval, redistribution, public playback and derivatives are all marked `true` in `manifest.jsonl`. |
| Source tier | `score_derived_render` for every track. There are no independent human recordings. |
| Split | `dev_val` (development only). The frozen evaluation set is held elsewhere and was never accessed by B1. |
| Labels | `annotations.jsonl` spans come from the score grid (`original_symbolic_exact`). They are single-reviewed by the builder. No second annotator. |
| Hashes | `content_sha256` (file) and `pcm_sha256` (samples) for each track in `manifest.jsonl`. The runner checks bytes against them. |
| Regenerate | `python3 -m theme_finder.library --out data/dev`. The seeds are fixed. Bytes matched on the build host, but cross-platform float differences could change hashes, so the committed WAVs are the reference. |

## Tracks and roles

| track_id | Role | What it tests |
|---|---|---|
| lantern_piano | theme, reference | Query source. C minor, 84 BPM, piano. |
| lantern_boss | theme, distinct arrangement | Same melody, 6 semitones up, 120 BPM (about 1.43x), brass, strings and drums, new accompaniment texture. |
| lantern_piano_rerelease | exact duplicate | Byte-identical copy. Must be excluded. |
| lantern_piano_remaster | near duplicate | Gain 0.8, light noise, 50 ms offset. Must be excluded. |
| harbor_lookalike | decoy | Same chords, rhythm, key, tempo and timbre as the piano theme, different melody. |
| ember_waltz | no match | Unrelated melody and harmony, 3/4. |
| clockwork_march | no match | Unrelated, with drums. |

Limits: these are synthetic renders with exact symbolic timing. They show the workflow and the abstention behaviour on designed cases. They do not show generalization to real recordings.
