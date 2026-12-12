# Soundtrack Theme Finder

A local listening app. Pick a short passage (8 to 30 s) from one soundtrack and it looks for where that musical theme comes back in other tracks, then plays both moments side by side (A/B) with two waveforms, the key shift in semitones, the tempo ratio and a confidence band. You can also drop in two of your own audio files (MP3 or WAV); they are compared on your machine and never uploaded.

Status: working research prototype on a local branch. Nothing is deployed or pushed. See [Known limits](#known-limits) before trusting any single answer.

## Quick start (CPU only, no account, key or GPU)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt                       # numpy, scipy, onnxruntime
# 1. the 24 gallery WAVs are not in git; copy them from a prepared source dir (sha256-checked)
python3 -m theme_finder.prepare --source-dir /path/to/library
# 2. one-time model fetch (needed only for Drop Your Own; the gallery ships precomputed frames)
pip install torch pyyaml gdown                        # export-time only
python3 scripts/fetch_model.py                        # writes models/coverhunter.onnx (11.7 MB), checks a golden output
# 3. run
python3 -m theme_finder.server --port 8765            # open http://127.0.0.1:8765
python3 -m theme_finder.cli validate                  # rights/provenance check of the gallery manifest
python3 -m theme_finder.cli eval --out runs/gallery   # same retrieval path the app uses, on annotated pairs
```

Runtime needs: Python 3.11+, numpy, scipy, onnxruntime. Browser tests additionally need Node and Playwright (`tests/browser/`).

## How it works

1. 16 kHz mono audio -> constant-Q spectrogram (NumPy) -> CoverHunter conformer encoder (ONNX, zero-shot, no training here) -> one 128-d vector per 0.48 s.
2. A query passage is cut from the query track's own frames and matched against every other track with a subsequence DTW (`theme_finder/match.py`), which returns where it starts and ends and the alignment path.
3. Scores are z-normalised per reference track against a fixed cohort of 93 public-domain / CC excerpts (`data/cohort/`), because some references score high against everything. Thresholds per span length live in `data/soundtrack/retrieval_config.json` and come from the INST-dev set (`bench/calibrate.py`).
4. Key shift comes from pitch-class features along the alignment path; tempo ratio is query length over aligned length.

The app and the CLI benchmarks call the same functions; there are no hard-coded answers.

## Results (all numbers from the code in this repo; commands and commit SHAs in `bench/results/test-runs.log`)

Protocol, pinned before scoring: [`bench/PROTOCOL.md`](bench/PROTOCOL.md) (addenda A to C record every change and when it was made relative to test results).

**Covers80** (80 songs x 2 versions, 160 real recordings; split by song into 40 val / 40 test, seed 20261211). Local evaluation only: it is commercial music and is not in this repository or any bundle. Thresholds always from val. 80 test recordings.

| Method (test) | MAP | P@1 | mean rank of true partner | FPR at val tau | TPR |
|---|---|---|---|---|---|
| DSP: CENS + subsequence DTW | 0.316 | 0.225 | 22.2 | 0.062 | 0.000 |
| DSP: CENS + Qmax (Serra-style) | 0.588 | 0.537 | 12.7 | 0.050 | 0.450 |
| CoverHunter whole-track embedding | 0.949 | 0.938 | 2.3 | 0.075 | 0.825 |
| CoverHunter frame DTW | 0.944 | 0.912 | 2.7 | 0.075 | 0.775 |
| 30 s excerpt queries, DSP Qmax | 0.479 | 0.413 | | 0.046 | 0.260 |
| 30 s excerpt queries, CoverHunter slice + passage DTW (val tau 0.60) | 0.899 | 0.875 | 3.0 | 0.133 | 0.792 |
| **Shipped recipe**: slice + passage DTW + cohort z (tau 2.07 from INST-dev, not Covers80) | 0.898 | 0.867 | 2.8 | 0.125 | 0.800 |

Paired bootstrap, CoverHunter whole vs DSP Qmax: delta MAP +0.361, 95% CI [0.228, 0.500]. The val-chosen thresholds did not hold their 5% false-positive target on test (7.5% to 15%); this is reported, not tuned away.

**INST** (instrumental recordings of the same work by different performers/arrangers; Wikimedia Commons PD/CC; 22 families, split by family 11 dev / 11 test; 15 s excerpt queries; test = 37 recordings, 99 positive and 111 negative queries):

| Engine (test) | P@1 | MAP | FPR | TPR | Note |
|---|---|---|---|---|---|
| Chroma Qmax (CENS) | 0.727 | 0.669 | 0.000 | 0.192 | dev tau |
| Frame slice, raw | 0.909 | 0.851 | 0.000 | 0.364 | dev tau 0.73 |
| Shipped recipe, first run (tau 2.01) | 0.909 | 0.841 | **0.514** | 0.889 | **failed**: threshold did not transfer |
| Shipped recipe, corrected (tau 3.40) | 0.909 | 0.841 | 0.117 | 0.768 | **non-blind second look**, see below |

What happened: the cohort is made of INST-dev recordings, so dev references saw their own family in their background and the dev threshold came out too low. The leak was found and confirmed on dev data only (tau 2.01 -> 3.40), documented in PROTOCOL Addendum C, then INST-test was re-scored. That second number was seen after the first, so it is not a clean held-out result. Even corrected, FPR 11.7% is above the 5% target. The normalisation did not improve ranking on test (MAP 0.841 vs 0.851 raw); it trades recall for abstention at a different operating point.

**Gallery** (the 24 CC-licensed game-style tracks in `data/soundtrack/`; 25 annotated pairs, 40 negative queries; **development data: nothing was tuned on it, but we looked at it while building, so it is not a held-out result**):

| Check | Result |
|---|---|
| Positives where the top admitted match is in the right family | 13 of 25 (several queries are listed once per target track) |
| Positives with the right track and span (start within 1 s of annotation) | 9 of 25 |
| False accepts: family-removed queries and queries from the 6 lookalike tracks | 5 of 40 |
| Median search time | about 150 ms |

With the first, leaky calibration (tau 2.0) the same gallery had 29 of 40 false accepts; the corrected thresholds give 5 of 40. Span accuracy is only meaningful on pairs 1 and 2, whose spans come from MIDI scores; the others are single-reviewed and machine-assisted (creator-disclosed lineage plus chroma alignment). No human listening review was done.

## Known limits

- The neural engine was trained on pop covers (SHS100K). On synth, chiptune and orchestral renderings of the same theme it is much weaker than on Covers80, and its embeddings of unrelated game tracks are often 0.7 to 0.99 similar. Lookalike hubs such as `broken_kingdom_piano` still pull matches from `better_world_orig` in some queries.
- Operating points are loose: measured false-positive rates at the shipped thresholds were 11.7% (INST-test), 12.5% (Covers80 test windows) and 12.5% (gallery negatives) against a 5% design target. Treat "Possible" matches as leads, not answers, and use A/B to judge by ear.
- Thresholds come from small calibration sets (INST-dev: 93 negative excerpts per span).
- Cost on a quiet i9-9880H (load about 4, one thread): encoding takes about 0.9 CPU-seconds per audio minute (60 s synthetic-noise clip, `theme_finder.coverhunter.encode`); one 15 s passage search against a 4 minute reference takes about 0.01 CPU-seconds. Earlier Covers80 timings of 2.1 to 3.0 s per minute were taken under heavy machine load.

## Licensing and rights

- Gallery audio: CC-BY, CC-BY-SA 3.0/4.0 only, with per-track source page, licence quote and attribution text in `data/soundtrack/manifest.jsonl` and [`data/soundtrack/README.md`](data/soundtrack/README.md). The WAVs are converted (modified) copies; CC-BY-SA tracks stay share-alike. Uncertain-rights candidates were excluded and are listed there.
- INST evaluation recordings and the cohort: Wikimedia Commons PD / CC0 / CC-BY / CC-BY-SA, see `data/instrumental/`.
- **CoverHunter is not redistributed.** The upstream repository (Liu-Feng-deeplearning/CoverHunter, commit 8ab82d0) has no licence file, so its weights and source cannot be bundled without the author's permission. `scripts/fetch_model.py` downloads them from their public locations on your machine. `theme_finder/coverhunter.py` re-implements the upstream constant-Q front end in NumPy and is subject to the same caveat. Permissively licensed alternatives were not evaluated (Re-MOVE is AGPL-3.0, MERT-v1 is CC-BY-NC-4.0).
- Covers80 is used locally for evaluation only and is never included in the repo or a deployment bundle.
- The shipped `data/soundtrack/frames/*.npy` and `data/cohort/*.npz` are encoder outputs of the CC audio above, derived data of that audio.

## Repository map

`theme_finder/` engine, server and CLI. `web/` browser UI. `bench/` benchmark harness, frozen protocol, results. `data/soundtrack/` gallery manifest, pairs, shipped frames, config. `data/instrumental/` INST set metadata. `data/cohort/` normalisation cohort. `scripts/fetch_model.py` model setup. `tests/` unit tests and browser runners.
