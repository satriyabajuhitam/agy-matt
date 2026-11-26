# ADR 0055: Antigravity 2.x Multi-Engine Orchestration and Gemini 4 Calibration

## Status
Accepted — Extends and recalibrates [ADR 0019](./0019-pre-flight-ticket-rejection-gate-and-zero-pre-execution-invariant.md), [ADR 0049](./0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md), and [ADR 0051](./0051-hybrid-watcher-strict-reconciliation-and-unified-spawner.md).

## Context

Running `agy-matt` end-to-end on Antigravity 2.x with Gemini 4 models (Hydrogen High and Neon High/XHigh) revealed three structural mismatches between legacy assumptions (built for earlier models and Antigravity 1.x/early 2.x) and current platform realities:

1. **Orchestration Friction & Shared Working Tree Risk**:
   - `agentapi new-conversation` empirically has no `--workspace` flag; spawning up to 5 concurrent tabs via `/implement-spawn` runs parallel workers directly inside a single shared working tree and `.git/index`, protected only by warning banners.
   - In native Antigravity watch mode, `watch_for_signals()` exited on the first resolved ticket, forcing ~10 manual Command Center wakeup cycles to reconcile, spawn the next wave, and re-arm `--watch`.
   - Slow workers (e.g., >900s) provided minimal progress observability without manually reading `transcript.jsonl`.
   - `implement-spawn.sh` lacked an explicit `--feature <slug>` flag despite `to-tickets/SKILL.md` recommending it, silently falling back to alphabetical `feat_dirs[0]`.
2. **Empirical Boundaries of Antigravity 2.x Native Primitives**:
   - Native `swarm` (`workspace: "share"`) provides true Git worktree isolation per worker, live Swarm UI visibility, dynamic model switching without killing workers, and fault isolation across siblings.
   - `run_workflow` provides async Python orchestration with structured JSON outputs (`finish` schema) and worktree support, **but** workflow agents cannot prompt the user for ungranted approvals (calls are denied) and any single failure inside `parallel()` cancels all sibling agents.
3. **Model Routing & Slicing Over-Fragmentation on Gemini 4**:
   - 5 of 8 bundled subagents (`code-reviewer`, `bug-diagnoser`, `design-explorer`, `issue-triager`, `primary-researcher`) hardcoded legacy `model: pro` or `model: flash`, and `implement-spawn/SKILL.md` defaulted to `--model=flash`, risking silent reasoning downgrades relative to the operator's active Gemini 4 High/XHigh model.
   - The rigid `<= 2` Given/When/Then scenarios ceiling (`[UP-02]`) fragmented a single delta feature into 14 micro-tickets (~42 agent contexts including micro-swarm overhead), creating orchestration latency disproportionate to Gemini 4's reasoning depth and context capacity.

## Decision

1. **Calibrated Dual-Engine Multi-Ticket Orchestration**:
   - **Native `/swarm` (`workspace: "share"`)**: Designated as the primary engine for **parallel multi-ticket waves**, guaranteeing true Git worktree isolation, sibling fault tolerance, and Swarm UI observability.
   - **Hardened `/implement-spawn` (`agentapi new-conversation`)**: Retained as the standalone sidebar-tab engine, upgraded with mandatory/explicit `--feature <slug>` targeting, **true in-process multi-wave auto-chaining** (reconciling completed tickets and spawning subsequent waves inside the CLI loop until the DAG completes, stalls, or hits an error), lightweight worker progress reporting, and **safe default concurrency = 1** on shared working trees (requiring explicit opt-in `--allow-shared-tree` or isolated worktree mode to exceed concurrency 1).
   - **`run_workflow`**: Scoped strictly to **read-only discovery and evaluation fan-outs** (e.g., parallel codebase research, 2-axis code review + security audit aggregation) where interactive approval prompts and mutable shared-branch recovery are not required.
2. **Inherit-First Model Routing Policy**:
   - Set `model: inherit` across all bundled `agents/*.md` definitions (removing hardcoded `pro`/`flash` pins).
   - Omit `--model` by default when `/implement-spawn` invokes `agentapi new-conversation`, ensuring spawned tabs inherit the operator's active model unless explicitly overridden via `--model` or `AGY_WORKER_MODEL`.
3. **Gemini 4 Cohesive Slice Sizing & Risk-Gated Micro-Swarm**:
   - Replace the rigid `<= 2` scenario ceiling (`[UP-02]`) with **Cohesive Slice Sizing**: target **4–6 related Given/When/Then scenarios per cohesive seam/domain slice** fitting comfortably within one clean context window, splitting only across distinct seams or context boundaries.
   - Keep `/implement` on Single-Hop `spec-implementer` + physical Double-Verification Gate by default, reserving Stage 2 Active Improvement Worker strictly for explicit risk triggers (retries >= 2, `Unverified` flags, schema migrations, or attack surface changes) and supporting `--direct` for small self-contained slices (<= 2 files).

## Considered Options

- **Hardened `implement-spawn` Only (Rejected)**: Keeping `agentapi new-conversation` as the sole multi-ticket engine leaves parallel work without native worktree isolation, forcing either serialized execution or brittle manual worktree choreography.
- **Full Deprecation of `/implement-spawn` in Favor of `run_workflow` / Native `/swarm` (Rejected)**: `run_workflow` cancels siblings on single error and cannot prompt for approvals; some operators still want persistent, inspectable top-level sidebar tabs for sequential multi-wave execution.

## Consequences

### Positive
- Eliminates shared working tree races during parallel execution by routing parallel waves to worktree-isolated `/swarm` and defaulting shared-tree tab spawning to safe serial execution.
- Eliminates ~10 redundant Command Center wakeups per feature through true CLI multi-wave auto-chaining.
- Cuts agent context overhead by ~60% on Gemini 4 High/XHigh features while preserving full TDD and verification rigor.
- Prevents silent downgrading of the operator's active Gemini 4 model selection.

### Negative
- Supporting both native `/swarm` and `/implement-spawn` requires clear routing guidelines in `/to-tickets` and `/ask-matt` so operators and agents know unambiguously when to pick each engine.
- Larger cohesive tickets (4–6 scenarios) require disciplined seam boundaries and targeted test commands so individual worker turns remain cleanly verifiable.
