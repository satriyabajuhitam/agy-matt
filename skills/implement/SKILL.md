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

`/implement` transitions the primary session into a **Pipeline Coordinator** (Single-Ticket Two-Stage Micro-Swarm): dispatching an isolated builder subagent ([`agents/spec-implementer.md`](../../agents/spec-implementer.md) with `Workspace: "inherit"`), adaptively routing the slice to an adversarial active improvement worker ([`agents/code-reviewer.md`](../../agents/code-reviewer.md)) upon risk escalation, executing a Double-Verification Gate in the primary terminal, and delivering a clean, committed slice.

> **Operational Invariant: Never Reopen the Plan**
> When `/implement` is invoked, the planning phase is sealed. Do not interview the user or propose alternative designs. Turn upstream requirements into clean, committed, verified code.

> **Operational Invariant: The Stage-Gated Single-Dispatch Invariant ([GATE-01])**
> Intermediate workers and primary worker sessions are **strictly prohibited from updating ticket status to `resolved` on disk or invoking `agy-matt resolve`** before Step 4 (Double-Verification Gate) exits with code 0. Ticket-level resolution on disk is strictly stage-gated to Step 5.

```mermaid
flowchart TD
    S1["1. Ingestion & Pre-Flight"] --> S_GATE{"Pre-Flight Gate"}
    S_GATE -- Pass --> M1["2. Stage 1 Builder Subagent (spec-implementer)"]
    M1 --> RevGate{"3. Adaptive Review Gate"}
    RevGate -- Clean Leaf --> M3["4. Double-Verification Gate"]
    RevGate -- Escalation --> M2["3b. Stage 2 Improvement Worker (code-reviewer)"]
    M2 --> M3
    M3 --> S5["5. Resolution & Commit (agy-matt resolve)"]
```

---

## Step-by-Step Execution Guide

### Step 1: Intelligent Ticket Ingestion, Shorthand Resolution & Pre-Flight

1. **Intelligent Ticket Ingestion & Explicit Path Priority ([ING-01])**:
   - Explicit syntax: `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` (Authoritative explicit path).
   - Shorthand syntax: `/implement <NN>` (e.g. `/implement 01`). Locates `.scratch/<feature-slug>/issues/<NN>-*.md` without asking operator for full path or metadata strings.
2. **Autonomous Execution Metadata Extraction ([ING-02], [OWN-01])**:
   - Extract contracts: `**Context:**`, `**Seam:**`, `**Must Not Touch:**`, `**Verification:**`, `**Guardrails:**`.
   - If `**Must Not Touch:**` is absent in single-ticket frontiers, default to `None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)` ([EDGE-OWN-01]).
   - Inspect spec section via `view_file`. Settle technical forks via empirical verification / runnable proof. Step 1 must explicitly document [PRUNE] ticket verification.
3. **Deterministic Pre-Flight Ticket Rejection Gate ([REJ-01], [REJ-02], [COMP-01])**:
   - The ticket must include line range anchors (`#L`), mandate concrete seam anchor with symbol ('#symbol') (strictly prohibit broad directories in Seam), mandate targeted test commands in Verification (strictly prohibit broad repository test suites in Verification), mandate Given/When/Then or BDD scenarios in Acceptance Criteria ([TRACK12_ANTI_SCENARIO_LOSS_VIOLATION]), and mandate Completion Protocol in ticket ([COMP-01]).
   - If contracts fail, HALT immediately and direct user to regenerate via /to-tickets. Clears gate with status 0 upon valid contracts. Details in [Error Handling and Recovery](references/error-handling-and-recovery.md).
