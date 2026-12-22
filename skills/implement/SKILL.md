---
name: implement
description: >-
  Execute and deliver a piece of work based on an assigned ticket, specification, or settled plan.
  Drives two-stage micro-swarm orchestration with background TDD builder, adversarial improvement worker,
  double-verification gate, and verifiable branch commits. Use when executing an assigned ticket, single-ticket task,
  or settled implementation slice with strict TDD.
---

# Implement: The Execution Engine (Antigravity Edition)

Execute and deliver the work described in a ticket, specification, or settled implementation slice.

`/implement` transitions the primary session into a **Pipeline Coordinator** (Single-Ticket Two-Stage Micro-Swarm): dispatching an isolated builder subagent ([`agents/spec-implementer.md`](../../agents/spec-implementer.md) with `Workspace: "inherit"`), adaptively routing risky slices to an adversarial active improvement worker (`TypeName: "self"`, `Role: "Active Improvement Worker (<ticket-id>)"`), executing the physical Double-Verification Gate in the primary terminal, and delivering a verified commit.

> **Operational Invariant: Never Reopen the Plan**
> Planning is sealed. Do not interview the user or redesign the feature; turn upstream requirements into clean, committed, verified code.

> **Operational Invariant: Stage-Gated Single-Dispatch ([GATE-01])**
> Intermediate workers and pre-gate coordinator stages are **strictly prohibited from marking tickets `resolved` on disk or calling `.agents/plugins/agy-matt/scripts/agy-matt resolve`** before Step 4 (Double-Verification Gate) exits code 0.

```mermaid
flowchart TD
    S1["1. Ingestion & Pre-Flight"] --> S_GATE{"Pre-Flight Gate"}
    S_GATE -- Pass --> M1["2. Stage 1 Builder (spec-implementer)"]
    M1 --> RevGate{"3. Adaptive Review Gate"}
    RevGate -- Clean Leaf --> M3["4. Double-Verification Gate"]
    RevGate -- Escalation --> M2["3b. Stage 2 Improvement Worker"]
    M2 --> M3
    M3 --> S5["5. Resolution & Commit (agy-matt resolve)"]
```

---

## Step-by-Step Execution Guide

### Step 1: Ticket Ingestion, Concurrency Guard & Pre-Flight
1. **Path & Shorthand Resolution ([ING-01])**: Accept explicit `.scratch/<feature-slug>/issues/<NN>-<slug>.md` or shorthand `<NN>` (resolving `.scratch/<feature-slug>/issues/<NN>-*.md` without prompting).
2. **Metadata Extraction ([ING-02], [OWN-01], [EDGE-OWN-01])**: Extract `**Context:**`, `**Seam:**`, `**Must Not Touch:**` (if absent on a sole active frontier ticket, default to `None — restrict edits strictly to declared Seam and its test file`), `**Verification:**`, and `**Guardrails:**`. Inspect the anchored spec section via `read_file`. Document `[PRUNE]` removals before additions.
3. **Deterministic Pre-Flight Rejection Gate ([REJ-01], [REJ-02], [COMP-01])**: Verify `**Context:**` has line anchors (`#L`), `**Seam:**` has file+symbol (`#symbol`), `**Verification:**` uses targeted test commands, Acceptance Criteria have Given/When/Then scenarios, and `## Completion Protocol` is present. Halt and direct `/to-tickets` regeneration on failure (see [Error Handling and Recovery](references/error-handling-and-recovery.md)).
4. **Concurrency Protection & Claiming ([LIFE-01], [CLAIM-01], [ERR-EXCL-03])**:
   - Run `.agents/plugins/agy-matt/scripts/agy-matt resolve --validate-concurrency <ticket-id> --feature <feature-slug>`. If already `in-progress` or `resolved`, reject execution (`[ERR-EXCL-03]`), touch nothing, and direct return to Command Center.
   - Otherwise claim via `.agents/plugins/agy-matt/scripts/agy-matt claim <ticket-id> --feature <feature-slug>` (updates ticket and `task-graph.md` to `in-progress`).
