# R1 Research Memo: Music Information Retrieval for Cross-Track Theme Finding

- **Task ID:** `R1`
- **Owner:** `r1-mir`
- **Base commit:** `e4de43f`
- **Target runtime:** CPU-first on Intel Core i9-9880H (x86_64, 32 GB RAM, macOS, no CUDA; no API key, no LLM in audio search path, no external uploads)
- **Authoritative scope:** [docs/brief.md](../brief.md) (§1, §2, §4, §5), [AGENTS.md](../../AGENTS.md), [docs/crew/setup-handoff.md](../crew/setup-handoff.md)

---

## 1. Problem Formulation (Why This Is Not Standard Cover ID or MIREX DRTS)

Soundtrack Theme Finder solves **cross-track, open-set, local melodic/thematic subsequence retrieval**: given a user-selected query span $q = (\text{track}_q, [t_0, t_1])$ (typically 4–20 s), locate $( \text{track}_r, [s_0, s_1] )$ in a *different* arrangement ($\text{track}_r \neq \text{track}_q$, excluding near-duplicates) and return playable start/end timestamps—or abstain cleanly when evidence is weak.

This differs in three structural ways from adjacent MIR benchmarks:
1. **Intra-opus pattern discovery (MIREX DRTS / JKUPDD)** finds repeated symbolic or score-aligned themes *within* a single piece. As noted in [docs/brief.md](../brief.md) §4, within-piece repetition or score-derived audio does not prove cross-track retrieval across independent arrangements.
2. **Full-track Cover Song Identification (SHS100K / Da-TACOS)** assumes whole-song queries against a closed set where a true cover usually exists and only track-level ranking (MAP / MRR) is scored. Our task requires **subsequence localization** (returning accurate `[start_s, end_s]` inside longer tracks) and **open-set abstention** on lookalikes and no-match queries.
3. **Exact acoustic fingerprinting (e.g., Shazam-style constellation hashes)** assumes identical masters/tempo/pitch and fails under transposition, tempo shifts, or re-orchestration (solo piano $\leftrightarrow$ orchestral/synth boss battle).

---

## 2. Primary Sources

1. **MIREX Discovery of Repeated Themes & Sections & JKU Benchmark:**
   - Collins, T. (2019). *MIREX 2019: Discovery of Repeated Themes & Sections*. https://www.music-ir.org/mirex/wiki/2019:Discovery_of_Repeated_Themes_%26_Sections
   - Meredith, D., Lemström, K., & Wiggins, G. A. (2002). *Algorithms for discovering repeated patterns in multidimensional representations of polyphonic music*. Journal of New Music Research.
   - Meredith, D. (2013). *COSIATEC and SIATECCompress: Pattern discovery by geometric compression*. ISMIR / MIREX.
   - *Relevance:* Defines pattern-discovery baselines and occurrence metrics; establishes why intra-opus symbolic repetition cannot substitute for cross-recording audio evaluation.

2. **Chroma / CENS Audio Matching & Subsequence DTW:**
   - Müller, M., Kurth, F., & Clausen, M. (2005). *Audio Matching via Chroma-Based Statistical Features*. ISMIR / WASPAA.
   - Müller, M. (2015). *Fundamentals of Music Processing: Audio, Analysis, Algorithms, Applications*. Springer (Ch. 7: Content-Based Audio Retrieval — CENS, subsequence DTW, step-size conditions $\Sigma$, path-length normalization).
   - *Relevance:* Canonical CPU-first framework for finding short audio motifs inside longer recordings under tempo and instrumentation changes; directly documents DTW overcompensation when step sizes are unconstrained.

3. **Harmonic-Percussive Source Separation (HPSS):**
   - FitzGerald, D. (2010). *Harmonic/Percussive Separation using Median Filtering*. DAFx-10.
   - *Relevance:* Training-free, fast CPU STFT median filtering that suppresses broadband drum transients before chroma/pitch extraction—essential when matching a quiet piano phrase against percussion-heavy boss music.

