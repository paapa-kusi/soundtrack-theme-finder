# Development acceptance contract

The builder owns the scripts behind these proposed command names. Run the full suite on an exact candidate revision using the README setup. The development fixture catalog and expected spans are checked in with the rights manifest. A failing required gate returns nonzero. Use deterministic fatal assertions for behavior and record latency separately.

```sh
python3 ops/demo_acceptance.py --evidence-dir artifacts/vertical-slice
```

The runner starts the loopback app and executes the CLI benchmark and real-browser checks. It emits the commands it ran plus candidate revision, dirty-state disclosure, environment, catalog/index hashes, config, seed if used, and paths for raw predictions and recording. Failing assertions identify the fixture and expected/actual values. A fresh reviewer runs the same command and reports the exit code and evidence paths.

| Gate | Executable assertion or review procedure |
|---|---|
| Provenance | Verify asset bytes against the manifest, require separate documented rights for composition and recording and permission for demo playback and redistribution, exercise rejection of a missing or mismatched entry, and review the source of each indicated grant. |
| Known cross-track return | Query a labeled span and assert the first admitted match is an eligible arrangement with start within 1 second of the annotated start. Record interval overlap and all eligible ranks. Select a fixture with an intentional change in key, tempo or instrumentation and identify each change. |
| Lookalike and no-match | Include an unrelated phrase sharing a musical feature and verify that it is not admitted. A query with no labeled match returns the explicit no-match state even with eligible candidates. Exact and near-duplicate fixture IDs are absent from eligible results. |
| Shared path | Send identical track and span through the UI's API and CLI, asserting the same index, rank, timing and admission. Check source call sites for one retrieval entry point. Run changed query spans to exercise input-sensitive behavior. |
| Failure taxonomy | Drive an empty index, in-progress index, missing source audio and injected internal failure. Assert distinct user messages and available recovery actions. Check that late responses to expired selections cannot replace a newer selection. |
| Listening | Use real media in the browser. Select a span by keyboard, search, jump to the matched start, play, switch A/B in both directions and assert phase within 250 ms on stabilized media time, then check looping resets to the same phrase. Verify play/pause remains stable on switching and no autoplay on load. |
| Accessibility | Run desktop and narrow viewport journeys with visible focus and named controls. Verify result and error announcements through live region updates, then report any manual assistive-technology coverage separately. Hand a fresh reviewer only the instruction “Find where this phrase comes back” and record where they hesitate. |
| Reproduction | Record a short local interaction and save unfiltered development predictions, exact reproduction command and revision, rights evidence, and cold/warm p50 and p95 with sample counts and host details. A reviewer opens the recording and reproduces the match and abstention with the pinned candidate. |

The one-second retrieval and 250 ms playback tolerances are provisional development gates. Confirm or revise them using R1–R3 evidence before the implementation checkpoint. Freeze any headline evaluation thresholds with the scorer before opening hidden labels. The development checks can pass independently of blind evaluation.
