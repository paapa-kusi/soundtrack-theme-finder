# T3 routes

The 2026-12-09 capability response exposes both approved Codex models, both approved Claude models, and both approved Antigravity Gemini models. Cross-provider child tasks are enabled. The option IDs match the handoff. Route authentication remains governed by the handoff and ops/limits.json. Additional models in the catalog are outside this project's allowlist.

| Lane | Provider | Model | Option |
|---|---|---|---|
| PLAN-0 | codex | gpt-6.2-sol | reasoningEffort medium |
| R1 | antigravity | gemini-4-hydrogen | thought_level high |
| R2 | antigravity | gemini-4-neon | thought_level high |
| R3 | claudeAgent | claude-sonnet-5-5 | effort high |

The installed T3 CLI help and exposed capabilities show no /goal or /swarm entry for this thread. Native child tasks and the project ledger provide dispatch, claims, handoffs, clocks, and evidence tracking. No provider fallback selected.