4. **Cover Song / Version Identification, Transposition Invariance & Local Alignment:**
   - Ellis, D. P. W., & Poliner, G. E. (2007). *Identifying "Cover Songs" with Chroma Features and Dynamic Programming Beat Tracking*. IEEE ICASSP.
   - Serrà, J., Gómez, E., Herrera, P., & Serra, X. (2008). *Chroma Binary Similarity and Local Alignment Applied to Cover Song Identification*. IEEE Transactions on Audio, Speech, and Language Processing, 16(6), 1138–1151. (HPCP, Optimal Transposition Index [OTI], Smith-Waterman local alignment).
   - Serrà, J., Serra, X., & Andrzejak, R. G. (2009). *Cross recurrence quantification for cover song identification*. New Journal of Physics, 11(9), 093017. https://doi.org/10.1088/1367-2630/11/9/093017 ($Q_{max}$ over curved/disrupted diagonals).
   - *Relevance:* Establishes OTI/circular-shift transposition invariance and local sequence alignment as strong DSP baselines, while highlighting why global key-histogram OTI can misalign short motifs (motivating exhaustive 12-shift search for short queries).

5. **Melody vs. Harmony Representations & Polyphonic Transcription:**
   - Salamon, J., Serrà, J., & Gómez, E. (2012/2013). *Melody, Bass Line, and Harmony Representations for Music Version Identification*. WWW 2012 Companion (AdMIRe), pp. 887–894; expanded in Int. J. Multimedia Information Retrieval, 2(1), 45–58 (2013).
   - Bittner, R. M., Bosch, J. J., Rubinstein, D., Meseguer-Brocal, G., & Ewert, S. (2022). *A Lightweight Instrument-Agnostic Model for Polyphonic Note Transcription and Multipitch Estimation* (Basic Pitch). IEEE ICASSP 2022. https://arxiv.org/abs/2203.09893 (Code/weights: Apache-2.0, `spotify/basic-pitch`).
   - *Relevance:* Salamon et al. show harmony (chroma) is the strongest standalone feature across version shifts, while extracted melody and bass provide complementary discrimination when fused. Basic Pitch provides an Apache-2.0 lightweight multi-pitch/note-event model runnable on CPU for short spans.

6. **Leitmotif Retrieval & Modern Pretrained / Segment-Contrastive Encoders:**
   - Krause, M., Zalkow, F., Zalkow, J., Weiß, C., & Müller, M. (2020). *Classifying Leitmotifs in Recordings of Operas by Richard Wagner*. ISMIR 2020; and Krause, M., Müller, M., & Weiß, C. (2021). *Towards Leitmotif Activity Detection in Opera Recordings*. TISMIR.
   - Li, Y. et al. (2023/ICLR 2024). *MERT: Acoustic Music Understanding Model with Large-Scale Self-supervised Training*. https://arxiv.org/abs/2306.00107 (95M / 330M params; code Apache-2.0, model weights CC BY-NC 4.0).
   - Serrà, J., Araz, R. O., Bogdanov, D., & Mitsufuji, Y. (2025/ICML). *Supervised Contrastive Learning from Weakly-Labeled Audio Segments for Musical Version Matching* (CLEWS). https://arxiv.org/abs/2502.16936 (Code: MIT, `sony/clews`).
   - *Relevance:* Krause et al. document motif transformations in dramatic scores (transposition, ornamentation, reharmonization, orchestration). CLEWS directly targets 10–20 s segment matching (making it a strong candidate learned retriever if paired with local alignment), whereas MERT weights carry a non-commercial CC BY-NC 4.0 license and raw MERT embeddings lack native transposition invariance and timestamp alignment.

---

## 3. Melody Representations & Invariance Trade-Offs

