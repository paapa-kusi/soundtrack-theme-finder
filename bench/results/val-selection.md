# Selections made on val only (frozen before the first test run)

Rule (PROTOCOL.md): per method, the configuration with the highest val MAP.

| method | configs tried on val | chosen | val MAP |
|---|---|---|---|
| CENS + subseq-DTW (20 s windows, top-3 mean) | 1 (defaults, no tuning) | defaults | 0.366 |
| CENS + Qmax local alignment | kappa {0.05, 0.1, 0.15, 0.2, 0.3} x gap {0.25, 0.5, 1.0} (8 runs), OTI top-3 vs all 12 shifts | kappa 0.15, gap 0.5, OTI top-3 shifts | 0.683 |
| CoverHunter (zero-shot ONNX) | whole-track, 135 s chunks, 20/30/45/60 s segments, frame-DTW | whole-track embedding (0.950); chunk135 (official rule, 0.934) and frame-DTW (passage-capable, 0.921) also reported because the app uses the frame route | 0.950 |
| Fusion CoverHunter + Qmax (global-z, weight w on Qmax) | w in {0, .1, .2, .3, .5, 1} | none: no weight beat w=0 (MAP 0.950 -> 0.949 at best) | no gain, not run on test |

tau rule: smallest tau with partner-removed FPR <= 5% on val; applied unchanged to test. Window protocol tau from val excerpts.
Test is scored once for the rows in `bench/freeze.py`; any rerun is appended to `bench/results/test-runs.log` with the reason.

## Addendum (pinned before any test number was read): shipped window variant

The app slices a selected span out of the *whole-track* encoder frames of the query recording (one model pass per
recording at index time), instead of re-encoding the excerpt alone. This "win-slice" variant is scored with the shipped
`theme_finder.match.passage_match` and is the window-protocol headline. tau for it is chosen on val only (same 5% FPR
rule). The excerpt-alone variant (`win-framedtw`) stays in the report as a secondary row. If win-slice is clearly worse
on val than win-framedtw we still ship win-slice and say so; no further variants are added after test is read.

## Addendum 2 (pinned before its test run)
`qmaxcqt`: the same Qmax recipe (kappa 0.15, gap 0.5, OTI top-3, no new tuning) on chroma folded from the encoder's own CQT, implemented in NumPy (`theme_finder/chroma.py`) so the shipped app needs neither librosa nor numba. Val: MAP 0.676, P@1 0.600, MR1 7.29 (librosa-CENS version: 0.683 / 0.650 / 11.5). It is scored once on test.
