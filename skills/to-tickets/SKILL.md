---
name: to-tickets
description: >-
  Deconstruct a technical specification or plan into a Directed Acyclic Graph (DAG)
  of independent, tracer-bullet vertical slice tickets with explicit blocking edges.
  Prepares tickets for single-session execution or parallel subagent swarms.
  Use when deconstructing a technical specification into a Directed Acyclic Graph (DAG) of tracer-bullet tickets.
---

# To-Tickets: Tracer-Bullet DAG Decomposer (Antigravity Edition)

Deconstruct a plan, technical specification (`spec.md`), or architecture conversation into self-contained **tracer-bullet tickets** with explicit **blocking edges** in a Directed Acyclic Graph (DAG).

---

## Core Invariants

### 1. Vertical Slices (Tracer Bullets) & Foundation-First Slicing
- **Vertical Slices by Default**: Each ticket cuts a thin, end-to-end slice (*schema $\to$ logic $\to$ API $\to$ tests $\to$ UI/CLI*) sized to fit 1 clean context window (~150k tokens).
- **Foundation-First Slicing (Relational Systems)**: Only **Ticket 01** may establish core DB models, initial migrations, base layouts, and auth boundaries to prevent migration collisions across worktrees. All Ticket 02+ slices MUST remain vertical tracer bullets.

### 2. Wide Refactors: Expand–Contract Pattern
1. **Ticket 01 (Expand)**: Introduce new symbol/interface alongside old; CI stays green.
2. **Tickets 02..N (Migrate)**: Batch caller migrations per module/package (or authorize [`/codemod`](../codemod/SKILL.md) AST transforms in $<2$s), each blocked by Expand.
3. **Final Ticket (Contract)**: Remove deprecated form once all callers migrate.

### 3. Subtract-Before-Add & Delta Slicing Rule (`[PRUNE]` / `[SUBTRACT]`)
- When modifying/refactoring existing modules or decomposing a Delta Spec (`.scratch/<feature-slug>/spec.md`), all `## REMOVED Requirements` MUST automatically form **Ticket 01 `[PRUNE]`** (or `[SUBTRACT]`) to delete dead code/wrappers/tests *before* layering new abstractions.
- **Prune-to-Target Parity**: Any core calculation excised in Ticket 01 `[PRUNE]` MUST be explicitly mapped to a downstream target-module ticket (never leave core engines stubbed/unassigned).
- **Verification Gate**: Ticket 01 must pass static typechecking and existing tests with 0 errors on the reduced baseline.

### 4. Agent-Ready By Construction & Zero-Click Push
- Tickets are tagged `ready-for-agent`; **never run `/triage` on them**.
- Never ask permission to emit starter commands. Per ADR 0015 and ADR 0065:
  - **Task Graph Cockpit (`[DASH-01]`)**: Visual progress only (zero starter prompt blocks).
  - **Command Center Chat (`[DASH-02]`, `[DUAL-HANDOFF-01]`, `[EDGE-DUAL-HANDOFF-01]`)**: Emits explicit 1-line `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` commands for active unblocked frontier tickets (suppressing both the model-picker tip and `/swarm` starter block when frontier size is `1`), and adds a 1-line pre-fence `Neon` fresh-tab model-picker tip immediately above a single standardized 4-backtick `/swarm` starter block when frontier size is `>= 2` orthogonal tickets (omitting `/implement-spawn` from default chat output).