| Representation | Tempo Invariance | Key / Transposition Invariance | Instrument / Timbre Invariance | Reharmonization Resilience | Timestamp Granularity | CPU Cost (i9-9880H) |
|---|---|---|---|---|---|---|
| **HPSS + Tuned Light-Smoothed Chroma / CENS (12-bin)** | Subsequence DTW with slope constraints $\Sigma$ ($\sim 0.5\times$–$2.0\times$ local tempo) | Exact 12-shift circular rotation over all semitones + tuning correction | **High** (octave folding + L2 normalization + HPSS drum suppression) | **Low–Moderate** (accompaniment chords bleed into the 12 bins) | Frame-accurate ($\sim 100\text{ ms}$ at 10 Hz) | **Very low** (ms/query with cached track chroma) |
| **Predominant $F_0$ / Interval Contour ($\Delta$ semitones)** | DTW on voiced frames | **Native** (pitch intervals are transposition-invariant) | Moderate on solo lead; **Poor** in dense polyphonic mixes (octave jumps, accompaniment capture) | **High** *if* lead line is cleanly tracked | Frame-accurate | Low–Moderate (pYIN/MELODIA) |
| **Polyphonic Multi-Pitch / Upper-Register Salience (Basic Pitch or High-Band CQT)** | Subsequence DTW on salience roll / onset-chroma | 12-shift transposition (or interval-projection) | **Moderate–High** (Basic Pitch is instrument-agnostic across pitched instruments) | **Moderate–High** (separates melody register/notes from bass/pad chords) | Note/frame-accurate ($\sim 10$–$50\text{ ms}$) | Moderate (CPU inference feasible for cached catalog + short queries) |
| **Frozen / Contrastive Audio Encoders (MERT / CLEWS)** | Learned across training windows (10–20 s in CLEWS); needs local alignment for sub-span speed changes | MERT: **No** (pitch-sensitive without fine-tuning/shifting); CLEWS: **Learned** via pitch-shift training | **High** (learned across covers/versions) | **Moderate–High** (CLEWS trained on covers) | **Coarse** (chunk/window level; requires deterministic local alignment for precise `[s0, s1]`) | High for MERT-330M; Moderate for CLEWS on short catalogs |

### Critical Technical Nuances for Short-Phrase Soundtrack Retrieval
1. **Standard CENS smoothing is too long for 4–8 s motifs:** Classic Müller CENS uses a smoothing window of ~41 frames at 10 Hz ($\approx 4.1\text{ s}$) designed for 20–60 s structural matching. On a 4–6 s query phrase, a 4.1 s box/Hann window blurs the entire phrase into 1–2 smeared vectors and washes out boundary timestamps. Use **short-window smoothing** ($w \in \{3, 5\}$ frames $\approx 0.3$–$0.5\text{ s}$ at 10 Hz) on HPSS-harmonic CQT chroma for fine alignment, optionally paired with $w=11$ only for coarse candidate filtering.
2. **Do not use global-track OTI for short motif queries:** Computing OTI from a whole track's pitch histogram fails when a motif is in a secondary key/modulation or when the target track modulates between sections. Because a 4–20 s query at 10 Hz has only $M = 40$–$200$ frames, evaluating **all 12 circular shifts** in vectorized NumPy/Numba is trivial ($< 50\text{ ms}$ across dozens of tracks) and exact.
3. **Beat-synchronous chroma is risky as the sole baseline:** Ellis & Poliner (2007) used beat-synchronous chroma, which works well for steady-meter pop/rock covers. Soundtrack cues frequently contain rubato, ambient intros, meter changes ($5/4, 7/8$), and solo piano passages where beat trackers make double/half-time errors. Fixed-rate 10 Hz chroma + slope-constrained subsequence DTW handles rubato and odd meters without beat-tracker fragility.

---

## 4. Strong CPU Baselines (Recommended Progression)

Per [docs/brief.md](../brief.md) §5, build and prove the deterministic baseline first; any learned model must beat it on the same corpus, query spans, and false-accept budget.

### Baseline B0 (Vertical Slice MVP — Deterministic, Zero-ML, CPU-Fast)
1. **Preprocessing (cached by `(audio_sha256, feature_version)`):**
   - Decode mono 22,050 Hz float32 via `soundfile` / `ffmpeg`.
   - Estimate tuning offset (`estimate_tuning`) so non-A440 recordings align to semitone bins.
   - Apply **HPSS** (FitzGerald 2010) to isolate the harmonic spectrogram and suppress percussive transients.
   - Extract 12-bin CQT chroma at **10 Hz** (`hop_length=2205` at 22,050 Hz, or `2048` $\approx 10.77\text{ Hz}$), apply light temporal smoothing ($w=5$ frames $\approx 0.5\text{ s}$), soft thresholding (suppress low-energy noise floor before L2 normalization so quiet frames do not inflate uniform vectors), and L2-normalize per frame.
