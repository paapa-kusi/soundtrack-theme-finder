# Soundtrack Theme Finder

Mark a short phrase in one recording. The app finds where that phrase comes back in a different recording, even when the key, tempo or instruments have changed. You can then switch between the two moments without losing your place. When the evidence is weak, it says "no reliable match" instead of guessing.

![Matched phrase with the A/B comparison](artifacts/vertical-slice/screens/desktop-matched.png)

Status: **first vertical slice (development evidence only).** Everything runs locally on CPU. There is no account, API key, GPU or network.
The default library is a small set of original synthetic renders. Three real recordings can be loaded locally with a development-only real-audio threshold (see below). That is a three-track demonstration, not a claim about real-world recordings in general.

## Quick start

Requires a Python 3.11+ interpreter that already has NumPy. Nothing is downloaded at run time. Check first:

```sh
python3 -c "import numpy; print(numpy.__version__)"
```

If that fails (for example `ModuleNotFoundError: numpy` with the macOS system Python), point `PATH` at an interpreter that has NumPy for these commands. On the build host that is the existing Anaconda install: `export PATH="/opt/anaconda3/bin:$PATH"`. Then:

```sh
python3 -m theme_finder.server            # http://127.0.0.1:8765/  (loopback only)
```

1. Lantern Walk is selected, with its opening phrase already marked: 2.9 to 8.6 s, the first statement of the melody. This comes from the catalog's `featured_phrase`, a curation field the search never reads. The note beside the times says where the selection came from.
2. Press **Find this theme**. With the selection untouched, the first click returns Lantern Siege at 4.0 s. To pick your own phrase, drag on the waveform (mouse or touch), type the start and end, use the ± buttons, or press `[` / `]` at the playhead. If a phrase gets no reliable match, the result offers **Widen phrase**, **Use the melody's first phrase** and **Try another phrase**. For example, 0 to 6 s is mostly the chord intro that Harbor Lights shares, so it abstains.
3. The best match opens in the comparison panel at the aligned phrase.
4. Press **Play**, then **Switch A/B** (`T`). Looping is on, and switching keeps your place in the phrase.

Nothing plays until you press Play.

## Reproduce the evidence

From a clean checkout of the candidate revision. Node and a cached Playwright Chromium must already be installed, and `npm install --offline` only resolves from the local npm cache. `ffmpeg` (on `PATH`) is required for a passing run: the browser gate muxes the page's Web Audio capture into the recording and fails unless `ffmpeg` measures it as non-silent. Without `ffmpeg` the app still works, but the runner exits non-zero.

```sh
export PATH="/opt/anaconda3/bin:$PATH"     # only if the default python3 lacks NumPy (see Quick start)
git status --porcelain                     # must print nothing for a pinned run
npm install --offline                      # dev only: Playwright for the browser check (ADR 0002)
python3 ops/demo_acceptance.py --evidence-dir "$(mktemp -d)/stf-evidence"
```

Write evidence outside the tracked tree so the pinned candidate stays clean. `evidence.json` records `candidate_revision`, `dirty`, and `python_executable`. The tracked `artifacts/vertical-slice/` directory holds the B1 evidence pinned to `e0ce837`. It predates the B2 fixes and is kept for history only. Current evidence is produced by the command above and registered on the crew ledger.

The runner exits non-zero if any gate fails. It writes `<evidence-dir>/evidence.json` with the revision, dirty state, environment, catalog, config hashes and every command it ran. Other outputs:

| Evidence | Path |
|---|---|
| Raw, unfiltered predictions (all eligible candidates, scores, gates) | `<evidence-dir>/predictions.jsonl` |
| Scores per query | `<evidence-dir>/scores.json` |
| Cold and warm latency | `<evidence-dir>/latency.json` |
| Browser checks, including the transport lifecycle checks (`transport:` names): a Play still loading audio never starts playback or reports an error after the comparison closes, the track changes, the side switches, a seek or a newer Play replaces it. The playback recovery checks (`playback recovery:` names) fail a recording's audio once by network error and once with a bad WAV body: the failure stays visible while retries fail, and an audible retry clears its own status line and alert and leaves the search status. A newer search failure is never cleared by a later Play or by an obsolete retry. The alert ownership checks (`alert ownership:` names) fail a search and a Play in both orders: each error keeps its own visible line and `role=alert` region, an audible retry clears only the playback error, a search retry clears only the search error, and a phrase edit, a cancelled search or a track change removes only the state it makes stale. Audio responses are held at the network, and output level is sampled from the page's Web Audio destination. | `<evidence-dir>/e2e-results.json` |
| Short interaction recording: opening selection and first search, the 0 to 6 s no-match, the suggested-phrase recovery, and A/B playback. The video comes from Playwright, and the audio track is a MediaRecorder capture of the page's Web Audio output (`interaction-audio.webm`). This shows the browser's audio graph output, not what came out of a speaker. | `<evidence-dir>/interaction.webm` |
| Screenshots: desktop, mobile, and the empty, indexing, unavailable and failed states | `<evidence-dir>/screens/` |