### 5. Execution Contracts & Cohesive Slice Sizing (`[UP-01]`, `[UP-02]`, `[OWN-01]`, `[SEAM-MUTEX-01]`)
- **`**Seam:**` (`[UP-01]`, `[OWN-01]`)**: Exact file path + symbol (`path/to/file.ts#symbol_or_handler`); broad directories prohibited.
- **`**Must Not Touch:**` (`[OWN-01]`, `[EDGE-OWN-01]`)**: Physical paths owned by sibling active-frontier tickets, or `None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)`.
- **`**Verification:**` (`[UP-01]`)**: Targeted test command isolating file/tag (e.g., `npm test -- tests/auth.test.ts -t "valid session" --bail 1`, or for Python prefer sandbox-native `python3 -m unittest discover -s <dir> -p "test_*.py" -k "<tag>"`, `.venv/bin/pytest <file> -k "<tag>" --maxfail=1`, or `python3 -m pytest <file> -k "<tag>" --maxfail=1`; avoid bare `uv run pytest`, which writes to `~/.local/share/uv/` and fails under `BypassSandbox: false`—when `uv` is unavoidable, require `UV_CACHE_DIR=/tmp/uv-cache uv run pytest <file> -k "<tag>" --maxfail=1`); broad repository test suites/global scripts prohibited.
- **Cohesive Slice Sizing (`[UP-02]`)**: Target **4–6 related Given/When/Then scenarios** per cohesive single-seam slice as the default for **multi-file features**; split with `Blocked by: N` only across distinct seams, conflicting files, or context bounds.
- **Single-File Serial Coalescing (`[UP-02]`, `[SEAM-MUTEX-01]`)**: When a feature targets a single physical source file (zero parallel execution benefit under `[SEAM-MUTEX-01]`), coalesce requirements into **1 cohesive ticket** when `<= 8` scenarios fit comfortably in one clean session, or into **2–3 coarser sequential slices** (`Blocked by:`) when exceeding 8 scenarios, rather than fragmenting into `5+` micro-tickets.
- **Physical Seam Mutual Exclusion (`[SEAM-MUTEX-01]`)**: Tickets sharing the same physical source file in `**Seam:**` MUST NEVER appear in the active unblocked frontier simultaneously; serialize via `Blocked by:`.

---

## Execution Runbook

### Step 1: Gather Context & Inspect Prefactoring
Read `spec.md` / issue / conversation. Identify Ticket 01 `[PRUNE]` (from `## REMOVED Requirements` or legacy module refactors) or Ticket 01 Foundation-First schema boundaries.

### Step 2: Establish the DAG & Active Frontier
1. Number tracer-bullet tickets sequentially (`01`, `02`, ...), ensuring Ticket 01 is `[PRUNE]`/`[SUBTRACT]` when removing/refactoring existing behavior.
2. Target 4–6 Given/When/Then scenarios per ticket for multi-file features (`[UP-02]`), or apply Single-File Serial Coalescing (`1` ticket for `<= 8` scenarios, `2–3` sequential slices otherwise) for single-file features, and declare explicit `Blocked by` edges.
3. Enforce `[SEAM-MUTEX-01]` so the unblocked **Frontier** contains only orthogonal physical file seams.

### Step 3: Publish to Configured Tracker (`docs/agents/issue-tracker.md`)
- **Local Markdown (`.scratch/`)**:
  - Write each ticket to `.scratch/<feature-slug>/issues/<NN>-<slug>.md` strictly following [`ticket-template-local.md`](./resources/ticket-template-local.md) (never clone arbitrary `.scratch/` issues `[CLONE-01]`).
  - Include `Context` (`#Lxx-Lyy`), `Seam` (`#symbol`), `Must Not Touch`, `Verification`, `Guardrails`, optional `**Model Tier:**` (`fast | strong` — `fast` for standard vertical leaf slices on `Hydrogen`; `strong` for Foundation-First schema/migrations, Domain A/B attack surfaces, or complex concurrency/state seams on `Neon` / `inherit`, subject to Coordinator High-Risk Floor), BDD scenarios (`4–6` multi-file default or coalesced single-file slice), and `## Completion Protocol` (`[UP-03]`): targeted verification exit 0, static typecheck exit 0, `git commit`, `.agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`, and Recommend-and-Stop.
- **GitHub Issues**: Publish via `gh issue create --parent ...` following [`ticket-template-github.md`](./resources/ticket-template-github.md), set `blocked_by` dependencies, and label `ready-for-agent`.

