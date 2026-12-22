# ADR 0067: Brownfield Workflow Resilience, Multi-Context Preflight, and Command Center Ergonomics

## Status
Accepted — Extends [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md), [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md), [ADR 0061](./0061-spec-drift-hygiene-spawner-parity-and-sandbox-test-transport.md), [ADR 0062](./0062-explicit-security-gate-bypass-and-pr-clearance-contract.md), [ADR 0064](./0064-per-wave-command-center-sync-and-canonical-progress-card.md), and [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md).

## Context
End-to-end execution of a 5-ticket serial brownfield feature inside a multi-context monorepo (`trading-labs`, running on WSL/NTFS) exposed five concrete reliability, schema, and ergonomic friction points across the `agy-matt` CLI runtime and Main Flow skill runbooks:

1. **Fatal Watcher Crashes on Transient `.git/index.lock` & Broken `--watch --single-wave` Re-Attach (`spawner.py` + `phase.py`)**:
   - `run_multi_wave_loop()` invoked `reconcile_feature()` on every 2-second poll tick and aborted immediately (`exit 1`, `[ERR-RECONCILE-FAILED]`) whenever an active worker held `.git/index.lock` during a `git commit` on the shared working tree (especially noticeable under WSL/NTFS).
   - Code inspection also uncovered a latent recovery bug in `agy-matt spawn --watch --single-wave --feature <slug>`: attaching without `initial_spawned_conversations` left `waves_dispatched = 0` and failed to hydrate `TicketState.conversationId` from `state.json`. Once the active `in-progress` ticket resolved, the watcher skipped the `SINGLE_WAVE_COMPLETE` exit and crashed trying to spawn the next wave with `spawn_wave_fn=None`.
