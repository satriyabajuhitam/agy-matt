# ADR 0050 (0050-A): Decommissioning `/implement-spec` & Native `/swarm` Main Flow Optimizations

> **Numbering Disambiguation (`0050-A`)**: Two historical ADRs share prefix `0050-`. Per `DEC-04`, both filenames are preserved to keep existing cross-links valid. This record is **`0050-A`** (decommissioning `/implement-spec`); the sibling record is **`0050-B`** ([`0050-filesystem-background-watcher-and-reactive-auto-chaining.md`](./0050-filesystem-background-watcher-and-reactive-auto-chaining.md)).

## Status
Accepted — Supersedes [ADR 0036](./0036-guarded-autonomous-pipeline.md) and extends [ADR 0031](./0031-three-tier-swarm-and-ephemeral-context-hygiene.md) and [ADR 0049](./0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md).

## Context

With the introduction of `/implement-spawn` ([ADR 0049](./0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md)) and Google Antigravity's native `/swarm` engine (`swarm`, `post_message`, `read_board`, `swarm_wait`, `swarm_monitor`), maintaining `/implement-spec` as a separate 26th skill created architectural redundancy, routing collisions, and severe rule footprint pressure (`rules/AGENTS.md` reaching 19,628 / 20,000 bytes).

Furthermore, empirical live-testing of Antigravity's native `/swarm` engine revealed four critical runtime behaviors in background worker transcripts (`transcript.jsonl`):
1. **Immediate Wake on Add**: Calling `swarm{action: "add"}` for a downstream `@verifier` on Turn 1 alongside `@author` immediately wakes `@verifier` before `@author` has written any files, burning ~16,000 input tokens on an empty-state check before `swarm_wait`.
2. **Double-Turn Sandbox Glob Penalty**: Background workers default to `BypassSandbox: false` on their first `run_command` invocation, failing on Linux hosts (`readonly /etc/*: globs not supported`) and burning two extra tool turns per command.
3. **Zero-Copy Reference by Sequence (`#seq`)**: Native `/swarm` bans coordinators from copy-pasting or summarizing one worker's output into another worker's prompt, mandating direct pointer references.
4. **Coordinator Model Inheritance & Stall Monitoring**: Native `/swarm` defaults every worker to the coordinator's active model (guaranteed to have remaining quota) and uses a stateful stall monitor (`swarm_monitor`) with a 3-tick cooldown and 3-alert circuit breaker to detect deadlocked or quota-halted workers without interrupting active builds.

## Decision

1. **Full Decommissioning of `/implement-spec`**:
   - Remove `skills/implement-spec/`, `evals/cases/implement-spec.json`, and `Sub-Trigger A1`, restoring the canonical 25-skill suite and reclaiming rule budget in `rules/AGENTS.md`.
   - Consolidate Phase 4 execution onto `/implement` (single-ticket micro-swarm) and `/implement-spawn` (Command Center multi-ticket tab spawner and watcher).

2. **Hybrid Execution Engine for `/implement` & `/to-spec` (Fast `invoke_subagent` + 4 `/swarm` Disciplines)**:
   - Retain lightweight 1-turn `invoke_subagent` dispatch for single-ticket `/implement` and `/to-spec` (avoiding the multi-turn board initialization and daemon monitor overhead of full `/swarm` on single slices) while enforcing four empirical `/swarm` disciplines:
     - **First-Attempt Unsandboxed Execution**: Subagent briefs mandate `BypassSandbox: true` on the very first `run_command` call on Linux hosts.
     - **Zero-Copy Stage Handoff (`.scratch/<feature-slug>/stage1-<ticket-id>.md`)**: Stage 1 Builder in `/implement` writes its Skeptical Reporting Protocol summary (3-Tier Verification Record and modified file list) directly to `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk (consistent with `.stage1.md` in `/research`); the Coordinator passes only the on-disk file pointer in `<prior_attempt>` to Stage 2 without copy-pasting or summarizing reports in chat memory.
     - **Backward-Compatible Boundary Ownership Contract (`**Seam:**` as `Owns` + `Must Not Touch`)**: Preserve `**Seam:**` as the canonical owned-file declaration (maintaining 100% backward compatibility with the Seam Collision Detector in `implement_spawn.py`) while adding explicit `Must Not Touch` declarations for sibling active-frontier files in `/to-tickets` and `<strict_guardrails>` in `/implement`.
     - **Coordinator Model Inheritance (`Model: "inherit"`)**: Eliminate hardcoded `Model: "flash"` overrides across Main Flow subagents (`/code-review`, `/security-audit`, `/implement`, `/to-spec`) and remove the hardcoded `--model=flash` default in `implement_spawn.py` so workers inherit the operator's active conversation model by default unless explicitly overridden via `--model` or `AGY_WORKER_MODEL`.

3. **Worker Stall Detection in `/implement-spawn` Watcher (`--stall-timeout 300`, Max 3 Alerts)**:
   - Upgrade the `/implement-spawn` background watcher with `swarm_monitor`-style stall detection: track worker activity timestamps (`execution-state.json` / git / transcript progression) with a default inactivity threshold of **300 seconds (5 minutes, configurable via `--stall-timeout <sec>`)** and wake the Command Center with `[STALL_DETECTED]` (bounded by a 3-alert maximum per stall) when an `in-progress` worker stalls without producing a completion signal.

4. **Native `/swarm` Multi-Frontier Composition Protocol & Unified Delta Specification**:
   - Document the opt-in composition pattern in `/implement-spawn` and `/ask-matt` for executing multi-ticket unblocked frontiers via native `/swarm` (`workspace: "share"` Git worktrees, 1 `@verifier` per 2–4 `@author` workers, and **Lazy Verifier Activation** so verifiers are added or awakened only after author deliverables exist on disk).
   - Deliver all four pillars via a single unified brownfield Delta Specification (`/to-spec --delta implement` under feature slug `swarm-main-flow-optimization`).

## Consequences

- **Positive**: Restores the clean 25-skill taxonomy, frees ~2 KB of rule budget under the 20,000-byte ceiling, eliminates 2 wasted sandbox-retry turns per worker, cuts coordinator handoff token consumption via zero-copy pointers, and detects stalled worker tabs in minutes rather than waiting for a 3600s hard timeout.
- **Trade-off**: Existing references to `/implement-spec` across skills, rules, manifests, and integrity/routing test suites must be systematically migrated to `/implement` and `/implement-spawn`.