### Step 4: CLI-Exclusive State Bootstrapping & Cockpit Scaffolding (`[ANCH-01]`, `[STATE-01]`, `[DISK-01]`, `[DISK-02]`, `[BAN-01]`, `[ERR-SCAFFOLD-EMPTY]`)
- **Absolute Ban on Manual `state.json` & `task-graph.md` Authoring (`[DISK-01]`, `[STATE-01]`, `[STATE-BOOT-01]`)** and **Brain UI Mirroring (`[DISK-02]`, `[BAN-01]`, ADR 0035)**: Never hand-author `.scratch/<feature-slug>/state.json` manually, never draft `task-graph.md` manually, and never write to `<appDataDir>/brain/`.
- Immediately after Step 3 publishes `.scratch/<feature-slug>/issues/*.md`, run the sole canonical schema v2 initializer and unidirectional cockpit projector:
  ```bash
  .agents/plugins/agy-matt/scripts/agy-matt render --feature <feature-slug>
  ```
  (Aborts with `[ERR-SCAFFOLD-EMPTY]` if `issues/` is empty.) Atomically bootstraps schema v2 `.scratch/<feature-slug>/state.json` (`[ANCH-01]`, `[STATE-01]`) and renders Stage I (Phases 1–3), Stage II (progress count, Active Frontier links, 5-column status table), and Stage III (Phases 5–7, ending at `/pr`) to `task-graph.md`. Details in [Command Center Routing & Cockpit](./references/command-center-routing-and-cockpit.md).
- Confirm granularity and minimal blocking edges with the user via `ask_question`.

### Step 5: Command Center Handoff & Report-Back Loop
1. **Branch Check (`[DISK-01]`)**: Verify `git branch --show-current` is `feat/<feature-slug>` (checkout/create if on `main`).
2. **Frontier Filtering & Dual Handoff Output (`[DASH-02]`, `[DASH-03]`, `[DUAL-HANDOFF-01]`, `[EDGE-DUAL-HANDOFF-01]`)**:
   - Inspect `.scratch/<feature-slug>/issues/*.md` `Status:`; if all frontier tickets are `in-progress`, emit standby notice instead of `/implement` or `/swarm` commands.
   - **Frontier Size `1` (`[EDGE-DUAL-HANDOFF-01]`)**: Emit strictly the single 1-line `/implement` command inside a 4-backtick bash block and suppress both the model-picker tip line and the multi-ticket `/swarm` starter block:
     ````bash
     /implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
     ````
   - **Frontier Size `>= 2` Orthogonal Tickets (`[DUAL-HANDOFF-01]`)**: Emit **both** individual 1-line `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` commands (each in a 4-backtick bash block) **and** a single concise model-picker tip line immediately above (outside) a single copy-pasteable 4-backtick `/swarm` starter block below (omitting `/implement-spawn` from default chat handoff output):
     > **Model-Picker Tip:** Open a **fresh tab** on a **Single Strong Model (`Neon`)** (never inside Command Center or Antigravity Orchestrator Mode—worker tiering across `{Neon, Hydrogen}` is handled dynamically by the playbook).
     ````markdown
     /swarm
     Feature: <feature-slug>
     Task Graph: .scratch/<slug>/task-graph.md
     Playbook: .agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md
     Instructions:
     1. Verify current branch is `feat/<feature-slug>`, query `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>`, and run `swarm{action: "models"}` once at Wave 1 strictly within `{Neon, Hydrogen}` (never auto-select `Carbon`, `Sonnet`, or `Opus`; degrade safely to `inherit` if unavailable).
     2. Follow `.agents/plugins/agy-matt/skills/to-tickets/references/swarm-dag-playbook.md` strictly: filter `readyFrontier` by `[SEAM-MUTEX-01]` (`<= 8`-ticket advisory soft cap), run `agy-matt claim`, and spawn parallel `@author` workers (`workspace: "share"`) via Work-Type Dynamic Model Tiering (`Hydrogen` for standard leaf slices; `Neon` / `inherit` for High-Risk / Foundation-First slices; escalate non-trivial cycle-1 failures in-place via `swarm{action: "model"}` `Hydrogen` -> `Neon`).
     3. Enforce Lazy Verifier Activation (forbid Turn 1 `swarm{action: "add"}` for `@verifier`; spawn Lazy `@verifier` strictly on `Neon` / `inherit` at 1 `@verifier` per 2–4 `@author` workers; Coordinator Fast Path only on clean 2-ticket leaf waves).
     4. Land branches sequentially onto `feat/<feature-slug>`, run the physical Double-Verification Gate on `HEAD`, run `agy-matt resolve`, and clean up landed workers (`swarm{action: "kill"}`).
     5. Auto-chain Wave 1..N via `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <slug>` until `DAG_COMPLETE`, then emit a concise summary and report `DAG_COMPLETE` back to the Command Center tab (Strict CC Hub handoff; never emit downstream review prompts inside `/swarm`).
     ````