4. **Ticket Concurrency Protection & Autonomous Claiming Protocol ([LIFE-01], [CLAIM-01], [ERR-EXCL-03])**:
   - When invoked with `/implement <ticket>`, the worker session MUST inspect ticket file and session state on disk (`agy-matt resolve --validate-concurrency <ticket-id> --feature <feature-slug>` or `.agents/plugins/agy-matt/scripts/agy-matt resolve --validate-concurrency <ticket-id> --feature <feature-slug>`). If the ticket frontmatter status is already `in-progress` (claimed by another session) or `resolved`, the worker MUST reject execution with a concurrency advisory (`[ERR-EXCL-03]`), MUST NOT proceed with code modifications or test generation, and MUST direct the operator to return to the Command Center to refresh the active frontier.
   - If available (`ready-for-agent`), updates the ticket metadata to `Status: in-progress` and claims ticket on disk before dispatching background subagents via `agy-matt claim <ticket-id> --feature <feature-slug>` (or `.agents/plugins/agy-matt/scripts/agy-matt claim <ticket-id> --feature <feature-slug>`), marking ticket and `.scratch/<feature-slug>/task-graph.md` as in-progress.
5. **State Initialization ([STATE-01])**: Write `.scratch/<feature-slug>/execution-state.json` (`"feature": "<feature-slug>"`, `"ticketId": "<NN>"`, `"activeStage": "STAGE_2_BUILDER"`, `"1_preflight": "COMPLETED"`, `"2_builder": "IN_PROGRESS"`, `"3_adaptive_review": "PENDING"`, `"4_double_verification": "PENDING"`, `"5_commit_and_resolve": "PENDING"`) before subagent dispatch so `scripts/agy_matt/spawner.py` filters stage telemetry accurately by ticket ownership across multi-wave runs ([STATE-TICKET-01]).
6. **Branch Check ([DISK-01])**: Assert active git branch matches feat/<feature-slug> and check branch via git branch --show-current.
7. **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**:
   - The primary orchestrator is strictly prohibited from calling run_command with test runners, compilers, or build scripts prior to subagent dispatch ([PRE-01]).
   - Must restrict pre-flight file reads to at most two files (ticket + spec) ([PRE-02]). Dispatch on Turn 1 or Turn 2.
8. **Autonomous Routing & Single-Hop Builder ([ORCH-01], [ORCH-02])**:
   - Direct Mode (`--direct`): For small self-contained cohesive slices (`<= 2` files) or trivial hotfixes, execute inline in primary session via [TDD Skill](../tdd/SKILL.md) and jump to Step 4.
   - Single-Hop Delegation: Dispatch `spec-implementer` (`Workspace: "inherit"`, `"Model": "inherit"`), keeping the primary chat session free from raw test runner logs and intermediate file edits, preventing Antigravity auto-compaction.

### Step 2: Milestone 1 Notification & Stage 1 Builder Subagent Dispatch ([ORCH-01])

1. **Single-Notification Stream Invariant ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   - Turn 1: Silent pre-call dispatch (ban on conversational preambles). Turn 2: Emit concise milestone blockquote:
     ```markdown
     > 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...
     ```
2. **Autonomous Brief & Given/When/Then Scenario Binding ([ORCH-01], [PRUNE-01], [OWN-01])**:
   - Construct 6-field brief. Translate Given/When/Then Scenario Binding 1:1 to public seam tests. Subagents observe fast-path targeting [FAST-01].
   - **Boundary Ownership & Must Not Touch Guardrail Injection ([OWN-01], [EDGE-OWN-01])**:
     The Pipeline Coordinator injects both the owned `**Seam:**` boundary and the `**Must Not Touch:**` exclusion list into the 6-field brief for Stage 1 (and Stage 2 Active Improvement Worker in Step 3.4) workers:
     - `<architectural_seam>`: Explicitly defines owned targets (from `**Seam:**` and its corresponding test file) and prohibited sibling files (from `**Must Not Touch:**`, or `None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)`).
     - `<strict_guardrails>`: Enforces `Must Not Touch list: <sibling active-frontier files>` (strictly prohibited from modifying any file listed under Must Not Touch; coordinator rejects commits with boundary ownership violation diagnostics if touched per `[ERR-OWN-01]`).
   - **Ticket Mutation & Commit Prohibition in Brief Guardrails ([GATE-01], [PRUNE-01], [SANDBOX-01], [EDGE-SANDBOX-01])**:
     The brief template `<strict_guardrails>` strictly mandates:
     - Session-Scoped Sandbox Fallback ([SANDBOX-01]): Attempt sandboxed execution (`BypassSandbox: false`) first once per session on healthy hosts; ONLY upon observing `readonly /etc/*: globs not supported`, immediately retry with `BypassSandbox: true` (preserving identical `toolSummary`) and switch to direct `BypassSandbox: true` for the remainder of that session.
     - Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]): Under `BypassSandbox: true`, invoke focused, atomic commands (such as `./scripts/verify-build.sh` or `python3 -m unittest <test-module>`) without wrapping them in shell wrappers (`env`, `sudo`, `eval`) or multi-stage shell pipelines, preserving prefix-based command approval compatibility.
     - Ticket Mutation Prohibition: NEVER edit ticket files in .scratch/ or set Status: resolved. Only the Pipeline Coordinator executes agy-matt resolve in Step 5.
     - Prohibition of Intermediate Commits ([PRUNE-01]): NEVER execute `git add` or `git commit`. Subagents report stage completion without committing to HEAD.
     - Subagents report stage completion without ticket-level resolution status.
     - Boundary Ownership: Strictly prohibit modifying any files listed in `Must Not Touch` ([OWN-01]).
     - NEVER attempt cross-conversation ConnectRPC signaling (`agentapi_client` or IPC).
