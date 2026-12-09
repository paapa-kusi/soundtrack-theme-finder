# T3 routes

The 2026-12-09 capability response exposes both approved Codex models, both approved Claude models, and both approved Antigravity Gemini models. Cross-provider child tasks are enabled. The option IDs match the handoff. Route authentication remains governed by the handoff and ops/limits.json. Additional models in the catalog are outside this project's allowlist.

| Lane | Provider | Model | Option |
|---|---|---|---|
| PLAN-0 | codex | gpt-6.2-sol | reasoningEffort medium |
| R1 | antigravity | gemini-4-hydrogen | thought_level high |
| R2 | antigravity | gemini-4-neon | thought_level high |
| R3 | claudeAgent | claude-sonnet-5-5 | effort high |

`/goal` is a Codex thread feature available when running Codex through T3. The orchestrator confirmed it by setting an active Codex goal for the first milestone. T3 CLI help and the orchestration capability listing showed no `/swarm` entry. Native T3 child tasks and the project ledger handle dispatch, claims, handoffs, time limits, and evidence tracking.