Individual tools:

```sh
python3 -m theme_finder.cli validate                                   # fail-closed rights and hash check
python3 -m theme_finder.cli search --track lantern_piano --start 2.857 --end 8.571
python3 -m theme_finder.cli predict --out /tmp/preds.jsonl             # same search() the app calls
python3 -m theme_finder.cli bench --out /tmp/latency.json
python3 -m unittest discover -s tests
```

## Real recordings (local only)

`data/real/manifest.jsonl` pins three third-party human recordings by exact bytes, with rights recorded separately for the composition, the arrangement and the recording:

| track_id | What it is | Rights |
|---|---|---|
| `debra_air` | Bach, BWV 1068 Air, Paul De Bra (Professor P), multi-track acoustic accordions | Composition public domain (worldwide); arrangement and recording CC BY 4.0 |
| `papalin_air` | Same Air, Papalin, multi-track recorders, about 2 semitones lower | Composition public domain (worldwide); arrangement and recording CC BY 3.0 |
| `debra_kanon` | Pachelbel Kanon, same performer and key as `debra_air` (unrelated-piece control) | Composition public domain (worldwide); arrangement and recording CC BY 4.0 |

Attribution text, source terms, the decode step and one known IMSLP metadata conflict (the Kanon) are in each manifest row. The WAVs are not committed. Rebuild them from the already downloaded MP3s; the script checks every source and output hash and places nothing that does not match.

### Quick start: real corpus

```sh
export PATH="/opt/anaconda3/bin:$PATH"   # only if the default python3 lacks NumPy
python3 data/real/prepare.py --source-dir <dir with debra_air.mp3, papalin_air.mp3, debra_kanon.mp3>
python3 -m theme_finder.cli --data data/real validate
python3 -m theme_finder.server --data-dir data/real --config data/real/retrieval_config.json
```

Open http://127.0.0.1:8765/. De Bra's Air opens with 9.5 to 25.4 s marked (`featured_phrase` in the manifest, mm. 2–3; curation only, search never reads it). Press **Find this theme**: it returns a *possible* match in Papalin's Air at 57.2 to 73.8 s, 2 semitones lower. Press **B**, then **A**, to hear both. Choose the Kanon, mark 2.4 to 18.4 s and Find: no reliable match.

The same request from the CLI (the API and CLI call the same `search()`):

```sh
python3 -m theme_finder.cli --data data/real --config data/real/retrieval_config.json search --track debra_air --start 9.5 --end 25.4
```

Without `--config data/real/retrieval_config.json` the synthetic threshold (0.877) applies and the real tracks get "no reliable match".

### Real-audio operating point (M2 R2, development only)

`data/real/retrieval_config.json` is M2's `R2_score_audited_melody_guard` recipe, unchanged: `tau_abs` 0.7471, `tau_strong` 0.818, `min_melodic_movement` 6.0. It was fitted on a different composition (Bach BWV 1043, with Handel and Brandenburg controls) and used no Air or Canon data. See `docs/research/real-calibration.md`.

`min_melodic_movement` adds one guard to `search()`. It sums `1 - cos` between consecutive upper-stream feature frames of the selection. A selection below 6.0 is mostly sustained notes and gets `query_too_short_or_ambiguous`. The guard runs after the existing activity and variation checks. Configs without the key (or with 0) skip it and return exactly what they did before. `data/dev` is unaffected.

There are two operating points, and both are reported:

| Point | How it was set | Air (8 queries) |
|---|---|---|
| Strict preregistered (R1): `tau_abs` 0.8075 | Frozen BWV 1043 truth before the run | 0/8 admitted |
| Post hoc score-audited (R2): `tau_abs` 0.7471, **shipped here** | After inspecting the score, BWV 1043 mm. 10–12 was recounted as a +7 st recurrence of the theme | see below |

