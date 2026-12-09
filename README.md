# Soundtrack Theme Finder

Mark a short phrase in one recording. The app finds where that phrase comes back in a different recording, even when the key, tempo or instruments change, and plays both moments on one transport. When the evidence is weak it says "no reliable match" instead of guessing.

Status: **development demonstration on three real recordings.** Everything runs locally on CPU, with no account, API key, GPU or network at run time. Three recordings show the workflow; they say nothing about music in general.

## Quick start: listen to the real library

Needs Python 3.11+ with NumPy and `ffmpeg` on `PATH`. If `python3 -c "import numpy"` fails, run `export PATH="/opt/anaconda3/bin:$PATH"` first (the build host's Anaconda).

```sh
python3 data/real/prepare.py --source-dir "$HOME/Projects/soundtrack-theme-finder/.crew/evidence/real-pair"
python3 -m theme_finder.cli --data data/real validate
python3 -m theme_finder.server --data-dir data/real --config data/real/retrieval_config.json
```

The source directory above holds the MP3s already downloaded on the build host. `prepare.py` checks each MP3's size and sha256 and each WAV's file and PCM hashes, and places nothing that does not match. The WAVs are not committed.

**No local copy?** Save these exact files into any directory under the names shown, then pass that directory as `--source-dir`:

| Save as | Source |
|---|---|
| `debra_air.mp3` | https://www.de-bra.nl/muziek/Air.mp3 |
| `papalin_air.mp3` | IMSLP #185293, https://imslp.org/wiki/Special:ReverseLookup/185293 |
| `debra_kanon.mp3` | https://www.de-bra.nl/muziek/Kanon.mp3 |

Then open http://127.0.0.1:8765/ (loopback only). Nothing plays until you press Play.

1. De Bra's Air opens with **9.5 to 25.4 s** marked as the *Suggested phrase* (`featured_phrase` in the manifest, bars 2–3; catalog curation that search never reads). Press **▶ Play** to hear it.
2. Press **Find this theme**. It returns a *possible* match in Papalin's recorder Air at **57.2 to 73.8 s**, 2 semitones lower.
3. Press **A** and **B** (or `T`) to switch performances. The single Play/Pause transport keeps your place in the phrase, and **⟲ Loop** repeats it.
4. Abstention: choose the Kanon, set 2.4 to 18.4 s, and press Find. The app answers **no reliable match**.

Drag on the waveform, type times, or press `[` / `]` at the playhead to mark your own phrase. Shortcuts inside the player: Space play/pause, `F` find, `T` switch A/B, `L` loop. Without `--config data/real/retrieval_config.json` the server uses the synthetic development threshold and the real tracks get "no reliable match".

## Credits and rights

`data/real/manifest.jsonl` pins each recording by exact bytes, with composition, arrangement and recording rights recorded separately:

| track_id | Credit | Rights |
|---|---|---|
| `debra_air` | J.S. Bach, Orchestral Suite No. 3 BWV 1068: II. Air. Arranged and performed by Paul De Bra (Professor P), accordions. https://www.de-bra.nl/muziek/Air.mp3 | Composition public domain; arrangement and recording CC BY 4.0 |
| `papalin_air` | Same Air, arranged and performed by Papalin, recorders. https://imslp.org/wiki/Special:ReverseLookup/185293 | Composition public domain; arrangement and recording CC BY 3.0 |
| `debra_kanon` | J. Pachelbel, Canon in D (Kanon). Arranged and performed by Paul De Bra (Professor P), accordions. https://www.de-bra.nl/muziek/Kanon.mp3 | Composition public domain; arrangement and recording CC BY 4.0 |

Change made to each: decoded and downmixed to 22.05 kHz mono WAV, with no edits, trims or gain. Full attribution text, source terms and one recorded IMSLP metadata conflict (the Kanon) are in each manifest row. The validator rejects any entry with unknown rights, missing fields or mismatched bytes; that track cannot be played or returned as a match.

## Checks

From a clean checkout with the WAVs prepared, `ffmpeg` on `PATH` and Playwright already cached (`npm install --offline`, ADR 0002):

```sh
node tests/browser/real-listen-slice.mjs "$(mktemp -d)/stf-real"
STF_RAW_OUT="$(mktemp -d)/raw-search.jsonl" python3 -m unittest tests.test_real_search
python3 -m unittest discover -s tests
```

The browser runner starts a fresh server on `data/real` with an empty feature cache and a new browser, then writes `receipt.json` with five checks: (1) rights and hashes over the exact bytes; (2) the suggested phrase lands on Papalin's repeat; (3) the Canon phrase abstains; (4) at 390 × 844 and desktop size, Find sits above the fold, there is one Play/Pause, no horizontal overflow, and A then B play non-silent audio inside their spans on the looping transport; (5) all 12 development windows go through the HTTP API and the CLI and must match byte for byte (`raw-api.jsonl`, `raw-cli.jsonl`), plus a short interaction recording. `interaction.webm` captures the page's Web Audio output, not a speaker; headless Chromium plays to a null sink, so no one listened. Timings in the receipt are single runs, not a benchmark. The second command saves direct and partner-removed raw results.

The same search from the CLI (the API and CLI call the same `search()`):

```sh
python3 -m theme_finder.cli --data data/real --config data/real/retrieval_config.json search --track debra_air --start 9.5 --end 25.4
```

## Operating point and limitations

`data/real/retrieval_config.json` is M2's post hoc **score-audited** recipe (R2): `tau_abs` 0.7471, `tau_strong` 0.818, `min_melodic_movement` 6.0. It was fitted on a different composition (Bach BWV 1043, with Handel and Brandenburg controls) and used no Air or Canon data, but it was set *after* recounting BWV 1043 bars 10–12 from the score. The strict preregistered point (R1, `tau_abs` 0.8075, frozen truth) admitted 0/8 Air queries. See `docs/research/real-calibration.md`.

R2 on the 12 development windows (`tests/test_real_search.py`):
- 5/8 Air queries matched at the right place (onset error 0.1–0.5 s, IoU 0.96–0.98 against score-derived repeat spans); 1/8 abstained just below the threshold; 1/8 was refused by the melodic-movement guard.
- **1/8 matched the wrong passage.** Q1 (De Bra 1.5–17.4 s) finds the right recording but lands at 206.5 s instead of 1.7 or 49.7 s (similarity 0.7549). A selection that starts on the long opening note can still mis-localize.
- 0/12 false accepts: 0/4 Canon queries and 0/8 Air queries with the true partner removed.

Every R2 admission is below `tau_strong`, so the app labels it *possible*. These are separate cases, not a rate. Air and Canon were seen while choosing the method, so this is a development demonstration, not a blind test against the frozen evaluation set. Other limits: A/B mapping is proportional and approximate under uneven tempo; only 22.05 kHz mono 16-bit WAV is accepted; no human listening session, manual screen-reader test or axe-core run has been done.

## How it works

`theme_finder/provenance.py` checks rights and hashes, `features.py` builds 10 fps two-stream pitch-class features with NumPy, `index.py` caches them and groups duplicates from the audio, `align.py` runs a 12-shift × 25-tempo rigid match then banded subsequence DTW, and `search.py` is the only retrieval entry point for both `server.py` (loopback API and static UI in `web/`) and `cli.py`. The query recording and its duplicates are excluded, and no labels are read at runtime. Design records: [ADR 0001](docs/adr/0001-numpy-only-runtime.md), [ADR 0002](docs/adr/0002-playwright-dev-dependency.md), [ADR 0003](docs/adr/0003-rigid-tempo-grid-then-banded-dtw.md).

The earlier seven-track synthetic library walkthrough, its acceptance runner and results are kept at commit `80fa80b`.

## Who did what

Code and docs were written by crew agents through T3 following Paapa's brief (`docs/brief.md`); the ledger (`ops/board.py show`) records tasks, artifacts and the run log. The recordings belong to their credited performers and arrangers.
