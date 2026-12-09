# R2 Research Deliverable: Dataset Rights, Evaluation Protocol & Blind Holdout Governance

- **Task / Owner:** `R2` / `r2-data-eval`
- **Base Commit:** `e4de43f`
- **Date:** 2026-12-09
- **Handoff Recipients:** `orch` (for `docs/plan/decision-record.md`), downstream data/retrieval builders (dev-only schemas), and blind scorer (evaluation & seal contract only)
- **Scope Boundary:** Builders receive **development schemas and dev-corpus recipes only**. The private external holdout custody store is restricted to the dataset/evaluation lane and the scorer; its location, contents, labels, and family identifiers are excluded from this document and the crew ledger.

---

## Executive Summary (Decisions for `docs/plan/decision-record.md`)

1. **Fail-Closed Dual-Rights Gate:** Track **composition rights**, **sound-recording rights**, and (for score-derived renders) **instrument/sample-library rights** separately in every asset manifest. Any asset with unknown, unverified, streaming-ripped, game-ripped, `ND` (NoDerivatives), or uncleared `NC` rights is rejected at ingestion (`exit != 0`).
2. **Strict Source-Tier Separation:** Keep `independent_human_recording`, `score_derived_render`, and `generated_augmentation` strictly separated in manifests, splits, and reported metric slices. For the v1 vertical slice (CPU-only Intel Mac, no `fluidsynth`, $0), ship **100% original, deterministic multi-instrument rendered themes** (`score_derived_render`) with explicit provenance labels; **do not claim real-world generalization** until a Stage 2 slice of independently performed, rights-cleared acoustic recordings is evaluated.
3. **Family-First Splits + Production Controls:** Partition by `family_id` (underlying musical theme/composition) **before** any slicing, query extraction, or augmentation. Track `performer_or_pipeline_id` separately to guard against Flexer's artist/album/production leakage effect.
4. **Joint Localization + Open-Set Abstention Metrics:** Never evaluate with track-level `Hit@1` alone. A hit requires **both** a valid non-excluded target track **and** phrase localization (`tIoU >= 0.50`, with sensitivity reporting at `midpoint_in_span` and `boundary_err <= 2.0s`). Tune abstention threshold `tau_accept` on `dev_val` to satisfy a fixed false-accept cap (`FAR <= 5%` on hard-negative lookalikes + genuine no-match queries), reporting `Passage-Hit@1/@3`, `Passage-MRR`, `Coverage`, `FAR`, `AURC`, and `Occurrence-Recall@5`.
5. **Honest Blind Holdout Freeze Status (No Premature Freeze):** The private external holdout store is initialized in **`UNFROZEN_STAGED`** state (**Generation 1**, `0` frozen families, `0` frozen tracks, `0` frozen queries, `0` blind evaluations run). Per Brief §4, freezing is intentionally deferred until `PLAN-0` locks metrics, dev thresholds calibrate on `dev_val`, and disjoint holdout-only families are curated, deduplicated against Dev, and SHA-256 sealed.

---

## 1. Aggregate Blind Holdout Custody Status

| Custody Field | Current Value | Notes |
|---|---|---|
| **Generation** | `1` | Initial staged generation |
| **Freeze State** | `UNFROZEN_STAGED` | Intentionally **not** frozen prematurely |
| **Frozen Families / Tracks / Spans** | `0 / 0 / 0` | Populated only after dev metrics & thresholds lock |
| **Frozen Queries (Pos / Hard-Neg / No-Match)** | `0 / 0 / 0` | Disjoint from Dev families and hashes |
| **Blind Runs Consumed (`burn_count`)** | `0` | No unsealed evaluations performed |
| **Custody Access** | Dataset/Eval lane + Scorer only | Private store path, contents, labels, and family IDs withheld from repo and ledger |

**Why not freeze now?** Freezing before `docs/plan/decision-record.md` locks the exact metric formulas (`tIoU` threshold, tie-breaking, abstention rule) and before a baseline retriever calibrates `tau_accept` on `dev_val` violates Brief §4 (*"Freeze labels, catalog snapshot, acceptance metrics, and thresholds before opening the blind test"*). Staged custody schemas (`freeze_status.json`, `custody_schema.json`) are already in place so sealing is a single deterministic gate once Dev locks.

---

## 2. Music Rights, Allowed Uses & Provenance (Fail-Closed)

### 2.1 Dual-Copyright Legal Baseline
Under U.S. copyright law and international treaties (Berne Convention), every musical audio file embodies **two distinct copyrightable works** that must be cleared independently [1][2]:
1. **Musical Composition (Work):** Melody, harmony, rhythm, arrangement, and lyrics (17 U.S.C. § 102(a)(2)). In the U.S. as of 2026, works published before January 1, 1931 are generally in the public domain; in EU/UK jurisdictions, standard term is composer life + 70 years. Note that a *modern arrangement* of a public-domain melody carries its own derivative copyright unless released under a permissive license.
2. **Sound Recording (Master):** The specific fixation of sounds in a recording (17 U.S.C. § 102(a)(7)). Crucially, **pre-1972 sound recordings** are governed by federal statutory protection under the Music Modernization Act / Classics Protection and Access Act (17 U.S.C. § 1401) with phased public-domain timelines—meaning a public-domain Beethoven score recorded in 1965 is *not* automatically public domain as a recording [2][3].
3. **Synthesis / Sample-Library Rights (for Score-Derived Renders):** Commercial DAW libraries and many free SoundFonts restrict redistributing rendered stems or dataset clips. Programmatic DSP synthesis (pure NumPy/SciPy additive/FM/Karplus-Strong physical modeling) or explicitly MIT/CC0 SoundFonts eliminate third-party sample-library encumbrance.

### 2.2 Fail-Closed License Gate Matrix
Ingestion MUST parse both `composition_rights` and `recording_rights` (plus `synth_rights` when applicable) and enforce the **most restrictive** permission across all layers:

| Rights Combination (Composition + Recording) | Train | Eval | Redistribute in Repo/Demo | Public Playback | Slice / Augment | Policy Decision |
|---|---|---|---|---|---|---|
| **Project-Original (`CC0-1.0` or `MIT/CC-BY-4.0` authored by Paapa/repo)** | Yes | Yes | Yes | Yes | Yes | **ALLOW (Primary v1 source)** |
| **Verified Public Domain (US & EU) + `CC0-1.0` Recording** | Yes | Yes | Yes | Yes | Yes | **ALLOW (Primary Stage 2 real-audio source)** |
| **Verified Public Domain + `CC-BY-4.0` Recording** | Yes | Yes | Yes (with attribution + change notice) | Yes (attribution shown in UI) | Yes (must note changes) | **ALLOW (Mandatory UI attribution)** |
| **Verified Public Domain + `CC-BY-3.0` w/ No-Modified-Redistribution** (e.g., SWD Scarlata/Denk [8]) | Local only (no modified redist.) | Yes | Unmodified original only | Yes (unmodified + attribution) | **No modified clip redist.** | **CONDITIONAL (Stage 2 eval only; never redistribute modified clips)** |
| **`CC-BY-SA` (ShareAlike)** | Caution | Yes | Only if derivative demo adopts SA | Yes | Triggers SA on adaptations | **EXCLUDE from bundled v1 demo** (avoids copyleft entanglement) |
| **`CC-BY-NC` (NonCommercial)** | No (for portfolio/commercial clarity) | Local non-commercial only | **No** | **No** (ambiguous portfolio/hosting exposure) | No | **EXCLUDE by default** |
| **`CC-BY-ND` / `CC-BY-NC-ND` (NoDerivatives)** | **No** (conservative CC guidance [4]) | **No** (blocks slicing/excerpts) | **No** | **No** | **Prohibited** | **HARD EXCLUDE** [4] |
| **Streaming rips (Spotify/YouTube), game-soundtrack rips, unclear sample packs, private uploads, or `unknown`** | **No** | **No** | **No** | **No** | **No** | **HARD EXCLUDE (Fail-closed)** |

### 2.3 Mandatory Provenance & Source-Tier Separation
Every asset row MUST record:
- `source_url_or_origin`, `creator_composition`, `creator_recording`, `composition_rights`, `recording_rights`, `synth_or_sample_rights`, `rights_verified_by`, `rights_verified_at`
- Explicit permission flags: `allow_training`, `allow_eval`, `allow_redistribution`, `allow_public_playback`, `allow_derivatives`
- `attribution_text`, `asset_version`, `content_sha256` (raw bytes), `pcm_sha256` (canonical decoded PCM), `near_dup_group_id`
- `family_id`, `performer_or_pipeline_id`, `split` (`dev_train` | `dev_val` | `holdout`)
- **`source_tier`** (strictly one of):
  - `independent_human_recording`: Real acoustic/studio performance recorded independently of other arrangements in the family.
  - `score_derived_render`: Audio synthesized deterministically from symbolic notation/MIDI/code (different arrangements must be genuinely re-arranged in instrumentation, voicing, key, or tempo—not identical MIDI with filter tweaks).
  - `generated_augmentation`: DSP-perturbed copy (pitch-shift, time-stretch, EQ, noise, reverb) of an existing audio track. **Never placed in `holdout` as a substitute for a true arrangement; never pooled into headline cross-arrangement metrics.**

---

## 3. Prior Art Review & Explicit Limits (Primary Sources)

### 3.1 MIREX Discovery of Repeated Themes & Sections (2019) and JKU-PDD
- **Primary Sources:** MIREX 2019 *Discovery of Repeated Themes & Sections* task specification [5]; Collins (2013) *JKU Patterns Development Database* (`JKUPDD-Aug2013`) [6]; `mir_eval.pattern` evaluation toolkit [5].
- **What It Established:** JKU-PDD pairs expert musicological motif/theme annotations with dual symbolic (LISP/CSV/MIDI/Kern) and auxiliary synthesized audio for **five Western classical pieces**: (1) Orlando Gibbons, *The Silver Swan*; (2) J.S. Bach, Prelude & Fugue in A minor, BWV 889; (3) W.A. Mozart, Piano Sonata in F major, K. 282 (2nd mvt); (4) Ludwig van Beethoven, Piano Sonata in F minor, Op. 2, No. 1 (3rd mvt); (5) Frédéric Chopin, Mazurka in A-flat major, Op. 24, No. 4 [6]. MIREX introduced three complementary metric families: **Establishment F1** (did the system discover that a theme repeats at least twice?), **Occurrence F1** (did it find all occurrences of discovered themes?), and **Three-Layer F1** (hierarchical pattern structure), alongside runtime [5].
- **Why It Is Prior Art Only (Limits for Soundtrack Theme Finder):**
  1. **Within-piece discovery vs. cross-track query retrieval:** MIREX evaluates unsupervised intra-piece pattern mining in a single piece, whereas our user selects a 4–12s phrase in Track A and searches for its reappearance in a *different* arranged Track B.
  2. **Score-derived synthesized audio:** JKU-PDD audio is synthesized for verification rather than independently recorded cross-instrumentation performances (e.g., quiet piano vs. brass/percussion boss arrangement).
  3. **No open-set no-match or deliberate lookalike queries:** MIREX assumes repeated patterns exist in every piece; it does not test abstention when a query theme never returns or when a decoy shares rhythm/chords.
  4. **Tiny, stylistically narrow scope & mirror provenance:** Five classical pieces cannot prove cross-genre/soundtrack generalization, and legacy 2013 Dropbox links fragmented into community GitHub mirrors whose per-file redistribution terms must be verified individually.
- **What We Adopt:** Separating **any-match discovery** (our `Passage-Hit@K`) from **all-occurrence completeness** (`Occurrence-Recall@K`), plus explicit runtime measurement.

