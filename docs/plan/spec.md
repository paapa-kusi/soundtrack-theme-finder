# First vertical slice

A listener opens a local library of original recordings or renders, plays a track, marks the beginning and end of a short phrase, and searches the indexed library. A result opens at the aligned phrase in a different recording. The listener can play, pause, loop, and switch between the two passages while preserving their position within the phrase. Keep track title, time, strength, and credit visible. Place experimental evidence one click away.

The sample library contains an identifiable motif in distinct arrangements, a different motif that sounds similar, and a query with no corresponding phrase in the catalog. Exact and near-duplicate recordings are excluded. A top score alone cannot admit a match. Provide actionable empty, unindexed, index-in-progress, playback-unavailable, and search-failed states. In the empty state offer a wider span. Use labels and announcements, visible keyboard focus, non-color cues, and no autoplay. Support desktop and narrow screens.

## Proposed interface

Use seconds relative to the recording start. A query contains a stable track identifier and finite start and end with start below end and both inside the track. Each playable result includes a distinct eligible track, aligned start and end, and the strength used to decide admission. The shared CPU retrieval entry takes an index and query and returns ranked candidates, their eligibility and admission diagnostics, and a typed outcome. The UI shows only admitted playable candidates. The CLI records all eligible predictions needed to reproduce abstention and ranking, plus config and index identities.

Map playback offsets through normalized phase between the two spans for the initial implementation. Re-anchor after seeking, clamp to the bounds, and preserve play/pause and loop state during A/B switches. A later alignment map may improve perceived sync under local tempo changes. Measure this with audible and timestamp checks.

Serve local static UI, built-in media, and same-origin search using a CPU-only local process. Core runtime needs no account, network, GPU, or model service. Keep it bound to loopback for local use. Prefer deterministic generation or rights-cleared assets and record separate composition and recording rights. R1–R3 may revise implementation details at fan-in. Every new dependency requires an ADR.

## Scope of evidence

The first slice exercises one deterministic transposition-aware alignment baseline on development material. It establishes that the workflow is reproducible on that material. Thresholds, independent recordings, blind eval, learned comparisons, and production infrastructure have separate evidence gates. Document synthetic or single-reviewed labels with their provenance and record exact hardware for any measured latency.
