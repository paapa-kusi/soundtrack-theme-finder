# /goal: Build Soundtrack Theme Finder

> Authoritative build brief from Paapa, copied verbatim by the setup agent on 2026-12-09.
> Its local-only and item-specific approval boundaries apply to every agent in this project.

You are the lead orchestrator for a new standalone portfolio product. Build Soundtrack Theme Finder: a listening app that finds where a short musical theme reappears in a different track, then plays both moments so the listener can hear the connection.

A game-soundtrack fan hears a melody in a quiet piano track and thinks, “Wasn’t that in the boss music?” They select a short phrase. The app jumps to the corresponding phrase in another recording, even if the key, tempo, or instruments changed, when evidence supports the match. Music students can use the same workflow to hear how a theme changes across arrangements. Do not infer composer intent, authorship, copying, or infringement.

The bar is an experience a great consumer product team would ship: simple on the surface, precise underneath, fast on ordinary hardware, accessible, private by default, and honest about uncertainty. Do not imitate Apple branding, require Core ML, or build another AI dashboard. The portfolio proof is a usable app plus a reproducible experiment, not the number of agents, services, or passing tests.

## 1. Start now; define what counts as done

Inspect the available T3 capabilities and local workspace. Work in a separate local repo or an isolated worktree if the project already exists. Do not modify my other portfolio repos or global harness. Read any existing handoff, source, and rules before acting. Write a brief product spec, ownership map, and executable acceptance criteria. Use /goal or /swarm only if the installed harness actually supports those commands; otherwise use its documented equivalent and state which behavior is missing.

The first vertical slice must:
- Start in a playable, permission-cleared sample library with no account, API key, or GPU required.
- Let me mark a short span in a recording, search the catalog, and jump straight to a match in a different arrangement. Toggle A/B and loop the same musical phrase without losing position.
- Include a deliberate lookalike and a genuine no-match query. Do not return a confident match just because one candidate ranked first. Exclude the query recording and near-duplicates by default.
- Run the same retrieval path in the app and CLI benchmark. Do not hard-code showcase answers. Distinguish “no reliable match” from “audio not indexed” and “search failed.”
- Save an exact reproduction command, a short recording of the interaction, and raw predictions. After planning, start implementing the slice. If a dependency blocks one lane, continue the others and report the exact blocker.

## 2. Use real T3 collaboration, not parallel prompt tabs

Lead: medium reasoning by default, read-only for product code. Own the plan, interfaces, dispatch, scope changes, and evidence gates. Escalate reasoning only for hard design or conflicting results. Create specialists as needed using authorized Claude, GPT/Codex, and Gemini routes; assign based on the task, not a fixed provider hierarchy. Verify available routes first. If a provider is unavailable, use an allowed fallback and record it. No surprise metered API use.

Start with exactly three independent, PhD-style research assignments. These are research roles, not credential claims. Each delivers primary sources, a competing explanation, a cheap falsification experiment, and an actionable handoff:
1. Music information retrieval: melody representations, invariance to tempo/key/instrument, strong baselines, and foreseeable false matches.
2. Dataset and evaluation: asset rights, annotations, hard negatives, family-level splits, and a blind listening protocol. Own the frozen evaluation set; builders only see development data.
3. Product and systems: competitor walkthroughs, listener workflow, accessibility, latency, and the smallest dependable production architecture.

Fan out research, then fan in at a short decision record. For implementation, use narrow builder lanes for data/retrieval, listening UI, and release/reliability only when work is genuinely independent. Use a fresh reviewer, preferably a different model family, who gets the task contract, diff, and reproducible checks rather than the builder’s pitch. No worker reviews its own result. A single strong worker is preferable for tightly coupled changes.

Use T3’s shared state or a minimal repo-local task ledger, not a new swarm platform. Record task ID, owner, dependencies, file scope, base commit, status, acceptance check, artifacts, and handoff recipient. Use one writable owner per file; workers read current constraints before starting and again before submitting. Use atomic claims, expiring leases, and idempotent retries where supported; otherwise have the coordinator assign and reclaim tickets. Keep short shared notes and an append-only run log. Record model/provider, task IDs, actual skill reads, artifact hashes, outcomes, and time or usage where measurable. A teammate must actually consume another’s artifact to count as collaboration. After two failures, checkpoint and rescope. Integrate serially against an updated local base with build, targeted checks, and independent review.

