# Soundtrack Theme Finder

A local listening app. Pick a short passage (8 to 30 s) from one soundtrack, and it looks for where that musical theme comes back in other tracks, then plays both moments side by side (A/B) with two waveforms, the key shift in semitones, the tempo ratio and a confidence band. You can also drop in two of your own audio files (MP3 or WAV); they are compared on your machine and never uploaded.

**Status: research prototype, not a finished product. It is not deployed.** The code is public on GitHub. The matcher works well on pop cover songs but is unreliable on the instrumental game-music this app is about. Read the numbers below before trusting any single answer.

## Honest numbers

| Where | What was measured | Result |
|---|---|---|
| Gallery (24 CC-licensed game tracks, 25 annotated pairs = **16 unique query passages**; development data, not held out) | right family at the top | 13 of 25 pairs; **10 of 16** unique queries |
| | right track **and** right time span | 9 of 25 pairs; **9 of 16** unique queries (56%) |
| | false accepts on 40 negative rows (family removed, plus lookalike tracks) = **31 distinct searches** | 5 of 40 rows (12.5%); **5 of 31** distinct searches (16%) |
| Gallery, same engine with the first (leaky) calibration, tau 2.0 | false accepts on the same 40 negative rows | **29 of 40** (the corrected thresholds above give 5 of 40, at the price of fewer hits: the first calibration had 19 family hits, 11 track hits and 9 span hits out of 25 pairs, the corrected one 13, 9 and 9) |
| Instrumental benchmark "INST", test set, first and blind run of the shipped recipe | false-accept rate at the dev-calibrated threshold (target 5%) | **51.4%. The pinned recipe failed.** |
| INST test after a calibration-leak fix (non-blind second look, see below) | false-accept rate / hit rate | 11.7% / 76.8% |
| Covers80 test, 30 s excerpts, shipped matcher (component result, pop covers) | MAP / P@1 / false-accept rate | 0.898 / 0.867 / 12.5% |

The false-accept target was 5% everywhere; no measured set met it with the shipped thresholds. The Covers80 number is a result for one component (the neural matcher on 30 s excerpts of pop songs), not a claim about the product. The 25 gallery pairs are not 25 independent queries: four passages appear three times and one twice, each with a different correct target track, and the evaluator grades the single top result against every target. Under that scoring even a perfect matcher cannot exceed 16 of 25 pairs, so the per-unique-query numbers are the fairer ones. The span rule is also lenient: it checks the returned start (from 1 s before an annotated span start up to its end), not the end. 16 queries and 31 negatives are far too few to support any claim at the 5% level. Only pairs 1 and 2 have score-derived (MIDI) time spans; the rest are single-reviewed and machine-assisted, and no human listening review was done.

**Known gap in the benchmark:** `bench/PROTOCOL.md` Addendum A promised that a chroma + subsequence-DTW baseline would be scored on INST. That run was never made. INST contains only the neural matcher and chroma + Qmax local alignment (see below). So we have not measured whether a plain chroma/DTW method beats the neural one on instrumental music. The only evidence is a 6-query informal check that favoured chroma Qmax on the gallery, which was not kept as a result.

## Quick start (CPU only, no account, key or GPU; needs a network once)

