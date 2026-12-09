# First slice decision record

Research fan-in is complete. The following decisions define the first development slice.

| Decision | Expected evidence | Status |
|---|---|---|
| Featurization, alignment, exclusion, abstention | R1 artifact #5, SHA-256 b7b8f1d3ff5c | Research accepted. Baseline design provisional pending dataset handoff. |
| Rights, fixture labels, blind evaluation | R2 artifact #8, SHA-256 2aec1bc6a940 | Research accepted. Blind holdout staged and unfrozen. |
| Interaction, accessibility, local architecture | R3 artifact #7, SHA-256 09b03e7ce91d | Research accepted with documented-only competitor evidence |
| Builder checkpoint and review | PLAN-0 local commit, B1 and V1 ledger tasks | One Claude builder, then fresh Codex review on the exact B1 candidate. |

Record each accepted choice, alternatives considered, rejected hypotheses, unresolved limits, and which registered research artifacts changed the choice. Track the implementation and review tasks in the ledger.

## R1 retrieval evidence

Build a deterministic pitch-class alignment baseline with 12 shifts, constrained subsequence DTW, explicit span backtracking, default self and near-duplicate exclusion, and an information floor plus development-calibrated absolute admission threshold. Use a compatible feature hop and test initialization and backtracking with a known shifted and stretched query. Validate score normalization under unequal step weights and keep the selection threshold and config with predictions. Evaluate joint track and span IoU at 0.5, report onset error, and retain the separate one-second demo jump gate pending R2. A ranked item can remain unadmitted.

R1 proposes harmonic isolation and tuning-corrected CQT before DTW. Benchmark the dependency and runtime trade-offs on the actual host. R1’s latency figures are estimates. Treat a query-specific background z-score as a diagnostic for the tiny corpus until enough eligible comparisons support a calibrated gate. A high score against a weak catalog offers limited evidence. Check the shared-chord lookalike both with and without the valid arrangement in the index. Test an upper-register feature against the same dev queries if full-band chroma admits the decoy or loses valid reharmonized phrases. Keep headline blind evaluation separate.

## R3 product and systems evidence

Use a static browser UI on a loopback-only Python server with an on-disk index and one retrieval function shared by the API and CLI. Keep status announcements tied to meaningful transitions and scope optional shortcuts to player focus. Use proportional A/B phase mapping first. Verify both directions and loop continuity using real playback. Test an aligned-path mapping if the reviewer hears a missed beat on the tempo-changed pair.

Track selection-to-audition time and record where the fresh reviewer hesitates. Test warm search p95 against a 300 ms target and end-to-end click-to-result p95 against a one-second target on the local host. Start with exhaustive alignment at development scale. Compare a coarse pass against the exhaustive results only if measured latency calls for it, including candidate recall and the chord-loop decoy. R3 measured a synthetic feature kernel. Whole-app performance and comparative workflow usability are open. Peachnote, Soundslice, and Moises were inspected through documentation. The blocked fetches and absence of hands-on checks limit comparisons to documented behavior.

## R2 data and evaluation evidence

Start with deterministic score-derived renders with original compositions and synthesis. Record the provenance and rights of composition, recording and any synthesis inputs. Ship the smallest library that covers the arranged return, same-harmony lookalike, unrelated no-match, and a duplicate control. Preserve R2’s schema and family-level split discipline. Treat the broader eight-family recipe as the next development evaluation expansion. Store expected phrases separately from runtime features and label their symbolic or single-reviewed provenance. Keep exact and near-duplicate recording groups distinct from musical theme families so true arrangements stay eligible.

Lock joint passage Hit@1 and Hit@3 at temporal IoU 0.50 as accuracy measures and report counts for admitted matches, coverage, and false accepts on genuine no-match and decoy-only queries. Retain the one-second onset gate and 250 ms phase gate for the demo walkthrough. Use a 5% false-accept budget for a later family-level development comparison and require a five percentage point improvement in Passage Hit@1 plus the CPU target for learned promotion. Small smoke-test counts support case-level claims. They cannot estimate generalization or establish the learned promotion gate.

R2 reports zero frozen families, tracks, queries and blind runs. Freeze only after the scorer and R2 capture the metric version, catalog snapshot, labels, thresholds and disjointness checks. The first slice uses development material only.

## Dispatch

A single Claude builder owns the connected demo surface in a T3-isolated worktree. The reviewer starts after B1 provides the exact candidate commit and commands, and receives the contract and diff without the builder’s commentary. Use Codex on the verified subscription route for the independent review. Any second attempt addresses concrete review findings and gets a fresh review session.
