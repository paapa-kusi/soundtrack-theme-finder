# Soundtrack Theme Finder: rules for every agent

A listening app that finds where a short musical theme comes back in a different track and plays both moments. Standalone portfolio product for Paapa. CLAUDE.md and GEMINI.md are symlinks to this file.

## Current work

Follow the current task brief. The December 9 build brief and crew handoff describe the first milestone.

## Hard boundaries (fail closed)
- Local, reversible work only. Do NOT push, add remotes, create remote branches or PRs, merge into main, delete others' work, publish, upload, contact anyone, change accounts, deploy, spend money, or start metered compute. Paapa approves each of those item by item. If you need one, the orchestrator batches it into one request that names the exact action, destination, exposure, and cost limit. Meanwhile, keep doing independent work.
- No paid or metered API routes. Use only the T3 provider routes listed in `ops/limits.json`. Do not read, print, or use API keys or tokens from the shell environment (for example `GEMINI_API_KEY`), `.env` files, or keychains.
- Do not touch other repositories, `~/.t3` settings, `~/.codex`, `~/.claude`, `~/.gemini`, or T3 permission modes. Do not install whole skill bundles or run third-party setup scripts.
- Music rights fail closed. Use original or explicitly permission-cleared audio only. No streaming rips, game-soundtrack rips, unclear sample packs, or private uploads. Unknown rights mean the asset is excluded.
- The frozen evaluation set lives outside this repo. Only the dataset/evaluation lane and the scorer know where. Builders use development data only and must not look for it.
- Never send recordings to outside providers. Never put an LLM in the audio search path.

## Working on the branch

- Assign one writer per file and have a fresh reviewer reproduce the result independently.
- Keep benchmark partitions and threshold selection reproducible. A failed check stays visible until the underlying behavior is fixed.
- Keep exact commands and raw evidence with the work.

## Engineering defaults
- CPU first. The demo must run on Paapa's Intel Mac (i9-9880H, 32 GB, no CUDA) with no account, API key, or GPU.
- The app and the CLI benchmark use the same retrieval code path. No hard-coded showcase answers.
- No fabricated metrics, users, adoption, or credits. Label simulated or single-reviewed labels as such.
- Prefer small, testable modules and few dependencies. Document new runtime requirements in the quick start.