2. **All-12-Shift Subsequence DTW:**
   - Local cost: cosine distance $c(x_m, y_n) = 1 - \langle x_m, y_n \rangle \in [0, 2]$ (precomputed cleanly for all 12 shifts via matrix multiply $X_{\text{shifted}} Y^T$).
   - Step sizes: $\Sigma = \{(1,1), (2,1), (1,2)\}$ with symmetric weights (e.g., $(1,1): 1.0$, $(2,1): 1.5$, $(1,2): 1.5$ or standard Müller step weights) to allow $\approx 0.5\times$ to $2.0\times$ tempo change while preventing unbounded frame stalling.
   - Normalize accumulated path cost by query length $M$ (or path weight sum) so scores are comparable across query durations.
   - Extract local minima in the subsequence end-cost curve (using non-maximum suppression separated by $\ge 0.5 M$ frames) and backtrack to obtain exact `[start_s, end_s]` and optimal `transposition_semitones`.
3. **Runtime Budget Check (Local Hardware):**
   - Local environment already has `numpy 2.1.3`, `scipy 1.15.3`, and `numba 0.61.0` on Python 3.13.5 (8-core i9-9880H). With Numba-JIT subsequence DTW, scoring a 10 s query ($M=100$) against 30 three-minute tracks ($N=1800$ each) across 12 shifts is $\sim 6.5 \times 10^7$ elementary DP ops ($\approx 20$–$80\text{ ms}$ warm CPU latency).

### Baseline B1 (Melody-Weighted Chroma Fusion — CPU Upgrade if Lookalikes Hurt B0)
- Compute a second 12-bin stream emphasizing **upper-register / melodic salience** (e.g., CQT restricted to $\ge \text{C4}$ / ~261.6 Hz or spectral-flux / harmonic-salience weighted chroma), fused with full-band HPSS-chroma: $D = (1 - \alpha) D_{\text{full}} + \alpha D_{\text{melody}}$ (evaluated on dev set).
- Alternatively, test **Basic Pitch** (`arXiv:2203.09893`, Apache-2.0) posteriorgram / pitch-salience frames on CPU for short queries and cached catalog features as a separate ablation.

### Learned Variant B2 (Only After B0/B1 Work — Brief §5)
- **Candidate Retriever + Local Alignment:** Test **CLEWS** (`arXiv:2502.16936`, MIT code) segment embeddings for coarse top-$K$ candidate pruning, followed by B0/B1 subsequence DTW for exact timestamp localization and abstention scoring. Do **not** use MERT as a shipped default unless licensing (CC BY-NC 4.0) and transposition invariance are explicitly resolved.

---

## 5. Foreseeable False Matches (Failure Taxonomy)

1. **FM1 — Shared Harmonic Skeleton / Chord-Loop Lookalikes:** Two unrelated cues share I–V–vi–IV, i–VI–III–VII, or a minor-third ostinato vamp with completely different lead melodies. Full-spectrum chroma rewards matching chords/bass and ranks the decoy high.
2. **FM2 — Pedal Point / Drone / Sustained Pad:** Boss themes often sit on a single bass pedal or sustained synth fifth. L2-normalizing low-energy or sparse frames turns a single active pitch class into unit vector norm, creating high cosine similarity with any other track resting on that pitch class.
3. **FM3 — Low-Entropy / Overly Short Queries ($< 2.5\text{ s}$):** Marking 1–2 notes or a pause yields too little melodic information to disambiguate across a catalog.
4. **FM4 — Percussive / Distortion Bleed:** Heavy cymbals, taiko drums, or distorted guitars flatten the 12 chroma bins toward `[1/√12, ...]`—causing dense noisy passages to match other dense noisy passages via cosine similarity.
5. **FM5 — Degenerate Time-Warping:** Using unconstrained DTW step sizes $\{(1,0),(0,1),(1,1)\}$ lets one sustained chord in a target track absorb an entire 8 s query (infinite vertical stretch) or skip most of the query.
6. **FM6 — Relative Major/Minor & Modal Confusion under Reharmonization:** A theme originally in C minor harmonized in E$\flat$ major shares the exact pitch-class set; conversely, reharmonizing a theme with chromatic boss chords can push pure chroma scores below unrelated diatonic tracks.
7. **FM7 — Self-Matches and Near-Duplicates:** Querying a track returns the query span itself or a slightly mastered/stem-muted duplicate unless excluded by `track_id` and near-duplicate family ID.

---

## 6. Competing / Rival Explanations (Brief §2)

