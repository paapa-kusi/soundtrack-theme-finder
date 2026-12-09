# Ownership and sequencing

| Task | Writer | Scope | Recipient |
|---|---|---|---|
| PLAN-0 | orch | docs/plan/** and task rows | builders and reviewer |
| R1 | r1-mir | docs/research/r1-mir.md | orch and retrieval builder |
| R2 | r2-data-eval | docs/research/r2-data-eval.md and private eval custody | orch for public protocol, scorer for private material |
| R3 | r3-product-systems | docs/research/r3-product-systems.md | orch and listening builder |
| Proposed B1 | assigned Claude builder | retrieval, local serving, CLI, dev fixtures, listening UI and milestone acceptance suite | independent reviewer |
| Proposed V1 | fresh cross-family reviewer | independent review receipt only | orch |

Start implementation in a T3-created local worktree from the exact planning and research checkpoint. A single builder is the default because the alignment response, playback state, fixtures and end-to-end checks change together. Split out a release evidence lane only once the candidate and command contract are pinned and the writer scopes are independent. Keep main free of product integration until Paapa approves it.

Each worker claims one row and renews within the lease interval. Register artifacts by content hash and record each actual handoff with consume. Builders get public research and development fixtures. Private evaluation material stays with R2 and the scorer. Pass reviewers the fixed revision, task contract, diff and run commands. The lead gates acceptance from their evidence. After two failed attempts, preserve the checkpoint and rescope. At 90% of the timebox start wind-down.

## Optional controlled comparison

After the slice passes, consider a bounded cache-invalidation change with a frozen manifest-mutation regression suite. Give one Claude worker and a crew the same clean local snapshot, acceptance command, CPU host, time and aggregate worker-minute cap, and zero-spend routes. Keep candidate patches isolated. A fresh reviewer applies the same check to both. Record elapsed time, aggregate agent minutes, available usage, rework and gate result. Run only if both arms fit the remaining time and leases, and report feasibility separately from measured results.