### 3.2 Spotify Audio & Visual Intelligence Research
- **Primary Sources:** Spotify Research *Audio & Visual Intelligence* portal [7]; Bittner et al. (ICASSP 2022), *A Lightweight Instrument-Agnostic Model for Polyphonic Note Transcription and Multipitch Estimation* (`Basic Pitch`, Apache 2.0) [7]; Spotify research on acoustic vs. collaborative music similarity, joint pitch-lyrics alignment, and semantic IDs [7].
- **What It Established:** Demonstrates that lightweight, instrument-agnostic neural multi-pitch transcription (`Basic Pitch`) can extract note-level + pitch-bend representations on CPU without heavy GPU stacks, and clarifies the gap between **acoustic similarity** (audio features capturing timbre/tempo/key) and **collaborative similarity** (playlist co-occurrence) [7].
- **Why It Is Prior Art Only (Limits for Soundtrack Theme Finder):**
  1. **Closed proprietary catalog:** Streaming catalogs cannot be scraped, downloaded, or redistributed (Brief §4 hard boundary).
  2. **Track-level recommendation != localized motif retrieval:** Global acoustic/collaborative embeddings retrieve tracks with similar mood/timbre/genre—which actively *hurts* cross-arrangement motif retrieval when the target changes from solo piano to full orchestra (same-timbre decoys outrank cross-timbre true themes).
  3. **Checkpoint verification required:** Even open-source Spotify tools like `Basic Pitch` require verifying exact model license, Intel Mac CPU latency, and accuracy against a deterministic pitch/chroma baseline on `dev_val` before earning a place in the retrieval pipeline (Brief §5).

### 3.3 Adjacent MIR Benchmarks (Version ID, Leitmotifs & Rights-Cleared Multi-Performance Audio)

| Benchmark / Corpus | Primary Source | Core Contribution to Our Design | Exact Rights & Task Limits |
|---|---|---|---|
| **Da-TACOS** (2019) & **Discogs-VI** (2024) | Yesiler et al., ISMIR 2019 [9]; Araz, Serrà & Bogdanov, ISMIR 2024 [10]; Yesiler et al., IEEE SPM 2021 [11] | Gold standard for **clique/family-level train/val/test splits** (up to 348k cliques) and cover/version-ID scalability trade-offs. | Distributes precomputed features or YouTube IDs only—**no rights-cleared audio** for local playback; **track-level** retrieval without phrase timestamps. |
| **Wagner Ring Leitmotif Dataset** | Krause et al., ISMIR 2020 [12]; Krause, Müller & Weiß, TISMIR 2021 [13] | Closest conceptual task: recurring dramatic leitmotifs across 16 orchestral recordings with massive tempo, key, and orchestration shifts. | Annotations are open, but audio derives from **copyrighted commercial opera recordings**—cannot ship or ingest raw audio. |
| **Schubert Winterreise Dataset (SWD)** | Weiß et al., ISMIR 2021 [8] | Model for **rights-separated multimodal curation**: PD scores + 1 CC-BY 3.0 live recording (Scarlata/Denk) + withheld commercial versions. | Scarlata/Denk CC-BY 3.0 **forbids redistributing modified audio**; primarily same-song cross-performance rather than cross-track re-arrangement. |
| **OpenScore / Musopen / Slakh2100** | OpenScore (CC0 scores); Musopen (PD/CC0 recordings); Manilow et al. Slakh2100 (CC-BY 4.0) [14] | OpenScore + Musopen provide a clean Stage 2 path for real PD/CC0 performances; Slakh2100 shows multitrack synth separation. | Slakh2100 is **score-derived synth** (not live acoustics); Musopen tracks require per-track verification of *both* composition PD and recording CC0/PD status. |

---

## 4. Annotations, Alternate Matches & Inter-Annotator Disagreement

### 4.1 Phrase-Level Timestamping Rules
- **Unit of Annotation:** Musical phrase/motif span `[start_sec, end_sec]` lasting **3.0s to 15.0s** (typical memorable soundtrack theme: 4–8 bars).
- **Boundary Convention:** `start_sec` marks the first melodic onset (including clear melodic anacrusis/pickup notes); `end_sec` marks the release of the final melodic note *before* pure reverb tail decay (unless the sustain carries the cadence).
- **Label Provenance Stamp (Mandatory — Brief §4 Honesty Rule):** Every span carries `label_provenance`:
  - `original_symbolic_exact`: Derived programmatically from authored score/MIDI timestamps of original Stage 1 compositions, then listening-checked for perceptual boundary alignment (recording any symbolic-vs-audible offset).
  - `single_reviewer_human`: Manually timestamped by a single reviewer (e.g., Paapa) on real recordings; MUST be explicitly disclosed as single-reviewed in every report and dataset card.
  - `dual_annotator_adjudicated`: Independently timestamped by two human listeners and adjudicated (target gold standard for Stage 2 real-audio holdout).
  - `simulated_perturbation`: Programmatically transformed timestamps from a DSP-augmented track (never mixed into headline real-arrangement results).

### 4.2 Alternate Matches & Ambiguous Passages
Soundtrack themes commonly recur multiple times inside a single track (quiet intro, full climax, coda) and across multiple tracks in a family. Every ground-truth span is tagged with `match_validity`:
- `primary_valid`: Clear, unmistakable statement of the theme (exact, transposed, tempo-shifted, or re-orchestrated).
- `alternate_valid`: Valid secondary recurrence—either another repetition in the same track, a slightly ornamented/harmonized variation, or a clear partial statement (`>= 50%` of core motif intervals) that a listener recognizes as the same theme.
- `ambiguous`: Borderline passage (e.g., 2–3 note rhythmic cell, heavily masked inner counter-melody, or annotator disagreement).

**Scoring Rule for Alternate & Ambiguous Matches:**
- **Primary Retrieval Hit (`Passage-Hit@K`, `Passage-MRR`):** A returned `(track_id, [t_start, t_end])` is a **true hit** if it matches *any* `primary_valid` or `alternate_valid` span of the query's `family_id` (on a non-excluded track) with `tIoU >= 0.50`.
- **All-Occurrence Completeness (`Occurrence-Recall@5`):** Fraction of distinct valid target spans (collapsed per non-overlapping occurrence) recovered within the top-5 results—rewarding systems that find both the quiet and climax returns without penalizing systems that rank the alternate match #1.
- **Ambiguity Isolation:** Predictions landing exclusively on `ambiguous` spans are logged in an explicit `ambiguous_hits` slice rather than silently scored as hard errors or clean wins, preventing metric gaming.

