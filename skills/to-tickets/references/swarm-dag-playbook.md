# DAG-Aware Native Swarm Playbook

[← Back to to-tickets SKILL.md](../SKILL.md)

Operational Coordinator playbook for running multi-wave tracer-bullet DAGs through Antigravity's native `/swarm` (`workspace: "share"`), bound directly to `.scratch/<slug>/state.json` and `.scratch/<slug>/issues/*.md` without adding a 28th skill or colliding with built-in `/swarm`.

---

## Overview & Prerequisite Guardrails

1. **Zero 28th Skill & Built-in `/swarm` Alignment (`[SWARM-DAG-01]`)**: The `skills/` inventory stays strictly at `27` skills; this playbook extends `/to-tickets` as an operational reference without introducing a `/swarm-dag` skill.
2. **Branch & State Anchor Pre-Flight**: Run `/swarm` in a **fresh tab** (never inside the Command Center tab) and verify `git branch --show-current` is `feat/<feature-slug>` and `.scratch/<slug>/state.json` exists before dispatching Wave 1.
3. **Seam Mutual Exclusion (`[SEAM-MUTEX-01]`)**: Never dispatch two tickets declaring the same physical file in `**Seam:**` into the same concurrent `workspace: "share"` wave.
4. **Advisory `<= 8` Ticket Soft Cap (`[EDGE-SWARM-DAG-02]`)**: Native `/swarm` targets DAGs of `<= 8` tickets per session. When total DAG tickets exceed `8`, emit an advisory notice recommending `/implement-spawn --feature <slug> --frontier --auto` or wave-batched `/swarm` sessions without hard-aborting execution.
5. **Model Mode & Dynamic Worker Tiering (`[TIER-DISC-01]`, `[ERR-SWARM-DAG-03]`)**: Run the `/swarm` Coordinator under a **Single Strong Model** (`Neon`; see [Ask Matt Model Mode Guidance](../../ask-matt/SKILL.md)) to avoid redundant Plan-Execute handoffs on board messages. At Wave 1 startup, proactively invoke `swarm{action: "models"}` once strictly within the `{Neon, Hydrogen}` allowlist (never auto-selecting `Carbon`, `Sonnet`, `Opus`, or any non-`{Neon, Hydrogen}` family, and with zero hardcoded versioned vendor slugs or plan-tier aliases). Route standard leaf `@author` slices to `Hydrogen` and High-Risk `@author` / Lazy `@verifier` workers to `Neon` / `inherit`, escalate struggling `Hydrogen` workers in-place via `swarm{action: "model"}` (never `kill`), and log resolved tier assignments on the swarm board without mutating `.scratch/<slug>/state.json` (`SCHEMA_VERSION == 2`).

---

## Work-Type Dynamic Model Tiering & In-Place Escalation

1. **Proactive Wave-1 Discovery & `{Neon, Hydrogen}` Allowlist (`[TIER-DISC-01]`, `[ERR-TIER-EXCL-01]`, `[ERR-SWARM-DAG-03]`)**:
   - Invoke `swarm{action: "models"}` once at Wave 1 startup to resolve live model IDs strictly inside the **`{Neon, Hydrogen}`** allowlist:
     - **Allowed Swarm Model Families**: `Neon` (Strong / Reasoning tier) and `Hydrogen` (Fast / Executor tier) ONLY.
     - **Excluded Model Families (Never Auto-Select)**: Explicitly exclude `Carbon`, `Sonnet`, `Opus`, and any non-`{Neon, Hydrogen}` family—never auto-select them for any `@author` or `@verifier` worker, even if present in `swarm{action: "models"}`.
     - **Zero Hardcoded Vendor Slugs**: Never hardcode versioned vendor model slugs or plan-tier aliases in `skills/` or `agents/*.md`; all 8 bundled `agents/*.md` manifests stay strictly at `model: inherit`.
   - **Safe Degradation (`[ERR-TIER-EXCL-01]`)**: If `swarm{action: "models"}` fails, returns an empty catalog, omits `Hydrogen`, or exposes only excluded families (`Carbon`, `Sonnet`, `Opus`), degrade safely to `inherit` (omitting `model` in `swarm{action: "add"}`) and log the fallback on the swarm board (`models discovery fallback -> inherit`) without mutating `.scratch/<slug>/state.json`.

