# Soundtrack Theme Finder

Mark a short phrase in one recording. The app finds where that phrase comes back in a different recording, even when the key, tempo or instruments have changed. You can then switch between the two moments without losing your place. When the evidence is weak, it says "no reliable match" instead of guessing.

![Matched phrase with the A/B comparison](artifacts/vertical-slice/screens/desktop-matched.png)

Status: **first vertical slice (development evidence only).** Everything runs locally on CPU. There is no account, API key, GPU or network.
The library is a small set of original synthetic renders. Nothing here claims performance on real-world recordings.

## Quick start

Requires Python 3.11+ with numpy.

```sh
python3 -m theme_finder.server            # http://127.0.0.1:8765/  (loopback only)
```

1. Pick a track. Lantern Walk is selected by default.
2. Mark a phrase. Drag on the waveform (mouse or touch), type the start and end, use the ± buttons, or press `[` / `]` at the playhead. Try 2.9 to 8.6 s.
3. Press **Find this theme**. The best match opens in the comparison panel at the aligned phrase.
4. Press **Play**, then **Switch A/B** (`T`). Looping is on, and switching keeps your place in the phrase.

Nothing plays until you press Play.

## Reproduce the evidence

```sh
npm install --offline     # dev only: Playwright for the browser check (ADR 0002)
python3 ops/demo_acceptance.py --evidence-dir artifacts/vertical-slice
```

The runner exits non-zero if any gate fails. It writes `artifacts/vertical-slice/evidence.json` with the revision, dirty state, environment, catalog, config hashes and every command it ran. Other outputs:

| Evidence | Path |
|---|---|
| Raw, unfiltered predictions (all eligible candidates, scores, gates) | `artifacts/vertical-slice/predictions.jsonl` |
| Scores per query | `artifacts/vertical-slice/scores.json` |
| Cold and warm latency | `artifacts/vertical-slice/latency.json` |
| Browser checks | `artifacts/vertical-slice/e2e-results.json` |
| Short interaction recording (video only, no audio) | `artifacts/vertical-slice/interaction.webm` |
| Screenshots: desktop, mobile, and the empty, indexing, unavailable and failed states | `artifacts/vertical-slice/screens/` |

Individual tools:

```sh
python3 -m theme_finder.cli validate                                   # fail-closed rights and hash check
python3 -m theme_finder.cli search --track lantern_piano --start 2.857 --end 8.571
python3 -m theme_finder.cli predict --out /tmp/preds.jsonl             # same search() the app calls
python3 -m theme_finder.cli bench --out /tmp/latency.json
python3 -m unittest discover -s tests
```

## Results on the development library

These are from the acceptance run on commit `e0ce837` (clean tree). That commit's evidence is in `artifacts/vertical-slice/evidence.json`. They are case-level evidence on 7 queries, and the threshold was calibrated on the same queries.

| Query | What changes | Outcome |
|---|---|---|
| Piano theme → boss arrangement | +6 semitones, about 1.43x faster, piano → brass with drums | Matched Lantern Siege at 4.0 s. The annotation says 4.0 s, so onset error is 0.0 s and IoU is 0.97. |
| Boss → piano family | Reverse direction, with drums in the query | Matched the piano family at 3.1 s against an annotated 2.907 s (0.19 s error). The re-release and remaster collapse into the same row. |
| Piano theme with the true match removed | Only the same-chord decoy and unrelated tracks remain | No reliable match. The decoy ranked 3rd and was not admitted. |
| Lookalike query (same chords, rhythm, key and timbre, different melody) | | No reliable match |
| Waltz and march | Genuine no-match | No reliable match |
| Bridge that exists only in duplicates | Exclusion check | No reliable match. Duplicates are excluded by default. |

Joint passage Hit@1 at IoU 0.5 is 2/2, with 0/5 false accepts. Admission threshold `tau_abs` = 0.8605. The lowest true match scored 0.884 and the highest non-match 0.837 (`data/dev/retrieval_config.json`).

Latency on the build host (Intel x86_64 Mac, 16 logical CPUs, Python 3.13.5, single process, 7 tracks):
- Warm `search()`: p50 134 ms, p95 187 ms (n = 70).
- Cold, with an empty feature cache (index all tracks, then the first search): p50 339 ms, p95 349 ms (n = 3).
- Browser click to result: 127 ms (one sample, headless Chromium).