### 4.3 Quantifying Inter-Annotator Disagreement
Flexer & Grill (2016) proved that limited human inter-rater agreement establishes a real **upper bound** on MIR system performance [15]; music structure analysis (MSA) benchmarks similarly report boundary hit-rates at both strict (`±0.5s`) and perceptual (`±3.0s`) tolerances because listeners disagree on exact phrase edges [16]. Whenever dual annotation is available (Stage 2 or blind listening audit):
1. **Boundary Agreement:** Report median absolute onset/offset difference (seconds), matched temporal `tIoU`, and boundary hit-rate F1 at `±0.5s` and `±2.0s`.
2. **Match / No-Match Agreement:** Report Cohen's $\kappa$ (2 annotators) or Krippendorff's $\alpha$ ($\ge 2$ annotators) over the 3-level rubric (`2 = clear return`, `1 = ambiguous`, `0 = unrelated`).
3. **Adjudication Rule:** Spans where annotators agree (`2/2`) become `primary_valid`; `2/1` becomes `alternate_valid` or `ambiguous` after listening review; `2/0` triggers adjudication and is quarantined as `ambiguous` if unresolved. If only a single annotator reviewed a slice, report `inter_annotator_agreement: "N/A (single-reviewer)"` honestly—never fabricate agreement scores.

---

## 5. Hard Negatives & Genuine No-Match Queries

A soundtrack listener loses trust instantly if the app confidently jumps to a track that merely shares the same tempo, drumbeat, or chord loop. Both `dev_val` and `holdout` catalogs MUST include four structured hard-negative classes plus genuine no-match queries:

| Negative / Abstention Class | Tag | Musical Construction | Failure Mode Exposed |
|---|---|---|---|
| **Rhythmic / Tempo Lookalike** | `neg_rhythm` | Same BPM, meter, percussion groove, and note-onset rhythm as a target theme, but distinct pitch intervals. | Catches systems over-relying on onset envelopes, tempograms, or beat-synchronous energy. |
| **Harmonic / Chord-Vamp Lookalike** | `neg_harmony` | Same key and chord progression (e.g., `i–VI–III–VII`) with an unrelated top-line melody. | Catches coarse chroma-average or chord-histogram matchers that confuse accompaniment with melody. |
| **Contour / Pickup Lookalike** | `neg_contour` | Shares the opening 2–3 interval pickup or broad up-down melodic arch, then diverges completely. | Catches overly short window matching or coarse global contour embeddings. |
| **Same-Timbre / Production Lookalike** | `neg_timbre_prod` | Completely unrelated melody rendered with the *exact same* instrument patch, room reverb, or performer. | Directly tests Flexer's artist/album/production effect [17][18]—crucial for pretrained audio encoders. |
| **Genuine No-Match Query** | `no_match` | Query phrase from a standalone `family_id` whose **only** catalog track is the query track itself (excluded by default). | Forces true open-set abstention (`status: "no_reliable_match"`) instead of always returning rank-1 noise. |

**Strict Training Separation (Brief §5):** Any hard negatives used to train or fine-tune a learned retrieval model MUST be mined **strictly from `dev_train` families**—never from `dev_val` lookalikes and never from `holdout`.

---

## 6. De-duplication & Near-Duplicate Exclusion

### 6.1 Three-Stage Ingestion De-duplication (Runs Before Splitting)
1. **Stage 1 — Exact File Hash (`content_sha256`):** SHA-256 of raw file bytes; rejects exact duplicate files immediately.
2. **Stage 2 — Canonical Decoded PCM Hash (`pcm_sha256`):** Decode via `ffmpeg` to mono `16,000 Hz`, 16-bit signed PCM, strip container/ID3 metadata, trim leading/trailing silence (`< -60 dBFS`), and RMS-normalize to `-20 dBFS`, then hash PCM bytes. Catches lossless/lossy re-encodes (`WAV ↔ FLAC ↔ MP3 ↔ OGG`) and tag edits.
3. **Stage 3 — Acoustic Near-Duplicate Clustering (`near_dup_group_id`):** Compute lightweight frame-level normalized CQT/chroma sequences (hop `50 ms`) and run fast diagonal cross-correlation over small time lags (`±5 s`). Any track pair with aligned frame cosine similarity `>= 0.92` across `>= 60%` of the shorter track (same recording with mild EQ, remastering, loudness change, or intro/outro trim) is linked into the same `near_dup_group_id`.

### 6.2 Runtime Exclusion Contract (App & CLI Identical)
Per Brief §1, searching with a query span from `query_track_id` MUST exclude by default:
1. `track_id == query_track_id` (self-match),
2. any track with `pcm_sha256 == query.pcm_sha256`, and
3. any track with `near_dup_group_id == query.near_dup_group_id`.

Flags `include_same_track=False` and `include_near_duplicates=False` exist only for diagnostic unit tests and MUST remain `False` in default UI playback and all benchmark runs.

---

## 7. Family-Level Splits Before Augmentation & Performer/Production Holdout

### 7.1 Split-Before-Augment Invariants
Following Da-TACOS / Discogs-VI clique splitting [9][10] and Flexer's artist/album filter principles [17][18]:
- **Atomic Split Unit:** `family_id` (the underlying musical theme/composition). All arrangements, transpositions, tempo variants, stems, remasters, and near-duplicate groups belonging to a theme move together into exactly **one** split: `dev_train`, `dev_val`, or `holdout`.
- **Augmentation Rule:** DSP augmentations (`source_tier: "generated_augmentation"`) may be generated **only after** `split` assignment and **only inside** `dev_train` (for training) or as a clearly tagged diagnostic stress-slice in `dev_val` (never mixed into headline cross-arrangement scores, and never used as primary holdout targets).
- **Automated Leakage Assertions (CI & Pre-Seal Gate):**
  - `families(dev_train) ∩ families(dev_val) == ∅`
  - `families(dev_all) ∩ families(holdout) == ∅`
  - `pcm_sha256(dev_all) ∩ pcm_sha256(holdout) == ∅`
  - `near_dup_group_id(dev_all) ∩ near_dup_group_id(holdout) == ∅`
- **Performer / Production Pipeline Holdout:** Assign distinct `performer_or_pipeline_id` values (distinct acoustic performers in Stage 2; distinct synthesis/arrangement chains in Stage 1) and hold out at least one unseen performer/pipeline group in `dev_val` and `holdout` so reports include `seen_pipeline` vs. `unseen_performer_or_pipeline` slices.

