# Independent review of the first vertical slice

Start at the exact B1 candidate commit in a separate T3 worktree. Verify HEAD, its parent range against the planning checkpoint, and a clean source tree. Record the environment and any setup or evidence files created locally. Keep review output separate from candidate files and builder evidence. Use the public development corpus.

## Fresh listener task

Before opening the README walkthrough, fixture labels, predictions, or the diff, use the app in a real browser and try this instruction:

> Find where this phrase comes back.

Record the first controls you try, whether you reach playable A/B, and any hesitation. Then check keyboard selection, useful focus order, loop and playback state after switching, and narrow-screen layout. Report whether the browser audio was actually audible or verified through media state. Report live region and manual assistive technology evidence separately.

## Reproduce and inspect

- Run the README setup and `python3 ops/demo_acceptance.py --evidence-dir <review-output-directory>` from the pinned revision. Record exact commands, exit codes, checks, hardware and runtime versions.
- Match every row of the acceptance contract to executed evidence. Check the runner’s assertions and exit paths so an omitted or failed check cannot produce an overall pass. Note any setup step that breaks offline reproducibility.
- Compare rights-manifest claims with the original composition and synthesis implementation, asset hashes, and actual files served. Check unknown-rights rejection and runtime separation from evaluation labels.
- Compare app and CLI behavior on the same source and span. Trace both to the same audio-derived search implementation. Verify a timestamped distinct arrangement, the chord lookalike with the true match present and absent, an unrelated query that abstains, and duplicate exclusion without excluding distinct arrangements.
- Inspect A/B position and play state in both directions, loop boundaries, and behavior on a stale search response. Check the first result and the no-match, unindexed, indexing, unavailable-audio, and failed-search states.
- Open the saved recording and raw predictions. Confirm the recording shows the claimed interaction, the outputs identify the candidate and active index/config, and an independent run reproduces the match and no-match. Report warm and cold sample counts and timing scope.
- Return a pass or fail on the exact commit. Include failures with a reproduction command and expected versus observed behavior. Record the most consequential issue from the fresh listener task. Register the review receipt and consumption in V1.
