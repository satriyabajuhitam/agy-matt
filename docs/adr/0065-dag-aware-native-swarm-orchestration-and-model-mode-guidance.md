# ADR 0065: DAG-Aware Native `/swarm` Orchestration, Antigravity Model Mode Guidance, and Spawner Maintenance Freeze

## Status
Accepted — Extends [ADR 0050-A](./0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md), [ADR 0055](./0055-antigravity-2x-multi-engine-orchestration-and-gemini-4-calibration.md), [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md), and [ADR 0064](./0064-per-wave-command-center-sync-and-canonical-progress-card.md).

## Context
Operating `agy-matt` across multi-wave feature DAGs on Antigravity 2.x revealed four structural gaps in how parallel execution, model selection, and tab spawning fit together:

1. **Ungrounded `/swarm` Recommendations from `/to-tickets`**:
   - When an unblocked frontier contained `>= 2` orthogonal tickets, `/to-tickets` emitted individual `/implement` lines plus a prose mention of `/swarm`, without a ready-to-run `/swarm` starter block or a concrete wave-by-wave DAG protocol binding native `/swarm` to `state.json`, `agy-matt claim`, `agy-matt resolve`, and worktree landing. Operators still had to report back manually between waves.
2. **Worktree Commit Boundary Ambiguity (`[PRUNE-01]` vs `workspace: "share"`)**:
   - In single-ticket `/implement` (`Workspace: "inherit"`), `spec-implementer` is barred from creating intermediate commits (`[PRUNE-01]`). In native `/swarm` (`workspace: "share"`), however, `swarm{action: "kill"}` permanently deletes the worker's worktree directory—so `@author` workers must commit atomically to their isolated worktree branch before Coordinator landing and cleanup.
3. **Uncodified Antigravity Model Mode Strategy (`Orchestrator` vs Single Model)**:
   - Antigravity's **Orchestrator** model mode pairs a top-tier Planner model (e.g., Gemini 4 Neon High) with a faster, cheaper Executor model (e.g., Gemini 4 Hydrogen High) inside one conversation. Empirical inspection of a full `/implement` ticket run (314 total steps across Coordinator, `spec-implementer`, and reviewer) confirmed that `model: inherit` subagents invoked from an Orchestrator execution turn inherit the Executor model directly with zero double-orchestration—consuming only 6 Planner turns while preserving full architectural rigor. Conversely, running a `/swarm` Coordinator under Orchestrator mode introduces redundant Plan-Execute handoffs on every board message.
4. **Diminishing Returns on `scripts/agy_matt/spawner.py` Investment**:
   - `spawner.py` has grown to >2,100 lines yet remains structurally constrained by `agentapi new-conversation` lacking `--workspace` worktree isolation (forcing `concurrency=1` by default). Continuing to add parallel orchestration features there conflicts with [ADR 0059](./0059-native-first-alignment-anti-bloat-and-structural-validation.md) (Native-First Alignment).

## Decision