- **Primary Hypothesis ($H_1$): HPSS-Chroma + 12-Shift Subsequence DTW Is Sufficient as the Core Retriever.**
  In typical soundtrack arrangements (e.g., piano theme returning as orchestral/synth climax), both melody and harmonic progression travel together or preserve strong pitch-class overlap once percussion is suppressed by HPSS. Therefore, short-window HPSS-chroma with slope-constrained 12-shift DTW plus a background-normalized abstention gate will achieve high Track+Span Hit@1 and separate chord-loop lookalikes when combined with upper-register melodic weighting.
- **Competing / Rival Explanation ($H_2$): Full-Spectrum Chroma Is Structurally Conflated with Accompaniment, So Reharmonized Motifs & Chord-Loop Lookalikes Break Chroma Regardless of Alignment Tuning.**
  Under $H_2$, soundtrack re-arrangements frequently keep only the *melodic contour/intervals* while changing the harmony (reharmonization, pedal bass, dense boss chords), while unrelated tracks frequently share common cinematic chord loops (FM1). Because 12-bin chroma pools accompaniment and melody together, no tuning of DTW weights or CENS windowing can cleanly separate reharmonized true themes from chord-loop decoys; instead, a **melody-separated or polyphonic multi-pitch interval representation** (e.g., upper-voice salience or Basic Pitch note-activation roll) is required.

---

## 7. Cheap Falsification Experiment ($0, CPU-Only, Dev Fixtures Only)

Before committing the final retrieval stack or training any model, run this single reproducible ablation on the **development** set only (never touch the external holdout):

1. **Minimal Diagnostic Dev Micro-Slice (can be built with original/CC0 MIDI-rendered or recorded dev themes, 6–10 families):**
   - `true_arranged`: same theme in solo piano vs. brass+strings+drums ($\pm 20\%$ tempo, $\pm 5$ semitones).
   - `true_reharmonized`: identical lead melody over altered minor/chromatic boss accompaniment.
   - `decoy_chord_loop`: identical chord progression & tempo to a query, completely different lead melody.
   - `no_match_unrelated`: distinct tonal/rhythmic tracks with no shared motif.
2. **Competing Pipelines (identical query spans, identical exclusion & abstention protocol):**
   - **Arm A ($H_1$):** HPSS + 10 Hz light-smoothed CQT chroma ($w=5$) + 12-shift slope-constrained sub-DTW.
   - **Arm B ($H_2$):** Upper-register / Basic Pitch multi-pitch salience + 12-shift sub-DTW (and Arm A+B fusion).
3. **Falsification Criteria:**
   - **$H_1$ is falsified** if Arm A scores `< 0.50` Track+Span Hit@1 on `true_reharmonized` OR if the score gap between `true_arranged` and `decoy_chord_loop` collapses (e.g., $\ge 20\%$ false-accept rate on `decoy_chord_loop` at the threshold needed for 80% recall on `true_arranged`).
   - **$H_2$ is falsified** if Arm B drops `> 20` percentage points behind Arm A on `true_arranged` (heavy drums/orchestration causing multi-pitch/melody tracking breakdown) while Arm A maintains strong separation on `decoy_chord_loop`.

---

## 8. Actionable Build Handoff (To Orchestrator & Data/Retrieval Builder)

