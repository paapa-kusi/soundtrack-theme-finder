# R3: Product and systems research

Owner: `r3-product-systems` (claudeAgent / claude-sonnet-5-5). Ledger task R3. Base `e4de43f`. Written 2026-12-09.
Hands off to: orch, then the listening-UI and release/reliability builders. The retrieval builder only needs the interface in §7.

## 0. Bottom line

1. **No reference tool does our exact task.** That task: select a short phrase in one *audio* recording, and the app finds and plays the corresponding phrase in a *different arrangement* with a timestamp. Peachnote searches OCR'd *scores* by interval n-grams. Soundslice switches between recordings that a human has already synced to notation. Moises loops sections it detects *within one song*. Every comparison below is therefore a **product reference**, not a benchmark. Do not publish competitor numbers.
2. **The closest prior art is academic, not a consumer product.** It is "audio matching" from Müller's FMP: CENS chroma with subsequence DTW, which returns positions in other performances. That is also the natural baseline. Segment-level version matching (CLEWS, ICML 2025) and sample identification are research systems. Neither ships a listener-facing phrase locator. Two web searches found no current consumer app that does audio-to-audio phrase retrieval with timestamps. That is absence of evidence, not proof.
3. **The user task we improve:** *"From a 3–15 s phrase I marked in one recording, hear the matching phrase in another arrangement in one action, then flip A/B at the same musical position, and get an honest 'no reliable match' when there isn't one."* Today this takes manual scrubbing (any player), prior manual syncing (Soundslice), or guesswork.
4. **CPU is not the bottleneck at demo scale (measured, synthetic).** On the i9-9880H, numpy subsequence DTW over all 12 transpositions takes the following p50 times: **17–21 ms** at 2 Hz features for a 10 s query against 30 three-minute tracks, and **511 ms** at 10 Hz. Recommendation: coarse search at 2 Hz, then refine timestamps at 10 Hz on the top few candidates. Details in §5.
5. **Smallest dependable architecture:** one Python process. It contains a shared `search()` used by both the CLI benchmark and a stdlib or tiny HTTP server, a file-based index keyed by content hash and preprocessing version, and one static page using Web Audio for the A/B and loop player. There is no database, queue, embeddings store, or build step. Details in §6.

## 1. Method and evidence classes

| Class | Meaning in this doc |
|---|---|
| **Tested** | I ran it on this machine in this session. The only item in this class is the synthetic latency probe in §5. |
| **Documented** | Read from the vendor's or author's own page in this session (fetched 2026-12-09). Quotes are short and verbatim. |
| **Secondary** | Seen only in search snippets or third-party pages. Marked as such and never used for a decision. |
| **Not reached** | The fetch failed or the item was not attempted. Listed so no one assumes it was checked. |

None of the competitors were **tested hands-on**. Each one needs an account, an upload, or interactive browser work. The brief and AGENTS.md forbid accounts and uploads without Paapa's per-item approval, and browser work was not part of this task. §2 says what a fair hands-on test would need.

## 2. Competitor and prior-art walkthroughs

### 2.1 Peachnote Music Ngram Viewer (documented, product reference)
Source: https://www.peachnote.com/info.html (footer © 2021, no update date shown).
- **Corpus is symbolic.** It is "around 1,600,000 OMR'ed sheets from some 160 thousand scores" from IMSLP, the Library of Congress, and Duke. There is no audio.
- **Query is an interval sequence.** The example is "a 7-gram, '0 1 2 0 -2 -1 -2'" where "the numbers represent differences between consequent notes". Matching is "up to a [pitch] shift", which makes it transposition-invariant by design. Tempo does not apply.
- **Results** are a graph of occurrences by year plus "the list of scores containing the given melody" (up to 88 per period). There are no recordings and no timestamps.
- **Stated limits:** n-grams of length ≤ 15 ("melodies of up to sixteen notes or chords"), ≥ 3 occurrences per year, polyphony flattened per voice, melody-only search, and acknowledged OMR errors.
- **Lesson for us:** interval (relative-pitch) encoding is the established way to get key invariance. That supports R1's interval or transposition-search baseline. Peachnote cannot take an audio span, so it is out of scope as a benchmark.
- **Fair test possible?** Only a symbolic one: type a dev-set theme's interval string into Peachnote. Its result would describe IMSLP, not our catalog, so it is **not comparable**. Classify it as a product reference.

