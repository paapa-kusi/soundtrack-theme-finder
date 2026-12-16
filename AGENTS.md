# Soundtrack Theme Finder: rules for every agent

A listening app that finds where a short musical theme comes back in a different track and plays both moments. Standalone portfolio product for Paapa. CLAUDE.md and GEMINI.md are symlinks to this file.

## Current work

Follow the current task brief. The December 9 build brief and crew handoff describe the first milestone.

## Hard boundaries

- Work on the local branch. Paapa approves any merge to main, public deployment, public GitHub creation or push, paid action, or missing external credential.
- Spend $0 beyond existing subscriptions. For the December 11 round, existing Colab usage is capped at 25 units per session and 250 units total. Never top up.
- Never read credentials directly from elsewhere on the machine, print secrets, or commit them. Use official authenticated tools.
- Use real audio. Verify rights for the intended benchmark or gallery use and exclude uncertain gallery assets. Never send user audio or private evaluation material to a remote service.
- Keep the historical frozen evaluation set outside this round. Use the new benchmark's own pinned split and calibration rules.

## Working on the branch

- Assign one writer per file and have a fresh reviewer reproduce the result independently.
- Keep benchmark partitions and threshold selection reproducible. A failed check stays visible until the underlying behavior is fixed.
- Keep exact commands and raw evidence with the work.

## Engineering defaults
- CPU first. The demo must run on Paapa's Intel Mac (i9-9880H, 32 GB, no CUDA) with no account, API key, or GPU.
- The app and the CLI benchmark use the same retrieval code path. No hard-coded showcase answers.
- No fabricated metrics, users, adoption, or credits. Label simulated or single-reviewed labels as such.
- Prefer small, testable modules and few dependencies. Document new runtime requirements in the quick start.