A fresh clone contains no audio and no model. Everything below is fetched onto your machine:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt                 # numpy, scipy, onnxruntime
pip install -r requirements-model.txt           # only for the one-time model export (torch 2.2.2 is the last Intel-Mac build)
python3 scripts/fetch_model.py                  # clones the model author's repo + downloads their checkpoint, exports models/coverhunter.onnx
python3 scripts/fetch_audio.py gallery          # 24 CC tracks from their source pages (about 8 min in one run), sha256-checked; credits in data/soundtrack/audio/credits/ATTRIBUTION.txt
python3 scripts/fetch_audio.py inst-dev         # 31 Wikimedia Commons recordings for the normalisation cohort; slow (Wikimedia rate-limits, one run took well over 30 min, reported by the worker that wrote the script; no log kept)
python3 scripts/build_cohort.py                 # builds data/cohort/*.npz locally
python3 -m theme_finder.server --port 8765      # open http://127.0.0.1:8765  (first start encodes the gallery, a few minutes, then cached in .cache/)
python3 -m theme_finder.cli validate            # rights/provenance check of the gallery manifest
python3 -m theme_finder.cli eval --out runs/gallery   # same retrieval path the app uses, on the annotated pairs
```

Needs Python 3.11 or 3.12 for the model export (`torch==2.2.2` has no wheels for 3.13), Python 3.11 to 3.13 for everything else, and `ffmpeg` with `ffprobe` (for `fetch_audio.py`). The quick start above was run from a fresh `git clone` and a fresh Python 3.11 venv on an Intel Mac (audio already downloaded): the gallery evaluation summary and the rebuilt cohort matched the original exactly. Without the model fetch the matcher cannot run at all: the app shows "needs model" and `theme_finder/coverhunter.py` raises. Browser tests (`tests/browser/`) additionally need Node and Playwright.

## How it works

1. 16 kHz mono audio goes through the model author's constant-Q front end and the CoverHunter conformer encoder (ONNX, zero-shot, no training here), giving one 128-d vector per 0.48 s.
2. A query passage is cut from the query track's own frames and matched against every other track with a subsequence DTW (`theme_finder/match.py`, our code), which returns where it starts and ends and the alignment path.
3. Scores are z-normalised per reference track against a fixed cohort of 93 public-domain / CC excerpts, because some references score high against everything. Thresholds per span length are in `data/soundtrack/retrieval_config.json`, from the INST-dev set (`bench/calibrate.py`).
4. Key shift comes from pitch-class features along the alignment path; tempo ratio is query length over aligned length.

The app and the CLI benchmarks call the same functions; there are no hard-coded answers.

## Benchmark details (reproducing the benchmarks needs `librosa` and `numba` in addition to the requirements files; every test run is logged with its commit SHA in `bench/results/test-runs.log`)

Protocol, pinned before scoring: [`bench/PROTOCOL.md`](bench/PROTOCOL.md). Addenda B and C record every change and when it was made relative to the test results.

**Covers80** (80 songs x 2 versions, 160 real recordings; split by song into 40 val / 40 test, seed 20261211). Local evaluation only: it is commercial music and is not in this repository. Thresholds from val unless stated.

| Method (test, 80 recordings) | MAP | P@1 | mean rank of partner | FPR at val tau | TPR |
|---|---|---|---|---|---|
| DSP: CENS + subsequence DTW | 0.316 | 0.225 | 22.2 | 0.062 | 0.000 |
| DSP: CENS + Qmax (Serra-style) | 0.588 | 0.537 | 12.7 | 0.050 | 0.450 |
| DSP: CQT-chroma + Qmax (NumPy) | 0.627 | 0.575 | 11.5 | 0.000 | 0.425 |
| CoverHunter whole-track embedding | 0.949 | 0.938 | 2.3 | 0.075 | 0.825 |
| CoverHunter 135 s chunks | 0.936 | 0.912 | 2.2 | 0.150 | 0.838 |
| CoverHunter frame DTW | 0.944 | 0.912 | 2.7 | 0.075 | 0.775 |
| 30 s excerpt queries, DSP Qmax | 0.479 | 0.413 | | 0.046 | 0.263 |
| 30 s excerpt queries, CoverHunter excerpt encoded alone + frame DTW | 0.826 | 0.792 | | 0.088 | 0.671 |
| 30 s excerpt queries, CoverHunter slice + passage DTW (val tau 0.60) | 0.899 | 0.875 | 3.0 | 0.133 | 0.792 |
| 30 s excerpt queries, shipped recipe (slice + passage DTW + cohort z, tau 2.07 from INST-dev) | 0.898 | 0.867 | 2.8 | 0.125 | 0.800 |

Paired bootstrap, CoverHunter whole vs DSP Qmax: delta MAP +0.361, 95% CI [0.226, 0.500]. For the neural rows the val-chosen thresholds did not hold the 5% false-positive target on test (7.5% to 15%); the DSP rows landed between 0% and 6.3%.

**INST** (instrumental recordings of the same work by different performers; Wikimedia Commons PD/CC; 22 families, split by family 11 dev / 11 test; 15 s excerpt queries; test = 37 recordings, 99 positive and 111 negative queries):

| Engine (test) | P@1 | MAP | FPR | TPR | Note |
|---|---|---|---|---|---|
| Chroma + Qmax (CENS) | 0.727 | 0.669 | 0.000 | 0.192 | dev tau |
| Frame slice, raw | 0.909 | 0.851 | 0.000 | 0.364 | dev tau 0.73 |
| Shipped recipe, first run (tau 2.01) | 0.909 | 0.841 | **0.514** | 0.889 | **failed**: threshold did not transfer |
| Shipped recipe, corrected (tau 3.40) | 0.909 | 0.841 | 0.117 | 0.768 | **non-blind second look** |

What happened: the cohort is made of INST-dev recordings, so dev references saw their own family in their background and the dev threshold came out too low. The leak was found and confirmed on dev data only (tau 2.01 to 3.40), documented in PROTOCOL Addendum C, and INST-test was then re-scored. That second number was seen after the first, so it is not a clean held-out result. Even corrected, 11.7% false accepts is above the 5% target. The normalisation did not improve ranking on test (MAP 0.841 vs 0.851 raw).

## Known limits

- The neural model was trained on pop covers (SHS100K). On synth, chiptune and orchestral renderings of the same theme it is much weaker, and an early diagnostic (output not kept) found whole-track embeddings of different gallery pieces mostly 0.7 to 0.99 similar. Lookalike hubs such as `broken_kingdom_piano` still pull matches from `better_world_orig` in some queries.
- Thresholds come from small calibration sets (INST-dev: 93 negative excerpts per span).
- Cost (`bench/timing.py`, `bench/results/timing.json`; i9-9880H, one thread, machine load average about 10 at the time): encoding takes about 0.8 CPU-seconds per audio minute, and the passage matcher alone takes about 0.003 CPU-seconds for a 15 s query against 5.6 minutes of reference (a microbenchmark of `passage_match`, not a full search; a full gallery search through the app took a median of 147 ms in `runs/gallery/summary.json`).
- Dev thresholds are rounded to three decimals and search scores are rounded before the comparison, so at the 15 s calibration point the live gate admits 5 of the 93 dev negatives (5.4%) where the unrounded benchmark admits 4.
- The browser-test receipts in `tests/browser/receipts/` were regenerated from a cold start on the commit named inside each receipt. They store z-scores only, not raw similarities.

## Licensing and rights

- **This repository's own code, benchmark harness, documentation and metadata are MIT licensed** ([`LICENSE`](LICENSE), Copyright (c) 2026 Paapa Kusi). No file in the tree is kept under different terms, because the tree contains no third-party code, weights, audio or model-derived arrays. [`NOTICE`](NOTICE) lists the third-party material that is used or described but not included, and the terms that apply to it. The MIT licence does not cover CoverHunter, the gallery and INST audio, or Covers80.

- **The matcher depends on third-party software that has no licence, and it is not included here.** CoverHunter (github.com/Liu-Feng-deeplearning/CoverHunter, commit 8ab82d0) has no licence file, so its weights, source and anything derived from them cannot be redistributed without the author's permission. This repository contains none of its code, weights, ONNX export or encoder outputs (no frame arrays, embeddings, cohort or background files). It does contain aggregate evaluation results computed by running the model: metrics, thresholds, per-query result lists with normalised z-scores and alignment paths. Raw similarity scores and golden output values were removed from the tree, but those aggregates are model-derived numbers, and a strict reading of "nothing derived from the model" would not allow them. `scripts/fetch_model.py` clones the author's repository and downloads the author's checkpoint onto your machine; at run time `theme_finder/coverhunter.py` loads the author's own `src/cqt.py` from that clone. Encoder outputs (gallery frames, the normalisation cohort, cached backgrounds) are generated locally and are git-ignored. If you cannot or do not want to fetch the model, the engine does not run. Permissively licensed alternatives were not evaluated (Re-MOVE is AGPL-3.0, MERT-v1 is CC-BY-NC-4.0).
- **Older commits contain an earlier port of CoverHunter's preprocessing.** Upstream has no licence. Commits N1, N3 and N4 on the `claude/v5-soundtrack` branch contained a NumPy re-implementation of the model's constant-Q front end (`theme_finder/coverhunter.py`, `bench/neural/coverhunter.py`), and commits B11 and B14 contained encoder frames and a cohort file computed with the model. The current tree contains none of the model's code, weights or derived artifacts. By the owner's decision (2026-12-16) the git history is left as it is: it was not rewritten and the repository was not made private. Anyone who needs a licence-clean history should start from the current tree, or from `main`, which receives this work as a single squashed commit.
- Gallery audio: CC0 1.0 (5 tracks), CC-BY 3.0 (7), CC-BY 4.0 (4), CC-BY-SA 3.0 (6) and CC-BY-SA 4.0 (2), with per-track source page, licence quote and attribution text in `data/soundtrack/manifest.jsonl` and [`data/soundtrack/README.md`](data/soundtrack/README.md). `fetch_audio.py` downloads from the original source pages and writes `credits/ATTRIBUTION.txt`; if a different ffmpeg build changes a converted file's bytes it labels the track `unverified-bytes`, and the app will then reject that file. The WAVs are converted (modified) copies; CC-BY-SA tracks stay share-alike. Uncertain-rights candidates were excluded and are listed there.
- INST recordings and the cohort: Wikimedia Commons PD / CC0 / CC-BY / CC-BY-SA, see `data/instrumental/`.
- Covers80 is used locally for evaluation only and is never in the repo.

## Repository map

`theme_finder/` engine, server and CLI. `web/` browser UI. `bench/` benchmark harness, frozen protocol, results. `data/soundtrack/` gallery manifest, pairs, config. `data/instrumental/` INST set metadata. `scripts/` model and audio fetchers, cohort builder. `tests/` unit tests and browser runners.