### 2.2 Soundslice multiple recordings (documented, product reference)
Sources: https://www.soundslice.com/help/en/creating/recordings/173/multiple-recordings/ ; https://soundslice.com/help/en/player/basic/79/switching-recordings/ ; https://www.soundslice.com/blog/310/new-features-and-fixes-may-2026/ (dated May 22, 2026).
- **Alignment is manual and per recording.** "Each recording has its own syncpoints". Recordings may have "wildly different tempos or different feels". Syncpoints can be copied between recordings of the same performance.
- **Switching:** viewers can switch "at any point, even during playback", from a control-bar interface. The default recording is the bottom one in the list.
- **Position preservation is not documented on either help page.** A Soundslice changelog entry, seen in a search snippet only (secondary), describes fixing a case where "we wouldn't maintain the playhead position through the switch". That implies position preservation is intended. Not verified.
- **The anchor is notation.** Recordings are synced to a score that a human transcribed and synced. There is no search across recordings.
- **Lesson for us:** this is the reference UX for "switch arrangement without losing your place". Soundslice gets there through human syncpoints against a shared score. We have to derive the mapping from the alignment path (§3.4). Where our path is uncertain, say so instead of pretending to sync like Soundslice.
- **Fair test possible?** It needs an account and uploading audio into a slice, which is forbidden without approval. **Documented only.**

### 2.3 Moises Sections (documented, product reference)
Sources: https://moises.ai/features/song-parts (no date) ; https://moises.ai/blog/moises-news/new-song-sections-feature/ (Sep 11, 2023). The help article at https://help.moises.ai/hc/en-us/articles/10138829000988-How-do-I-use-Sections returned **HTTP 403** (two URL variants). **Not reached.**
- **Detection is automatic and within one song.** "Within seconds, our app will identify and display each song's sections". "Each beginning section will precisely start at the right downbeat." The method is not disclosed.
- **Looping is one tap.** Tapping a section "will automatically create a looping". Multiple sections can be selected and sections can be renamed (Intro/Verse/Chorus presets). Loops are "with downbeat precision".
- **Platforms and plan:** Web, desktop, iOS, and Android. "Premium users can … loop sections of all the songs in their library without limitations". Free-tier limits were not verified. Search snippets conflict (secondary).
- **Input** is "Upload any song from your library or any public URL", which means server-side processing.
- **Lesson for us:** one-tap looping and downbeat-snapped loop edges are the bar for "loop the phrase". Snapping span edges to beats is a candidate refinement, not a slice requirement. Moises shows the processing ("within seconds"), and we should show indexing state the same way. It does nothing across tracks.
- **Fair test possible?** It needs an account and an upload of audio, which is a privacy and rights problem. **Documented only.**