5. **State Initialization & Branch Check ([STATE-01], [STATE-TICKET-01], [DISK-01])**: Write `.scratch/<feature-slug>/execution-state.json` (`"feature"`, `"ticketId"`, `"activeStage": "STAGE_2_BUILDER"`, `"1_preflight": "COMPLETED"`, `"2_builder": "IN_PROGRESS"`, `"3_adaptive_review": "PENDING"`, `"4_double_verification": "PENDING"`, `"5_commit_and_resolve": "PENDING"`). Verify `git branch --show-current` matches `feat/<feature-slug>`.
6. **Zero Primary Pre-Execution & Fast Dispatch ([PRE-01], [PRE-02], [ORCH-01], [ORCH-02])**:
   - **Prohibited** from calling `run_command` with test runners, compilers, or build scripts before subagent dispatch (`[PRE-01]`).
   - Read at most two files (ticket + spec) in primary session (`[PRE-02]`) and dispatch on Turn 1 or Turn 2 (`spec-implementer`, `Workspace: "inherit"`, `Model: "inherit"`).
   - `--direct` escape hatch: For trivial `<= 2`-file slices, implement via [TDD Skill](../tdd/SKILL.md) and jump to Step 4.

### Step 2: Builder Subagent Dispatch ([ORCH-01])
1. **Native Progress Telemetry (ADR 0063)**:
   - Call `invoke_subagent` silently (zero pre-call announcements, zero manual progress blockquotes, and zero standalone `"Standing by..."` narration-only turns), paired with `update_steps` (2–6 word plain imperative titles strictly free of `"Stage 1"`, `"Stage 2"`, or `"Step N:"` prefixes) and `update_focus`. Rely exclusively on Antigravity's native `Started <Role>` card.
2. **6-Field Brief & Guardrails ([PRUNE-01], [OWN-01], [GATE-01], [SANDBOX-01], [EDGE-SANDBOX-01], [FAST-01])**:
   - Bind Given/When/Then scenarios 1:1 to public seam tests.
   - Inject `<architectural_seam>` (`**Seam:**` + test file; prohibited `**Must Not Touch:**` files) and `<strict_guardrails>`:
     - `[SANDBOX-01]` / `[EDGE-SANDBOX-01]`: Attempt `BypassSandbox: false` first once per session; ONLY on `readonly /etc/*: globs not supported`, retry and stay on `BypassSandbox: true` using atomic commands without `env`/`sudo`/`eval` or pipelines.
     - `[GATE-01]`: NEVER edit `.scratch/` ticket statuses or set `Status: resolved`.
     - `[PRUNE-01]`: NEVER execute `git add` or `git commit`; report `stage_status: "BUILDER_GREEN"` without committing to HEAD.
     - `[OWN-01]`: Strictly prohibit modifying any `Must Not Touch` file.
     - NEVER attempt cross-conversation ConnectRPC or IPC signaling.
3. **Skeptical Reporting & Zero-Copy Stage 1 Handoff ([ZCOPY-01], [EDGE-ZCOPY-01])**:
   - Builder atomically writes (`Overwrite: true`) its Skepticism Disclaimer (`> [!WARNING] **Skepticism Disclaimer**`) and 3-Tier Verification Record (`Deep Verification`, `Shallow Verification`, `Unverified`) to `.scratch/<feature-slug>/stage1-<ticket-id>.md` and sends the path via `send_message`.
   - 2 consecutive failures trip the Attack the Premise circuit breaker ([Error Handling and Recovery](references/error-handling-and-recovery.md)).

