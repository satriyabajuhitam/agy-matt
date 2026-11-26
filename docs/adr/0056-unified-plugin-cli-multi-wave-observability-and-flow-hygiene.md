# ADR 0056: Unified Plugin CLI, State Schema v2, Multi-Wave Inactivity Observability, and Main Flow Hygiene

## Status
Accepted — Extends [ADR 0041](./0041-pre-flight-feature-branch-lifecycle-in-main-flow.md), [ADR 0047](./0047-ultra-lean-command-center-handoff-and-sediment-elimination.md), [ADR 0051](./0051-hybrid-watcher-strict-reconciliation-and-unified-spawner.md), [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md), and [ADR 0055](./0055-antigravity-2x-multi-engine-orchestration-and-gemini-4-calibration.md).

## Context

Following the foundational decisions in ADR 0054 (JSON-first state & modular `scripts/agy_matt/` namespace) and ADR 0055 (Antigravity 2.x multi-engine orchestration & Gemini 4 calibration), five concrete operational contracts remained to eliminate consumer path failures, state drift, multi-wave wakeup thrashing, and cross-document contradictions observed during the `vault-authoritative-sync` end-to-end run:

1. **Fragmented Script Paths & Broken Prefix Auto-Approval**: Skill runbooks alternated between bare `./scripts/...` paths (Exit 127 in consumer workspaces) and long `[ -f "./scripts/..." ] && ... || .agents/plugins/agy-matt/scripts/...` shell chains that defeat Antigravity's prefix-based command auto-approval. Consumer repos with stale local copies under `scripts/internal/` also went undetected.
2. **State Schema, SHA, and Blocker Drift**: Legacy `session.json` mixed ad-hoc `phaseOverrides` with reverse-parsed Markdown, recorded inconsistent 7-char vs 40-char commit SHAs (or `-` on resolved tickets), and ticket templates encouraged `NN: Title` inside `Blocked by:` where commas broke naive `.split(",")` parsers.
3. **Single-Ticket Watch Exits & Opaque Slow Workers**: Native watch exited after the first resolved ticket (~10 manual Command Center wakeups per feature), omitted `--feature <slug>` with an unsafe silent alphabetical fallback to `feat_dirs[0]`, and measured stall timeouts against total wall-clock elapsed time rather than actual worker inactivity.
4. **Rule Contradictions & `main` Branch Pollution**: `/to-spec` auto-committed inception docs on `main` prior to `git checkout -b feat/<slug>` and ignored `CONTEXT.md`; `to-tickets/SKILL.md` (`[BRIEF-01]`) contradicted `rules/AGENTS.md` (`[LEAN-CMD-01]`); rules retained legacy "Gemini & Argon" branding and mandated unconditional pre-emptive sandbox bypass on all hosts.
5. **Delivery Blast Radius**: Shipping both the modular JSON-first runtime rewrite and orchestration/calibration overhaul in a single monolithic PR would inflate review risk and prevent dogfooding the new runtime while building the orchestration upgrades.

## Decision

1. **Unified Plugin CLI (`scripts/agy-matt`) & Drift Detection**:
   - Introduce a single canonical entrypoint `scripts/agy-matt <subcommand>` (`spawn`, `claim`, `resolve`, `report`, `render`, `reconcile`, `spec`, `status`) backed by `scripts/agy_matt/`.
   - `install.sh --global` exposes a `~/.local/bin/agy-matt` symlink; consumer workspace invocations standardize on `.agents/plugins/agy-matt/scripts/agy-matt <subcommand>` (or `agy-matt <subcommand>` on PATH), retiring `[ -f ... ] && ... || ...` chains.
   - Retain legacy `scripts/*.sh` entrypoints (`resolve-ticket.sh`, `implement-spawn.sh`, `report-phase.sh`, `claim-ticket.sh`, `verify-spec.sh`) as thin 5-line delegating shims.
   - Extend `install.sh` and `enable-in-project.sh --verify` to detect and warn when stale legacy `scripts/internal/resolve_ticket.py` or `verify_integrity.py` copies exist outside `.agents/plugins/agy-matt/` in a consumer workspace.