3. **Skeptical Reporting Protocol & Zero-Copy On-Disk Stage Handoff ([ZCOPY-01], [EDGE-ZCOPY-01])**:
   - Builder writes its full Skeptical Reporting Protocol report (Skepticism Disclaimer, 3-Tier Verification Record, and modified files) atomically (`Overwrite: true`) to `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk and notifies the coordinator via `send_message` with the file path ([ZCOPY-01]).
   - **Overwrite Idempotency ([EDGE-ZCOPY-01])**: When writing or updating `.scratch/<feature-slug>/stage1-<ticket-id>.md` across retry or repair cycles, the report file is overwritten atomically (`Overwrite: true`) with the latest verification record and modified file list, ensuring Stage 2 reads fresh on-disk state without stale artifact corruption.
   - Skepticism Disclaimer template:
     ```markdown
     > [!WARNING] **Skepticism Disclaimer**
     > Self-reported green status may harbor subtle edge-case gaps.
     ### 3-Tier Verification Record
     - **Deep Verification**: [Real public APIs tested]
     - **Shallow Verification**: [In-memory stubs]
     - **Unverified**: [Untested edge cases]
     ```
   - 2 consecutive failures trip Attack the Premise circuit breaker. Details in [Error Handling and Recovery](references/error-handling-and-recovery.md).

### Step 3: Adaptive Review Gate & Milestone 2 Notification (Stage 2 Improvement Worker On Escalation)

1. **Stage Transition ([STATE-02])**: Transition `STAGE_2_BUILDER` to `COMPLETED` and update `execution-state.json` to `STAGE_3_ADAPTIVE_REVIEW` without premature resolution or invoking `agy-matt resolve`.
2. **Autonomous Adaptive Review Routing Protocol ([ADAPT-01], [ADAPT-02])**:
   - **Fast Path (~80% Clean Leaf Slices, 2 to 3 minute turnaround) ([ADAPT-01])**: Clears clean leaf slices with `<= 1` retry cycle (at most 1 retry cycle), 100% Deep Verification (zero Unverified warnings), and zero public attack surfaces or schema changes. Skips Stage 2; advances directly to Step 4.
   - **Escalation Path (Risk-Triggered Active Review) ([ADAPT-02])**: Triggers Stage 2 Active Improvement Worker strictly on `>= 2` retry cycles (2 or more retry cycles), Unverified edge cases or warnings, schema mutations/migrations, or public attack surfaces: `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`. Coordinator dispatches Stage 2 `code-reviewer` (`TypeName: "self"`, `Role: "Active Improvement Worker (<ticket-id>)"`, `Workspace: "inherit"`, `"Model": "inherit"`) to stress-test the implementation upon escalation.
3. **Milestone 2 Notification (On Escalation)**:
   - **Same-Turn Tool-Call Pairing Mandate ([CONT-02])**: On escalation, emit the blockquote `> 🔍 **Stage 2 (Improvement)**: Subagent `code-reviewer` active in background. Standing by for audit...` **in the same tool-call turn** alongside dispatching Stage 2 `invoke_subagent`; on Fast Path, skip Stage 2 and advance directly to Step 4 in the same tool-call turn alongside updating `execution-state.json` and invoking `run_command`.
   - **Strict Prohibition of Standalone Narration-Only Turns**: The coordinator **MUST NOT** emit the `> 🔍 **Stage 2 (Improvement)**` milestone blockquote as a standalone narration-only turn with zero tool calls prior to Stage 2 `invoke_subagent` dispatch or Stage 4 transition.
4. **Dispatch Active Improvement Worker & Dual-Mode Reviewer Invariant ([ADAPT-02], [IMPR-01], [IMPR-02], [EPHM-01], [TAG-01], [ZCOPY-01], [EDGE-ZCOPY-01], [ERR-ZCOPY-01])**:
   - **Rejection of Missing or Empty Stage 1 Report ([ERR-ZCOPY-01])**: Before dispatching Stage 2 Active Improvement Worker or evaluating the Adaptive Review Gate, the Pipeline Coordinator inspects `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk. If Stage 1 Builder returns `BUILDER_GREEN` via `send_message` but fails to write `.scratch/<feature-slug>/stage1-<ticket-id>.md` or writes a zero-byte file, the coordinator detects the missing or empty artifact on disk, rejects blind Stage 2 dispatch, and halts Stage 2 dispatch to require Stage 1 artifact persistence or escalates via the failure circuit breaker ([ERR-ZCOPY-01]).
   - **Dual-Mode Reviewer Invariant (ADR 0025)**: When Stage 2 Active Review escalation occurs, the Pipeline Coordinator dispatches the improvement worker using `TypeName: "self"` with `Role: "Active Improvement Worker (<ticket-id>)"` and `Workspace: "inherit"`. This ensures the subagent inherits file mutation tools to patch defects in-place on the active workspace, while `agents/code-reviewer.md` remains strictly read-only for passive diff audits.
   - Spawns a brand-new subagent instance via `invoke_subagent` with `Workspace: "inherit"`, `"Model": "inherit"`, TypeName: 'self', `Role: "Active Improvement Worker (<ticket-id>)"`, and 0 prior tokens ([EPHM-01]). Primary session is strictly prohibited from sending review instructions via `send_message` or reusing Stage 1 subagent ID ([EPHM-02]); cross-stage transitions are mediated exclusively by spawning fresh subagents.
   - Standardized Three-Tag enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`) ([`templates/worker-handoff.md`](../../templates/worker-handoff.md)) ([TAG-01], [TAG-02], [ZCOPY-01]): passes only structured markdown summaries and file pointers; strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs.
   - **Zero-Copy Pointer Handoff ([ZCOPY-01], [EDGE-ZCOPY-01])**: When Stage 2 Active Improvement Worker escalation triggers, the Pipeline Coordinator passes only the on-disk file pointer `.scratch/<feature-slug>/stage1-<ticket-id>.md` inside `<prior_attempt>` without copy-pasting or summarizing the report text in chat memory or the prompt ([ZCOPY-01]). Stage 2 reads the fresh on-disk state without stale artifact corruption ([EDGE-ZCOPY-01]).
   - **Active Improvement Worker <strict_guardrails> ([GATE-01], [PRUNE-01], [OWN-01], [SANDBOX-01], [EDGE-SANDBOX-01])**: Includes `<strict_guardrails>` with Session-Scoped Sandbox Fallback ([SANDBOX-01]) attempting `BypassSandbox: false` first once per session on healthy hosts and switching to direct `BypassSandbox: true` (preserving identical `toolSummary`) for the remainder of that session ONLY upon observing `readonly /etc/*: globs not supported`, Atomic Unsandboxed Command Discipline ([EDGE-SANDBOX-01]) invoking focused atomic commands without wrapping in shell wrappers (`env`, `sudo`, `eval`) or pipelines, Ticket Mutation Prohibition: NEVER edit ticket files in .scratch/ or set Status: resolved, Prohibition of Intermediate Commits ([PRUNE-01]): report stage completion without committing to HEAD, Boundary Ownership: Strictly prohibit modifying any files listed in `Must Not Touch` ([OWN-01]), injects owned `**Seam:**` and `**Must Not Touch:**` into `<architectural_seam>` and `<strict_guardrails>`, and NEVER attempt cross-conversation ConnectRPC signaling (`agentapi_client`).
   - Worker must instruct worker to break the prior attempt, instruct in-place defect remediation, and verify exit code 0 ([IMPR-01]).
   - Report via `send_message` with "What the prior attempt got wrong" section specifying failure lineage fields: `Input`, `Expected`, `Actual`, `Root Cause`, Skepticism Disclaimer, and 3-Tier Verification Record ([IMPR-02]).
5. **Fail-Safe Escalation Degradation Protocol ([ESC-01])**: On timeout or quota exhaustion, mark `ESCALATION_BYPASSED_TIMEOUT`, add risk advisory, advance to Step 4. See [Error Handling and Recovery](references/error-handling-and-recovery.md).

### Step 4: Milestone 3 Notification & Double-Verification Gate ([GATE-01], [CONT-01])

1. **Milestone 3 Notification ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md), [CONT-01])**:
   - **Same-Turn Tool-Call Pairing Mandate ([CONT-01])**: Emit the blockquote `> 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary session...` **in the same tool-call turn** alongside updating `.scratch/<feature-slug>/execution-state.json` (`"activeStage": "STAGE_4_DOUBLE_VERIFY"`, `"3_adaptive_review": "COMPLETED"`, `"4_double_verification": "IN_PROGRESS"`) AND invoking the physical Double-Verification `run_command`.
   - **Strict Prohibition of Standalone Narration-Only Turns**: The coordinator **MUST NOT** emit the `> 🛡️ **Stage 3 (Verification Gate)**` blockquote as a standalone narration-only turn with zero tool calls (leaving `execution-state.json` in `STAGE_3_ADAPTIVE_REVIEW`).
2. **Coordinator Continuation Mandate & Pipeline Coordinator Exclusivity ([GATE-01])**:
   - Under Pipeline Coordinator Exclusivity, coordinator is strictly prohibited from concluding its turn upon receiving `send_message` and continues to physical double-verification. Receiving `send_message` from a worker subagent is an intermediate milestone, NOT a termination trigger.
3. **Double-Verification Execution**:
   - Execute physical `run_command` for `./scripts/verify-build.sh` (or `./scripts/verify-plugin-integrity.sh` / `tsc --noEmit && npm test -- <targeted-test-file>`).
   - Anti-False-Green Invariant (Prohibition of Premature Victory): must mandate exit code 0 before resolving the ticket. Defer full repository regression suites to pull request creation.
4. **Bounded Verification Output Invariant ([BND-01], [BND-02])**:
   - Emits concise summary notification on clean exit 0 ([BND-01]) and does not dump hundreds of lines of passing test traces. On failure, prints error diagnostics, stack traces, and failing assertions ([BND-02]).
5. **Boundary Ownership Verification & Sibling File Revert ([ERR-OWN-01])**:
   - Before committing, the Pipeline Coordinator executes `git status --porcelain` / `git diff --name-only` to inspect worker modifications against `**Must Not Touch:**`.
   - If any file listed under `**Must Not Touch:**` was modified, the coordinator rejects the commit with a boundary ownership violation diagnostic (`[ERR-OWN-01]`), and reverts unauthorized modifications (`git checkout -- <file>` or `git restore <file>`) before slice commit creation.
6. **Coordinator Commit Authority ([ORCH-03], [PRUNE-01])**: Pipeline Coordinator retains exclusive authority to commit; subagents are prohibited from committing ([PRUNE-01]). Coordinator executes: `git commit -m "feat(<scope>): <summary>"`.

### Step 5: Completion Artifact & Branch Commit

1. **Commit Verified Changes**: Ensure slice commit on HEAD. Coordinator executes `git commit -m "feat(<scope>): <summary>"`.
2. **Runbook Resolution Command Mandate (`agy-matt resolve`) ([RUN-01], [RUN-02], [LIFE-02], [GATE-01], [IDEMP-01])**:
   - Under the Stage-Gated Single-Dispatch Invariant ([GATE-01]), the Pipeline Coordinator holds exclusive authority over resolution.
   - **Commit-Based Idempotency ([IDEMP-01])**: Recorded in `session.json` under `reviewedCommits` to prevent redundant ticket resolution.
   - **Macro Phase Synchronization ([SYNC-01])**: Micro-level ticket files in `.scratch/<feature-slug>/issues/*.md` remain locked at `Status: resolved` without mass status mutations during post-implementation review phases (`code-review`, `security-audit`, `pr`, `fix`). Macro feature progression is coordinated exclusively via `activePhase` in `.scratch/<feature-slug>/session.json` ([SYNC-01]).
   - Updates the ticket metadata to `Status: resolved` on disk before rendering completion artifact via `agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>` (or `.agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`) as a single command, without separate manual edits to ticket files and without invoking ConnectRPC or background signaling daemons.
   - Document session.json resolution and state teardown in `execution-state.json` (verifying `activeStage` is `"STAGE_5_COMMIT_AND_RESOLVE"` and marking `5_commit_and_resolve` as `"COMPLETED"` while preserving the completed execution record on disk for auditability).
3. **Render Completion Artifact**: Render [Completion Artifact](./resources/completion-artifact-template.md).
4. **Phase Boundary Transition, Single-Ticket Termination & Prompt Suppression Invariant ([TERM-01], [TERM-02], [ERR-TERM-01], [EDGE-TERM-01], [EXCL-01], [EXCL-02], [RUN-03], [ERR-EXCL-01], [EDGE-EXCL-01], [EDGE-BIFUR-01])**:
   - **Command Center Prompt Exclusivity ([EXCL-01])**: The Command Center session retains exclusive ownership of phase routing decisions and generating authoritative, copy-pasteable execution briefs for all Main Flow downstream phases (`/implement`, `/code-review`, `/security-audit`, `/pr`) as well as any on-demand `/retro` invocation.
   - **Worker Downstream Prompt Suppression ([EXCL-02])**: Fresh worker sessions (`/implement <ticket>`) are strictly forbidden from outputting `/implement <next-ticket>`, `/code-review`, `/security-audit`, `/pr`, `/retro`, or any subsequent phase commands.
   - **Single-Ticket Frontier Boundary Protection ([ERR-EXCL-01])**: Worker agent execution policy MUST block downstream prompt generation as a boundary violation when attempting to inspect peer ticket dependencies or draft downstream starter prompts for unassigned tickets. The agent MUST suppress all speculative downstream commands from chat output and enforce single-ticket scope by restricting its completion output exclusively to local ticket resolution.
   - **Worker-Tab Frontier Draining Rejection ([ERR-TERM-01])**: When completing `/implement <ticket-ref>` or receiving an operator prompt attempting to drain subsequent DAG tickets inside the worker tab, the worker strictly refuses in-tab frontier draining, claiming downstream frontier tickets, or invoking deprecated implement-spec. The worker strictly limits execution to the assigned ticket and outputs its bounded 2-line completion confirmation directing the operator back to the Command Center under Recommend-and-Stop.
   - **Final DAG Ticket Resolution Boundary ([EDGE-TERM-01], [EDGE-EXCL-01])**: When a worker session executes the final remaining ticket in `.scratch/<feature-slug>/task-graph.md` such that `agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>` brings the DAG to 100% completion, the worker session still terminates strictly under the Single-Ticket Termination Invariant with its 2-line completion confirmation and Command Center return instruction (`"semua tiket selesai"`). The worker session MUST NOT synthesize `/code-review` briefs, initiate review workflows within the worker tab, or autonomously execute `/code-review`, `/security-audit`, `/pr`, or decommissioned implement-spec from inside the worker tab.
   - **Multi-Turn Worker Termination Hygiene ([EDGE-BIFUR-01])**: When a worker session undergoes multiple turns during implementation and verification, upon final verification success and slice commit creation, the agent MUST NOT synthesize retroactive or predictive summaries of subsequent tickets. The agent MUST conclude the turn strictly with the 2-line status confirmation and Command Center return instruction under Recommend-and-Stop.
   - **Ultra-Lean Status Confirmation & Return Directive ([EXCL-02], [BIFUR-02])**: When execution concludes after passing the Double-Verification Gate and creating a verified slice commit, the worker runbook MUST instruct the worker to emit an ultra-lean status confirmation containing task identity, commit SHA, and report path, and explicitly instruct the operator to return to the Command Center to report completion.
   - **Single-Ticket Termination Invariant and Anti-Frontier-Draining ([TERM-01], [TERM-02], [ERR-ZCOPY-01])**: Coordinator immediately concludes its turn under Recommend-and-Stop. Strictly prohibited from recalculating the DAG frontier in the same session; multi-ticket frontier spawning and reactive auto-chaining are exclusively permitted from the Command Center via `/implement-spawn` (or opt-in native `/swarm` multi-frontier composition), and single-ticket execution under `/implement` categorically rejects draining the frontier ([TERM-02]). Rejects missing or empty Stage 1 artifacts on disk prior to escalation or resolution ([ERR-ZCOPY-01]).
   - **Cross-Conversation Signals Prohibition**: The agent does not output any claim of dispatching cross-conversation signals to Command Center; all state reporting is handled exclusively on disk.
   - **Lean Summary & Immediate Halt**: Emit Lean 3-Line Summary confirming on-disk update of `task-graph.md` with zero references to Brain UI Artifact mirroring. Prohibition of transcript diagram dumps ([SUMM-02]). Conclude immediately under Recommend-and-Stop.

---

## Common Rationalizations

When executing assigned tickets, models frequently rationalize shortcuts. Recognize and reject them:
- *"I'll use `as any` temporarily."* — Zero tolerance on `any`.
- *"The plan in the spec is sub-optimal."* — The plan is sealed. Deliver the settled seam.
- *"Running compiler checks is slow."* — Check types frequently (`tsc --noEmit`).
- *"I'll write code directly in primary session."* — Anti-Monolithic Invariant: delegate to `spec-implementer`.
- *"The subagent failed twice; I'll loop retries."* — 2 consecutive failures trip Attack the Premise circuit breaker.
- *"I can mark resolved as soon as Stage 1 reports green."* — Stage-Gated Single-Dispatch ([GATE-01]).
- *"Now that this ticket is done, I should recalculate DAG and do next ticket."* — Single-Ticket Termination / Anti-Frontier-Draining: multi-ticket frontier spawning and reactive auto-chaining are exclusively permitted from the Command Center via `/implement-spawn` (or opt-in native `/swarm` multi-frontier composition), and single-ticket execution under `/implement` categorically rejects draining the frontier ([TERM-01], [TERM-02]).
- *"Now that this ticket is done, I should drain the next frontier ticket or run implement-spec in this tab."* — Rejection of in-tab frontier draining or deprecated implement-spec invocations ([ERR-TERM-01]). The worker tab strictly bounds to the assigned ticket, refusing in-tab frontier draining, and outputs its 2-line completion confirmation directing return to Command Center under Recommend-and-Stop.
- *"Since resolving this final ticket reaches 100% DAG completion, I should transition to code review, security audit, or PR right here."* — Final DAG ticket resolution boundary ([EDGE-TERM-01], [EDGE-EXCL-01]). Even on 100% DAG completion, the worker tab terminates under Single-Ticket Termination Invariant with its 2-line confirmation without running `/code-review`, `/security-audit`, `/pr`, or decommissioned implement-spec.
- *"I should tell the operator what command or ticket to run next."* — Command Center retains exclusive ownership of phase routing decisions and generating execution briefs ([EXCL-01]). Worker sessions must suppress downstream commands ([EXCL-02]).
- *"I should check peer dependencies or draft prompts for next tickets."* — Blocked as a boundary violation; worker sessions must enforce single-ticket scope exclusively ([ERR-EXCL-01]).
- *"Since this is the final ticket in the DAG, I should synthesize the `/code-review` brief or prompt."* — Rejection of downstream phase hopping. Direct operator to report `"semua tiket selesai"` to CC and conclude under Recommend-and-Stop ([EDGE-EXCL-01]).
- *"I've finished multiple turns of debugging, so I should summarize what's next or forecast downstream tickets."* — Multi-turn worker termination hygiene forbids synthesizing retroactive or predictive summaries of subsequent tickets; conclude strictly with the 2-line confirmation and Command Center return ([EDGE-BIFUR-01]).

See [Rationalizations and Red Flags](references/rationalizations-and-red-flags.md) for full catalogue.

---

## Red Flags

Halt implementation immediately if any of these red flags are detected:
- Introducing `any`, double-casting (`as unknown as T`), or blind assertions to silence compilers.
- Unilaterally altering settled schemas, domain terms, or architectural patterns defined in `spec.md` or `GLOSSARY.md`.
- Failing to bind Given/When/Then specification scenarios into TDD tests at the public seam.
- Staging code without executing both focused test command and `./scripts/verify-build.sh`.
- Committing code while `tsc --noEmit` reports warnings or compiler errors.
- Attempting to stage files inside `.scratch/` (ephemeral local state must remain git-ignored).
- Declaring completion without executing Double-Verification Gate with exit code 0 in primary session ([GATE-01]).
- Implementing code directly in primary session without `--direct` flag (Anti-Monolithic Invariant).
- Skipping Stage 2 Active Improvement Worker when risk signals are detected.
- Proceeding to Stage 2 escalation or Double-Verification Gate when `.scratch/<feature-slug>/stage1-<ticket-id>.md` is missing or zero-byte on disk (violates [ERR-ZCOPY-01]).
- Looping retries or downgrading models upon review timeout instead of `ESCALATION_BYPASSED_TIMEOUT` ([ESC-01]).
- Polling in a loop instead of relying on reactive wakeup via `send_message`.
- Calling test runners or compilers in primary session prior to subagent dispatch ([PRE-01]).
- Reading more than two files in primary session before subagent dispatch ([PRE-02]).
- Recalculating DAG frontier or claiming downstream tickets after completing assigned ticket (violates Single-Ticket Termination / Anti-Frontier-Draining [TERM-01], [TERM-02]).
- Attempting to drain downstream DAG frontier tickets or invoke deprecated implement-spec within a worker tab instead of returning to Command Center under Recommend-and-Stop ([ERR-TERM-01]).
- Autonomously executing `/code-review`, `/security-audit`, `/pr`, or deprecated implement-spec from inside the worker tab upon resolving the final remaining ticket in the DAG ([EDGE-TERM-01]).
- Updating ticket status to `resolved` on disk before Double-Verification Gate exits code 0 ([GATE-01]).
- Subagents attempting git commits or ticket resolution on disk ([PRUNE-01], [GATE-01]).
- Outputting `/implement <next-ticket>`, `/code-review`, or any subsequent phase commands from worker session instead of directing operator return to Command Center ([EXCL-01], [EXCL-02]).
- Inspecting peer ticket dependencies or drafting downstream starter prompts for unassigned tickets ([ERR-EXCL-01]).
- Synthesizing `/code-review` briefs or review workflows within the worker tab upon final DAG ticket completion instead of directing operator to report `"semua tiket selesai"` to CC ([EDGE-EXCL-01]).
- Executing or modifying code for a ticket whose frontmatter status is already `in-progress` (claimed by another session) or `resolved` instead of rejecting execution with a concurrency advisory and directing return to Command Center ([ERR-EXCL-03]).
- Synthesizing retroactive or predictive summaries of subsequent tickets after multi-turn worker sessions instead of concluding strictly with the 2-line status confirmation and Command Center return ([EDGE-BIFUR-01]).

See [Rationalizations and Red Flags](references/rationalizations-and-red-flags.md) for full red flags catalogue.