2. **Two-Tier Work-Type Routing Matrix (`[TIER-ROUTE-01]`)**:

   | Tier | Resolved Model | `swarm{action: "add"}` Usage | Eligible Swarm Roles & Work Types |
   | :--- | :--- | :--- | :--- |
   | **Fast / Executor** | `Hydrogen` | `model: "<resolved-hydrogen>"` | Standard vertical leaf `@author` slices: clear Given/When/Then acceptance criteria, isolated single-file seams, CRUD/UI/CLI/test slices, focused local refactors, docs/config updates, and `[PRUNE]`/`[SUBTRACT]` cleanups. |
   | **Strong / Reasoning** | `Neon` / `inherit` | Omit `model` when Coordinator runs `Neon`, or pass `model: "<resolved-neon>"` | **Swarm Coordinator** (`Neon`); High-Risk `@author` slices: Foundation-First `Ticket 01` DB schemas/migrations/auth boundaries, Domain A/B attack surfaces (`auth`, `middleware`, `api`/`routes`, `scripts/*.py` with `subprocess`/`sqlite3`/`tempfile`, `hooks.json`), complex concurrency/state-machine/algorithmic core seams; and **Lazy `@verifier`**. |

3. **Deterministic Routing Precedence & Invalid Hint Safety (`[ERR-TIER-FLOOR-01]`)**:
   - Resolve every worker's tier using this strict precedence order:
     `Explicit Operator Override` > `Coordinator High-Risk Floor` > Ticket `**Model Tier:**` Hint > Default `fast`
   - **Coordinator High-Risk Floor**: Automatically elevates Foundation-First schema/migration tickets and Domain A/B attack-surface tickets to `strong` (`Neon` / `inherit`), overriding a mistaken `**Model Tier:** fast` hint when no `Explicit Operator Override` is active.
   - **Invalid / Excluded Hint Safety**: Ignore invalid/excluded `**Model Tier:**` hint values safely (never forwarding raw hint values to `swarm{action: "add"}`) and fall back deterministically to the Coordinator High-Risk Floor / default `fast` rule. Legacy tickets omitting `**Model Tier:**` route cleanly through the same deterministic heuristics.

4. **Swarm Board Tier Observability (`[TIER-DISC-01]`)**:
   - Log every resolved tier assignment and escalation directly on the swarm board without mutating `.scratch/<slug>/state.json` (`SCHEMA_VERSION == 2`):
     - `ticket-01 -> strong (Neon / inherit)`
     - `ticket-02 -> fast (Hydrogen)`
     - `ticket-02 escalated fast (Hydrogen) -> strong (Neon)`

5. **In-Place Worker Escalation & Escalation Circuit Breaker (`[TIER-ESC-01]`, `[EDGE-TIER-BREAKER-01]`)**:
   - **Non-Trivial Cycle-1 Failure -> In-Place Escalation**: When a `Hydrogen` `@author` fails retry cycle 1 due to non-trivial reasoning, typing, or architectural complexity, escalate in-place strictly to `Neon` via:
     `swarm{action: "model", name: "ticket-<NN>", model: "<resolved-neon>"}`
     preserving conversation history and the isolated `workspace: "share"` worktree, and post `ticket-<NN> escalated fast (Hydrogen) -> strong (Neon)` on the swarm board. NEVER call `swarm{action: "kill"}` to upgrade a worker's model, and NEVER escalate to `Carbon`, `Sonnet`, or `Opus`.
   - **Missing `Neon` Safe Fallback (`[ERR-TIER-EXCL-01]`)**: If `Neon` is missing/unavailable in `swarm{action: "models"}` during an escalation attempt, remain safely on the worker's current tier without calling `swarm{action: "kill"}` and without selecting an excluded family.
   - **Trivial Failures Stay Fast (`[EDGE-TIER-BREAKER-01]`)**: Trivial syntax/lint/import typos on retry cycle 1 MUST remain on `Hydrogen` without unnecessary escalation to `Neon`.
   - **Second Consecutive Failure Trips Circuit Breaker**: A second consecutive verification failure (on retry cycle 2 post-escalation) trips the 2-failure **Attack-the-Premise** circuit breaker: halt blind retries, run `.agents/plugins/agy-matt/scripts/agy-matt claim <NN> --unclaim --feature <slug>`, preserve the unlanded worktree without calling `swarm{action: "kill"}`, and escalate cleanly to the operator without mutating `.scratch/<slug>/state.json`.