2. **Feature State Store (`state.json` v2), SHA Normalization, & Comma-Safe Blockers**:
   - Persist `.scratch/<feature-slug>/state.json` with `schemaVersion`, `feature`, `title`, `mission`, `branch`, `activePhase`, typed `phases` (`"1"`..`"8"` holding `status`, `deliverable`, `verdict`, `fixLoopCount`, `updatedAt`), typed `tickets` (2-digit IDs holding `file`, `title`, `blockers: list[str]`, `seam`, `status`, `commitSha`, `claimedBy`, `claimedAt`, `resolvedAt`, `stage`), and `reviewedCommits`. Perform safe lazy one-time read-migration if only legacy `session.json` exists.
   - Store canonical full 40-character commit SHAs in `state.json` (resolved via `git rev-parse`) and uniformly render 7-character short SHAs in `task-graph.md`.
   - Standardize `ticket-template-local.md` on ID-only `**Blocked by:**` values (`01, 02` or `None`) while keeping the blocker parser tolerant of legacy `NN: Title, with comma` lines via structured ID extraction rather than naive comma splitting.
3. **Full-DAG Multi-Wave Auto-Chaining & Inactivity-Based Progress Observability**:
   - Add explicit `--feature <slug>` to `agy-matt spawn` / `implement-spawn.sh`; when omitted, auto-detect only if the active `feat/<slug>` branch uniquely matches one `.scratch/` directory, failing fast on ambiguity rather than falling back to alphabetical `feat_dirs[0]`.
   - In `--frontier --auto` mode, run an in-process wave loop (`reconcile -> render -> spawn next wave -> wait`) that wakes the Command Center only upon (a) 100% DAG completion, (b) hard error / unresolvable collision, or (c) genuine inactivity stall (retaining `--single-wave` as opt-in).
   - Track `last_activity_ts` from `state.json` / `execution-state.json` and the spawned worker's `transcript.jsonl` mtime, emitting lightweight `[PROGRESS]` heartbeats (stage, last tool age, elapsed time) and triggering stall alerts strictly on inactivity exceeding `stall_timeout` (default 600s).
4. **Main Flow Hygiene, Branch-First `/to-spec`, & Rule Calibration**:
   - Reorder `/to-spec` pre-flight to validate slug, verify base branch, and execute `git checkout -b feat/<slug>` **before** committing inception docs (`GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/*`, or custom paths declared in `docs/agents/domain.md`) so `main` is never dirtied.
   - Remove the contradictory multi-line `CODE_REVIEW_RESULT` brief mandate (`[BRIEF-01]`) from `skills/to-tickets/SKILL.md`, enforcing Ultra-Lean 1-line commands in 4-backtick bash blocks universally.
   - Refactor `rules/gemini-behavior-guardrails.md` into model-agnostic **Agent Behavior Guardrails**, pruning obsolete "Gemini & Argon" branding and calibrating `[SANDBOX-RULE-01]` to a **Session-Scoped Sandbox Fallback** (try sandboxed once per session; switch to direct `BypassSandbox: true` for the remainder of the session only after observing `readonly /etc/*: globs not supported`).
5. **Two-Track Sequential Delivery Roadmap**:
   - **Track A (Core Runtime & State Engine — Delta Spec on `agy-matt`)**: Modular `scripts/agy_matt/` package, `state.json` v2 + lazy migration, pure unidirectional renderer, unified `scripts/agy-matt` CLI + thin shims, SHA normalization, comma-safe blocker parsing, legacy regex-patcher pruning, and consumer script-drift verification.
   - **Track B (Orchestration, Gemini 4 Calibration & Flow Hygiene — Delta Spec following Track A)**: True multi-wave auto-chaining + `--feature` + inactivity observability + safe default concurrency=1, Dual-Engine routing (native `/swarm` + `run_workflow` read-only fan-out), `model: inherit` across `agents/*.md`, Cohesive Slice Sizing (4–6 scenarios), branch-first `/to-spec` with `CONTEXT.md`, and rules/brief harmonization.

## Considered Options

- **Per-Wave Wakeups (Rejected)**: Still requires repetitive manual Command Center turn cycles across multi-wave DAGs without adding safety over fail-fast error/stall wakeups.
- **Single Mega-Track Delivery (Rejected)**: Combines high-churn runtime refactoring with workflow/prompt/rule calibration in one massive PR, increasing regression risk and forfeiting the opportunity to dogfood Track A's runtime while delivering Track B.

## Consequences

### Positive
- Prefix-approvable `agy-matt <subcommand>` invocations work identically across the plugin repository, workspace installs, and global installs.
- Eliminates silent wrong-feature targeting, false stall alerts on long healthy workers, `main`-branch inception commits, and `[BRIEF-01]` vs `[LEAN-CMD-01]` contradictions.
- Sequential 2-track execution lets Track B dogfood the clean JSON-first runtime built in Track A.

### Negative
- Thin wrapper shims must remain synchronized with `scripts/agy-matt` subcommands for backward compatibility during consumer migration.
- Inactivity-based transcript probing requires graceful degradation when a worker's `transcript.jsonl` is outside readable sandbox bounds (falling back to `state.json` / `execution-state.json` mtimes).
