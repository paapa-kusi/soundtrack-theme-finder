# Soundtrack Theme Finder: rules for every agent

A listening app that finds where a short musical theme comes back in a different track and plays both moments. Standalone portfolio product for Paapa. CLAUDE.md and GEMINI.md are symlinks to this file.

## Read before you start, and again before you submit
1. `docs/brief.md`: the full build brief. It is authoritative.
2. `docs/crew/setup-handoff.md`: verified T3 routes, limits, ledger, and reference material.
3. Your notes: `python3 ops/board.py read <your-owner-id>`.
4. `ops/limits.json`: the timebox and caps. Read it, never edit it.

## Hard boundaries (fail closed)
- Local, reversible work only. Do NOT push, add remotes, create remote branches or PRs, merge into main, delete others' work, publish, upload, contact anyone, change accounts, deploy, spend money, or start metered compute. Paapa approves each of those item by item. If you need one, the orchestrator batches it into one request that names the exact action, destination, exposure, and cost limit. Meanwhile, keep doing independent work.
- No paid or metered API routes. Use only the T3 provider routes listed in `ops/limits.json`. Do not read, print, or use API keys or tokens from the shell environment (for example `GEMINI_API_KEY`), `.env` files, or keychains.
- Do not touch other repositories, `~/.t3` settings, `~/.codex`, `~/.claude`, `~/.gemini`, or T3 permission modes. Do not install whole skill bundles or run third-party setup scripts.
- Music rights fail closed. Use original or explicitly permission-cleared audio only. No streaming rips, game-soundtrack rips, unclear sample packs, or private uploads. Unknown rights mean the asset is excluded.
- The frozen evaluation set lives outside this repo. Only the dataset/evaluation lane and the scorer know where. Builders use development data only and must not look for it.
- Never send recordings to outside providers. Never put an LLM in the audio search path.

## How the crew works
- The **orchestrator** (Codex, medium reasoning) plans, assigns, manages hand-offs, and gates on evidence. It never writes product code. It owns `docs/plan/**` and the ledger's task rows.
- **Specialists** are T3 delegated tasks on verified routes. Each gets one ledger task, a file scope, and an acceptance check.
- **One writer per file.** Stay inside your task's file scope. If you need a change outside it, leave a note for the owner.
- **No one reviews their own work.** Reviewers are fresh sessions, preferably from a different model family. They get the task contract, the diff, and the reproducible checks, not the builder's chat.
- After **two failed attempts** at a task, stop. Checkpoint what you have and leave a note for the orchestrator to rescope.

## Ledger (shared state; chat should point to row IDs)
`python3 ~/Projects/soundtrack-theme-finder/ops/board.py <command>`. The database is `.crew/board.db` in the main checkout, shared by every worktree.
- `claim <task> <owner>` / `renew <task> <owner>`: atomic claims with expiring leases. A claim is refused once 90% of the timebox is used.
- `note <task> <author> <recipient|all> "<=1200 chars"`: findings and dead ends. Post dead ends too, so no one repeats them.
- `artifact <task> <path> --kind --summary`: registers a deliverable with its sha256.
- `consume <artifact-id> <your-task> --how "..."`: required when you actually use a teammate's artifact. This is how collaboration is counted.
- `log <task> --provider --model --thread --skills '[...]' --outcome --minutes --usage`: append-only run log. Record the skills you actually opened.
- `guard <owner>`: run before submitting. It fails while notes addressed to you are unread.
- `finish <task> <owner> --status review|blocked`. Only the orchestrator marks tasks `done`.
- `show [--write]`: the board as Markdown (tasks, artifacts and who consumed them, run log, events).

## Engineering defaults
- CPU first. The demo must run on Paapa's Intel Mac (i9-9880H, 32 GB, no CUDA) with no account, API key, or GPU.
- The app and the CLI benchmark use the same retrieval code path. No hard-coded showcase answers.
- No fabricated metrics, users, adoption, or credits. Label simulated or single-reviewed labels as such.
- Prefer small, testable modules and few dependencies. Justify each new dependency in an ADR under `docs/adr/`.