---

## Wave-by-Wave Coordinator Execution Loop

Execute each wave (`Wave 1` .. `Wave N`) inside one fresh-tab `/swarm` session using this deterministic loop:

1. **Query Live Frontier & Wave-1 Model Discovery**:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>
   ```
   On Wave 1 startup, call `swarm{action: "models"}` once to map `{Neon, Hydrogen}` (degrading to `inherit` if discovery fails, returns empty, or omits `Hydrogen`). Inspect `readyFrontier` and total ticket count; if total DAG tickets exceeds `8`, emit the soft-cap advisory notice and proceed without hard-aborting.
2. **Filter by `[SEAM-MUTEX-01]` (`[EDGE-SWARM-DAG-02]`)**:
   Inspect `**Seam:**` across every ticket in `readyFrontier`. If two candidate tickets declare an identical physical file in `**Seam:**`, hold the overlapping-seam sibling out of the concurrent `workspace: "share"` wave—claim and spawn only orthogonal seams in the active wave.
3. **Atomic Claiming & Tier Resolution**:
   Claim each selected orthogonal candidate before spawning its worker:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt claim <NN> --feature <slug>
   ```
   Resolve each worker's tier via the deterministic precedence chain (`Explicit Operator Override` > `Coordinator High-Risk Floor` > `Ticket **Model Tier:** Hint` > `Default fast`) and log the assignments on the swarm board without mutating `.scratch/<slug>/state.json`.
4. **Spawn `@author` Workers (`workspace: "share"`) (`[SWARM-DAG-01]`, `[EDGE-SWARM-DAG-01]`)**:
   Spawn parallel `@author` workers via `swarm{action: "add", name: "ticket-<NN>", workspace: "share", ...}`, passing `model: "<resolved-hydrogen>"` for Fast leaf tickets or using `Neon` / `inherit` (omitting `model` or passing `model: "<resolved-neon>"`) for Strong / High-Risk tickets. Pass each worker:
   - Its ticket path (`.scratch/<slug>/issues/<NN>-<slug>.md`) and spec line-range pointer
   - Explicit `Owns` (`**Seam:**` + corresponding test file) and `Must Not Touch` boundaries
   - Explicit `Verification:` command contract and worktree commit instructions
   **Lazy Verifier Activation**: Strictly forbid spawning `@verifier` on Turn 1.
5. **Escalate (If Needed), Verify, Land, Resolve, and Clean Up**:
   Apply in-place `swarm{action: "model"}` escalation if a `Hydrogen` `@author` fails cycle 1 on non-trivial complexity (and trip the 2-failure Attack-the-Premise circuit breaker on a second failure), apply Risk-Gated Strong-tier Lazy `@verifier` or Fast Path, land each branch sequentially onto `feat/<feature-slug>`, pass the physical Double-Verification Gate on `HEAD`, run `agy-matt resolve`, and only then call `swarm{action: "kill", name: "ticket-<NN>"}`.