Use configured limits that workers cannot override. Start winding down at 90% of the approved budget or timebox; stop at the cap and preserve runnable work. Fail closed on permissions or secrets. If feasible, compare one bounded task done by one strong agent vs. a crew on the same starting snapshot and acceptance check under the same resource cap. Report time, usage if measurable, rework, and result. Never claim savings from an unmatched comparison.

## 3. Open the skills before using them

Select and read installed skills as needed: Superpowers for spec/TDD/review; Grill-with-docs or Wayfinder for hard product choices; UI UX Pro Max for interface direction; Impeccable for a critique of the actual running app; Taste for a serious alternate design; Emil Kowalski only when a specific interaction needs motion; Playwright for real-browser workflow and accessibility checks. Use Hugging Face resources for model training/eval where relevant, not for ceremonial training. Record the skill name and version if known, the decision it changed, and the evidence. Find missing skills by name; don't install a whole bundle or run third-party setup scripts. Use an explicit fallback if not installed.

## 4. Build a corpus that can support honest claims

Use original or explicitly permission-cleared music for the shipped demo. Record source URL/creator, composition and recording rights separately, allowed uses for training/evaluation/redistribution/public playback, attribution, version, content hash, and split membership. Fail closed if rights are unknown. No Spotify stream downloads, ripped game soundtracks, sample packs of unclear provenance, or private uploads. Game soundtracks are creative inspiration, not the dataset.

Start with a small curated library of original themes and distinct arrangements, plus decoys with similar rhythm, harmony, or contour. Record or render permitted examples, keeping independently performed recordings, score-derived renders, and generated augmentations distinct. Timestamp spans at the phrase level; include ambiguous passages, alternate valid matches, and known no-match cases. Use a second annotator where available, record disagreement, and report when labels were only simulated or single-reviewed. Scale only when provenance and label quality hold up.

Research references: MIREX repeated themes and JKU data
https://www.music-ir.org/mirex/wiki/2019:Discovery_of_Repeated_Themes_%26_Sections
and Spotify audio research
https://research.atspotify.com/audio-visual-intelligence
Use them as prior art. JKU within-piece repetition or score-derived audio is not proof of cross-track performance on independently recorded arrangements. Verify exact terms before using any external asset or model checkpoint. If a real recorded test corpus is unavailable, label the limits and don't claim real-world generalization.

Deduplicate hashes and near-duplicates. Split the theme/composition families before augmentation; keep related arrangements, rereleases, and stems together. Hold out whole families and report an independent performer/production holdout when possible. A held-out query can search an index that contains its true matches; those families must not influence training or threshold selection. Freeze labels, catalog snapshot, acceptance metrics, and thresholds before opening the blind test. If a frozen set gets used for tuning, replace it for the next headline comparison.

## 5. Make the model earn its place

Implement a credible transposition-aware pitch/chroma or note-interval baseline with subsequence alignment that returns both track and time. Then compare a frozen pretrained audio encoder and a small fine-tuned retrieval model under the same corpus, query spans, and ranking budget. Test learned candidates plus deterministic local alignment as a separate variant. Use training hard negatives from the development families, not the locked test labels. Do not add an LSTM, embeddings database, or giant model just to satisfy a list.

Report top-K passage retrieval and timestamp accuracy together: a correct track at the wrong phrase is not a successful hit. Also report coverage, false accepts on no-match/decoy cases, and p50/p95 latency with warm and cold caches. Publish counts, thresholds, hardware, configs, seed(s), raw outputs, and failure slices for changed tempo/key/instrument and similar but unrelated phrases. Decide on the development set what improvement justifies using the model; compare at a fixed false-match budget. If the learned model loses, ship the baseline and explain what you learned. Never write a résumé speedup or accuracy win until it’s measured.

## 6. Make a listening product, not a report