### 2.4 Closer audio-to-audio prior art
| Item | What it does (documented) | Closer than the three above? | Usable by us |
|---|---|---|---|
| **FMP audio matching** (Müller, AudioLabs). https://www.audiolabs-erlangen.de/resources/MIR/FMP/C7/C7S2_AudioMatching.html | "given a short query audio clip … retrieve all excerpts from all recordings … that musically correspond to the query". It uses CENS chroma (10 Hz STFT chroma smoothed to 2 Hz) and subsequence DTW with steps {(2,1),(1,2),(1,1)}. Output is a matching function whose minima give positions. It notes the task is harder across very different instrumentation. Transposition was not covered in the part I read. | **Yes, this is our exact task as research.** No listener UI. | As the R1/retrieval baseline. Its code license was not checked this session, so reimplement from the description rather than copying. |
| **CLEWS** (Serrà, Araz, Bogdanov, Mitsufuji; ICML 2025). https://arxiv.org/abs/2502.16936 , https://github.com/sony/clews | Segment-level musical version matching ("e.g., 20s chunks"). Code is MIT. Checkpoints are on Zenodo (license **not verified**), trained on SHS100K/DiscogsVI. The inference script embeds whole files, so locating a segment would have to be built on top. | Closer in task. Coarse in time (20 s). | Candidate for the "frozen pretrained encoder" comparison **only after** R1/R2 verify checkpoint terms. Until then it is excluded (unknown rights). |
| **Sample identification** (Cheston, Van Balen, Durand, 2025). https://arxiv.org/abs/2502.06364 | Robust to pitch shift and time stretch. Locates "the position of a sample to within five seconds" for half of the tested recordings. No code linked on the abstract page. | Adjacent: samples, not re-arranged themes. | A calibration point: even research systems localize coarsely. Report timestamp accuracy honestly. |
| **trackswitch.js** (AudioLabs). https://github.com/audiolabs/trackswitch.js , MIT | Web player in which "listeners switch between alternatives without interrupting playback". Has looping controls and keyboard shortcuts (keys not listed in the README). | Closer for **A/B UX**, no search. | A UX reference. It could be tested locally under MIT. Not run this session. |
| **WhoSampled** | Human-curated sample relations from a moderated community (secondary sources only). The site refused automated fetch (403). | Human curation, not retrieval. | A product reference for "two excerpts side by side". Not reached. |
| LIVI (Deezer et al., 2026). https://arxiv.org/abs/2601.11262 | Cover retrieval with lyrics-informed embeddings, at track level. | No timestamps, and needs lyrics. | Not relevant to instrumental themes. |
| Consumer hum-to-search (Google, SoundHound) | Identifies a public catalog song from humming (secondary). | Track-level, public catalog. | Out of scope. |

## 3. Listener flow specification

### 3.1 Default screen (desktop)
```
┌ Library (left, collapsible) ┐┌ Now playing: "Quiet Piano Theme" · composer/attribution ──────────┐
│ ● Quiet Piano Theme         ││ [waveform with selection overlay ███▓▓▓▓███]  0:42 ─ 0:50 (8.0 s)  │
│ ● Boss Battle               ││ ▶ Play   ⟲ Loop phrase   Start [0:42.0 ±] End [0:50.0 ±]           │
│ ◌ Town at Night (indexing…) ││ [ Find this theme ]   (Searches 23 tracks · excludes this track)   │
│ ⚠ Rain Variation (unavail.) │└────────────────────────────────────────────────────────────────────┘
└─────────────────────────────┘┌ Matches ────────────────────────────────────────────────────────────┐
                               │ 1 Boss Battle  1:42–1:50  ● Strong match  key +3 · ~1.3× faster ▶ A/B│
                               │ 2 Title Screen 0:12–0:21  ◐ Possible match                     ▶ A/B│
                               │ Why these matched? (evidence: score, threshold, alignment) ›        │
                               └─────────────────────────────────────────────────────────────────────┘
┌ Compare bar (sticky) ── [A Quiet Piano 0:45]  ⇄  [B Boss Battle 1:45] ── ▶ ⟲ ─ position-linked ──┐
```
No charts on the default screen. Evidence is one click away ("Why these matched?" opens alignment details, raw score, threshold, and versions). There is no autoplay.

### 3.2 Span selection
- Three equivalent input methods, all required:
  1. Drag on the waveform.
  2. Drag the two handles. The handles are a two-thumb slider, per the APG multi-thumb slider pattern.
  3. Set start or end at the playhead with keys `[` and `]` or buttons.
  Numeric start/end fields with ± nudge buttons are the non-drag alternative WCAG 2.5.7 requires.
- Constraints: minimum 2 s and maximum 30 s, with the default suggestion around 8 s (R1 may tune it). Out-of-range input is clamped, and the clamp is announced.
- "Find this theme" stays enabled whenever a valid span exists. If there is no span, pressing it creates one from the playhead to +8 s and says so ("Using 0:42–0:50").

### 3.3 Search and result states
Each state has its own text, icon, and announcement, never color alone. The API returns a typed `status` (§7). The UI never decides a match on its own.

