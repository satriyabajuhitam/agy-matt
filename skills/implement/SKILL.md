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

Instead of running implementation and code review sequentially within a degrading monolithic chat session, `/implement` transitions the primary session into a **Pipeline Coordinator** (Single-Ticket Two-Stage Micro-Swarm): dispatching an isolated background builder subagent ([`agents/spec-implementer.md`](../../agents/spec-implementer.md) with `Workspace: "inherit"`), adaptively routing the staged slice to an adversarial active improvement worker ([`agents/code-reviewer.md`](../../agents/code-reviewer.md)) upon risk escalation, executing a physical Double-Verification Gate in the primary terminal, and delivering a clean, committed slice.

> **Operational Invariant: Never Reopen the Plan**
> When `/implement` is invoked, the planning phase is sealed. Do not interview the user, reopen settled architecture decisions, or propose alternative designs. Turn the upstream requirements into clean, committed, verified code.

> **Operational Invariant: The Stage-Gated Single-Dispatch Invariant ([GATE-01])**
> Intermediate workers (subagents in Stage 1 or Stage 2) and primary worker sessions are **strictly prohibited from updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh`** before Step 4 (Double-Verification Gate) exits with code 0. Ticket-level resolution on disk is strictly stage-gated to Step 5, guaranteed to execute exactly once per ticket.

---

## When to Reach for `/implement`

| Work State | Action |
| :--- | :--- |
| **A ticket on the issue tracker** | **Run `/implement .scratch/<feature-slug>/issues/<NN>-<title>.md` (Authoritative explicit path) or shorthand `/implement 01` (Single-feature fallback)** |
| A spec whose build spans multiple sessions | Run `/to-tickets` first, then `/implement` per ticket (or `/implement-spec`) |
| A spec or plan that fits in a single session | Run `/implement` directly against the spec |
| Unsettled idea or fuzzy requirements | Run `/grill-with-docs` first |
| Need a test-first slice without a full spec | Run `/tdd` directly |
| Code already written, needs quality audit | Run `/code-review` directly |

---

## The Hybrid Adaptive Execution Loop

```mermaid
flowchart TD
    subgraph PreFlight["1. Pre-Flight & Seam Establishment"]
        S1["Read Ticket & Spec (<= 2 files)<br/>([PRE-02])"] --> S_GATE{"Pre-Flight Ticket Rejection Gate<br/>([REJ-01], [REJ-02])"}
        S_GATE -- "Fail (Ambiguous/Incomplete)" --> S_REJ["🛑 HALT & REJECT<br/>Direct user to /to-tickets"]
        S_GATE -- "Pass (Concrete Contracts)" --> S_STATE["Init execution-state.json<br/>([STATE-01])"]
        S_STATE --> S_ZERO["Zero Primary Session Pre-Execution<br/>([PRE-01], [PRE-02])"]
        S_ZERO --> S_CHECK{"Direct Flag (--direct)?"}
    end

    subgraph DirectPath["Direct Execution Path"]
        S_CHECK -- Yes --> D1["Inline TDD Execution in Primary Session"]
    end

    subgraph SingleHopPipeline["Single-Hop Builder Pipeline"]
        S_CHECK -- No --> M1["Milestone 1: Dispatch Stage 1 Builder Subagent"]
        M1 --> W1["spec-implementer (Workspace: inherit)"]
        W1 -->|send_message with Skeptical Report| S_TRANS["Update execution-state.json<br/>([STATE-02])"]
        S_TRANS --> ReviewGate{"Adaptive Review Gate<br/>([ADAPT-01], [ADAPT-02])"}
        ReviewGate -- "Risk Detected (Escalation Path)" --> M2["Milestone 2: Dispatch Stage 2 Improvement Worker"]
        M2 --> W2["code-reviewer (Workspace: inherit, Break-and-Fix)"]
        ReviewGate -- "Clean Leaf (Fast Path)" --> M3["Enter Double-Verification Gate"]
        W2 -->|send_message with Clean Audit| M3
    end

    subgraph VerifyGate["Double-Verification Gate"]
        D1 --> V1["Run Targeted Verification (Primary Session)"]
        M3 --> V1
        V1 --> V2{"Exit Code 0?"}
        V2 -- No --> V_ERR["Halt & Diagnose Failure"]
        V2 -- Yes --> V_COMMIT["Coordinator Slice Commit<br/>([ORCH-03])"]
        V_COMMIT --> S5["5. Completion Artifact & Git Commit"]
    end
```

---

## Step-by-Step Execution Guide

### Step 1: Intelligent Ticket Ingestion, Shorthand Resolution & Pre-Flight

1. **Intelligent Ticket Ingestion & Explicit Path Priority ([ING-01])**:
   - `/implement` supports minimal one-line invocations:
     - **Authoritative Explicit Path Syntax (Strictly Recommended)**: `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md` (e.g. `/implement .scratch/ephemeral-swarm-and-context-hygiene/issues/01-ephemeral-worker-context-and-session-isolation.md`). Emitting and invoking explicit ticket paths is strictly recommended across all multi-track environments to eliminate ambiguity and prevent ticket collisions when multiple Command Center sessions are concurrently open.
     - **Shorthand Syntax (Single-Feature Fallback)**: `/implement <NN>` (e.g. `/implement 01` or `/implement 2`). When invoked with a 1- or 2-digit number in single-feature environments, `/implement` locates and reads `.scratch/<feature-slug>/issues/<NN>-*.md` without prompting the user for the full file path.
   - The engine proceeds autonomously without asking or prompting the operator for file paths or confirmation.
2. **Autonomous Execution Metadata Extraction ([ING-02])**:
   - Read the assigned ticket directly from the issue tracker (`.scratch/<feature-slug>/issues/<NN>-*.md` or configured tracker in [`docs/agents/issue-tracker.md`](../../docs/agents/issue-tracker.md)).
   - Autonomously extract first-class execution contracts directly from the ticket Markdown key-values:
     - `**Context:**`: Relative path to spec with line range (e.g. `.scratch/<feature-slug>/spec.md#Lxx-Lyy` or `docs/specs/<domain>/spec.md#Lxx-Lyy`).
     - `**Seam:**`: Architectural boundary or public module entrypoint being modified or tested.
     - `**Verification:**`: Deterministic terminal command proving correctness (e.g. `./scripts/verify-plugin-integrity.sh` or `./scripts/verify-build.sh`).
     - `**Guardrails:**`: Engineering constraints (strict TDD, zero `any`, anti-lazy-truncation, host execution protocol).
   - Inspect the referenced spec section lines via `view_file` (or `read_file`) without asking the operator to provide or paste context strings.
   - State the ticket title, acceptance criteria, and target architectural seam explicitly before modifying or creating any files.