3. **Report-Back, Phase Routing & Dual-Engine Execution (`[DUAL-ENG-01]`, `[DUAL-ENG-02]`, `[EDGE-DUAL-ENG-01]`)**:
   - When operators report completed tickets, Command Center refreshes `task-graph.md` via `rescan_and_refresh_dashboard` / `agy-matt render`, emits the Lean 3-Line Summary (`[SUMM-01]`, `[SUMM-02]`), updates `activePhase` in `.scratch/<feature-slug>/state.json` (`[SYNC-01]`), and drives post-implementation routing (`/code-review --fix` $\to$ Dual-Domain Security Gate $\to$ `/security-audit --fix` or `/pr`, with `fixLoopCount > 2` circuit breaker).
   - **Dual-Domain Security Gate Bypass Persistence (`[CCBYP-01]`, `[ERR-CCBYP-01]`)**: Never bypass when manual overrides (`audit_required: true`, `--audit`, `--force-audit`, `--all`) or Domain A / Domain B (`*.sh`, `scripts/**/*.py` with `subprocess`/`sqlite3`/`tempfile`, `hooks.json`) attack surfaces are modified. When zero Domain A/B matches exist and no manual override is active, emit the single-line `> 🛡️ Security Gate: Bypassed (0 attack surface files detected)` blockquote AND execute the standalone atomic CLI command (zero `&&`, `||`, `;`, `|` shell chaining) before emitting the `/pr` starter command:
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt report security-audit PASS --bypassed --bypass-reason "0 attack surface files detected" --active-phase pr --feature <feature-slug> --from-cc
     ```
     Never edit `activePhase: "pr"` directly in `state.json` without persisting the Phase 6 bypass through `agy-matt report`.
   - **Dual-Engine Routing**:
     - **Primary Parallel Engine (`>= 2` orthogonal tickets, `<= 8` advisory soft cap)**: Route to **Native `/swarm`** (`workspace: "share"`) following [DAG-Aware Native Swarm Playbook](./references/swarm-dag-playbook.md) with **Lazy Verifier Activation** (forbid Turn 1 `swarm{action: "add"}` for `@verifier`; 1 `@verifier` per 2–4 `@author` workers) and [Ask Matt Model Mode Guidance](../ask-matt/SKILL.md).
     - **Maintenance-Only Fallback**: [`/implement-spawn`](../implement-spawn/SKILL.md) (`.agents/plugins/agy-matt/scripts/agy-matt spawn --feature <slug> --frontier --auto`, serial `concurrency=1` default) is a **maintenance-only fallback** (bugfixes only, zero new parallel-orchestration features), reserved for `> 8`-ticket sequential sidebar-tab DAGs or unattended standalone terminal runs.
     - **`run_workflow` (Read-Only Only)**: Strictly for read-only discovery and evaluation fan-outs (workflow agents follow the active permission preset and pause for ungranted approvals; any single failure inside `parallel()` cancels all sibling agents). Mutable implementation waves are strictly barred.
   - Full state-machine rules, Lean 3-Line templates, and circuit-breaker alert formats are in [Command Center Routing & Cockpit](./references/command-center-routing-and-cockpit.md).

---

## References
- [DAG-Aware Native Swarm Playbook](./references/swarm-dag-playbook.md): Wave-by-wave `/swarm` (`workspace: "share"`) coordinator protocol, Worktree-Commit-Then-Land, Risk-Gated Lazy `@verifier`, and auto-chaining to `DAG_COMPLETE`.
- [Command Center Routing & Cockpit](./references/command-center-routing-and-cockpit.md): Three-Stage Cockpit spec, `state.json` report-back loop, Step 5 Dual Handoff Output, Dual-Domain Security Gate, Fix-Loop Circuit Breaker, and Dual-Engine Matrix.
- [Ask Matt Model Mode & `/swarm` Fit Guidance](../ask-matt/SKILL.md): Antigravity Orchestrator vs Single Strong Model guidance and Multi-Phase `/swarm` Fit Matrix.
- [Local Ticket Template](./resources/ticket-template-local.md) & [GitHub Ticket Template](./resources/ticket-template-github.md)
- [Task Graph Template](./resources/task-graph-template.md)