6. **Auto-Chain Next Wave**:
   Re-query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` and repeat Steps 2–5 for the next wave until `DAG_COMPLETE`.

---

## Worktree-Commit-Then-Land Contract

The commit boundary differs strictly by execution workspace (`[SWARM-LAND-01]`):

| Mode | Workspace | Worker Commit Rule | `[GATE-01]` Ticket Resolution Rule |
| :--- | :--- | :--- | :--- |
| **Single-Ticket `/implement`** | `Workspace: "inherit"` on `feat/<feature-slug>` | `[PRUNE-01]`: Strictly prohibited from running `git commit`; Coordinator commits after Double-Verification. | Strictly barred from editing ticket `Status:` or calling `agy-matt resolve`. |
| **Native `/swarm` `@author`** | `workspace: "share"` on `ticket/<NN>-<slug>` | **Required**: Commit verified TDD source and test changes atomically on isolated worktree branch `ticket/<NN>-<slug>` before handoff (`swarm{action: "kill"}` deletes the worktree). | Strictly barred from editing `.scratch/<slug>/issues/*.md` `Status:` or calling `agy-matt resolve`. |

### Worker Handoff Requirements (`workspace: "share"`)
Before posting completion on the swarm board, each `@author` worker MUST:
1. Complete Red-Green-Refactor TDD and polyglot static checks (`[POLY-01]`, `[TYPE-01]`) with exit code `0`.
2. Commit verified source/test edits atomically on `ticket/<NN>-<slug>`.
3. Write its Skeptical Reporting summary (`> [!WARNING] **Skepticism Disclaimer**`, retry cycle count, and 3-Tier Verification record: `Deep Verification`, `Shallow Verification`, `Unverified`) to `.scratch/<slug>/stage1-<NN>.md` inside its worktree (`.scratch/` is gitignored).
4. Post a completion summary on the swarm board containing: worktree branch (`ticket/<NN>-<slug>`), commit SHA, modified files, retry cycle count, 3-Tier Verification status, and worktree `.scratch/<slug>/stage1-<NN>.md` path.

### Coordinator Sequential Landing Sequence (`feat/<feature-slug>`)
1. **Inspect Handoff & Boundaries**: Review the worker board summary (and `<worktree>/.scratch/<slug>/stage1-<NN>.md` prior to worktree deletion if needed) and verify `git diff --name-only feat/<feature-slug>..ticket/<NN>-<slug>` touches zero `Must Not Touch` paths.
2. **Sequential Integration**: On `feat/<feature-slug>`, integrate each completed branch one at a time via `git merge --no-ff` (or fast-forward) or `git cherry-pick`.
3. **Physical Double-Verification Gate on `HEAD`**: Execute the ticket's `Verification:` command and the repository polyglot verification cascade directly on integrated `HEAD` (exit `0` mandatory).
4. **Landed SHA Resolution**: Capture the landed commit SHA on `feat/<feature-slug>` (`git rev-parse HEAD`) and resolve atomically:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt resolve <NN> <commit-sha> --feature <slug>
   ```
5. **Post-Land Cleanup**: Only after landing and `agy-matt resolve` exit `0`, terminate the worker and remove its worktree:
   `swarm{action: "kill", name: "ticket-<NN>"}`

---

## Risk-Gated Lazy Verifier & Clean Leaf Fast Path

**Lazy Verifier Activation (`[EDGE-SWARM-DAG-01]`)**: Never spawn `@verifier` on Turn 1. Scale Lazy `@verifier` at 1 `@verifier` per 2–4 `@author` workers only after `@author` workers commit and report on the swarm board.

### Coordinator Fast Path (Clean 2-Ticket Leaf Waves) (`[SWARM-WAVE-01]`)
For a `2`-ticket orthogonal leaf wave, the Coordinator MAY bypass spawning a separate `@verifier` and proceed directly to sequential landing and the physical Double-Verification Gate on `HEAD` when **all** criteria hold:
- Wave contains `2` parallel `@author` workers (neither is a `>= 3` worker wave).
- Each worker finished in `<= 1` retry cycle.
- `0` schema or migration mutations were modified.
- `0` Domain A/B attack-surface files were edited.
- Both workers reported `100% Deep Verification` (zero `Unverified` warnings) in `.scratch/<slug>/stage1-<NN>.md` and on the swarm board.

### Mandatory Lazy `@verifier` (Fast Path Disabled) (`[EDGE-SWARM-DAG-01]`, `[EDGE-SWARM-DAG-03]`)
Disable the Fast Path and spawn Lazy `@verifier` (1 `@verifier` per 2–4 `@author`) strictly on the **Strong / Reasoning tier (`Neon` / `inherit`)**—even when all wave `@author` workers executed on the Fast tier (`Hydrogen`)—to audit the worker branches before Coordinator landing and `agy-matt resolve` whenever **any** condition holds:
- The wave runs `>= 3` parallel `@author` workers.
- A 2-ticket wave includes any worker that touched schema/migrations or Domain A/B attack surfaces, reached `>= 2` retry cycles, or recorded `Unverified` warnings in `.scratch/<slug>/stage1-<NN>.md` or on the swarm board.

---

## Multi-Wave Auto-Chaining & DAG Complete Handoff

1. **Per-Wave Cleanup & Auto-Chaining (`[SWARM-WAVE-01]`)**: After landing Wave 1 onto `feat/<feature-slug>`, passing Double-Verification on `HEAD`, running `agy-matt resolve` per ticket, and calling `swarm{action: "kill", name: "ticket-<NN>"}` for Wave 1 workers, immediately re-query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`.
2. **Continuous Wave 1 .. Wave N Loop**: Chain Wave 2 through Wave N inside the same fresh-tab `/swarm` session automatically without pausing for manual operator report-back until `readyFrontier` is empty and `progress.resolved == progress.total` (`DAG_COMPLETE`).
3. **Final `DAG_COMPLETE` Strict CC Hub Report-Back (`[SWARM-WAVE-01]`, `[ERR-SWARM-DAG-03]`)**: Once `DAG_COMPLETE` is confirmed—with all tickets landed on `feat/<feature-slug>` and resolved via `agy-matt resolve` so `.scratch/<slug>/state.json` and `.scratch/<slug>/task-graph.md` are synchronized at `N/N` resolved—emit a concise completion summary (`N/N` resolved, landed commits, model-tier summary) and direct the operator back to the **Command Center (CC) tab** (where CC queries `agy-matt status --json --feature <slug>` and owns Stage III routing). Strictly prohibit emitting `/code-review --fix` or any downstream starter prompt block inside the `/swarm` tab.

---

## Conflict Recovery & Circuit Breakers

1. **Merge Conflict Abort & Isolated Worktree Recovery (`[ERR-SWARM-DAG-01]`)**:
   If `ticket-01` lands cleanly onto `feat/<feature-slug>` and merging `ticket-02` hits a Git merge conflict, immediately run `git merge --abort` (or `git cherry-pick --abort` if cherry-picking) so `feat/<feature-slug>` preserves `ticket-01`'s landed commits cleanly. Strictly forbid calling `agy-matt resolve` or `swarm{action: "kill"}` on `ticket-02`. Resolve the conflict inside `ticket-02`'s isolated worktree (rebasing or merging `feat/<feature-slug>` into the worktree branch), re-pass Double-Verification, and only then land, resolve, and kill `ticket-02`.
2. **Two-Failure Attack-the-Premise Circuit Breaker (`[ERR-SWARM-DAG-02]`)**:
   If an `@author` worker fails `>= 2` consecutive verification or fix cycles, trip the **Attack-the-Premise** circuit breaker: halt blind retries, unclaim the ticket cleanly without corrupting `.scratch/<slug>/state.json`:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt claim <NN> --unclaim --feature <slug>
   ```
   and escalate cleanly to the operator with the failing root cause and worktree branch details (preserving the unlanded worktree without calling `swarm{action: "kill"}`).
3. **Premature Worktree Kill Prohibition (`[ERR-SWARM-DAG-02]`)**:
   Strictly forbid calling `swarm{action: "kill"}` before the worker's commits have landed on `feat/<feature-slug>` and `.agents/plugins/agy-matt/scripts/agy-matt resolve` has exited `0`. Because `kill` permanently removes the worktree directory, premature cleanup destroys unlanded work.

---

## Cross-References & Related Guides

- [Command Center Routing & Cockpit](./command-center-routing-and-cockpit.md)
- [Ask Matt: Master Flow Router](../../ask-matt/SKILL.md)
- [Implement-Spawn Fallback](../../implement-spawn/SKILL.md)
- [Spec Implementer Subagent](../../../agents/spec-implementer.md)
- Architecture Decision Records (authoring repo): `docs/adr/0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md` and `docs/adr/0066-work-type-dynamic-model-tiering-for-native-swarm.md`