1. **DAG-Aware Native `/swarm` Packaged as a Reference Playbook (Zero New Skill)**:
   - Author a focused operational playbook at `skills/to-tickets/references/swarm-dag-playbook.md` rather than creating a 28th skill (avoiding slash-command collision with Antigravity's built-in `/swarm` and preserving routing/rule budgets).
   - Bind native `/swarm` directly to `agy-matt` CLI state: `agy-matt status --json --feature <slug>` -> `agy-matt claim` -> parallel `@author` workers (`name: "ticket-<NN>"`, `workspace: "share"`, explicit `Owns` / `Must Not Touch` boundaries) -> landing -> `agy-matt resolve` -> wave auto-chaining.
2. **Worktree-Commit-Then-Land Contract**:
   - Clarify the boundary between `/implement` and `/swarm`:
     - Under `/implement` (`Workspace: "inherit"`), `[PRUNE-01]` continues to bar intermediate commits from `spec-implementer`.
     - Under DAG-Aware Native `/swarm` (`workspace: "share"`), each `@author` commits verified TDD changes atomically on its isolated worktree branch and writes its verification report without calling `agy-matt resolve` (`[GATE-01]`).
     - The Swarm Coordinator merges or cherry-picks each branch sequentially onto `feat/<feature-slug>`, executes the physical Double-Verification Gate on `HEAD`, runs `agy-matt resolve <NN> <commit-sha> --feature <slug>`, and only then calls `swarm{action: "kill"}` on the landed worker.
3. **Multi-Wave Auto-Chaining & Risk-Gated Lazy `@verifier` Fast Path**:
   - Inside a single `/swarm` session, the Coordinator automatically re-queries `agy-matt status --json --feature <slug>` after each landed wave and chains Wave 1 through Wave N until `DAG_COMPLETE` (killing landed workers per wave to keep board and context lean, with an advisory soft cap of `<= 8` tickets before recommending `/implement-spawn` fallback), concluding with a 1-line `/code-review --fix` handoff.
   - Preserve **Lazy Verifier Activation** (never spawn `@verifier` on Turn 1; 1 `@verifier` per 2–4 `@author`). For clean 2-ticket leaf waves (`<= 1` retry, 0 schema/attack-surface edits, 100% Deep Verification), permit a Coordinator **Fast Path** that runs the physical Double-Verification Gate directly on `HEAD` after landing without spawning a separate `@verifier` worker; mandate Lazy `@verifier` for `>= 3` parallel workers or any risky slice (schema mutations, attack surfaces, retries `>= 2`, or `Unverified` warnings).
4. **Dual Handoff Output in `/to-tickets` for Multi-Ticket Frontiers (`>= 2`)**:
   - When the active unblocked frontier contains `1` ticket, emit strictly the 1-line `/implement <path>` command.
   - When the active unblocked frontier contains `>= 2` orthogonal tickets, emit **both** the individual 1-line `/implement <path>` commands (preserving `[DASH-02]` single-ticket flexibility) **and** a single copy-pasteable `/swarm` starter block (4-backtick fence) referencing the feature slug, `.scratch/<slug>/task-graph.md`, and `.agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md`. Omit `/implement-spawn` from default chat output.
5. **Antigravity Model Mode Guide & Multi-Phase `/swarm` Fit Matrix (Centralized in `/ask-matt`)**:
   - Centralize concise guidance in [skills/ask-matt/SKILL.md](../../skills/ask-matt/SKILL.md) (cross-referenced from `swarm-dag-playbook.md` and cockpit docs) without adding bytes to `rules/AGENTS.md` and while keeping all 8 `agents/*.md` strictly on `model: inherit`:
     - **Antigravity Orchestrator Mode** (Planner + Executor): Recommended for single-session execution (`/implement`, `/implement --direct`, `/lite`, `/diagnosing-bugs`).
     - **Single Strong Model**: Recommended for `/swarm` Coordinators (avoiding double orchestration) and pure reasoning/review sessions (`/grill-with-docs`, `/to-spec`, `/to-tickets`, `/code-review`, `/security-audit`).
     - **Swarm Worker Model Routing**: Workers default to `inherit` (omit `model` in `swarm{action: "add"}`); use faster execution tiers only on explicit operator request after querying `swarm{action: "models"}`.
     - **Multi-Phase `/swarm` Fit**: High value for parallel ticket waves, large cross-domain review+security+fix sweeps, 3-variant UI `/prototype`, parallel `/diagnosing-bugs` falsification, and large-repo `/improve-codebase-architecture`; avoid for `/grill-with-docs`, `/to-spec`, `/to-tickets`, single-ticket `/implement`, `/lite`, and `/pr`.
6. **Maintenance-Only Freeze for `/implement-spawn`**:
   - Freeze `/implement-spawn` ([skills/implement-spawn/SKILL.md](../../skills/implement-spawn/SKILL.md) & [scripts/agy_matt/spawner.py](../../scripts/agy_matt/spawner.py)) as a **maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features), reserved for long sequential DAGs (`> 8` tickets) needing isolated top-level sidebar tabs per ticket or unattended standalone terminal runs.

## Considered Options
- **Dedicated 28th `/swarm-dag` Skill (Rejected)**: Risks semantic collision with Antigravity's built-in `/swarm` command and adds unnecessary routing eval/manifest surface under ADR 0059.
- **Pause & Ask Operator Between Every Wave in `/swarm` (Rejected)**: Reintroduces manual report-back friction across multi-wave DAGs.
- **Hardcoding `model: pro` or `model: flash` in `agents/*.md` (Rejected)**: Generic subagent tiers risk silent downgrades relative to operator-selected frontier models; empirical logs confirmed `model: inherit` adapts cleanly across both Orchestrator and Single Model modes.
- **Full Deletion of `/implement-spawn` / `spawner.py` (Rejected)**: Breaks backward compatibility and removes the only standalone-terminal / long-serial-tab fallback for `> 8`-ticket DAGs.

## Consequences
### Positive
- Delivers zero-friction, worktree-isolated multi-wave parallel execution directly through Antigravity's native `/swarm` UI while preserving 100% `state.json` / `task-graph.md` / Double-Verification discipline.
- Eliminates token waste and double-orchestration confusion with empirically verified `Orchestrator` vs Single Model guidance while preserving non-hardcoded `model: inherit` portability.
- Caps maintenance surface on `spawner.py` without breaking existing tests or workflows.

### Trade-offs
- Very large DAGs (`> 8` tickets) inside one `/swarm` session can accumulate coordinator context, addressed via per-wave worker cleanup (`swarm{action: "kill"}`) and explicit fallback guidance to `/implement-spawn` or wave-batched swarms.
- Requires clear documentation in `spec-implementer.md` and `swarm-dag-playbook.md` so workers distinguish `/implement` (`Workspace: "inherit"`, no commits) from `/swarm` (`workspace: "share"`, commit on isolated branch before landing).