| State | Trigger | UI | Recovery |
|---|---|---|---|
| `searching` | request in flight | Results region `aria-busy=true`. After 300 ms, show "Searching 23 tracks…". | Cancel (Esc) |
| `match` | ≥1 candidate passes the frozen threshold | Up to 5 rows: track, start–end timestamp, strength in words ("Strong match" or "Possible match"), and key shift and tempo ratio in plain words. Focus moves to the results heading. | — |
| `no_reliable_match` | no candidate passes the threshold, even if one ranked first | "No reliable match in 23 tracks." Buttons: **Widen phrase** (+2 s each side), **Try another phrase**, and a collapsed "Show closest below threshold", labeled as unreliable and with no A/B emphasis. | Widen or retry |
| `partial` | some catalog tracks are not indexed | Results as usual plus "Searched 21 of 23 tracks. 2 are still indexing." | Auto-refresh offer when indexing finishes |
| `not_indexed` | the query track itself is not indexed | "This track is still being prepared for search (40%)." The Find button is disabled and shows that reason as visible text, not only `disabled`. | Wait, with progress |
| `unavailable` | the audio file is missing, its hash doesn't match the manifest, or rights are revoked | The library row shows ⚠ "Unavailable". The track can't be played or searched and is never returned as a match. | None. Explain why. |
| `failed` | exception or timeout | "Search failed. This is a problem with the app, not with the phrase you chose." Show an error id and a Retry button. | Retry |

Default exclusions: the query recording and near-duplicates are filtered by the manifest's family/duplicate fields, with a visible note, "excludes this track". An evidence-panel toggle can include them, for debugging only.

### 3.4 Position-preserving A/B and loop (core interaction)
- **A** is the query span `[qa, qb]` in track Q. **B** is the match span `[ma, mb]` in track M.
- The search returns a downsampled monotone **alignment path**, a list of (q_time, m_time) pairs, with each match. Toggling at playhead `t` in A starts B at `f(t)`, where `f` is piecewise-linear interpolation of the path. Toggling back uses `f⁻¹`. If no path is available, fall back to proportional mapping `ma + (t−qa)·(mb−ma)/(qb−qa)` and show "approximate position".
- **Fit with `docs/plan/spec.md`:** the spec starts with normalized-phase (proportional) mapping. R3 agrees for the first slice: ship proportional mapping and add path mapping only if falsifier 3 (§9) shows proportional mapping misses the beat on tempo-changed pairs. In either case, re-anchor after seeks and clamp to span bounds.
- Looping applies to whichever side is active, and **stays on across toggles**. The loop range for B is `[ma, mb]`.
- Implement with Web Audio:
  - One `AudioContext`.
  - Decode Q and M into `AudioBuffer`s.
  - For each side, an `AudioBufferSourceNode` with `loop=true`, `loopStart`, and `loopEnd`, started with `start(when, offset)`, which gives sample-accurate loop edges.
  - A 15–30 ms `GainNode` crossfade when toggling, to avoid clicks.
  - `<audio>` with `timeupdate` loops is too coarse (event granularity is about 250 ms), so it is a fallback only.
- The AudioContext is created or resumed on the first user gesture (needed on iOS Safari and for autoplay policies). There is no autoplay.
- Keep **one** shared `PlaybackState {activeSide, playing, loop, positionSec}` model and drive both the visuals and the announcements from it. That keeps the keyboard, pointer, and screen-reader paths consistent.

### 3.5 Keyboard, focus and announcements
- Shortcuts are active only while focus is inside the player or results region. A setting turns them off, which satisfies WCAG 2.1.4 Character Key Shortcuts. `?` lists them.
  - `Space` play/pause
  - `[` / `]` set start/end at playhead
  - `←`/`→` move the focused handle 0.1 s, and `Shift` with them moves 1 s
  - `F` find
  - `T` toggle A/B
  - `A`/`B` jump to a side
  - `L` loop
  - `J`/`K` previous/next match
  - `Esc` cancel the search