R2 on the 12 M1 windows (`tests/test_real_search.py`; the same numbers come from the API and CLI in the browser receipt):
- 5/8 Air queries admitted at the right place (Q2, Q4, Q6, Q7, Q8: onset error 0.1–0.5 s, IoU 0.96–0.98 against score-derived repeat spans).
- 1/8 abstained just below the threshold (Q3, 0.7463).
- 1/8 was refused by the movement guard (Q5, papalin 1.7–17.7 s, movement 5.015).
- **1/8 was admitted at the wrong place (Q1, debra 1.5–17.4 s).** Papalin's Air is the right recording, but the match lands at 206.5 s against the expected 1.7 or 49.7 s. Similarity is 0.7549 and movement 7.68, so it passes both gates. This is a known residual error: a selection that starts on the long opening note can still mis-localize. Every R2 admission here is below `tau_strong`, so the app labels it a *possible* match.
- 0/4 Canon queries and 0/8 Air queries with the true partner removed were accepted (0/12 false accepts).

These outcomes are separate cases, not one rate. Air and Canon were seen while choosing the method, so this is development demonstration evidence, not a blind test, and it says nothing about other music. The threshold was not refit on Air, and no match label is used at runtime.

### Cold browser receipt

```sh
npm install --offline                                    # Playwright (ADR 0002); needs ffmpeg on PATH
node tests/browser/real-listen-slice.mjs "$(mktemp -d)/stf-real"
STF_RAW_OUT=/tmp/raw-search.jsonl python3 -m unittest tests.test_real_search   # direct + partner-removed raw results
```

The runner starts a fresh server on `data/real` with an empty feature cache and a new browser. It writes `receipt.json` with five checks:

1. Rights and hashes: `cli validate` over the exact bytes.
2. Passage match and timestamp: the default phrase lands on Papalin's repeat within 1.5 s onset and IoU 0.5.
3. Unrelated control: Canon 2.4–18.4 s abstains.
4. Cold listening with A/B: B then A play inside their spans on the one looping transport, with non-silent decoded audio and non-silent captured Web Audio output. At 390 × 844 and at desktop size there is no horizontal overflow, there is exactly one Play/Pause, and Find sits above the fold.
5. Raw output: all 12 M1 windows go through the HTTP API and the CLI, are saved (`raw-api.jsonl`, `raw-cli.jsonl`) and must match byte for byte after removing `elapsed_ms`. A short interaction recording is also saved.

`interaction.webm` combines Playwright video with a MediaRecorder capture of the page's Web Audio destination. That capture is the browser's audio graph, not speaker output. Its alignment with the video is approximate. Headless Chromium plays to a null sink, so no one listened. Cold ready time and click-to-result times in the receipt come from one run on the build host. They are not a benchmark.

## Results on the development library

The table below is from the B1 acceptance run on commit `e0ce837`. B2 changes it in three ways. The receipt for each B2 change comes from the runner, not from this file.
- **Reverse query.** Duplicate groups now collapse to their canonical recording (the earliest catalog entry of the audio-derived group) before scoring. Boss → piano now ranks only `lantern_piano`, at 0.8864. The re-release and the remaster are listed as excluded copies and never enter the eligible ranking.
- **New hard negative.** `q08_mixed_intro_crop` (Lantern Walk 0 to 6 s) is the former opening selection. Harbor Lights scores 0.8701 there and must not be admitted.
- **Recalibrated threshold.** Calibration ran again on the 8 development queries with q08 included. `tau_abs` moved from 0.8605 to **0.877**, the midpoint of max negative 0.8701 and min positive 0.8839. The gap is only 0.0138, so this is a narrow development threshold calibrated on the same cases it is checked against. It is not a held-out estimate. Raw scores and rejected candidates stay visible in the predictions and in the app's "closest candidates" list.

They are case-level evidence on a tiny development set.