3. **Deterministic Pre-Flight Ticket Rejection Gate ([REJ-01], [REJ-02])**:
   Immediately upon ticket ingestion and metadata extraction, `/implement` executes a mechanical pre-flight contract check before exploring the codebase, running test runners, or spawning subagents:
   - **Context Anchor Check**: The `**Context:**` key must include exact line range anchors (e.g. `spec.md#Lxx-Lyy` or `.scratch/<feature-slug>/spec.md#Lxx-Lyy` or `docs/specs/<domain>/spec.md#Lxx-Lyy`). Bare specification files or tickets lacking line range anchors (`#L`) are strictly rejected.
   - **Concrete Seam Anchor Check**: The `**Seam:**` key must point to an exact file and symbol (e.g. `path/to/file.ts#symbol_or_handler` or `skills/implement/SKILL.md#Step 1`). Broad directories (e.g. `src/auth/` or without `#symbol`) or ambiguous module paths are strictly prohibited.
   - **Targeted Verification Command Check**: The `**Verification:**` key must specify a targeted test command (e.g. including targeted test runner flags `-t "<scenario-tag>"` or `-k "<filter>"` or targeting a specific test file like `tests/test_micro_swarm.py`). Broad repository test suites (`npm test`, `pytest`, `./scripts/verify-build.sh` alone) without targeted scope are strictly prohibited.
   - **BDD Scenario Declaration Check**: The `## Acceptance Criteria` section must declare at least one Given/When/Then scenario or tagged BDD scenario (e.g. `[REJ-01]`, `[AUTH-01]`, `Given ... When ... Then`). Tickets lacking verifiable behavioral scenarios are strictly rejected.
   - **Completion Protocol Check ([COMP-01])**: The ticket MUST conclude with a `## Completion Protocol` section explicitly declaring targeted test verification exit code 0, static typing check, conventional git commit message, frontmatter status update to resolved, and Recommend-and-Stop completion advice. Tickets lacking `## Completion Protocol` are strictly rejected.
   - **Immediate Halt & Reject Protocol ([REJ-01])**:
     If any of the 5 execution contracts are missing or ambiguous, `/implement` MUST immediately HALT with a structured rejection diagnostic. The primary orchestrator is strictly prohibited from exploring the codebase, guessing missing parameters, running test runners, or spawning subagents. The rejection diagnostic explicitly identifies the violated contracts and instructs the operator to regenerate the ticket via `/to-tickets`.
   - **Clean Gate Clearance Protocol ([REJ-02])**:
     If all 5 execution contracts are present and concrete, the Pre-Flight Ticket Rejection Gate clears with exit status 0, and execution immediately proceeds to subagent dispatch.