### Step 3: Adaptive Review Gate
1. **Stage Transition ([STATE-02])**: Mark `STAGE_2_BUILDER` `COMPLETED` and `execution-state.json` `STAGE_3_ADAPTIVE_REVIEW` without resolving on disk.
2. **Routing Protocol ([ADAPT-01], [ADAPT-02])**:
   - **Fast Path ([ADAPT-01])**: Clean leaf slices with `<= 1` retry cycle, 100% Deep Verification (zero Unverified warnings), and zero schema/attack-surface edits skip Stage 2 and advance directly to Step 4.
   - **Intermediate Serial Fast Path ([ADAPT-01])**: Non-final intermediate slices in a serial single-file (`[SEAM-MUTEX-01]`) chain achieving `<= 1` retry cycle, 100% Deep Verification (zero Unverified warnings), and zero auth/tenancy, public attack-surface (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`), or schema mutations/migrations MAY take the Fast Path directly to Step 4, deferring holistic cross-slice review to the final slice and Phase 5 `/code-review`.
   - **Escalation Path ([ADAPT-02])**: Stage 2 remains strictly mandatory on the **final slice** of a serial single-file chain (holistic review before Phase 5 `/code-review`) and on ANY slice—including intermediate serial slices—exhibiting `>= 2` retry cycles, Unverified warnings or mock boundaries, schema mutations/migrations, or auth/tenancy/public attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`).
3. **Same-Turn Tool-Call Pairing ([CONT-02])**: On escalation, update `execution-state.json`, call `update_steps` / `update_focus`, and invoke `invoke_subagent` silently in the **same turn** (relying exclusively on the native `Started <Role>` card with zero manual progress blockquotes or standalone `"Standing by..."` narration turns). On Fast Path, transition directly to Step 4 with `execution-state.json` + `update_steps`/`update_focus` + `run_command`.
4. **Stage 2 Active Improvement Worker ([ERR-ZCOPY-01], [IMPR-01], [IMPR-02], [EPHM-01], [EPHM-02], [TAG-01], [TAG-02], [ZCOPY-01])**:
   - Inspect `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk first; if missing or zero-byte (`[ERR-ZCOPY-01]`), halt blind Stage 2 dispatch.
   - Spawn a **fresh** subagent (`TypeName: "self"`, `Role: "Active Improvement Worker (<ticket-id>)"`, `Workspace: "inherit"`, `Model: "inherit"`) so it has mutation tools while `agents/code-reviewer.md` stays read-only (ADR 0025). Never reuse Stage 1's conversation ID (`[EPHM-01]`, `[EPHM-02]`).
   - Use the Three-Tag contract (`<original_task>`, `<prior_attempt>`, `<instructions>`) from [`templates/worker-handoff.md`](../../templates/worker-handoff.md), passing only the file pointer `.scratch/<feature-slug>/stage1-<ticket-id>.md` in `<prior_attempt>` (zero raw log dumps) plus identical `<architectural_seam>` and `<strict_guardrails>`.
   - Instruct worker to break and patch defects in-place (`[IMPR-01]`) and return `"What the prior attempt got wrong"` (`Input`, `Expected`, `Actual`, `Root Cause`), Skepticism Disclaimer, and 3-Tier Verification Record (`[IMPR-02]`).
5. **Fail-Safe Escalation Degradation ([ESC-01])**: On timeout/quota exhaustion, mark `ESCALATION_BYPASSED_TIMEOUT`, attach risk advisory, and advance to Step 4 (details in [Error Handling and Recovery](references/error-handling-and-recovery.md)).

### Step 4: Double-Verification Gate ([GATE-01], [CONT-01])
1. **Same-Turn Verification Continuation ([CONT-01])**: Update `execution-state.json` (`"activeStage": "STAGE_4_DOUBLE_VERIFY"`, `"3_adaptive_review": "COMPLETED"`, `"4_double_verification": "IN_PROGRESS"`), call `update_steps` / `update_focus`, and invoke `run_command` directly in the **same turn** without emitting manual milestone blockquotes.
2. **Coordinator Continuation Mandate ([GATE-01])**: Never conclude turn on receiving worker `send_message`; proceed to physical double-verification.
3. **Physical Polyglot Verification ([POLY-01], [TYPE-01], [BND-01], [BND-02])**: Run the ticket's `Verification:` command and the workspace verification cascade (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`, or ecosystem toolchain `tsc --noEmit` / `mypy` / `cargo check` / `go vet` + targeted tests). Exit 0 is mandatory; emit concise summary on pass (`[BND-01]`) or exact diagnostics on failure (`[BND-02]`).
4. **Boundary Ownership Check & Coordinator Commit ([ERR-OWN-01], [ORCH-03], [PRUNE-01])**: Verify `git status --porcelain` / `git diff --name-only` touches zero `**Must Not Touch:**` files (revert unauthorized edits and reject commit on violation `[ERR-OWN-01]`). Commit atomically on HEAD: `git commit -m "feat(<scope>): <summary>"`.