| Query | What changes | Outcome |
|---|---|---|
| Piano theme → boss arrangement | +6 semitones, about 1.43x faster, piano → brass with drums | Matched Lantern Siege at 4.0 s. The annotation says 4.0 s, so onset error is 0.0 s and IoU is 0.97. |
| Boss → piano family | Reverse direction, with drums in the query | Matched the piano family at 3.1 s against an annotated 2.907 s (0.19 s error). The re-release and remaster collapse into the same row. |
| Piano theme with the true match removed | Only the same-chord decoy and unrelated tracks remain | No reliable match. The decoy ranked 3rd and was not admitted. |
| Lookalike query (same chords, rhythm, key and timbre, different melody) | | No reliable match |
| Waltz and march | Genuine no-match | No reliable match |
| Bridge that exists only in duplicates | Exclusion check | No reliable match. Duplicates are excluded by default. |

B1: joint passage Hit@1 at IoU 0.5 was 2/2 with 0/5 false accepts at `tau_abs` 0.8605. B2 config: `tau_abs` 0.877, lowest true match 0.8839, highest non-match 0.8701 (`data/dev/retrieval_config.json`).

Latency on the build host (Intel x86_64 Mac, 16 logical CPUs, Python 3.13.5, single process, 7 tracks):
- Warm `search()`: p50 134 ms, p95 187 ms (n = 70).
- Cold, with an empty feature cache (index all tracks, then the first search): p50 339 ms, p95 349 ms (n = 3, so p95 is the maximum).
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
- **Honest outcomes.** The typed statuses are `matched`, `no_reliable_match`, `query_too_short_or_ambiguous`, `invalid_query`, `indexing` (with progress), `not_indexed`, `unavailable`, `index_empty` and `failed` (with an error id). The index is published atomically: while it is being prepared, search answers `indexing` with progress and ranks nothing, so a re-release can never be ranked before duplicate groups are resolved. Recordings whose audio has been verified can already be played during preparation. A new track or changed phrase bounds is a new query: any search in flight is cancelled and its late reply ignored, and the previous result, its evidence, closest candidates, actions and comparison playback are cleared, whether or not a search was running. Starting a repeat search clears the previous outcome at once. Track availability messages are kept. A playback failure belongs to the recording that failed and is shown on its own line under the search status: it stays, with its alert, until that recording actually plays or the track, comparison or side moves away from it. Search outcomes neither hide nor clear it, and its recovery never clears a search error. Being ranked first does not admit a match on its own. The candidate also needs similarity ≥ `tau_abs`, a margin above the rest of the catalog, and a plausible tempo ratio.
- **Exclusions.** The query recording and its exact or near duplicates are excluded. Duplicate groups are detected from the audio (identical PCM hash, or near-identical whole-track features), not from labels.
- **No labels at runtime.** `annotations.jsonl` and `queries.jsonl` are read only by the offline scorer and the calibrator.
- **UI.** Static HTML, CSS and JS with no build step. Web Audio buffers give sample-accurate loops. A/B uses proportional phase mapping. One polite live region announces state changes. Failures use two persistent `role=alert` regions, one for search and one for playback, so one failure never overwrites or silences the other. Manual screen-reader speech has not been tested. Shortcuts apply only inside the player, matches or comparison panels, and you can turn them off. The layout has visible focus, works at 390 px, and honours reduced motion.

Design records: [ADR 0001](docs/adr/0001-numpy-only-runtime.md) (no new runtime dependencies), [ADR 0002](docs/adr/0002-playwright-dev-dependency.md) (Playwright, dev only), [ADR 0003](docs/adr/0003-rigid-tempo-grid-then-banded-dtw.md) (why plain 12-shift DTW was replaced, with the failed numbers).

## Rights

Every recording is an original composition rendered by code in this repo. What is granted today is **local demo use** of original project material, which the build brief authorizes. In the manifest that is `composition_rights`/`recording_rights` = `project-original-local-demo` and `allowed_uses.local_demo_playback` = true. A **public CC0-1.0 dedication** is recorded separately as `intended_public_license` with `public_dedication_status: pending_owner_confirmation`. Until Paapa confirms it, `public_playback` and `redistribution` stay `false`. The validator rejects any entry that claims them without a confirmed public license. See [data/dev/RIGHTS.md](data/dev/RIGHTS.md). Any manifest entry with unknown rights, missing fields or mismatched bytes is rejected. The track is then shown as unavailable, cannot be played, and is never returned as a match.

## Limitations

- The library is synthetic and tiny: 7 tracks, 1 theme family, and 8 development queries. The labels are symbolic and single-reviewed. The threshold was calibrated on the same queries it is checked against. This shows the workflow and the designed abstention cases. It does not show generalization to independently performed recordings.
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
