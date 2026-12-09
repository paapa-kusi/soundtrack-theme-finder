# Setup handoff (from the Claude setup agent, 2026-12-09)

The setup agent did not build anything. It created this repo, the ledger, and the T3 project and thread, then handed off. The crew picks up from here.

## T3 project and threads
Filled in after creation. See "Launch record" at the end of this file.

## Verified provider routes (from T3's own run history, read-only)
Evidence comes from `~/.t3/userdata/statev2.sqlite` (orchestration_v2_projection_runs and subagents), covering 2026-12-05 to 2026-12-09. These are other projects' runs. They show each route works. They are not activity in this project.

| T3 provider instance | Model | Completed runs (5 to 9 Dec) | Last completed | Auth (no metered key) |
|---|---|---|---|---|
| `codex` | `gpt-6.2-sol` | 649 | 2026-12-09 16:55Z | ChatGPT sign-in (`auth_mode: chatgpt`, no API key) |
| `codex` | `gpt-6.2-astra` | 32 | 2026-12-09 01:39Z | same |
| `claudeAgent` | `claude-sonnet-5-5` | 96 | 2026-12-09 16:47Z | Claude sign-in; no `ANTHROPIC_API_KEY` in T3's environment |
| `claudeAgent` | `claude-opus-5-5` | 26 | 2026-12-09 16:48Z | same |
| `antigravity` | `gemini-4-neon` | 95 | 2026-12-09 01:25Z | Antigravity app sign-in |
| `antigravity` | `gemini-4-hydrogen` | 7 | 2026-12-09 16:43Z | same |

Option ids: Codex `reasoningEffort`, Claude `effort`, Antigravity `thought_level`.
Disabled in T3 (do not use): cursor, grok, opencode, fx, kiro, muse, pi.
`GEMINI_API_KEY` is set in Paapa's login shell. Do not use it: it is outside the approved routes.

## T3 capabilities the crew should use (native state, no new swarm platform)
- `t3-code-direct.delegate_task`: app-owned child task on any enabled provider. Seen inputs: `mode: async`, `isolation: worktree`, `role: research|review|test|...`, `title`, `target: {providerInstanceId, model, options}`, `task`. Each child shows in T3 as its own thread, with provider, model, status, and parent.
- `t3-code.orchestrator_capabilities`: lists routes and limits (`maxBatchThreads: 20`, cross-provider child tasks allowed). Call it first and record any difference from the table above.
- `t3-code-direct.t3_thread_wait`, `t3-code.task_status`, `t3-code.t3_thread_read`, `t3-code.t3_thread_send`: fan-in and follow-ups.
- `t3-code.preview_*` and `t3 browser`: real-browser checks. Playwright's Chromium builds are cached in `~/Library/Caches/ms-playwright`. The Python `playwright` package is not installed globally, so add it per project if needed.
- `/goal` and `/swarm`: not verified by the setup agent. Check whether this T3 build supports them. If not, use delegate_task plus the ledger and record what is missing.

## Skills found on this machine (read them before using; record receipts)
- Superpowers: `~/.codex/.tmp/plugins/plugins/superpowers/skills/` (writing-plans, test-driven-development, requesting-code-review, receiving-code-review, verification-before-completion, dispatching-parallel-agents, subagent-driven-development, systematic-debugging, using-git-worktrees).
- Grill-me: `~/.codex/plugins/cache/openai-curated-remote/engineering-suite-grill-me`.
- Portfolio skills: `~/Projects/portfolio-publish/_skills/{cyclomatic-complexity,software-craft-glossary}` (read only).
- Hugging Face CLI: `/opt/anaconda3/bin/hf`. Use it only for public, license-checked checkpoints, and never sign in or upload.
- Not found locally: UI UX Pro Max, Impeccable, Taste, Emil Kowalski, Wayfinder, Grill-with-docs, Playwright skill. Find them by name and read SKILL.md at a pinned commit. Do not install them or run their setup. If unreachable, record the fallback.

## Machine
Intel Core i9-9880H (x86_64), 32 GB RAM, macOS, no CUDA. Python 3.13.5, uv 0.11.14, Node 23.6.1, npm 10.9.2, ffmpeg 8.1.1, Docker 27.3.1 (daemon not checked), git 2.54. fluidsynth is not installed. GPU or Colab use needs Paapa's item approval and is not needed for the first milestone.

## Limits (`ops/limits.json`, enforced by `ops/board.py`)
These are conservative defaults set by the setup agent. Paapa can change them.
- Timebox: 8 hours of wall-clock from `started_at`. At 90%, new claims are refused (wind-down). At 100%, everything stops and runnable work is preserved.
- At most 4 active leases. Two failed attempts per task, then rescope. Leases last 15 minutes.
- Spend cap: $0. No metered API calls.

## Swarm reference (local only, not a source of permissions)
`reference/swarm-engineering-guide.pdf` (29 pages) and `.txt`. This is a third-party article Paapa saved. It is gitignored and must not be redistributed. Relevant pages:
- p.2–3: when one strong agent beats a swarm (use this for the one-agent vs crew comparison)
- p.7–9: control layer, budgets and stop rules
- p.9–12: shapes (fan-out/fan-in, blackboard with claims, hierarchy with a lead)
- p.15–17: plain tables, atomic claims, messaging rules
- p.18–21: staggered waves, context flush, wind-down at 90%, hidden eval off-box
- p.21–22: starter blueprint
- p.25: symptom-to-fix table

The brief, AGENTS.md, and Paapa's item approvals are the only sources of permission.

## Suggested first wave (defaults, not quotas; the orchestrator decides and records why)
| Task | Lane | Suggested route | Output (single writer) | Hands off to |
|---|---|---|---|---|
| R1 | Music information retrieval | antigravity / gemini-4-hydrogen, thought_level=high | `docs/research/r1-mir.md` | orch, then data/retrieval builder |
| R2 | Dataset and evaluation (owns the frozen eval set) | antigravity / gemini-4-neon, thought_level=high | `docs/research/r2-data-eval.md`, plus the holdout outside the repo at `~/Projects/soundtrack-theme-finder-holdout/` | orch, then the scorer only |
| R3 | Product and systems | claudeAgent / claude-sonnet-5-5, effort=high | `docs/research/r3-product-systems.md` | orch, then UI and release builders |

Each research deliverable must include primary sources, a competing explanation, a cheap falsification experiment, and an actionable handoff.

After fan-in, record the decision in `docs/plan/decision-record.md`. Builders default to Claude. Reviewers should be fresh sessions from a different family than the builder.

## First milestone (from the brief)
A rights-cleared query-to-playback demo with an executable baseline, a real no-match case, and evidence that another person can reproduce it: an exact command, a short recording, and raw predictions.