4. **Autonomous Ticket Claiming Protocol ([LIFE-01], [CLAIM-01])**:
   On Turn 1 (Ingestion & Pre-Flight), immediately once the Pre-Flight Ticket Rejection Gate clears with status 0, `/implement` MUST claim the ticket before dispatching background subagents. The primary orchestrator executes `./scripts/claim-ticket.sh <ticket-id>` (or `./scripts/resolve-ticket.sh --claim <ticket-id>`), which atomically updates the ticket metadata to Status: in-progress (updating both the ticket markdown frontmatter to `**Status:** in-progress` and `.scratch/<feature-slug>/task-graph.md` on disk (row marked `🟡 in-progress`, Mermaid node marked `(In Progress)`), with safe fallback when `task-graph.md` does not yet exist ([CLAIM-01], [ERR-CLAIM-01]). Persisting the claimed status to disk immediately ensures cross-session visibility: Command Center sessions and concurrent worker subagents immediately observe that the ticket is actively being worked on, preventing duplicate assignments and git branch collisions.
5. **Pre-Implementation Task List & Execution State Machine Initialization ([STATE-01])**:
   On Turn 1 of `/implement <NN>` (and before dispatching background subagents), the Pipeline Coordinator MUST initialize and persist `.scratch/<feature-slug>/execution-state.json` to record stage-by-stage progression (`STAGE_1_PREFLIGHT` $\to$ `STAGE_2_BUILDER` $\to$ `STAGE_3_ADAPTIVE_REVIEW` $\to$ `STAGE_4_DOUBLE_VERIFY` $\to$ `STAGE_5_COMMIT_AND_RESOLVE`):
   - **Execution State Schema**:
     ```json
     {
       "ticketId": "<ticket-id>",
       "activeStage": "STAGE_2_BUILDER",
       "stages": {
         "1_preflight": "COMPLETED",
         "2_builder": "IN_PROGRESS",
         "3_adaptive_review": "PENDING",
         "4_double_verification": "PENDING",
         "5_commit_and_resolve": "PENDING"
       },
       "updatedAt": "2026-10-24T23:00:00Z"
     }
     ```
   - **Absolute Dispatch Gate Order**: The Pipeline Coordinator is **strictly prohibited from invoking `invoke_subagent` before `execution-state.json` is written to disk**. Persisting `execution-state.json` on Turn 1 guarantees that intermediate Stop hooks (`adaptive_gate.py`) recognize that the ticket is in active construction (`STAGE_2_BUILDER`), actively disarming premature Stop gate auto-healing resolution and duplicate signal dispatch.
6. **Verify Branch Alignment ([DISK-01])**: Verify that you are working on the intended branch (`git branch --show-current`). Ensure that the active git branch matches `feat/<feature-slug>`, automatically prompting or executing `git checkout -b feat/<feature-slug>` if currently on `main` or an unrelated legacy feature branch to eliminate branch pollution.
7. **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**:
   Prior to dispatching background subagents, the primary orchestrator enforces strict pre-execution boundaries to preserve the primary context budget and prevent premature execution thrashing:
   - **Absolute Prohibition on Primary Session Test Runners ([PRE-01])**: The primary orchestrator is strictly barred from calling `run_command` with terminal test runners (e.g. `npm test`, `pytest`, `unittest`, `cargo test`, `go test`), compilers (`tsc`, `rustc`), linters, or build scripts (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`) before subagent dispatch. All behavior test execution across the Red, Green, and Refactor phases is exclusively delegated to the background `spec-implementer` subagent (`Workspace: "inherit"`). The primary orchestrator only executes verification during Step 4 (Stage 3 Double-Verification Gate) after worker subagents complete.
   - **Bounded Pre-Flight File Reading ([PRE-02])**: File reading in the primary session prior to subagent dispatch is strictly restricted to at most two files:
     1. The assigned ticket Markdown file (`.scratch/<feature-slug>/issues/<NN>-*.md` or configured tracker path).
     2. The anchored specification section referenced in the ticket (`docs/specs/<domain>/spec.md#Lxx-Lyy` or `.scratch/<slug>/spec.md#Lxx-Lyy`).
     Exploring, grepping, or reading unreferenced source files, extra specifications, or directory trees prior to dispatch is strictly prohibited to prevent context window bloat and conversational trajectory degradation.
   - **Fast Turn Dispatch ([PRE-02])**: The primary orchestrator MUST execute `invoke_subagent` on Turn 1 (when ticket and spec are ingested immediately) or Turn 2 of the session. Speculative pre-flight probing, unprompted codebase scanning, or conversational preambles before dispatch are strictly banned.
   - **Settled Technical Forks**: Confirm that all technical, behavioral, and structural forks in the ticket are settled by runnable proof or verified specifications in upstream planning. Under the **Empirical Question Classification Invariant**, never prompt the operator via `ask_question` for observable technical choices.
8. **Dead-Code & Prune Verification (`[PRUNE]` / `[SUBTRACT]` Tickets)**: When executing a ticket designated with `[PRUNE]` or `[SUBTRACT]`:
   - Strictly scope changes to eliminating dead code, unreferenced exports, obsolete wrapper functions, and unused dependencies. Do NOT introduce new feature logic or speculative abstractions.
   - Verify dead code elimination: check that deleted exports, obsolete symbols, or pruned imports have zero active call sites across the codebase (`grep` or symbol references).
   - Prune obsolete or dead tests associated with deleted legacy wrappers, preserving test coverage for remaining active behavior.
   - Enforce the **Reduced Baseline Invariant**: verify that `tsc --noEmit` reports 0 errors and the existing test suite passes with 100% green exit code on the cleaner, reduced baseline before concluding the ticket (verified in the primary session strictly during Step 4 Double-Verification Gate; never execute compilers or test runners in the primary session prior to subagent dispatch).
9. **Autonomous Execution Routing & Builder Delegation ([ORCH-01], [ORCH-02])**:
   Before initiating implementation, evaluate the execution routing:
   - **Direct Execution (`--direct`) ([ORCH-02])**: If the user explicitly provided the `--direct` flag (`/implement <ticket-ref> --direct`) for trivial 1-line maintenance, simple docstrings, or minor typos, execute the change directly within the primary session using strict TDD at the seam ([TDD Skill](../tdd/SKILL.md)), then jump to Step 4 (Double-Verification Gate). Background subagents are not spawned.
   - **Single-Hop Subagent Builder Delegation ([ORCH-01])**: Transitions to the **Pipeline Coordinator** persona. Do NOT write implementation code directly in the primary session (**Anti-Monolithic Invariant**). Proceeds to Step 2 to dispatch a single `spec-implementer` builder subagent (`Workspace: "inherit"`). Single-ticket implementation delegates the entire vertical slice TDD loop (Red $\to$ Green $\to$ Refactor) and compiler check (`tsc --noEmit`) to this single subagent in an isolated context, ensuring the primary chat session context window remains free from raw test runner logs and intermediate file edits, preventing Antigravity auto-compaction.

### Step 2: Milestone 1 Notification & Stage 1 Builder Subagent Dispatch ([ORCH-01])

1. **Single-Notification Stream Invariant & Silent Pre-Call Dispatch ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   - **Turn 1 (Silent Dispatch)**: Execute `invoke_subagent` silently without pre-call chat announcements, status chatter, or speculative progress text. Immediate UI feedback is provided exclusively by Antigravity's native background task card widget.
   - **Turn 2 (Post-Dispatch Milestone 1 Notification)**: Once `invoke_subagent` returns the confirmed subagent ID, emit exactly one concise, single-line blockquote notification to the chat:
     ```markdown
     > 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...
     ```
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have initiated Stage 1 of the implementation pipeline..."*, *"Here is the current status..."*) are strictly prohibited. The message must consist exclusively of the single blockquote line. Immediately conclude the turn in reactive standby.

2. **Autonomous Brief Construction & Dispatch ([ING-02], [ORCH-01])**:
   Autonomously construct the canonical 6-field **Structured Subagent Brief** internally from the extracted ticket metadata (`Context`, `Seam`, `Verification`, `Guardrails`) without prompting the operator for context strings, and dispatch the [`agents/spec-implementer.md`](../../agents/spec-implementer.md) subagent using `invoke_subagent` configured for fast local execution (`Workspace: "inherit"`). The primary orchestrator delegates the complete vertical slice TDD loop (Red $\to$ Green $\to$ Refactor) to this single builder subagent, ensuring the primary chat session context window remains free from raw test runner logs, compiler output, and intermediate file edits, preventing Antigravity auto-compaction:
   - **`TypeName`**: `"self"` (or `"spec-implementer"`)
   - **`Role`**: `"Single-Ticket Implementer (<ticket-id>)"`
   - **`Workspace`**: `"inherit"` (Fast Workspace Mode: executes directly against the active repository workspace without the disk and setup overhead of `.worktrees/`, branch cloning, or dependency symlinking)
   - **`Prompt`**: Formatted with the canonical 6-field **Structured Subagent Brief**:

     ````markdown
     <role_and_objective>
     Implement ticket <ticket-id> adhering strictly to agents/spec-implementer.md and the vertical slice TDD Red-Green-Refactor loop.
     </role_and_objective>

     <context_pointers>
     - Ticket: <ticket-path>
     - Spec Section: docs/specs/<domain>/spec.md#Lxx-Lyy (or .scratch/<slug>/spec.md)
     - ADRs: docs/adr/0014-single-ticket-micro-swarm-orchestration.md, docs/adr/0017-swarm-ux-and-single-notification-stream.md, docs/adr/0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md
     - Seam: <tested-architectural-boundary>
     </context_pointers>

     <architectural_seam>
     Target module public API or handler specified in ticket execution notes. Test strictly at the highest public boundary.
     </architectural_seam>

     <verification_gate>
     Deterministic test command and compiler check: `./scripts/verify-build.sh` (or `tsc --noEmit && npm test`). Exit code 0 required.
     </verification_gate>

     <strict_guardrails>
     - Zero tolerance on `any` and blind type assertions (`as TargetType`).
     - No mocking internals; stub only external I/O boundaries.
     - Given/When/Then Scenario Binding: Every scenario tagged in the ticket MUST map 1:1 to an automated behavior test.
     - Fast-Path Unit Test Targeting [FAST-01]: Builder subagents MUST run targeted unit test modules (`python3 -m unittest tests.test_<module>` or `npm test -- <test-file>`) during the inner red-green loop to save cycle time and token budget, reserving full repository-wide test suites for the primary coordinator Double-Verification Gate.
     - Clean comment discipline (Fowler Smell #13 ban): Never write "What-comments" repeating syntax or narrating code.
     - Ticket Mutation Prohibition: NEVER edit ticket files in .scratch/ or set Status: resolved, and NEVER attempt cross-conversation ConnectRPC signaling or invoke agentapi_client. Only the Pipeline Coordinator executes resolve-ticket.sh in Step 5.
     - Subagents report stage completion without ticket-level resolution status.
     - Prohibition of Intermediate Commits [PRUNE-01]: Subagents MUST NOT execute git add or git commit; report stage completion via send_message with changes staged or in the working tree without committing to HEAD.
     - Anti-Lazy-Truncation: Full file replacements only.
     - Terminal output hygiene: observe [HYG-01] (targeted test runs) and [HYG-02] (line-bounded file inspection).
     - Host execution protocol: Run terminal commands with `BypassSandbox: true`.
     </strict_guardrails>

     <completion_protocol>
     Upon completing TDD and compiler verification, report back via send_message adhering strictly to the Skeptical Reporting Protocol. Include the mandatory Skepticism Disclaimer and 3-Tier Verification Record (Deep, Shallow, Unverified).
     </completion_protocol>
     ````

3. **Given/When/Then Scenario Binding (Red Phase)**:
   The builder subagent strictly translates Given/When/Then scenarios into public seam assertions:
   - **GIVEN**: Translates into test preconditions, fixtures, or state setup at the public seam.
   - **WHEN**: Translates into the public seam operation, function invocation, or endpoint request.
   - **THEN** (and **AND**): Translates directly into observable public seam assertions (returned values, state changes, emitted events, or raised errors).
   - **Anti-Invention Invariant**: Subagents are strictly prohibited from inventing arbitrary or unaligned test cases when Given/When/Then scenarios are provided in the ticket or specification. Every scenario tagged in the ticket MUST map 1:1 to an automated behavior test.

4. **Skeptical Reporting Protocol & Circuit Breaker**:
   - The builder subagent MUST report back via `send_message` formatted with the mandatory skepticism disclaimer and 3-tier verification record:
     ```markdown
     > [!WARNING] **Skepticism Disclaimer**
     > Self-reported green status may harbor subtle edge-case gaps, anchoring biases, or mock-leakage. All claims must be independently stress-tested.

     ### 3-Tier Verification Record
     - **Deep Verification**: [Real public APIs tested, deterministic behavior tests, end-to-end integration seams passing]
     - **Shallow Verification**: [In-memory stubs, simple type checks without edge-case assertions, basic happy-path coverage]
     - **Unverified**: [Untested edge cases, mock boundaries, third-party library integrations not exercised in automated tests]
     ```
   - **Circuit Breaker Activation**: If the builder subagent experiences 2 consecutive failing test cycles or an insurmountable architectural contradiction, it halts retries immediately (Attack the Premise) and returns a failure diagnostic (`<shared_premise>`, `<falsification_test>`) to the orchestrator for developer consultation.
   - **Reactive Wakeup**: Do NOT poll in a loop. The primary session resumes execution automatically when `send_message` arrives.

### Step 3: Adaptive Review Gate & Milestone 2 Notification (Stage 2 Improvement Worker On Escalation)

1. **Stage Transition & Execution State Machine Update ([STATE-02])**:
   - **State Machine Transition Upon Builder Completion**:
     GIVEN an active worker session where `execution-state.json` has `activeStage: "STAGE_2_BUILDER"`, WHEN the coordinator receives `send_message` with `stage_status: "BUILDER_GREEN"`, THEN the coordinator MUST immediately update `.scratch/<feature-slug>/execution-state.json`:
     - Update `activeStage` to `"STAGE_3_ADAPTIVE_REVIEW"`.
     - Update stage status `2_builder` to `"COMPLETED"`.
     - Update stage status `3_adaptive_review` to `"IN_PROGRESS"`.
     - Update `updatedAt` to current ISO timestamp.
   - **Prohibition of Premature Ticket Resolution**:
     The Pipeline Coordinator evaluates the Adaptive Review Gate (routing between Fast Path and Escalation Path) **without invoking `./scripts/resolve-ticket.sh`**. Ticket-level resolution is strictly prohibited at Stage 3. Receiving `stage_status: "BUILDER_GREEN"` is an intermediate stage milestone, not a ticket completion trigger.

2. **Autonomous Adaptive Review Routing Protocol ([ADAPT-01], [ADAPT-02])**:
   Upon receiving the builder subagent's completion report via `send_message`, the Pipeline Coordinator autonomously evaluates empirical risk signals (attack surface changes, unverified 3-tier report hunks, or high retry counts) to route between the **Fast Path** and the **Escalation Path**:

   - **Fast Path (~80% Clean Leaf Tickets) ([ADAPT-01])**:
     - **Evaluation Criteria**:
       1. **Verification Integrity**: 100% Deep Verification reported in the builder's 3-Tier Verification Record with zero Unverified warnings or untested edge cases.
       2. **Low Fragility / Iteration Count**: The builder completed the implementation in at most 2 test iterations / retry cycles.
       3. **Zero Public Attack Surface**: The staged diff touches no public attack surfaces (no `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, or schema mutations).
     - **Coordinator Action**: The Pipeline Coordinator automatically skips Stage 2 review, bypasses Stage 2 subagent dispatch, and advances directly to Step 4 (Double-Verification Gate) and ticket resolution within 2 to 3 minutes turnaround.

   - **Escalation Path (Risk-Triggered Active Review) ([ADAPT-02])**:
     - **Trigger Criteria (Any of the following)**:
       1. **Public Attack Surface**: Staged changes modify sensitive public attack surfaces (e.g. `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, or database schema mutations).
       2. **Unverified Warnings / Gaps**: The builder's 3-Tier Verification Record contains Unverified warnings, untested edge cases, or mock boundaries.
       3. **High Fragility / Retries**: The builder required 3 or more retry cycles / test iterations to achieve green status.
     - **Coordinator Action**: The Pipeline Coordinator automatically escalates to Stage 2 and dispatches Stage 2 `code-reviewer` as an Active Improvement Worker using `TypeName: "self"` with `Role: "Active Improvement Worker (<ticket-id>)"` and `Workspace: "inherit"`. Under the **Dual-Mode Reviewer Invariant (ADR 0025)**, dispatching via `TypeName: "self"` ensures the worker inherits file mutation tools to stress-test the implementation, break the prior attempt, patch defects and code smells in-place on the active workspace, and re-verify tests before completion, while [`agents/code-reviewer.md`](../../agents/code-reviewer.md) remains strictly read-only for passive diff audits.

3. **Single-Notification Stream Invariant & Silent Pre-Call Dispatch ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   - **Turn 1 (Silent Dispatch)**: When review escalation is triggered, execute `invoke_subagent` silently without pre-call chat announcements, status chatter, or speculative progress text. For clean leaf tickets where review is bypassed via the Fast Path, Step 3 is skipped entirely.
   - **Turn 2 (Post-Dispatch Milestone 2 Notification)**: Once `invoke_subagent` returns the confirmed subagent ID, emit exactly one concise, single-line blockquote notification to the chat:
     ```markdown
     > 🔍 **Stage 2 (Improvement)**: Subagent `code-reviewer` active in background. Standing by for audit...
     ```
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have dispatched Stage 2..."*, *"Here is the current status..."*) are strictly prohibited. The message must consist exclusively of the single blockquote line. Immediately conclude the turn in reactive standby.

4. **Dispatch Active Improvement Worker (On Escalation) & Dual-Mode Reviewer Invariant (ADR 0025, [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
   - **Mandatory Ephemeral Worker Context & Session Isolation ([EPHM-01], [EPHM-02], [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
     - **Brand-New Subagent Instance via `invoke_subagent` ([EPHM-01])**: When advancing to Stage 2, the Pipeline Coordinator spawns a brand-new subagent instance via `invoke_subagent` with a clean conversation ID. The new worker starts with zero token history from Stage 1 tool calls, compiler traces, or file reads, ensuring a pristine context window completely insulated from prior execution bloat.
     - **Prohibition of Cross-Stage Session Reuse ([EPHM-02])**: The Pipeline Coordinator is strictly prohibited from sending review instructions via `send_message` to the Stage 1 subagent ID. Reusing subagent conversation IDs across pipeline stages is categorically forbidden; all cross-stage communication and stage transitions are mediated exclusively by spawning fresh subagents with structured summaries.
   - **Standardized Three-Tag Worker Handoff Contract ([TAG-01], [TAG-02], [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
     - **Structured Three-Tag Prompt Enclosure ([TAG-01])**: GIVEN the Pipeline Coordinator preparing the brief for the Stage 2 improvement worker, WHEN formatting the prompt, THEN the brief encapsulates state transitions adhering to [`templates/worker-handoff.md`](../../templates/worker-handoff.md):
       1. The brief encapsulates the original ticket requirements verbatim within `<original_task>`.
       2. The brief encapsulates the Stage 1 completion summary, modified files, and Skepticism Disclaimer within `<prior_attempt>`.
       3. The brief encapsulates the active break-and-fix directives within `<instructions>`.
     - **Minimal Semantic Boundary Passing Without Raw Execution Log Dumps ([TAG-02])**: GIVEN state handoff between pipeline workers, WHEN composing handoff messages, THEN the coordinator passes only structured markdown summaries and file pointers. The coordinator is **strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs into the subagent prompt**.
   - **Dual-Mode Reviewer Invariant (ADR 0025)**: While [`agents/code-reviewer.md`](../../agents/code-reviewer.md) remains strictly read-only for passive diff audits (with tools limited to `view_file`, `run_command`, `send_message`), Stage 2 in `/implement` requires active remediation. Dispatching via `TypeName: "self"` ensures the worker inherits file mutation tools (`write_to_file`, `replace_file_content`) to stress-test and patch defects in-place on the active workspace.
   - **`TypeName`**: `"self"`
   - **`Role`**: `"Active Improvement Worker (<ticket-id>)"`
   - **`Workspace`**: `"inherit"` (Executes directly in the active workspace to patch issues in-place)
   - **`Prompt`**: Formatted with the standardized Three-Tag Markdown enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`):

     ````markdown
     <role_and_objective>
     Act as an Active Improvement Worker for ticket <ticket-id>. Understand independently, break the prior attempt, patch defects and code smells in-place on the active workspace, and re-verify the test suite.
     </role_and_objective>

     <original_task>
     - Ticket: <ticket-path>
     - Context & Seam: <tested-architectural-boundary>
     - Acceptance Criteria: <criteria-summary-and-bdd-scenarios>
     - Guardrails: Strict TDD, zero any, host execution protocol
     </original_task>

     <prior_attempt>
     - Builder Completion Summary: <builder-summary>
     - Modified Files: Inspect git diff in the workspace
     - Skepticism Disclaimer & 3-Tier Verification Record: Deep, Shallow, Unverified status from Stage 1
     </prior_attempt>

     <instructions>
     A prior worker attempted this task. Its code changes are already present on disk, and its report is provided in the <prior_attempt> tag. Follow your Step 1–4 workflow ([IMPR-01]):
     1. Understand independently: Comprehend the required public seam behavior from <original_task> without assuming the Stage 1 implementation is correct.
     2. Break the prior attempt: Actively test hypotheses and write new edge-case tests to break the prior attempt, exposing unhandled boundary conditions, race conditions, type flaws (`any`, loose casts), or Fowler code smells (especially Smell #13 Obvious Comments).
     3. Fix in-place: Directly modify code, tests, and types in-place on the active workspace (Workspace: "inherit") to remediate discovered defects.
     4. Re-verify: Re-execute the test suite and compiler checks (`./scripts/verify-build.sh` or `tsc --noEmit && npm test`) to confirm all tests pass cleanly with exit code 0 before reporting completion.

     Passing constraints:
     - Pass only structured markdown summaries and file pointers ([TAG-02]).
     - Strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs.
     </instructions>

     <strict_guardrails>
     - Zero tolerance on `any` and blind type assertions (`as TargetType`).
     - No mocking internals; stub only external I/O boundaries.
     - Anti-Lazy-Truncation: Full file replacements only.
     - Clean comment discipline (Fowler Smell #13 ban): Never write "What-comments" repeating syntax or narrating code.
     - Ticket Mutation Prohibition: NEVER edit ticket files in .scratch/ or set Status: resolved, and NEVER attempt cross-conversation ConnectRPC signaling or invoke agentapi_client. Only the Pipeline Coordinator executes resolve-ticket.sh in Step 5.
     - Subagents report stage completion without ticket-level resolution status.
     - Prohibition of Intermediate Commits [PRUNE-01]: Subagents MUST NOT execute git add or git commit; report stage completion via send_message with changes staged or in the working tree without committing to HEAD.
     - Terminal output hygiene: observe [HYG-01] (targeted test runs) and [HYG-02] (line-bounded file inspection).
     - Host execution protocol: Run terminal commands with `BypassSandbox: true`.
     </strict_guardrails>

     <completion_protocol>
     Report via send_message adhering to structured failure lineage ([IMPR-02]):
     - "What the prior attempt got wrong" section enumerating for each resolved issue:
       - Input: Exact inputs or state preconditions triggering the defect
       - Expected: Expected specification behavior or invariant
       - Actual: What actually occurred in the prior attempt
       - Root Cause: Underlying defect, race condition, or type flaw
     - Explicit Skepticism Disclaimer (> [!WARNING] **Skepticism Disclaimer**)
     - 3-Tier Verification Record (Deep Verification, Shallow Verification, Unverified)
     - Clean review verdict, list of in-place fixes made, and exit code 0 verification status.
     </completion_protocol>
     ````

5. **Receive Improvement Report & Structured Failure Lineage ([IMPR-01], [IMPR-02])**:
   The improvement worker patches any discovered defects, race conditions, smell violations, or unverified edge cases in-place on the workspace, confirms all tests pass with exit code 0 ([IMPR-01]), and reports back via `send_message` with structured failure lineage ("What the prior attempt got wrong" enumerating Input, Expected, Actual, and Root Cause for each resolved issue, accompanied by an explicit Skepticism Disclaimer and 3-Tier Verification Record) ([IMPR-02]). The primary session wakes up reactively.

6. **Fail-Safe Escalation Degradation Protocol ([ESC-01], [ADR 0025](../../docs/adr/0025-dual-mode-improvement-worker-and-graceful-degradation.md))**:
   When Stage 2 Active Review subagent dispatch encounters an IPC timeout, rate limit error, or model quota exhaustion:
   - **Degradation Status**: The Pipeline Coordinator marks the escalation status as `ESCALATION_BYPASSED_TIMEOUT`.
   - **Explicit Risk Advisory**: Appends an explicit risk advisory to the ticket completion record and summary, highlighting that Stage 2 adversarial review was bypassed due to dispatch timeout / quota exhaustion and the implementation relies exclusively on Stage 1 builder verification and primary terminal double-verification.
   - **Direct Advancement**: The Pipeline Coordinator advances directly to the Stage 3 Double-Verification Gate in the primary terminal (`./scripts/verify-build.sh` or targeted test command) without deadlocking the pipeline.
   - **Anti-Thrash & Model Invariants**: The Pipeline Coordinator executes without infinite retry loops or looping retries, and strictly operates without downgrading to low-reasoning models.

### Step 4: Milestone 3 Notification & Double-Verification Gate ([GATE-01])

Once worker execution has cleared either the **Fast Path** (clean leaf ticket with 100% deep verification, bypassing review), the **Escalation Path** (Stage 2 active improvement worker completed in-place remediation), or **Fail-Safe Escalation Degradation** (`ESCALATION_BYPASSED_TIMEOUT` when Stage 2 active review encounters timeout or quota exhaustion), the primary orchestrator prepares to finalize the ticket through the Double-Verification Gate.

- **Coordinator Continuation Mandate & Pipeline Coordinator Exclusivity**: Receiving `send_message` from a worker subagent (Stage 1 or Stage 2) is an intermediate milestone, NOT a termination trigger. The primary Pipeline Coordinator is **strictly prohibited from concluding its turn upon receiving `send_message`**. The coordinator MUST proceed to execute physical double-verification in the primary session and advance directly to Step 5 commit creation and `resolve-ticket.sh`.

1. **Emit Milestone 3 Notification ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   Output exactly one concise, single-line blockquote notification to the chat:
   ```markdown
   > 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary session...
   ```
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"Now running double verification..."*, *"Here is the current status..."*) are strictly prohibited. The notification must consist exclusively of the single blockquote line before executing the physical verification command.

2. **Execute Targeted Seam Double-Verification Command ([GATE-01])**:
   To enforce the **Anti-False-Green Invariant** and eliminate subagent hallucination risk without polluting the primary context window with whole-repo test outputs, the primary orchestrator MUST independently execute targeted test commands isolating the ticket seam combined with a TypeScript compiler check in the primary terminal session:
   ```bash
   tsc --noEmit && npm test -- <targeted-test-file>
   ```
   *(or `./scripts/verify-build.sh` or targeted test runner command like `pytest <test-file> -k "<scenario-tag>"` / `python3 -m unittest <test-file> -k "<scenario-tag>"` based on project repository conventions).*
   - **Targeted Seam Isolation**: Keep verification scoped strictly to the ticket seam to protect context tokens. Full repository-wide regression suites are deferred to pull request creation.

3. **Bounded Verification Output Invariant ([BND-01], [BND-02], [ADR 0031](../../docs/adr/0031-three-tier-swarm-and-ephemeral-context-hygiene.md))**:
   - **Compressed Summary on Clean Exit Code 0 ([BND-01])**: When double-verification commands exit with code 0, the coordinator emits only a concise summary notification indicating test counts and clean exit status to the chat transcript, and does NOT dump hundreds of lines of passing test traces into the primary context.
   - **Verbose Diagnostic Restriction to Failures ([BND-02])**: When any double-verification command fails with non-zero exit status, the coordinator prints the relevant error diagnostics, stack traces, and failing assertions to the chat transcript to facilitate immediate root-cause diagnosis.

4. **Verify Terminal Output as Ground Truth**:
   - The orchestrator must verify exit code 0 before updating ticket status to resolved or proceeding to commit creation.
   - The command must exit with status code 0 and zero diagnostic warnings.
   - **Prohibition of Premature Victory**: Verbal declarations of success without recent, verifiable tool execution output in the primary session are treated as hallucinations.
   - If the verification fails, do NOT declare completion or update ticket status to resolved. Diagnose the failure, dispatch a targeted fix, or escalate to the operator if an architectural contradiction is detected.

5. **Coordinator Commit Authority on Verified Slices ([ORCH-03])**:
   - Intermediate subagents (`spec-implementer` and active improvement workers) executing in `Workspace: "inherit"` are intermediate workers strictly barred from creating intermediate git commits on HEAD ([PRUNE-01]). All code and test edits remain staged or in the working tree without committing.
   - Upon successful Double-Verification exit code 0 in the primary session, the **Pipeline Coordinator** holds exclusive authority to create the single verified slice git commit on HEAD before advancing to Step 5:
     ```bash
     git commit -m "feat(<scope>): <concise description of verified slice>"
     ```
   - Concentrating git commit authority exclusively in the Pipeline Coordinator in Stage 4 guarantees that HEAD contains a verified, cleanly committed slice before advancing to Step 5 ticket-level resolution (`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> || .agents/plugins/agy-matt/scripts/resolve-ticket.sh <ticket-id> <commit-sha>`).

### Step 5: Completion Artifact & Branch Commit

1. **Commit Verified Changes (Coordinator Commit Authority [ORCH-03])**:
   Commit the verified changes to the current branch if not already committed at the conclusion of Step 4:
   ```bash
   git commit -m "feat(<scope>): <concise description of verified slice>"
   ```
   *Note*: `.scratch/` is intentionally git-ignored for local issue tracking and scratch work; do not attempt to stage `.scratch/` files. Only stage tracked repository code, tests, and configurations.
2. **Runbook Resolution Command Mandate in Implementation Flow (`resolve-ticket.sh`) ([RUN-01], [RUN-02], [LIFE-02], [GATE-01], [IDEMP-01], [SYNC-01])**:
   Immediately after the Stage 3 Double-Verification Gate exits with code 0 and the slice git commit is created, `/implement` MUST resolve the ticket on disk by executing the resilient script resolution command cascade as a single command before rendering the completion artifact:
   ```bash
   [ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> || .agents/plugins/agy-matt/scripts/resolve-ticket.sh <ticket-id> <commit-sha>
   ```
   - **Mandatory Single-Step Resilient Resolution Command ([RUN-01])**: GIVEN a worker session reaching Step 5 after passing Double-Verification Gate and creating the slice git commit, WHEN the agent executes the ticket resolution procedure, THEN the agent executes the resilient script resolution command (`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> || .agents/plugins/agy-matt/scripts/resolve-ticket.sh <ticket-id> <commit-sha>`), AND the resolution command executes successfully with exit code 0 regardless of whether the workspace is the plugin root or a consumer workspace (eliminating Exit Code 127 in consumer workspaces), AND the agent does NOT perform separate manual edits to ticket files in `.scratch/`, AND the agent does NOT invoke ConnectRPC or background signaling daemons (`agentapi_client.py`).
   - **Stage-Gated Ticket Resolution Clearance and State Teardown ([RUN-02])**: GIVEN a worker session executing `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`, WHEN the script resolves the ticket, THEN it verifies that `execution-state.json` exists and records `activeStage: "STAGE_5_COMMIT_AND_RESOLVE"`, AND it marks `5_commit_and_resolve: "COMPLETED"` in `execution-state.json`, AND it preserves the completed execution record on disk for auditability.
   - **Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Primary worker sessions and subagents are **strictly prohibited** from updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh` during Stage 1 or Stage 2 before the Double-Verification Gate (Step 4) exits with code 0. Subagents report stage completion (`stage_status: "BUILDER_GREEN"`) without ticket-level resolution status. The Pipeline Coordinator holds exclusive authority over Stage 3 Double-Verification, commit creation, and Step 5 `resolve-ticket.sh` execution. Ticket-level resolution and state clearance are strictly stage-gated to Step 5.
   - **Commit-Based Idempotency & Duplicate Dispatch Prevention ([IDEMP-01])**: When `./scripts/resolve-ticket.sh` evaluates a resolution request, it inspects `session.json` to determine whether the exact `commit-sha` is already recorded in `reviewedCommits`. If already recorded, it outputs an idempotent confirmation message with exit code 0. If not yet recorded, it updates on-disk ticket status to `Status: resolved`, records the commit SHA in `session.json`, updates `execution-state.json`, and records completed state even if the ticket file on disk was already marked resolved.
   - **Autonomous On-Disk Resolution ([LIFE-02])**: The helper validates inputs, updates the ticket metadata to `Status: resolved` (e.g. `**Status:** resolved`), and atomically updates its on-disk status to `Status: resolved` on the ticket file (`.scratch/<feature-slug>/issues/<NN>-*.md`) before rendering the completion artifact.
   - **DAG Completion Evaluation & Review Phase Transition**: The helper evaluates DAG completion. If all tickets in the DAG reach `Status: resolved`, it updates `session.json` (`activePhase: "code-review"`, records the commit), celebrating the 100% complete milestone and directing the operator to the Structured Session Brief for `/code-review`.
   - **Macro Phase Synchronization ([SYNC-01])**: Micro-level ticket files in `.scratch/<feature-slug>/issues/*.md` remain locked at `Status: resolved` without mass status mutations during post-implementation review phases (`code-review`, `security-audit`, `pr`, `fix`). Macro feature progression is coordinated exclusively via `activePhase` in `.scratch/<feature-slug>/session.json` ([SYNC-01]).
3. **Render Completion Artifact**:
   Render the [Completion Artifact](./resources/completion-artifact-template.md) for the user, detailing the verified criteria, 3-tier verification record, double-verification status, and on-disk ticket resolution status.
4. **Phase Boundary Transition (Terminal Hand-off & Session Conclusion) & Single-Ticket Termination Invariant ([RUN-03], [TERM-01], [TERM-02])**:
   - **Single-Ticket Termination Invariant & Anti-Frontier-Draining ([TERM-01], [TERM-02])**:
     - Execution under `/implement <ticket-ref>` is strictly bounded to the assigned ticket.
     - Upon rendering the completion artifact with the handoff command for the next unblocked ticket, the orchestrator MUST immediately conclude its turn (**Recommend-and-Stop**) without invoking further tools or subagents.
     - The orchestrator is **strictly barred from recalculating the DAG frontier or claiming downstream tickets in the same session**.
     - Autonomous DAG frontier recalculation and multi-ticket worker dispatch is exclusively permitted under `/implement-spec` ([TERM-02]); single-ticket execution under `/implement` categorically rejects draining the frontier.
   - **Terminal Hand-off Guidance & Session Conclusion (Report-Back Instruction) ([RUN-03], [BAN-01], [SUMM-01], [SUMM-02])**:
     - GIVEN an implementation ticket successfully resolved on disk via `resolve-ticket.sh`, WHEN the agent renders the completion response in the worker session, THEN the agent emits a concise completion summary adhering strictly to the Lean 3-Line Summary format ([SUMM-01]) confirming on-disk update of `.scratch/<feature-slug>/task-graph.md` with zero Brain UI Artifact mirroring ([BAN-01]) (Dual-Layer Task Graph Cockpit updated: Layer 1 progress counter advanced and Layer 2 verified commit recorded), AND the agent outputs the next unblocked frontier ticket command (`/implement <next-ticket>`) or review phase recommendation (`/code-review`), AND the agent adheres to the strict prohibition of transcript diagram dumps (zero raw Markdown tables or Mermaid graphs dumped into chat transcripts) ([SUMM-02]), AND the agent does NOT output any claim of dispatching cross-conversation signals to Command Center, AND the agent terminates its turn immediately following Recommend-and-Stop discipline.
     - **When all tickets in DAG are resolved**: Direct the developer to downstream review phases:
       > *"🎉 All tickets in the feature DAG are resolved (100% complete)! Confirmed on-disk update of `.scratch/<feature-slug>/task-graph.md` (Phase 4 ✅ completed, Phase 5 🟡 in-progress). Conclude turn immediately following Recommend-and-Stop discipline, or proceed directly to `/code-review` / `/pr`."*
     - **When unblocked frontier tickets remain**: Inform the developer of the completed ticket, confirm on-disk cockpit update, and advise returning to the Command Center session (or emit the clean 1-line execution command with ticket title above code block):
       > *"✅ Ticket `<NN>` completed and verified on disk (`<sha>`). Confirmed on-disk update of `.scratch/<feature-slug>/task-graph.md` (Phase 4 counter incremented). Conclude turn immediately following Recommend-and-Stop discipline. Return to the Command Center session, or execute the next unblocked frontier ticket: `/implement .scratch/<feature-slug>/issues/<next-ticket>.md`."*
   - **No Downstream Prompt Generation**: Do NOT attempt to generate downstream ticket prompts, verbose multi-line breakdown blocks, redundant status summaries, or unstructured ticket prompts from within this session. Any emitted `/implement` execution command MUST strictly label the ticket title above a dedicated single-line markdown code block. All overarching multi-frontier calculations and full visual DAG dashboards reside exclusively in the Command Center session. This preserves context window hygiene and ensures all subsequent prompts are synthesized by the Command Center agent holding complete architectural inception context.

---

## Common Rationalizations

When executing assigned tickets, models and agents frequently rationalize shortcuts that compromise system integrity. Recognize these rationalizations and reject them:

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"I'll use `as any` temporarily to unblock implementation and fix types later."* | **Zero tolerance on `any`.** Temporary `any` annotations are forgotten debt. Use `unknown` with runtime type narrowing, schema parsing, or generic constraints immediately. |
| *"The plan in the spec is sub-optimal; I should redesign the architecture now."* | **The plan is sealed.** `/implement` exists to deliver settled decisions. Reopening architectural debates mid-ticket destabilizes multi-ticket DAG execution. Deliver the agreed seam or report a blocker. |
| *"Running compiler checks after every change is slow; I'll run `tsc` at the end."* | **Compound error cascade.** Delaying compiler checks accumulates compounding type mismatches that become exponentially harder to isolate. Check types frequently (`tsc --noEmit`). |
| *"This ticket touches sensitive security boundaries, but it is minor so we can skip the code review."* | **Escalated review on risk boundaries is mandatory.** Two-axis review on attack surfaces ensures both Standards and Spec conformance. |
| *"I don't need to run the full test suite since my new test passes."* | **Cross-module regression risk.** Local green does not guarantee global green. Always verify the full test suite before committing changes to the branch. |
| *"I should ask the operator which API return shape or component style they prefer before writing code."* | **Empirical Question Gate.** Strictly prohibited from using `ask_question` for observable technical forks. Resolve empirical ambiguity through rapid prototyping (`/prototype`), test spikes, or benchmarks. Reserve user questioning solely for genuine business/product preferences. |
| *"I can just leave obsolete wrappers and dead code in place while adding new module layers to save time."* | **Subtract-Before-Add Invariant.** Never pile new abstractions over dead code. When executing a `[PRUNE]` or refactoring ticket, eliminating unreferenced exports and obsolete wrappers first prevents cognitive bloat, eliminates downstream confusion, and ensures a clean, verifiable baseline. |
| *"I can invent my own unit test cases rather than binding directly to the Given/When/Then scenarios in the spec."* | **Direct Scenario Binding.** Specification scenarios represent negotiated behavioral contracts. Inventing disconnected unit tests leaves public seam guarantees unverified and causes spec drift. Bind each scenario 1:1 to a failing behavior test first. |
| *"Since the Stage 1 builder reported green, I can skip Stage 2 review and commit immediately even though there are unverified warnings."* | **Adaptive review escalation is mandatory.** While clean leaf tickets bypass Stage 2 review, tickets with unverified warnings, fragile mocks, or attack surface changes must be escalated to the Stage 2 active improvement worker before commit. |
| *"I don't need to run the double-verification terminal command myself if the subagents reported passing tests."* | **Anti-False-Green Invariant & Double-Verification Gate.** Subagents may run in stubs or report false greens. The primary orchestrator must physically execute `./scripts/verify-build.sh` in the primary session and observe exit code 0. |
| *"I'll just write the code directly in this primary session instead of dispatching a subagent because it feels faster."* | **Anti-Monolithic Invariant.** Implementing code directly in the primary session floods the context window with raw traces and file edits, triggering rolling window amnesia. Always delegate to `spec-implementer` unless the user explicitly passed `--direct`. |
| *"The subagent failed twice; I'll let it retry in a loop until it passes."* | **Circuit Breaker Protocol.** 2 consecutive failing cycles means the fundamental premise or seam is flawed. Halt, attack the premise, and report the diagnostic to the developer. |
| *"I should announce that I'm dispatching the subagent before calling the tool, and then send an update once started."* | **Single-Notification Stream Invariant ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md)).** Emitting pre-call chat announcements produces duplicate bubbles and UI stutter. Turn 1 executes silently, relying on Antigravity's native background task card, followed by strictly one verified milestone blockquote in Turn 2. Conversational preambles are strictly banned. |
| *"I should run the tests or check the compiler in the primary session before dispatching the subagent to see if the baseline passes."* | **Zero Primary Session Pre-Execution Invariant ([PRE-01]).** Running test runners, compilers, or build scripts in the primary session before dispatch pollutes the context window with heavy terminal traces and wastes orchestrator budget. All test execution across Red, Green, and Refactor phases belongs strictly in the background subagent. |
| *"I should inspect multiple source files and grep the codebase in the primary session to prepare a deeper prompt."* | **Bounded Pre-Flight File Reading & Fast Turn Dispatch ([PRE-02]).** The primary orchestrator is restricted to reading at most two files (the ticket Markdown and the anchored spec section) and must invoke `invoke_subagent` on Turn 1 or Turn 2. The background worker in `Workspace: "inherit"` performs deep code exploration. |
| *"Now that this ticket is done and unblocks downstream tickets, I should just recalculate the DAG frontier and implement the next ticket in this same session."* | **Single-Ticket Termination Invariant & Anti-Frontier-Draining ([TERM-01], [TERM-02]).** Execution under `/implement` is strictly bounded to the assigned ticket. Recalculating the DAG frontier and claiming downstream tickets in the same session is categorically forbidden; multi-ticket frontier draining is exclusively reserved for `/implement-spec`. Conclude its turn immediately (Recommend-and-Stop) with the next-ticket handoff command. |
| *"I can mark the ticket resolved or run `resolve-ticket.sh` as soon as the Stage 1 builder reports green."* | **Stage-Gated Single-Dispatch Invariant ([GATE-01]).** Subagents and intermediate stages are intermediate workers. Premature disk resolution corrupts the feature DAG before independent double-verification passes. Ticket resolution on disk is strictly reserved for Step 5 after Step 4 double-verification exits code 0. |
| *"Stage 2 review dispatch timed out or hit a quota limit; I'll retry in a loop or downgrade to a cheaper model (`flash`)."* | **Fail-Safe Escalation Degradation ([ESC-01], [ADR 0025](../../docs/adr/0025-dual-mode-improvement-worker-and-graceful-degradation.md)).** Looping retries or downgrading to low-reasoning models causes pipeline deadlocks or hallucinated reviews. Mark `ESCALATION_BYPASSED_TIMEOUT`, append an explicit risk advisory to the ticket completion summary, and advance directly to the Stage 3 Double-Verification Gate in the primary terminal. |

---

## Red Flags

Halt implementation immediately if any of these red flags are detected:

- Introducing `any`, double-casting (`as unknown as T`), or blind assertions to silence the TypeScript compiler.
- Unilaterally altering settled schemas, domain terms, or architectural patterns defined in `spec.md` or `GLOSSARY.md`.
- Failing to bind Given/When/Then specification scenarios into TDD Red-phase tests at the public seam, or inventing arbitrary disconnected test cases.
- Staging code without executing both the focused test command and the full project verification suite.
- Committing code while `tsc --noEmit` reports diagnostic warnings or compiler errors.
- Attempting to stage files inside `.scratch/` (ephemeral local state must remain git-ignored).
- Generating downstream ticket prompts or continuing to subsequent unassigned tickets prematurely.
- Invoking `ask_question` for technical, behavioral, or performance decisions that could be resolved empirically through prototyping or test execution.
- Introducing new abstractions, feature logic, or speculative wrappers during a `[PRUNE]` or `[SUBTRACT]` ticket before achieving a verified, green reduced baseline.
- Declaring ticket completion without physically executing `./scripts/verify-build.sh` or `tsc --noEmit && npm test` with exit code 0 in the primary session (Double-Verification Gate).
- Implementing code directly in the primary session without the explicit `--direct` flag (Anti-Monolithic Invariant).
- Skipping the Stage 2 Active Improvement Worker when risk signals or unverified edge cases are detected, or treating Stage 2 as passive read-only commentary instead of in-place remediation.
- Looping retries or downgrading to low-reasoning models (`flash`) upon Stage 2 review dispatch timeout, rate limit, or token quota exhaustion instead of marking `ESCALATION_BYPASSED_TIMEOUT` and advancing to Stage 3 (violates Fail-Safe Escalation Degradation [ESC-01]).
- Allowing subagent retry loops after 2 consecutive failing test cycles instead of tripping the circuit breaker.
- Polling in a loop instead of relying on reactive wakeup via `send_message`.
- Emitting pre-call chat chatter or speculative progress text before tool execution, or adding conversational preambles to milestone blockquotes for Stage 1 (`🚀`), Stage 2 (`🔍`), or Stage 3 (`🛡️`) (violates the Single-Notification Stream Invariant).
- Calling `run_command` with terminal test runners, compilers, linters, or build scripts in the primary session prior to subagent dispatch (violates the Zero Primary Session Pre-Execution Invariant [PRE-01]).
- Reading more than two files (the ticket Markdown file and the anchored specification section) in the primary session before subagent dispatch, or delaying subagent dispatch beyond Turn 2 (violates Bounded Pre-Flight File Reading and Fast Turn Dispatch [PRE-02]).
- Recalculating the DAG frontier or autonomously claiming and executing downstream tickets after completing an assigned ticket in `/implement` (violates the Single-Ticket Termination Invariant and Anti-Frontier-Draining Invariant [TERM-01], [TERM-02]).
- Updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh` during Stage 1 or Stage 2 before the Double-Verification Gate exits code 0 (violates the Stage-Gated Single-Dispatch Invariant [GATE-01]).
- Reusing subagent conversation IDs across pipeline stages or sending review instructions via `send_message` to the Stage 1 subagent ID instead of spawning a brand-new subagent instance via `invoke_subagent` with a clean conversation ID and zero token history (violates Mandatory Ephemeral Worker Context & Session Isolation [EPHM-01], [EPHM-02]).
- Subagents declaring ticket completion (`status: "COMPLETED"`) or attempting to resolve tickets on disk instead of reporting stage completion (`stage_status: "BUILDER_GREEN"`).
- Dumping raw terminal test runner outputs, verbose compiler logs, or unconstrained conversational transcripts into Stage 2 handoff briefs instead of structured summaries within the Three-Tag Markdown enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`) (violates Three-Tag Worker Handoff Contract [TAG-01], [TAG-02]).