2. **Multi-Context `GLOSSARY.md` Rejection in `agy-matt spec --preflight` (`spec.py`)**:
   - `_is_inception_doc()` whitelisted only root `GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, `docs/adr/`, and literal non-template paths scraped from `docs/agents/domain.md` (explicitly skipping template paths containing `<` / `>` such as `cooking/<project-id>/GLOSSARY.md`). Editing a context-scoped glossary during `/grill-with-docs` caused `spec --preflight` to abort with `[ERR-BRANCH-DIRTY]`.
3. **Documentation Drift vs. `state.json` Schema v2 (`to-tickets/SKILL.md` + `state.py`)**:
   - `skills/to-tickets/SKILL.md` (Step 4) and `skills/to-tickets/references/command-center-routing-and-cockpit.md` still listed legacy v1 `state.json` fields (`feature`, `createdAt`, `activePhase`, `fixLoopCount`, `reviewedCommits`), tempting agents to hand-author incomplete JSON that immediately failed `agy-matt render` with `missing required top-level field 'phases'`—even though `agy-matt render --feature <slug>` already bootstraps a valid schema v2 `state.json` automatically.
4. **Serial Single-File DAG Overhead (`[SEAM-MUTEX-01]`)**:
   - Features targeting a single monolithic source file cannot run in parallel (`[SEAM-MUTEX-01]`). Over-fragmenting them into 5+ micro-tickets and firing full `STAGE_3_ADAPTIVE_REVIEW` on every clean intermediate slice added ~40–50% total duration prior to Phase 5 `/code-review`.
5. **Misleading `🛑 STOP TURN` Banner in Command Center `agy-matt report` Invocations (`phase.py` + `cli.py`)**:
   - When the Command Center itself executed `agy-matt report security-audit PASS --bypassed` (per [ADR 0062](./0062-explicit-security-gate-bypass-and-pr-clearance-contract.md)) or `agy-matt report pr PASS`, `report_phase()` unconditionally printed `🛑 STOP TURN: Return to the Command Center (CC) session`, conflicting with active CC orchestration.

---

## Decision

We adopt five tightly scoped, backward-compatible improvements across the CLI runtime and Main Flow skill contracts (strictly respecting [ADR 0065](./0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md)'s maintenance-only freeze on `spawner.py` by limiting changes there strictly to reliability bugfixes and recovery):

### 1. Transient Git Lock Deferral & Idempotent `--watch --single-wave` Re-Attach (`state.py`, `phase.py`, `spawner.py`, `implement-spawn/SKILL.md`)
- **Typed `GitLockError(StateConflictError)`**: Introduce `GitLockError` as a direct subclass of `StateConflictError` and raise it on `.git/index.lock` detection in `phase.py`. Standalone `agy-matt reconcile`, `report`, and `start_phase` preserve 100% fail-fast `StateConflictError` behavior without mutating `state.json` or forcibly deleting lockfiles.
- **Bounded Transient Lock Retry**:
  - In `run_multi_wave_loop()`: catch `GitLockError` as transient across consecutive ticks up to an injectable `git_lock_grace_seconds` budget (default `60.0s`), emitting a throttled `[GIT_LOCK_WAIT]` advisory and continuing JSON-based `probe_worker_activity()` checks against `state.json` / `execution-state.json` so stall detection remains active. Reset the timer as soon as reconciliation succeeds; abort with `status="ERROR"`, `exit_code=1`, and `🛑 [ERR-RECONCILE-FAILED]` only if the lock persists beyond the grace budget (genuine stale lock).
  - In `spawn_main()` pre-flight reconciliation: retry `GitLockError` briefly (up to `10.0s`) before failing, or defer directly into `run_multi_wave_loop()` during `--watch` attach.
- **Idempotent `--watch --single-wave` Recovery**:
  - When `--watch --single-wave` attaches, hydrate `initial_spawned_conversations` from persisted `TicketState.conversationId` for all currently `in-progress` tickets and treat the attached wave as dispatched (`waves_dispatched = 1`).
  - If zero tickets are `in-progress` upon `--watch --single-wave` attach (e.g., the worker finished and resolved between watcher exit and CC re-attach), exit `0` cleanly with `DAG_COMPLETE` (if all tickets resolved) or `SINGLE_WAVE_COMPLETE` (if unresolved downstream tickets remain), never crashing on `spawn_wave_fn=None`.
  - Document the explicit CC watcher re-attach recovery contract in `skills/implement-spawn/SKILL.md`.

### 2. Multi-Context Inception Whitelist with Safety Boundaries (`spec.py`, `to-spec/SKILL.md`)
- Extend `_is_inception_doc()` and `_extract_custom_domain_paths()` in `scripts/agy_matt/spec.py` to support multi-context monorepos safely:
  1. **Canonical Multi-Context Filenames**: Whitelist `GLOSSARY.md`, `GLOSSARY-MAP.md`, `CONTEXT.md`, and `.md` files directly under any `docs/adr/` segment at any confined repository depth (`**/GLOSSARY.md`, `**/GLOSSARY-MAP.md`, `**/CONTEXT.md`, `**/docs/adr/*.md`).
  2. **Single-Segment `<placeholder>` Expansion**: Parse template paths in `docs/agents/domain.md` containing `<placeholder>` tokens (e.g., `cooking/<project-id>/GLOSSARY.md` or `src/<context>/docs/adr/`) by compiling each `<...>` placeholder to a single non-traversal path segment (`[A-Za-z0-9._-]+`, never matching `/` or `..`), while continuing to exclude `docs/specs/`.
  3. **Excluded Subtree Guard**: Explicitly reject paths rooted under `.scratch/`, `.worktrees/`, `.agents/`, `node_modules/`, and `.git/` so vendored plugin bundles or ephemeral artifacts are never auto-staged or committed by `spec --preflight`.

### 3. CLI-Exclusive `state.json` Bootstrapping (`to-tickets/SKILL.md`, `command-center-routing-and-cockpit.md`, `state.py`)
- Establish an absolute prohibition on agents hand-authoring `.scratch/<feature-slug>/state.json` (matching `[DISK-01]` for `task-graph.md`).
- Reorder and harmonize Steps 3–4 in `skills/to-tickets/SKILL.md` (and `command-center-routing-and-cockpit.md`) so ticket markdown files are written first, followed by `.agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>` as the **sole canonical initializer** of schema v2 `state.json` and `task-graph.md`—preserving the 10-subcommand CLI surface ([ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md)).
- Enrich missing-top-level-field `StateValidationError` diagnostics in `scripts/agy_matt/state.py` with an actionable recovery hint directing operators/agents to delete the incomplete hand-authored file and run `agy-matt render --feature <slug>`.

### 4. Single-File Serial Coalescing & Intermediate Fast Path (`to-tickets/SKILL.md`, `implement/SKILL.md`, `error-handling-and-recovery.md`)
- **Upstream Sizing (`to-tickets/SKILL.md`)**: Under `[UP-02]` / `[SEAM-MUTEX-01]`, instruct that when a feature targets a single physical source file (zero parallelism benefit), coalesce requirements into fewer cohesive vertical slices (e.g., 1 cohesive ticket when `<= 8` scenarios fit one clean session, or 2–3 coarser slices) rather than fragmenting into 5+ micro-tickets.
- **Intermediate Serial Fast Path (`implement/SKILL.md` & `error-handling-and-recovery.md`)**: Clarify in the Adaptive Review Gate that non-final intermediate slices in a serial single-file chain achieving `<= 1` retry cycle and 100% Deep Verification without touching auth, tenancy, or destructive schema mutations may take the Fast Path—deferring holistic cross-slice review to the final slice and Phase 5 `/code-review`, while keeping Stage 2 mandatory on `>= 2` retries, `Unverified` warnings, or security/schema boundaries.

### 5. Caller-Scoped Phase Reporting (`--from-cc`) (`phase.py`, `cli.py`, `to-tickets/SKILL.md`, `command-center-routing-and-cockpit.md`)
- Add an opt-in `from_cc: bool = False` parameter to `report_phase()` (`phase.py`) and `--from-cc` flag to `agy-matt report` (`cli.py`).
- Default behavior (`from_cc=False`) remains 100% unchanged, preserving the mandatory `🛑 STOP TURN` banner for all isolated worker tabs (`/code-review`, `/security-audit` including Step 1.4 Lean Bypass, `/pr`) and existing unit tests.
- When `--from-cc` is passed, suppress the `🛑 STOP TURN` banner in favor of a concise Command Center continuation confirmation (`ℹ️ Recorded in Command Center context. Continue active CC orchestration.`). Update CC-side `agy-matt report` commands in `skills/to-tickets/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md` to include `--from-cc`.

---

## Considered Options
- **Decouple `run_multi_wave_loop()` completely to JSON-only polling (Rejected)**: Skipping `reconcile_feature()` on routine ticks would break fallback Git-commit reconciliation for workers that commit without running `agy-matt resolve` and break existing `spawner.py` reconciliation tests.
- **Strict `docs/agents/domain.md`-only multi-context matching without canonical `**/GLOSSARY.md` pattern (Rejected)**: Monorepos adopting `GLOSSARY-MAP.md` before customizing `docs/agents/domain.md` would still fail `spec --preflight` unnecessarily.
- **Adding an 11th CLI subcommand `agy-matt init` (Rejected)**: Duplicates `_bootstrap_feature_state()` already triggered by `agy-matt render --feature <slug>` and adds unnecessary CLI surface against [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md).
- **Sizing coalescing only without Adaptive Review calibration (Rejected)**: Still incurs redundant Stage 2 review overhead on clean intermediate serial slices when a monolith legitimately requires 2–3 sequential tickets.
- **Auto-suppressing `🛑 STOP TURN` whenever `--bypassed` is passed (Rejected)**: Breaks `/security-audit` Step 1.4 (*Lean Bypass*), which runs inside an isolated worker tab with `--bypassed` and still requires `🛑 STOP TURN` to return control to Command Center.

---

## Consequences

### Positive
- Eliminates fatal watcher crashes during active worker commits on WSL/NTFS while preserving stale-lock detection and standalone fail-fast CLI guarantees.
- Makes Command Center `--watch --single-wave` re-attach resilient to both transient locks and worker-finished race conditions, preserving `transcript.jsonl` telemetry via `conversationId` hydration.
- Unblocks multi-context monorepo workflows in `/grill-with-docs` $\to$ `/to-spec --preflight` without weakening `[ERR-BRANCH-DIRTY]` code-hygiene guards.
- Eliminates manual `state.json` schema v1/v2 drift and reduces serial single-file feature execution time without weakening security or verification gates.
- Removes misleading `🛑 STOP TURN` directives during Command Center-originated `agy-matt report` transitions.

### Trade-offs & Migration
- Requires an additive Delta Specification against `docs/specs/agy-matt/spec.md` (`/to-spec --delta agy-matt`) followed by targeted unit test coverage across `test_agy_matt_spawner.py`, `test_spec_engine.py`, `test_agy_matt_state.py`, `test_agy_matt_phase.py`, and `test_agy_matt_cli.py`.
- All new flags (`--from-cc`) and exception inheritance (`GitLockError(StateConflictError)`) are strictly additive and backward-compatible with existing consumers and test suites.