Default screen: a playable track, waveform or clear seek bar, “Find this theme,” and a small set of playable matches. The listening comparison should feel instant once indexed. Give me hands-on controls for selecting start/end, play/pause, A/B, loop, and auditioning the matched phrase. Show track, timestamp, match strength in plain language, and attribution without hiding playback behind charts. Give users a clear no-match state and a way to widen the selected span. No decorative 3D, autoplay, generic chat, or metrics wall. Technical evidence lives one click away.

Compare actual workflows against Peachnote’s music n-gram search (https://www.peachnote.com/info.html), Soundslice’s multiple recordings (https://www.soundslice.com/help/en/creating/recordings/173/multiple-recordings/), and Moises section looping (https://help.moises.ai/hc/en-us/articles/10138829000988-How-do-I-use-Sections). Check for a closer current competitor in audio-to-audio motif retrieval. Record what each already does, what we can test fairly, and exactly which user task we want to improve. Don't claim novelty or overall superiority from reading marketing pages. If a tool cannot do the exact task, mark it as a product reference rather than inventing benchmark numbers.

Use consistent type, spacing, useful shortcuts, visible focus, keyboard-operable selection, screen-reader labels and announcements, non-color status cues, reduced motion, and usable phone and desktop layouts. Run desktop and mobile browser checks on the real app. Have a fresh reviewer start with just “Find where this phrase comes back,” then record where they hesitated and improve the biggest issue. Include matched, no-match, unavailable audio, and slow-index states. Test on CPU and report actual hardware; prefer a responsive experience on my Intel Mac over a flashy GPU dependency.

## 7. Grow into the full industry stack after the slice works

- Data engineering and MLOps: immutable manifests, reproducible ingestion/training/eval, versioned model+index pairs, a candidate comparison in shadow mode, promotion criteria, rollback drill, and a last-known-good fallback. Simulate local traffic first and label it as replay, not real users.
- Model cache: cache embeddings and index results by input hash, preprocessing version, and model/index version as appropriate. Test invalidation and cold/warm behavior.
- Agentic AI and independent agent cache: optional “Why did these match?” workflow uses read-only tools to retrieve verified timestamps, alignment, and attribution, then generates a concise listening note with source links. Use typed outputs; verify claims or fall back to a deterministic explanation. Cache by evidence, model, and prompt version separately from the retrieval cache. Don’t put an LLM in the audio search path or send recordings to outside providers.
- Prometheus/Grafana: instrument latency, index freshness, cache performance, no-match rate, and failures without raw audio in telemetry. Watch feature and traffic shifts separately from measured quality. Replay deliberately shifted input to validate the alert and runbook. Drift does not automatically trigger retraining or promotion.
- Docker, CI/CD, and AWS/Terraform: get a one-command local demo first, including a documented manual alternative if Docker isn't available. Add CI for build, schema/unit checks, regression fixtures, a small retrieval smoke test, and browser acceptance. Prepare minimal AWS Terraform, cost assumptions, least-privilege architecture, health checks, release and rollback steps. Prefer simple CPU serving and private object storage if the evidence supports it. No Kubernetes for its own sake. A Terraform validation, local rehearsal, or workflow file is not an AWS deployment or a verified remote CI run.

## 8. Report proof, not activity

Deliver a polished README with screenshot/GIF, quick start, legitimate references that influenced decisions, limitations, and repro commands. Include permitted sample data, corpus and model cards, benchmark predictions, and a short systems write-up. Optionally draft two build-in-public posts: one about the retrieval experiment, one about serving and reliability. Do not publish them. Show one real success, one convincing failure, the comparison against the strongest baseline, actual model/crew/skill receipts, and which infrastructure was exercised versus only staged. Document my own contributions separately from agent output; no fabricated metrics, users, adoption, or credits.

Work autonomously on local reversible changes. Do not push, create remote branches/PRs, merge, delete, contact others, publish, upload private assets, change accounts, access secrets outside approved routes, deploy, spend, or launch metered compute without item-specific approval. If you need one of those, show the exact action, destination, exposure, and cost limit, then continue independent work. First milestone: a rights-cleared query-to-playback demo with an executable baseline, a real no-match case, and evidence that another person can reproduce it.