- Every control is a native `<button>` or `<input>`, or follows the APG slider pattern with `aria-valuetext`, for example "start 0 minutes 42 seconds".
- Focus is visible (WCAG 2.4.7) and not hidden behind the sticky compare bar (2.4.11).
- One `aria-live="polite"` status region (WCAG 4.1.3). Announce state transitions only, never the moving playhead. Example messages:
  - "Searching 23 tracks."
  - "3 matches. Best: Boss Battle, 1 minute 42 to 1 minute 50, strong match, 3 semitones higher."
  - "No reliable match in 23 tracks. You can widen the phrase."
  - "Now playing B, Boss Battle, at 1:45. Loop on."
  - Failures use `role="alert"`.
- Strength cues use **text plus a shape icon**. Color is supplementary (WCAG 1.4.1).
- `prefers-reduced-motion`: no animated waveform scroll or smooth transitions; the playhead jumps. Audio behavior is unchanged.

### 3.6 Mobile layout
- Single column: now-playing card, then the waveform at full width, then results. The compare bar becomes a sticky bottom transport.
- Touch targets are at least 44×44 px, above the WCAG 2.5.8 floor of 24 px. Span handles get enlarged invisible hit areas.
- Precise selection uses nudge buttons and "set at playhead", not fine dragging.
- No hover-only information. Test at 375×667 and 390×844, portrait.

## 4. Fresh-reviewer protocol (from brief §6)
Give the reviewer only the prompt "Find where this phrase comes back". Record:
1. Time to the first span selected.
2. Time to the first match auditioned.
3. Hesitations, with the place each one happened.
4. Whether they found A/B and loop unprompted.
5. What they did on a no-match query.
Fix the single biggest hesitation, then rerun. Label it **single-reviewer and qualitative**.

## 5. CPU latency

### 5.1 Measured probe (tested, synthetic, not accuracy)
Script: `scratchpad/sdtw_bench.py`. It is not in the repo. The method is fully described here so a builder can reproduce it:
- numpy 2.1.3 and Python 3.13.5 on the i9-9880H.
- Random L2-normalized 12-d features, with 3-minute tracks.
- Subsequence DTW with steps {(1,1),(2,1),(1,2)}, vectorized per query row, over all 12 cyclic transpositions.
- Cosine cost.
- Warm runs, n=9, numpy BLAS in multi-threaded mode. A single-thread run at 2 Hz gave similar numbers.

| Catalog | Feature rate | Query 5 s | 10 s | 20 s |
|---|---|---|---|---|
| 30 tracks | 10 Hz | 198 ms | 511 ms | 1015 ms |
| 100 tracks | 10 Hz | 893 ms | 1778 ms | 3538 ms |
| 30 tracks | 2 Hz | 6 ms | 21 ms | 38 ms |
| 100 tracks | 2 Hz | 31 ms | 63 ms | 92 ms |