### 7.2 Held-Out Query vs. Index Topology (Brief §4)
A common mistake in retrieval evaluations is confusing *split disjointness* with *empty target indexes*:
- **Correct Topology:** At blind evaluation time, a held-out query from `holdout` family $F_h$ **searches an indexed catalog that contains $F_h$'s true target arrangements** (plus distractor/hard-negative tracks). What is strictly forbidden is allowing $F_h$ (or any track in $F_h$) to influence **training weights, feature scaling/IDF statistics, hyperparameter choice, or abstention threshold selection**.
- **Two Separate Catalogs:**
  - **Dev Catalog (`data/dev/`):** Visible to builders and shipped in the playable demo; contains `dev_val` (and optionally `dev_train`) tracks + Dev lookalikes + Dev no-match tracks.
  - **Blind Holdout Catalog (private custody only):** Indexed exclusively inside the isolated scorer run from sealed holdout assets; never exposed to builders.

---

## 8. Metrics, Calibration & Blind Scorer Protocol

### 8.1 Joint Localization + Open-Set Abstention Metrics
A correct track at the wrong timestamp is a **failure** (Brief §5). Let $P = (t_{\text{track}}, [s_p, e_p], \hat{y})$ be a predicted match and $G = \{(g_{\text{track}}, [s_g, e_g])\}$ be the set of `primary_valid` $\cup$ `alternate_valid` spans for the query's `family_id` on non-excluded tracks.
- **Temporal IoU:** $\text{tIoU}([s_p, e_p], [s_g, e_g]) = \frac{\max(0, \min(e_p, e_g) - \max(s_p, s_g))}{\max(e_p, e_g) - \min(s_p, s_g)}$.
- **Primary Hit Criterion:** $t_{\text{track}} = g_{\text{track}}$ AND $\text{tIoU} \ge 0.50$.
- **Sensitivity Localization Metrics (Reported Alongside Primary):** `midpoint_in_span` ($\frac{s_p + e_p}{2} \in [s_g, e_g]$) and `boundary_err <= 2.0s` ($|s_p - s_g| \le 2.0\text{s}$ and $|e_p - e_g| \le 2.0\text{s}$).

| Metric | Definition | Role |
|---|---|---|
| **`Passage-Hit@1` / `Passage-Hit@3`** | Fraction of positive queries with a `tIoU >= 0.50` valid hit in top-1 / top-3 **accepted** (`score >= tau_accept`) results. | Headline accuracy |
| **`Passage-MRR`** | Mean Reciprocal Rank of first `tIoU >= 0.50` valid accepted hit (0 if abstained or missed). | Headline ranking |
| **`FAR_neg` (False Accept Rate)** | Fraction of (`no_match` $\cup$ hard-negative decoy-only) queries where the system returns *any* accepted match (`score >= tau_accept`). | **Fixed-budget constraint (`<= 5%` on `dev_val`)** |
| **`Coverage` & `Selective Risk` / `AURC`** | Fraction of all queries returning $\ge 1$ accepted match; error rate over covered queries; Area Under Risk-Coverage curve (Geifman & El-Yaniv 2017 [19]). | Calibration / abstention quality |
| **`Occurrence-Recall@5`** | Mean fraction of all valid target occurrences recovered in top-5 accepted results. | Alternate-match completeness |
| **Latency (`p50` / `p95` ms)** | End-to-end query search time on Intel i9-9880H CPU with warm & cold caches. | Systems constraint |
| **Diagnostic Status Hygiene** | Exact separation of `matched`, `no_reliable_match`, `audio_not_indexed`, and `search_failed` (Brief §1). | Contract correctness |

**Promotion Rule (Brief §5 — Making Learned Models Earn Their Place):**
Select `tau_accept` per model on `dev_val` at the **same fixed false-accept budget (`FAR_neg <= 5%`)**. A learned encoder or fine-tuned retriever promotes over the deterministic baseline **only if** it improves `Passage-Hit@1` by `>= +5 percentage points` (or `Passage-MRR` by `>= +0.05`) on `dev_val` **without** breaching `FAR_neg <= 5%` or the CPU latency target (from R3). If the baseline wins or ties, ship the baseline.

### 8.2 Five-Step Blind Freeze & Scorer Protocol
1. **Lock Dev Contract (`eval_contract.json`):** Orchestrator + R1/R2/B1 freeze metric code, `tIoU = 0.50`, `FAR <= 5%`, model commit SHA, and dev-tuned `tau_accept` in the repo (`eval_contract_sha256`).
2. **Curate Holdout-Only Families (Private Custody):** R2 populates the private holdout store with rights-cleared families disjoint in `family_id`, `content_sha256`, `pcm_sha256`, and `near_dup_group_id` from Dev, including all four hard-negative classes and genuine no-match queries.
3. **Seal Generation 1 (`UNFROZEN_STAGED` $\to$ `FROZEN_READY`):** R2 runs the custody seal check asserting zero overlap and zero rights failures, writes `seal_record.json` with SHA-256 digests of audio, manifests, annotations, queries, and `eval_contract.json`, and updates `freeze_status.json`.
4. **Isolated Scorer Execution:** The scorer runs the **exact same retrieval CLI** used by the app and Dev benchmark against the sealed holdout catalog in offline read-only mode, writes an immutable entry to `burn_log.jsonl`, and returns **only aggregate metrics and slice counts** to the repo/orchestrator (zero holdout filenames, paths, labels, or family IDs).
5. **Burn-After-Tuning Rule:** The first sealed run on Generation 1 is the headline blind result. If any threshold, feature, or weight is ever changed after seeing blind results, Generation 1 transitions to `BURNED_DEMOTED` and must be replaced by fresh disjoint families (Generation 2) before another headline comparison.

### 8.3 Human Blind Listening Audit Protocol
Before any milestone release, run a blinded listening check on **12–20 sampled query-result pairs** (stratified across accepted top-1 hits, borderline rejections just below `tau_accept`, and highest-scoring decoys):
- Strip track titles, model names, family IDs, and numerical scores; randomize pair order and A/B presentation.
- Audition synchronized query + matched span clips (with 1–2s musical lead-in) and score each pair on a 3-point scale: **`2` = unmistakable theme return**, **`1` = ambiguous/partial/disputable**, **`0` = false/unrelated match**.
- Report **Human Blind Precision** (`% rated 2` among accepted predictions), annotator count (`single-listener (Paapa)` vs. `dual-listener`), and any discrepancy with automated `tIoU` scores.