### 8.1 Shared Retrieval Interface & Status Contract
The app backend and CLI benchmark **must** call the same Python function (e.g., `search_theme(query_track_id, start_s, end_s, catalog, config)`) returning typed records:
- **Required top-level status enum (Brief §1, §6):**
  - `matched`: at least one non-excluded candidate passes both abstention gates.
  - `no_reliable_match`: catalog indexed and query valid, but top candidate fails abstention gates (never return a confident match solely because a track ranked #1).
  - `query_too_short_or_ambiguous`: query $< 2.0\text{ s}$ or chroma temporal variance/energy below floor (UI prompts user to widen selection).
  - `audio_not_indexed`: target catalog/track lacks valid cached features for the active `(feature_version, index_version)`.
  - `search_failed`: decode/alignment runtime failure (distinct from `no_reliable_match`).
- **Required per-candidate fields:**
  - `track_id`, `family_id` (eval/manifest only, never leaked to retrieval), `start_s`, `end_s`, `transposition_semitones` (`0..11`), `raw_distance`, `similarity_score` ($[0,1]$), `z_score` (vs. query-specific background), `margin_over_next`, `confidence_label` (plain language for UI), `alignment_ratio` (`matched_dur / query_dur`).
- **Default Exclusions:** Exclude `query_track_id` and any track flagged as `near_duplicate_group == query_near_duplicate_group` by default.

### 8.2 Mandatory Timestamp Checks (Brief §5)
A correct track at the wrong timestamp is a **failure**, not a hit. Builders and tests must verify:
1. **Joint Track + Span Metric (Primary):** A prediction counts as a hit only if `pred.track_id == true.track_id` AND `span_iou(pred_span, true_span) >= 0.5` (also report onset error $|\hat{t}_{start} - t_{start}| \le 1.5\text{ s}$ and midpoint-in-ground-truth-span). Report Track-only Hit@K separately so phrase-localization errors are visible.
2. **Warping Sanity Bounds:** Reject or penalize any DTW path whose matched span duration violates $0.5 \le \frac{\text{end}_s - \text{start}_s}{t_1 - t_0} \le 2.0$, or whose step-size implementation permits unbounded $(1,0)/(0,1)$ stalls.
3. **Self-Consistency / Synthetic Shift Check:** On a known dev clip, shifting pitch by $+k$ semitones and time-stretching by $1.25\times$ must recover the exact shifted span with `IoU >= 0.7` and `transposition_semitones == (12 - k) % 12` (or $+k$ per sign convention).

### 8.3 Mandatory Abstention & Threshold Calibration Checks (Brief §1, §5)
1. **Dual-Gate Abstention (calibrated on dev set only, frozen before opening holdout):**
   - **Gate 1 (Absolute Similarity):** $S_{top1} = 1 - \frac{1}{2}\bar{d}_{DTW} \ge \tau_{abs}$ (prevents matches on unrelated noise/silence).
   - **Gate 2 (Query-Adaptive Background Z-Score / Margin):** Compute $\mu_{bg}(q), \sigma_{bg}(q)$ over the best non-excluded match per *other* catalog track for query $q$, and require $Z_{top1} = \frac{S_{top1} - \mu_{bg}(q)}{\max(\sigma_{bg}(q), \epsilon)} \ge \tau_z$ (plus optional $\Delta S$ over median/runner-up non-match family). *Why:* generic chord-loop queries inflate similarity across many unrelated tracks simultaneously, raising $\mu_{bg}(q)$ and suppressing $Z_{top1}$—giving built-in resistance to FM1 lookalikes.
   - **Gate 3 (Query Information Floor):** If query active-energy frame fraction $< 0.5$ or mean frame-to-frame chroma delta $< \tau_{var}$ (e.g., single sustained note/pad), return `query_too_short_or_ambiguous` or `no_reliable_match` rather than matching arbitrary pads.
2. **Required Acceptance Tests:**
   - **Genuine No-Match Test:** Querying an out-of-family track with no motif match in the catalog **must** return `status == "no_reliable_match"` (and empty/unpromoted match list), verified at fixed dev false-accept budget (e.g. $\le 5\%$ FAR).
   - **Deliberate Lookalike Test:** Querying against a catalog containing a shared-chord/rhythm decoy (with true match removed vs. present) **must** abstain when the true match is absent and rank the true match above the decoy when present.
   - **Unindexed / Corrupted Audio Test:** Missing feature cache or unreadable audio **must** return `audio_not_indexed` / `search_failed`, never `no_reliable_match`.

### 8.4 Dependencies, Caching, and Reporting Slices
- **Dependencies:** Already installed: `numpy 2.1.3`, `scipy 1.15.3`, `numba 0.61.0`, `torch 2.5.1`, `ffmpeg 8.1.1`. If adding `librosa` and `soundfile` (recommended for CQT/HPSS/audio I/O), justify each in `docs/adr/` per [AGENTS.md](../../AGENTS.md). Avoid heavy GPL or CUDA-only dependencies.
- **Caching:** Key feature arrays by `(audio_sha256, sample_rate, hop_length, feature_name, feature_version)` so warm query searches skip audio decoding and CQT/HPSS recomputation. Measure and report cold vs. warm p50/p95 latency on the i9-9880H.
- **Required Evaluation Slices:** Report Track+Span Hit@1/@3, Timestamp IoU, FAR on no-match/lookalike, and p50/p95 CPU latency broken down by `tempo_changed`, `key_transposed`, `instrument_changed`, `reharmonized`, `lookalike_decoy`, `no_match`, and `short_query`.