Values are p50. The max of 9 runs was within 10% of p50. The probe excludes audio decode, feature extraction, refinement, JSON, and HTTP.
**Implication:** search at 2 Hz (as in FMP's CENS), then refine the top 3–5 candidates at 10 Hz inside a ±10 s window. That keeps server search well under 100 ms at demo scale on pure numpy, with no need for numba or a GPU. numba 0.61 is already installed but is not needed yet.

### 5.2 Budgets to adopt (proposed; the orchestrator confirms)
| Measure | How | Proposed budget |
|---|---|---|
| `search()` time, warm | CLI benchmark, p50/p95 over dev queries | p95 ≤ 300 ms for ≤ 50 tracks |
| `search()` time, cold | new process plus index load, then the first query | ≤ 3 s |
| Click → results rendered | `performance.mark` around fetch and render, read by Playwright | p95 ≤ 1 s |
| A/B toggle → new source scheduled | `AudioContext.currentTime` delta in a test hook | ≤ 50 ms, excluding device `outputLatency`, which should be reported separately |
| Track decode, first time | `decodeAudioData` timing | report it. Prefetch the top match's audio while results render. |
| Index build | CLI per track | report the realtime factor. Not on the interactive path. |
Report hardware, the thread count (`OMP_NUM_THREADS`), and warm vs cold for every number. Never mix synthetic probe numbers with real-audio numbers.

## 6. Smallest dependable architecture
```
catalog/manifest.json      (data lane: rights, sha256, family, split, duplicate group)
audio/*.wav                (dev library; WAV avoids MP3/AAC encoder-delay timestamp offsets)
index/<sha256>.<prepver>.npz   (features at 2 Hz + 10 Hz, peaks for the waveform)
stf/features.py   audio → chroma/CENS, PREPROC_VERSION constant
stf/index.py      build/load/status per track; status ∈ indexed|indexing|unavailable|failed
stf/search.py     search(SearchRequest) -> SearchResult   ← the ONLY retrieval path
stf/cli.py        bench/predict: calls search(), writes raw predictions JSONL
stf/server.py     static files + GET /api/library, GET /api/status, POST /api/search, GET /audio/<id>
web/index.html, web/*.js   vanilla ES modules, Web Audio player, no build step
```
- **Bind to loopback (127.0.0.1) only**, as `docs/plan/spec.md` requires. Same-origin API, so no CORS.
- **One process, read-mostly.** A missing or stale index file (from a hash or version change) yields `indexing`. A background thread builds it and `/api/status` reports progress. A missing file or hash mismatch yields `unavailable`. There is no database or queue.
- **Shared path.** The CLI and the server both import `stf.search.search`. A test asserts that both produce byte-identical JSON for the same request.
- **Cache keys** = (audio sha256, PREPROC_VERSION). Search results can be memoized by (request, index version) later (brief §7), but that is not needed for the slice.
- **Waveform peaks are precomputed** server-side, about 1,000 points per track, so the page draws immediately without decoding.
- **Audio serving.** The Web Audio path fetches whole files, so HTTP Range requests are not needed for the core player. If an `<audio>` fallback is used, Safari needs Range support. Either add a small Range handler or document the limitation.
- **Dependencies.**
  - numpy and scipy are already present.
  - An audio decoder is needed, either `soundfile` or ffmpeg through subprocess. ffmpeg 8.1.1 is installed.
  - Chroma can come from `librosa`, which is not installed, or a short numpy implementation.
  - Write an ADR for each choice. Prefer stdlib `http.server` (ThreadingHTTPServer) over a web framework unless an ADR justifies one.
- **Telemetry (later)** logs timings and statuses only, never audio or features.

## 7. Interface for the UI and retrieval builders (proposal)
```jsonc
// POST /api/search  (same dataclasses used by cli.py)
{"track_id":"q01","start_sec":42.0,"end_sec":50.0,"max_results":5,"include_duplicates":false}
// response
{"status":"match|no_reliable_match|not_indexed|failed","searched":21,"catalog":23,
 "pending":["t07","t11"],"threshold":0.31,"index_version":"cens-v1+sha...","elapsed_ms":38,
 "matches":[{"track_id":"m04","start_sec":102.1,"end_sec":110.4,"score":0.12,
   "strength":"strong|possible|below_threshold","key_shift_semitones":3,"tempo_ratio":0.77,
   "path":[[42.0,102.1],[43.0,102.9],"…"],"attribution":"…"}],
 "error_id":null}
```
`strength` is computed server-side from the frozen thresholds, so the UI never decides.

## 8. Competing explanation (rival hypotheses)
- **R-a: The value is aligned switching, not search.** Soundslice and trackswitch.js show that listeners already get the "hear the connection" moment once versions are known and aligned. With a small catalog where the user already knows which tracks are related, scrubbing manually might be as fast as automatic search, and search adds false-match risk. If so, product effort belongs in the A/B and alignment, and search mainly earns its place on larger catalogs and no-match honesty.
- **R-b: Perceived speed is dominated by audio load and span selection, not retrieval.** The probe shows search is tens of milliseconds. Decode, fetch, and fiddly span selection may dominate time to first audition.

## 9. Cheap falsifiers (each ≤ 1 hour once the slice runs)
1. **R-a (search vs manual).**
   - Setup: the fresh reviewer, or Paapa, does 3 dev queries two ways on the same dev catalog: (i) with "Find this theme", and (ii) told the target track, scrubbing manually to the phrase.
   - Measure time to first correct audition.
   - If (ii) is ≤ (i) on all 3 queries, R-a holds at this catalog size. Report that, and shift emphasis to A/B and no-match honesty.
   - Label the result as n=1–2 and qualitative.
2. **R-b (where the time goes).**
   - Instrument span-done → find-click → results → first audio frame.
   - If the time between `search()` returning and first audio is greater than `search()` time at p50, prioritize prefetch and decode over retrieval speed work.
3. **Path mapping vs proportional mapping in A/B.**
   - On dev pairs with tempo change, toggle at 25%, 50%, and 75% of the span and have a listener mark whether B lands on the same beat.
   - If proportional mapping lands within one beat as often as path mapping, drop path interpolation from the slice. Fewer moving parts.
4. **Latency claim check.** Rerun §5.1 with real dev-audio CENS features through the actual `search()`. If p95 exceeds 300 ms at 2 Hz, the synthetic probe was misleading. Investigate before adding numba.

## 10. Builder handoff

**Listening-UI builder** (files: `web/**`). Acceptance checks:
- [ ] All seven states in §3.3 can be reached in the real app using dev fixtures or a fault-injection flag. Each has distinct text and an icon, and Playwright screenshots exist at desktop 1440×900 and mobile 390×844.
- [ ] Span can be selected by mouse, by touch, and by keyboard only (`[`, `]`, arrows, numeric fields). Playwright keyboard-only run: select a span, find, toggle A/B, loop, and stop, all without a pointer.
- [ ] A/B toggle preserves position. A test hook exposes `positionSec`. After a toggle at t, B's position equals `f(t)` within 50 ms of the computed value. Loop stays on across toggles.
- [ ] The live region announces the §3.5 messages and no playhead spam. axe-core (or equivalent) shows no serious violations. Focus is visible and not obscured. `prefers-reduced-motion` is honored.
- [ ] There is no autoplay, and the AudioContext resumes only on a user gesture.

**Release/reliability builder** (files: `stf/server.py`, `stf/index.py` status, scripts, and docs for runbooks). Acceptance checks:
- [ ] One command starts the demo from a clean checkout on CPU, with no account, key, or network.
- [ ] A test proves the CLI and the server return identical `search()` output.
- [ ] Deleting an audio file gives `unavailable`. Bumping PREPROC_VERSION gives `indexing` with progress, then `indexed`. An injected exception gives `failed` with an `error_id`. All three are covered by tests.
- [ ] The §5.2 timings are printed by a `bench` command with hardware and thread count. Cold and warm are reported separately.

**Retrieval builder** (`stf/search.py`, `stf/features.py`). These are inputs from R3 only; R1 owns the method:
- Implement 2 Hz coarse search followed by 10 Hz refinement.
- Return the `path`, `key_shift_semitones`, and `tempo_ratio`.
- Return a typed `status`. Never return `match` from rank alone.

## 11. Gaps and dead ends
- The Moises help article (403, en-us and default locales) and WhoSampled (403) were not reached. Free-tier limits for Moises are unverified.
- Whether Soundslice preserves position when switching is not documented on its help pages. The only evidence is a secondary changelog snippet.
- The FMP code license and the CLEWS checkpoint license (Zenodo 15045900) were not checked. Treat both as excluded until R1/R2 verify them.
- WCAG 2.2, WAI-ARIA APG, and Web Audio API citations are from standing knowledge of the specs and **were not re-fetched this session**:
  - https://www.w3.org/TR/WCAG22/ (1.4.1, 2.1.1, 2.1.4, 2.4.7, 2.4.11, 2.5.7, 2.5.8, 4.1.3)
  - https://www.w3.org/WAI/ARIA/apg/patterns/slider-multithumb/
  - https://www.w3.org/TR/webaudio/ (`AudioBufferSourceNode.loopStart/loopEnd`, `start(when, offset)`)
  - the MDN page on `prefers-reduced-motion`

  The UI builder should check them against the live specs.
- No competitor was tested hands-on, and no competitor benchmark numbers exist or should be written.