---

## 9. Competing Explanation & Cheap Falsification Experiment

### 9.1 Primary Hypothesis ($H_1$) vs. Competing Explanation ($H_2$)
- **$H_1$ (This Proposal):** Valid evaluation of cross-arrangement motif retrieval on a small rights-cleared corpus requires (a) strict `family_id` + `performer_or_pipeline_id` separation before augmentation, (b) genuine re-arrangements separated by `source_tier` from DSP augmentations, (c) multi-cue hard negatives (`neg_rhythm`, `neg_harmony`, `neg_contour`, `neg_timbre_prod`) + no-match queries, and (d) joint timestamp (`tIoU >= 0.50`) + open-set `FAR`-budgeted scoring.
- **$H_2$ (Serious Rival — "Augmentation Proxy & Track-Level Sufficiency"):** Standard MIR practice often substitutes **DSP augmentations** (pitch-shift ±1–6 st, time-stretch 0.75–1.35x, EQ/reverb) on a single track per theme as a fast proxy for true re-arrangements, and relies on **closed-set track-level `Hit@1` / `MRR`** (as in Covers80/SHS100K) assuming passage timestamps and open-set rejection track monotonically with track ranking. $H_2$ is genuinely attractive because it cuts dataset authoring effort by ~5x.

### 9.2 Cheap Falsification Experiment (CPU-Only, <5 Minutes on Intel i9-9880H, $0)
Run the exact baseline retriever (from R1/B1) on the **initial 4 `dev_val` theme families** (once Stage 1 Dev audio is synthesized—zero external downloads, zero GPU):

1. **Part A — Falsifying the DSP-Augmentation Proxy & Production-Leakage Assumption ($H_2$ Claim A):**
   - Evaluate the baseline on two paired query slices from the **exact same 4 `dev_val` theme families**:
     - **Slice A (`generated_augmentation`):** Query track pitch-shifted (+4 semitones), time-stretched (1.20x), and EQ-filtered against its unperturbed source arrangement.
     - **Slice B (`score_derived_render` true re-arrangement):** Solo piano query against a genuinely re-arranged brass/strings/percussion arrangement (altered accompaniment, harmony voicing, tempo, and key).
   - **Shared-Patch Leakage Probe:** Measure the fraction of comparisons where an unrelated `neg_timbre_prod` decoy rendered on the **same synth patch** scores higher than a cross-patch true re-arrangement.
   - **Falsification Thresholds:** $H_2$ Claim A is **falsified** if: (i) `Passage-Hit@1(Slice A) >= 0.85` while `Passage-Hit@1(Slice B)` drops by `>= 25 percentage points`, **OR** (ii) `tau_accept` tuned on Slice A yields `FAR_neg > 15%` or recall drop `> 25pp` on Slice B, **OR** (iii) same-patch unrelated decoys outscore cross-patch true matches in `> 20%` of pairs.
2. **Part B — Falsifying Track-Level / Closed-Set Ranking Sufficiency ($H_2$ Claim B):**
   - On `dev_val` (positive + 4 hard-negative classes + 2 no-match queries), compute closed-set `Track-Hit@1` (ignoring timestamps and no-match queries) vs. joint `Passage-Hit@1 (tIoU >= 0.50)` and unconstrained top-1 `FAR_neg`.
   - **Falsification Thresholds:** $H_2$ Claim B is **falsified** if: (i) `Track-Hit@1 - Passage-Hit@1(tIoU >= 0.50) >= 15 percentage points` (right track, wrong phrase), **OR** (ii) unconstrained top-1 produces `FAR_neg >= 30%` on hard lookalikes/no-match queries while closed-set `Track-Hit@1 >= 0.70`.

**Outcome Action:** If either threshold trips (expected), $H_2$ is decisively rejected and the full $H_1$ protocol stays mandatory. If $H_2$ survives both checks cleanly, we record the empirical evidence in `docs/plan/decision-record.md` and may safely use lighter augmentation proxies for rapid dev iteration (while still keeping blind holdout strictly family-disjoint).

---

## 10. Actionable Handoff for Builders & Scorer (Dev-Only Contracts)