See `latency.json` for the exact numbers from each run.

A/B switch accuracy in real Chromium playback: the switched-to side lands within 0.01 s of the proportionally mapped position, in both directions. The loop wraps from the phrase end back to its start.

## How it works

```
data/dev/manifest.jsonl  →  theme_finder/provenance.py   fail-closed rights and sha256 per asset
data/dev/audio/*.wav     →  theme_finder/features.py     10 fps two-stream pitch-class features (numpy)
                            theme_finder/index.py        cached by (sha256, feature version); duplicate groups from audio
                            theme_finder/align.py        12 shifts × 25 tempo ratios rigid match, then banded subsequence DTW
                            theme_finder/search.py       search(): the ONLY retrieval entry point
                            ├── theme_finder/server.py   loopback HTTP API + static UI (web/)
                            └── theme_finder/cli.py      benchmark, predictions, calibration, latency
```

- **Same path.** The API and the CLI both call `theme_finder.search.search`. The runner checks that they return byte-identical results for the same request.
- **Honest outcomes.** The typed statuses are `matched`, `no_reliable_match`, `query_too_short_or_ambiguous`, `invalid_query`, `indexing` (with progress), `not_indexed`, `unavailable`, `index_empty` and `failed` (with an error id). Being ranked first does not admit a match on its own. The candidate also needs similarity ≥ `tau_abs`, a margin above the rest of the catalog, and a plausible tempo ratio.
- **Exclusions.** The query recording and its exact or near duplicates are excluded. Duplicate groups are detected from the audio (identical PCM hash, or near-identical whole-track features), not from labels.
- **No labels at runtime.** `annotations.jsonl` and `queries.jsonl` are read only by the offline scorer and the calibrator.
- **UI.** Static HTML, CSS and JS with no build step. Web Audio buffers give sample-accurate loops. A/B uses proportional phase mapping. One polite live region announces state changes, and failures use `role=alert`. Shortcuts apply only inside the player, matches or comparison panels, and you can turn them off. The layout has visible focus, works at 390 px, and honours reduced motion.

Design records: [ADR 0001](docs/adr/0001-numpy-only-runtime.md) (no new runtime dependencies), [ADR 0002](docs/adr/0002-playwright-dev-dependency.md) (Playwright, dev only), [ADR 0003](docs/adr/0003-rigid-tempo-grid-then-banded-dtw.md) (why plain 12-shift DTW was replaced, with the failed numbers).

## Rights

Every recording is an original composition rendered by code in this repo. CC0-1.0 is intended and still needs Paapa's confirmation before any release. See [data/dev/RIGHTS.md](data/dev/RIGHTS.md). Any manifest entry with unknown rights, missing fields or mismatched bytes is rejected. The track is then shown as unavailable, cannot be played, and is never returned as a match.

## Limitations

- The library is synthetic and tiny: 7 tracks, 1 theme family, and 7 queries. The labels are symbolic and single-reviewed. The threshold was calibrated on the same queries it is checked against. This shows the workflow and the designed abstention cases. It does not show generalization to independently performed recordings.
- No learned model and no held-out evaluation are included in this slice.
- A/B mapping is proportional. With uneven tempo inside a phrase it is approximate, and the UI says so.
- The automated browser check runs headless Chromium, and its audio goes to a null sink. No human listening test or fresh-listener session has been done yet; reviewer V1 owns that. axe-core was not run.
- Only 22.05 kHz mono 16-bit WAV is accepted.

## References that shaped decisions

- R1 retrieval memo (`docs/research/r1-mir.md`): 12-shift pitch-class features, constrained subsequence DTW step set, upper-register weighting, abstention gates. Sources include Müller, *Fundamentals of Music Processing* (2015), and Serrà et al. (2008).
- R2 data memo (`docs/research/r2-data-eval.md`): dual-rights manifest schema, source tiers, joint track-and-span metric at IoU 0.5.
- R3 product memo (`docs/research/r3-product-systems.md`): status taxonomy, A/B and loop interaction, loopback architecture, accessibility checklist.

## Who did what

The code, the compositions and these docs were written by the B1 builder agent (Claude, claude-sonnet-5-5, through T3), following Paapa's brief and the crew plan. The ledger (`ops/board.py show`) records the tasks, artifacts and run log. Paapa's own contributions are the brief and approvals, recorded separately in `docs/brief.md`.
