# DAG-Aware Native Swarm Playbook

[← Back to to-tickets SKILL.md](../SKILL.md)

Operational Coordinator playbook for running multi-wave tracer-bullet DAGs through Antigravity's native `/swarm` (`workspace: "share"`), bound directly to `.scratch/<slug>/state.json` and `.scratch/<slug>/issues/*.md` without adding a 28th skill or colliding with built-in `/swarm`.

---

## Overview & Prerequisite Guardrails

1. **Zero 28th Skill & Built-in `/swarm` Alignment (`[SWARM-DAG-01]`)**: The `skills/` inventory stays strictly at `27` skills; this playbook extends `/to-tickets` as an operational reference without introducing a `/swarm-dag` skill.
2. **Branch & State Anchor Pre-Flight**: Verify `git branch --show-current` is `feat/<feature-slug>` and `.scratch/<slug>/state.json` exists before dispatching Wave 1.
3. **Seam Mutual Exclusion (`[SEAM-MUTEX-01]`)**: Never dispatch two tickets declaring the same physical file in `**Seam:**` into the same concurrent `workspace: "share"` wave.
4. **Advisory `<= 8` Ticket Soft Cap (`[EDGE-SWARM-DAG-02]`)**: Native `/swarm` targets DAGs of `<= 8` tickets per session. When total DAG tickets exceed `8`, emit an advisory notice recommending `/implement-spawn --feature <slug> --frontier --auto` or wave-batched `/swarm` sessions without hard-aborting execution.
5. **Model Mode & Dynamic Worker Routing**: Run the `/swarm` Coordinator under a **Single Strong Model** (see [Ask Matt Model Mode Guidance](../../ask-matt/SKILL.md)) to avoid redundant Plan-Execute handoffs on board messages. Workers MUST default to `inherit` by omitting `model` in `swarm{action: "add"}`; query `swarm{action: "models"}` dynamically only upon explicit operator override request.

---

## Wave-by-Wave Coordinator Execution Loop

Execute each wave (`Wave 1` .. `Wave N`) inside one `/swarm` session using this deterministic loop:

1. **Query Live Frontier**:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>
   ```
   Inspect `readyFrontier` and total ticket count. If total DAG tickets exceeds `8`, emit the soft-cap advisory notice and proceed without hard-aborting.
2. **Filter by `[SEAM-MUTEX-01]` (`[EDGE-SWARM-DAG-02]`)**:
   Inspect `**Seam:**` across every ticket in `readyFrontier`. If two candidate tickets declare an identical physical file in `**Seam:**`, hold the overlapping-seam sibling out of the concurrent `workspace: "share"` wave—claim and spawn only orthogonal seams in the active wave.
3. **Atomic Claiming**:
   Claim each selected orthogonal candidate before spawning its worker:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt claim <NN> --feature <slug>
   ```
4. **Spawn `@author` Workers (`workspace: "share"`) (`[SWARM-DAG-01]`, `[EDGE-SWARM-DAG-01]`)**:
   Spawn parallel `@author` workers via `swarm{action: "add", name: "ticket-<NN>", workspace: "share", ...}` (omitting `model` so workers inherit cleanly). Pass each worker:
   - Its ticket path (`.scratch/<slug>/issues/<NN>-<slug>.md`) and spec line-range pointer
   - Explicit `Owns` (`**Seam:**` + corresponding test file) and `Must Not Touch` boundaries
   - Explicit `Verification:` command contract and worktree commit instructions
   **Lazy Verifier Activation**: Strictly forbid spawning `@verifier` on Turn 1.
5. **Verify, Land, Resolve, and Clean Up**:
   Apply Risk-Gated Lazy `@verifier` or Fast Path, land each branch sequentially onto `feat/<feature-slug>`, pass the physical Double-Verification Gate on `HEAD`, run `agy-matt resolve`, and only then call `swarm{action: "kill", name: "ticket-<NN>"}`.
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

### Mandatory Lazy `@verifier` (Fast Path Disabled) (`[EDGE-SWARM-DAG-01]`)
Disable the Fast Path and spawn Lazy `@verifier` (1 `@verifier` per 2–4 `@author`) to audit the worker branches before Coordinator landing and `agy-matt resolve` whenever **any** condition holds:
- The wave runs `>= 3` parallel `@author` workers.
- A 2-ticket wave includes any worker that touched schema/migrations or Domain A/B attack surfaces, reached `>= 2` retry cycles, or recorded `Unverified` warnings in `.scratch/<slug>/stage1-<NN>.md` or on the swarm board.

---

## Multi-Wave Auto-Chaining & DAG Complete Handoff

1. **Per-Wave Cleanup & Auto-Chaining (`[SWARM-WAVE-01]`)**: After landing Wave 1 onto `feat/<feature-slug>`, passing Double-Verification on `HEAD`, running `agy-matt resolve` per ticket, and calling `swarm{action: "kill", name: "ticket-<NN>"}` for Wave 1 workers, immediately re-query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`.
2. **Continuous Wave 1 .. Wave N Loop**: Chain Wave 2 through Wave N inside the same `/swarm` session automatically without pausing for manual operator report-back until `readyFrontier` is empty and `progress.resolved == progress.total` (`DAG_COMPLETE`).
3. **Final `DAG_COMPLETE` Handoff**: Once `DAG_COMPLETE` is confirmed, conclude with a 1-line `/code-review --fix` command inside a 4-backtick bash block:

````bash
/code-review --fix
````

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
- Architecture Decision Record (authoring repo): `docs/adr/0065-dag-aware-native-swarm-orchestration-and-model-mode-guidance.md`