### Step 5: Resolution, Completion Artifact & Single-Ticket Termination
1. **Runbook Resolution (`agy-matt resolve`) ([RUN-01], [RUN-02], [LIFE-02], [GATE-01], [IDEMP-01], [SYNC-01])**:
   - Execute `.agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>` once (idempotent via `reviewedCommits` in `state.json`; keeps ticket files at `Status: resolved` while macro progress lives in `activePhase` of `.scratch/<feature-slug>/state.json`).
   - Verify `execution-state.json` records `"activeStage": "STAGE_5_COMMIT_AND_RESOLVE"` and `"5_commit_and_resolve": "COMPLETED"`.
2. **Render Completion Artifact**: Render [Completion Artifact](./resources/completion-artifact-template.md).
3. **Single-Ticket Termination & Prompt Suppression ([TERM-01], [TERM-02], [ERR-TERM-01], [EDGE-TERM-01], [EXCL-01], [EXCL-02], [ERR-EXCL-01], [EDGE-EXCL-01], [EDGE-BIFUR-01], [BIFUR-02], [SUMM-02])**:
   - **Strict Single-Ticket Scope**: Recalculating the DAG frontier, claiming downstream tickets, running deprecated `implement-spec`, inspecting peer dependencies, or emitting downstream commands (`/implement <next>`, `/code-review`, `/security-audit`, `/pr`, `/retro`) is **strictly prohibited** (`[TERM-01]`, `[TERM-02]`, `[ERR-TERM-01]`, `[EXCL-01]`, `[EXCL-02]`, `[ERR-EXCL-01]`).
   - **Final DAG Ticket Boundary ([EDGE-TERM-01], [EDGE-EXCL-01])**: Even when resolving the final ticket brings the DAG to 100%, NEVER synthesize `/code-review` briefs or initiate downstream review phases in the worker tab; instruct operator to report `"semua tiket selesai"` to Command Center.
   - **Ultra-Lean Exit ([EDGE-BIFUR-01], [BIFUR-02], [SUMM-02])**: Emit a 2-line confirmation (task ID + commit SHA + report path, zero diagram dumps or cross-conversation IPC claims), direct operator return to Command Center, and conclude immediately under **Recommend-and-Stop**.

---

## Common Rationalizations

- *"I'll use `as any`, skip `tsc`, or implement inline."* — **Zero tolerance.** Typecheck continuously, delegate to `spec-implementer` unless `--direct`, and never reopen sealed specs.
- *"Stage 1 is green, so I can resolve now or drain the next DAG ticket."* — **Strictly barred (`[GATE-01]`, `[TERM-01]`).** Resolution is gated behind Step 4 Double-Verification; worker tabs terminate on the single assigned ticket.

## Red Flags

- Introducing `any` / blind casts, running pre-dispatch test runners (`[PRE-01]`), reading >2 files before dispatch (`[PRE-02]`), missing `.scratch/<feature-slug>/stage1-<ticket-id>.md` (`[ERR-ZCOPY-01]`), committing from subagents (`[PRUNE-01]`), or emitting downstream commands (`/code-review`, `/implement <next>`) from worker tabs (`[EXCL-02]`).

Full catalogue in [Rationalizations and Red Flags](references/rationalizations-and-red-flags.md).

---

## References
- [Error Handling and Recovery](references/error-handling-and-recovery.md): Pre-flight rejection, adaptive review matrix, Stage 1 missing-artifact guard, `ESC-01`, circuit breaker, and idempotency.
- [Rationalizations and Red Flags](references/rationalizations-and-red-flags.md): Complete catalogue of prohibited shortcuts and halt triggers.
- [Completion Artifact Template](./resources/completion-artifact-template.md): Canonical ticket delivery summary.