### 10.1 Concrete v1 Vertical-Slice Dev Corpus Recipe (Zero External Rights Risk, No `fluidsynth`)
Because `fluidsynth` is not installed on the target Intel Mac (`docs/crew/setup-handoff.md`) and v1 must run with $0 and clean rights:
- **Stage 1 (Immediate v1 Vertical Slice — `score_derived_render`, `original_symbolic_exact`):**
  - Deterministically compose and synthesize **8 original musical theme families** in pure Python (`numpy`/`scipy` additive + FM + Karplus-Strong plucked/bowed + filtered-noise percussion synthesis, exported as 16-bit 44.1 kHz WAV/OGG via `ffmpeg`).
  - **Split:** `4 families` $\to$ `dev_train` (training & hard-negative mining if learned models run); `4 families` $\to$ `dev_val` (threshold calibration, baseline-vs-learned comparison, and shipped v1 demo catalog).
  - **Per Family:** 2–3 **genuinely distinct arrangements** (45–90s each): e.g., (a) quiet solo piano/electric-piano theme (84 BPM, C minor), (b) intense boss-battle brass/strings/percussion arrangement (132 BPM, F# minor, full chords + ostinato + 2 distinct theme reappearances for alternate-match testing), and (c) plucked harp/music-box reprise (96 BPM, E-flat minor, ornamented variation).
  - **Mandatory Negative & Abstention Tracks in `dev_val` Demo Catalog:**
    - **4 deliberate lookalikes** (one each: `neg_rhythm`, `neg_harmony`, `neg_contour`, `neg_timbre_prod`),
    - **2 genuine no-match standalone tracks** (`no_match` families with zero other arrangements in the index).
  - **Resulting v1 Playable Catalog:** ~14–16 original, musical, rights-cleared tracks (~15 minutes total audio), indexing in seconds on CPU.
  - **Honesty Label:** Ship with an explicit Dataset Card noting v1 is `score_derived_render` (`original_symbolic_exact` timestamps, listening-audited) and does **not** by itself prove generalization to live acoustic recordings.
- **Stage 2 (Post-Vertical-Slice Real Acoustic Expansion — `independent_human_recording`):**
  - Add 3–5 theme families backed by **independently performed, rights-cleared acoustic recordings** (options: (a) Paapa's own recorded acoustic piano/guitar/vocal renditions of original themes under `CC0`/`CC-BY-4.0`, and/or (b) verified public-domain compositions with verified `CC0` Musopen / Wikimedia / Library of Congress recordings, passing the exact same fail-closed rights validator). Report Stage 1 and Stage 2 slices separately.

### 10.2 Dev-Only Data Schemas (Copy-Ready for Data/Retrieval Builders)

**1. `data/dev/manifest.jsonl` (one JSON object per audio track):**
```json
{
  "track_id": "dev_t001_piano",
  "title": "Lantern Walk (Quiet Piano)",
  "audio_relpath": "audio/dev_t001_piano.wav",
  "duration_sec": 62.4,
  "sample_rate_hz": 44100,
  "family_id": "dev_fam_01",
  "performer_or_pipeline_id": "synth_chain_a_piano",
  "split": "dev_val",
  "source_tier": "score_derived_render",
  "track_role": "theme_arrangement",
  "negative_subtype": null,
  "source_url_or_origin": "original:soundtrack-theme-finder/synth_v1",
  "creator_composition": "Soundtrack Theme Finder Project (Original)",
  "creator_recording": "Soundtrack Theme Finder Project (Deterministic DSP Synth v1)",
  "composition_rights": "CC0-1.0",
  "recording_rights": "CC0-1.0",
  "synth_or_sample_rights": "original-pure-dsp-cc0",
  "allowed_uses": {
    "training": true,
    "eval": true,
    "redistribution": true,
    "public_playback": true,
    "derivatives": true
  },
  "attribution_text": "Original demo composition & synth render (CC0-1.0).",
  "asset_version": "1.0.0",
  "content_sha256": "<64-hex>",
  "pcm_sha256": "<64-hex>",
  "near_dup_group_id": "ndg_001",
  "rights_verified_by": "r2-data-eval",
  "rights_verified_at": "2026-12-09T12:00:00-05:00"
}
```

**2. `data/dev/annotations.jsonl` (one JSON object per phrase-level span):**
```json
{
  "span_id": "sp_001",
  "track_id": "dev_t002_boss",
  "family_id": "dev_fam_01",
  "start_sec": 18.20,
  "end_sec": 26.80,
  "occurrence_type": "reorchestrated_transposed_tempo",
  "match_validity": "primary_valid",
  "label_provenance": "original_symbolic_exact",
  "annotator_ids": ["synth_grid_v1", "listening_audit_pending"],
  "key_shift_semitones_from_ref": 6,
  "tempo_ratio_from_ref": 1.57,
  "notes": "Main boss brass entrance; second valid return at 49.50-58.10s."
}
```

**3. `data/dev/queries.jsonl` (one JSON object per benchmark query):**
```json
{
  "query_id": "q_dev_001",
  "query_track_id": "dev_t001_piano",
  "start_sec": 8.00,
  "end_sec": 16.50,
  "query_family_id": "dev_fam_01",
  "expected_outcome": "match",
  "difficulty_slices": ["reorchestrated", "key_shift", "tempo_shift"],
  "negative_trap_track_ids": ["dev_t009_decoy_harmony"]
}
```
*(For a genuine no-match query: `"expected_outcome": "no_match"`, `"query_family_id": "dev_fam_nomatch_01"`, `"difficulty_slices": ["no_match"]`.)*

**4. Shared `predictions.jsonl` Output Contract (App Backend & CLI Benchmark Identical):**
```json
{
  "query_id": "q_dev_001",
  "status": "matched",
  "model_id": "chroma_cqt_subseq_dtw_v1",
  "index_version": "idx_sha256_prefix",
  "threshold_used": 0.62,
  "latency_ms": 42.7,
  "cache_state": "warm",
  "excluded_track_ids": ["dev_t001_piano"],
  "candidates": [
    {
      "rank": 1,
      "track_id": "dev_t002_boss",
      "start_sec": 18.40,
      "end_sec": 26.60,
      "score": 0.81,
      "accepted": true,
      "estimated_semitone_shift": 6,
      "estimated_tempo_ratio": 1.55
    }
  ]
}
```
*(Valid `status` enum strictly: `"matched" | "no_reliable_match" | "audio_not_indexed" | "search_failed"` — Brief §1.)*

**5. `eval_contract.json` (Locked Before Blind Freeze):**
Stores `metric_version`, `tiou_threshold` (`0.50`), `boundary_tolerance_sec` (`2.0`), `far_budget` (`0.05`), `top_k` (`[1, 3, 5]`), `model_id`, `code_commit_sha`, and dev-calibrated `tau_accept`.

### 10.3 Actionable Handoff Checklist by Role
- **To `orch` (`PLAN-0` / `docs/plan/decision-record.md`):**
  1. Adopt the fail-closed dual-rights validator and 3-tier provenance enum (`independent_human_recording`, `score_derived_render`, `generated_augmentation`).
  2. Lock primary metrics (`Passage-Hit@1/@3`, `Passage-MRR` at `tIoU >= 0.50`, `FAR_neg <= 5%` budget, `Coverage`/`AURC`, `Occurrence-Recall@5`) and promotion bar (`+5pp Passage-Hit@1` at fixed `FAR <= 5%`).
  3. Schedule the cheap falsification check (§9.2) on `dev_val` right after the first Stage 1 Dev corpus + baseline retriever land, and schedule blind holdout curation & sealing **only after** `eval_contract.json` locks.
- **To Data / Retrieval Builder:**
  1. Implement `stf validate-manifest` (fail-closed rights check, `content_sha256` + `pcm_sha256` + near-dup clustering, split-before-augment & zero-overlap assertions).
  2. Build the Stage 1 deterministic original Dev corpus (`dev_train` + `dev_val`, 8 families + 4 lookalikes + 2 no-match) conforming strictly to §10.2 schemas.
  3. Ensure the app backend and CLI benchmark (`stf search` / `stf eval`) execute the **exact same retrieval function**, exclude self + `pcm_sha256` + `near_dup_group_id` by default, and emit the exact `predictions.jsonl` status enum.
- **To UI Builder:**
  1. Display `attribution_text`, `source_tier` badge (transparent provenance), match strength in plain language, and distinct UI states for `no_reliable_match` (with "widen selected span" action), `audio_not_indexed`, and `search_failed`.
- **To Scorer (Blind Evaluation Lane Only):**
  1. Never run against the private holdout store while `freeze_status.json` is `UNFROZEN_STAGED`.
  2. Verify `seal_record.json` SHA-256 digests and `eval_contract.json` lock before executing, append every run to `burn_log.jsonl`, and emit aggregate metrics + slice counts only.

---

## 11. Primary Sources & References

1. **U.S. Copyright Office, Circular 56A** — *Copyright Registration of Musical Compositions and Sound Recordings* (distinction between musical works under 17 U.S.C. § 102(a)(2) and sound recordings under § 102(a)(7)). https://www.copyright.gov/circs/circ56a.pdf
2. **U.S. Copyright Law, 17 U.S.C. § 102 & § 1401** — *Subject matter of copyright* and *Unauthorized use of pre-1972 sound recordings* (Orrin G. Hatch–Bob Goodlatte Music Modernization Act / Classics Protection and Access Act). https://www.copyright.gov/title17/92chap14.html
3. **U.S. Copyright Office, 37 C.F.R. §§ 201.35 & 201.37** — Pre-1972 sound recording schedules and noncommercial use regulations requiring separate identification of sound recording and underlying musical composition. https://www.copyright.gov/music-modernization/pre1972-soundrecordings/
4. **Creative Commons Legal Code & FAQ** — `CC0 1.0`, `CC BY 4.0`, and `NoDerivatives (ND)` adaptation/excerpting and AI/ML training guidance. https://creativecommons.org/licenses/by/4.0/legalcode and https://creativecommons.org/faq/
5. **MIREX 2019 Wiki** — *Discovery of Repeated Themes & Sections* (task specification, Establishment/Occurrence/Three-Layer F1 metrics, runtime, and `mir_eval.pattern`). https://www.music-ir.org/mirex/wiki/2019:Discovery_of_Repeated_Themes_%26_Sections
6. **Collins, T. (2013)** — *JKU Patterns Development Database (`JKUPDD-Aug2013`)*, Johannes Kepler University Linz (5 annotated classical works: Gibbons, Bach, Mozart, Beethoven, Chopin; dual symbolic + synthesized audio). https://www.tomcollinsresearch.net/ (and MIREX reference [5])
7. **Spotify Research** — *Audio & Visual Intelligence* portal (including Bittner et al., ICASSP 2022, *Basic Pitch*; acoustic vs. collaborative similarity; joint pitch-lyrics alignment). https://research.atspotify.com/audio-visual-intelligence
8. **Weiß, C., Zalkow, F., Arifi-Müller, V., Müller, M., Koops, H. V., Volk, A., & Grohganz, H. G. (2021)** — *Schubert Winterreise Dataset: A Multimodal Scenario for Music Analysis*, ACM JOCCH / Zenodo (PD scores + CC-BY 3.0 Scarlata/Denk unmodified audio stipulation). https://zenodo.org/records/5139893
9. **Yesiler, F., Tralie, C., Correya, A., Silva, D. F., Tovstogan, P., Gómez, E., & Serra, X. (2019)** — *Da-TACOS: A Dataset for Cover Song Identification and Understanding*, Proc. ISMIR 2019 (clique/work-level cover splits; feature-only distribution). https://github.com/MTG/da-tacos
10. **Araz, R. O., Serrà, J., & Bogdanov, D. (2024)** — *Discogs-VI: A Musical Version Identification Dataset Based on Public Editorial Metadata*, Proc. ISMIR 2024 (`arXiv:2407.15709`; ~348k cliques, clique-disjoint splits). https://arxiv.org/abs/2407.15709
11. **Yeşiler, F., Doras, G., Bittner, R. M., Tralie, C. J., & Serrà, J. (2021)** — *Audio-Based Musical Version Identification: Elements and Challenges*, IEEE Signal Processing Magazine, 38(6), 115–136 (`arXiv:2109.02472`). https://arxiv.org/abs/2109.02472
12. **Krause, M., Zalkow, F., Zalkow, J., Weiß, C., & Müller, M. (2020)** — *Classifying Leitmotifs in Recordings of Operas by Richard Wagner*, Proc. ISMIR 2020. https://archives.ismir.net/ismir2020/paper/000083.pdf
13. **Krause, M., Müller, M., & Weiß, C. (2021)** — *Towards Leitmotif Activity Detection in Opera Recordings*, Transactions of the ISMIR (TISMIR). https://transactions.ismir.net/articles/10.5334/tismir.92
14. **Manilow, E., Wichern, G., Seetharaman, P., & Le Roux, J. (2019)** — *Cutting Music Source Separation Some Slakh: A Dataset to Study the Impact of Training Data Quality and Quantity*, IEEE WASPAA 2019 (Slakh2100, CC-BY 4.0 synthesized multitracks). http://www.slakh.com/
15. **Flexer, A., & Grill, T. (2016)** — *The Problem of Limited Inter-rater Agreement in Modelling Music Similarity*, Journal of New Music Research, 45(3), 239–251. https://doi.org/10.1080/09298215.2016.1200631
16. **Nieto, O., McFee, B., et al. (2014 / 2020)** — Music Structure Analysis boundary evaluation tolerances ($F_{0.5s}$ and $F_{3s}$ hit-rate measures in `mir_eval.segment` / SALAMI). https://arxiv.org/abs/2008.05966
17. **Flexer, A. (2007)** — *A Closer Look on Artist Filters for Musical Genre Classification*, Proc. ISMIR 2007 (train/test artist leakage). https://archives.ismir.net/ismir2007/paper/000180.pdf
18. **Flexer, A., & Schnitzer, D. (2010)** — *Effects of Album and Artist Filters in Audio Similarity Computed for Very Large Music Databases*, Computer Music Journal, 34(3), 20–28.
19. **Geifman, Y., & El-Yaniv, R. (2017)** — *Selective Classification for Deep Neural Networks*, NeurIPS 2017 (risk-coverage curves and selective prediction with abstention). https://arxiv.org/abs/1705.08500
