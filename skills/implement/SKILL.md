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

Instead of running implementation and code review sequentially within a degrading monolithic chat session, `/implement` transitions the primary session into a **Pipeline Coordinator** (Single-Ticket Micro-Swarm): dispatching an isolated background builder subagent ([`agents/spec-implementer.md`](../../agents/spec-implementer.md) with `Workspace: "inherit"`), routing the staged slice to an adversarial active improvement worker ([`agents/code-reviewer.md`](../../agents/code-reviewer.md)), executing a physical Double-Verification Gate in the primary terminal, and delivering a clean, committed slice.

> **Operational Invariant: Never Reopen the Plan**
> When `/implement` is invoked, the planning phase is sealed. Do not interview the user, reopen settled architecture decisions, or propose alternative designs. Turn the upstream requirements into clean, committed, verified code.

> **Operational Invariant: The Stage-Gated Single-Dispatch Invariant ([GATE-01])**
> Intermediate workers (subagents in Stage 1, Stage 1A, Stage 1B, Stage 2) and primary worker sessions are **strictly prohibited from updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh`** before Step 4 (Double-Verification Gate) exits with code 0. Ticket-level resolution on disk and ConnectRPC signal dispatch are strictly stage-gated to Step 5, guaranteed to execute exactly once per ticket.

---

## When to Reach for `/implement`

| Work State | Action |
| :--- | :--- |
| **A ticket on the issue tracker** | **Run `/implement <NN>` (e.g. `/implement 01`) or `/implement <ticket_ref>`** |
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
        S_GATE -- "Pass (Concrete Contracts)" --> S_ZERO["Zero Primary Session Pre-Execution<br/>([PRE-01], [PRE-02])"]
        S_ZERO --> S_CHECK{"Direct Flag (--direct)?"}
        S_CHECK -- No --> CompCheck{"Complexity Assessment?<br/>(≥3 Given/When/Then scenarios, OR<br/>>2 architectural modules, OR<br/>--split flag)"}
    end

    subgraph DirectPath["Direct Execution Path"]
        S_CHECK -- Yes --> D1["Inline TDD Execution in Primary Session"]
    end

    subgraph StandardPipeline["Standard 2-Stage Pipeline (Tickets < 3 Scenarios)"]
        CompCheck -- "No (Lightweight)" --> M1["Milestone 1: Dispatch Stage 1 Builder Subagent"]
        M1 --> W1["spec-implementer (Workspace: inherit)"]
        W1 -->|send_message with Skeptical Report| M2["Milestone 2: Dispatch Stage 2 Improvement Worker"]
        M2 --> W2["code-reviewer (Workspace: inherit, Break-and-Fix)"]
    end

    subgraph DecomposedPipeline["Decomposed Red-Green Pipeline (Tickets ≥ 3 Scenarios)"]
        CompCheck -- "Yes (Complex)" --> M1A["Milestone 1A: Dispatch Stage 1A Red Worker"]
        M1A --> W1A["spec-implementer (Workspace: inherit, Test Builder)"]
        W1A -->|Red Report: Failing Test Proof| M1B["Milestone 1B: Dispatch Stage 1B Green Worker"]
        M1B --> W1B["spec-implementer (Workspace: inherit, Fresh Context Code Builder)"]
        W1B -->|Green Report: Passing Code Proof| M2
    end

    subgraph VerifyGate["Double-Verification Gate"]
        W2 -->|send_message with Clean Audit| M3["Milestone 3: Enter Double-Verification Gate"]
        D1 --> V1["Run ./scripts/verify-build.sh (Primary Session)"]
        M3 --> V1
        V1 --> V2{"Exit Code 0?"}
        V2 -- No --> V_ERR["Halt & Diagnose Failure"]
        V2 -- Yes --> S5["5. Completion Artifact & Git Commit"]
    end
```

---

## Step-by-Step Execution Guide

### Step 1: Intelligent Ticket Ingestion, Shorthand Resolution & Pre-Flight

1. **Intelligent Ticket Ingestion & Shorthand Resolution ([ING-01])**:
   - `/implement` supports minimal one-line invocations:
     - **Shorthand Syntax**: `/implement <NN>` (e.g. `/implement 01` or `/implement 2`). When invoked with a 1- or 2-digit number, `/implement` autonomously locates and reads `.scratch/<feature-slug>/issues/<NN>-*.md` (or the matching ticket file in the active feature directory) without prompting the user for the full file path.
     - **Explicit Path Syntax**: `/implement <ticket-path>` (e.g. `/implement .scratch/<feature-slug>/issues/01-prune.md` or `docs/tickets/`).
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
   - **Immediate Halt & Reject Protocol ([REJ-01])**:
     If any of the 4 execution contracts are missing or ambiguous, `/implement` MUST immediately HALT with a structured rejection diagnostic. The primary orchestrator is strictly prohibited from exploring the codebase, guessing missing parameters, running test runners, or spawning subagents. The rejection diagnostic explicitly identifies the violated contracts and instructs the operator to regenerate the ticket via `/to-tickets`.
   - **Clean Gate Clearance Protocol ([REJ-02])**:
     If all 4 execution contracts are present and concrete, the Pre-Flight Ticket Rejection Gate clears with exit status 0, and execution immediately proceeds to subagent dispatch.
4. **Autonomous Ticket Claiming Protocol ([LIFE-01])**:
   On Turn 1 (Ingestion & Pre-Flight), immediately once the Pre-Flight Ticket Rejection Gate clears with status 0, `/implement` MUST claim the ticket before dispatching background subagents. The primary orchestrator updates the ticket metadata to `Status: in-progress` (e.g. `**Status:** in-progress`) and immediately persists the update to the on-disk ticket file (`.scratch/<feature-slug>/issues/<NN>-*.md` or configured tracker path). Persisting the updated status to disk immediately ensures cross-session visibility: Command Center sessions and concurrent worker subagents immediately detect that the ticket is actively being worked on, preventing duplicate assignments and git branch collisions.
5. **Verify Branch Alignment**: Verify that you are working on the intended branch (`git branch --show-current`).
6. **Zero Primary Session Pre-Execution Invariant ([PRE-01], [PRE-02])**:
   Prior to dispatching background subagents, the primary orchestrator enforces strict pre-execution boundaries to preserve the primary context budget and prevent premature execution thrashing:
   - **Absolute Prohibition on Primary Session Test Runners ([PRE-01])**: The primary orchestrator is strictly barred from calling `run_command` with terminal test runners (e.g. `npm test`, `pytest`, `unittest`, `cargo test`, `go test`), compilers (`tsc`, `rustc`), linters, or build scripts (`./scripts/verify-build.sh`, `./scripts/verify-plugin-integrity.sh`) before subagent dispatch. All behavior test execution across the Red, Green, and Refactor phases is exclusively delegated to the background `spec-implementer` subagent (`Workspace: "inherit"`). The primary orchestrator only executes verification during Step 4 (Stage 3 Double-Verification Gate) after worker subagents complete.
   - **Bounded Pre-Flight File Reading ([PRE-02])**: File reading in the primary session prior to subagent dispatch is strictly restricted to at most two files:
     1. The assigned ticket Markdown file (`.scratch/<feature-slug>/issues/<NN>-*.md` or configured tracker path).
     2. The anchored specification section referenced in the ticket (`docs/specs/<domain>/spec.md#Lxx-Lyy` or `.scratch/<slug>/spec.md#Lxx-Lyy`).
     Exploring, grepping, or reading unreferenced source files, extra specifications, or directory trees prior to dispatch is strictly prohibited to prevent context window bloat and conversational trajectory degradation.
   - **Fast Turn Dispatch ([PRE-02])**: The primary orchestrator MUST execute `invoke_subagent` on Turn 1 (when ticket and spec are ingested immediately) or Turn 2 of the session. Speculative pre-flight probing, unprompted codebase scanning, or conversational preambles before dispatch are strictly banned.
   - **Settled Technical Forks**: Confirm that all technical, behavioral, and structural forks in the ticket are settled by runnable proof or verified specifications in upstream planning. Under the **Empirical Question Classification Invariant**, never prompt the operator via `ask_question` for observable technical choices.
7. **Dead-Code & Prune Verification (`[PRUNE]` / `[SUBTRACT]` Tickets)**: When executing a ticket designated with `[PRUNE]` or `[SUBTRACT]`:
   - Strictly scope changes to eliminating dead code, unreferenced exports, obsolete wrapper functions, and unused dependencies. Do NOT introduce new feature logic or speculative abstractions.
   - Verify dead code elimination: check that deleted exports, obsolete symbols, or pruned imports have zero active call sites across the codebase (`grep` or symbol references).
   - Prune obsolete or dead tests associated with deleted legacy wrappers, preserving test coverage for remaining active behavior.
   - Enforce the **Reduced Baseline Invariant**: verify that `tsc --noEmit` reports 0 errors and the existing test suite passes with 100% green exit code on the cleaner, reduced baseline before concluding the ticket (verified in the primary session strictly during Step 4 Double-Verification Gate; never execute compilers or test runners in the primary session prior to subagent dispatch).
8. **Autonomous Complexity Assessment & Execution Routing ([ORCH-01], [ORCH-02], [ORCH-03])**:
   Before initiating implementation, evaluate ticket complexity across 3 empirical dimensions:
   - **Scenario Count**: Does the ticket specify $\ge 3$ Given/When/Then acceptance scenarios?
   - **Architectural Scope**: Does the ticket touch $> 2$ distinct architectural modules or packages?
   - **Explicit Split Flag**: Was `/implement` invoked with the `--split` flag (e.g. `/implement <ticket-ref> --split`)?

   **Routing Decisions**:
   - **Direct Execution (`--direct`) ([ORCH-02])**: If the user explicitly provided the `--direct` flag (`/implement <ticket-ref> --direct`) for trivial 1-line maintenance, simple docstrings, or minor typos, execute the change directly within the primary session using strict TDD at the seam ([TDD Skill](../tdd/SKILL.md)), then jump to Step 4 (Double-Verification Gate). Background subagents are not spawned.
   - **Standard Micro-Swarm (Lightweight Tickets: <3 scenarios, $\le 2$ modules, no `--split`) ([ORCH-01])**: Transitions to the **Pipeline Coordinator** persona. Do NOT write implementation code directly in the primary session (**Anti-Monolithic Invariant**). Proceeds to Step 2 (Path A) to dispatch a single `spec-implementer` builder subagent (`Workspace: "inherit"`).
   - **Decomposed Red-Green Pipeline (Complex Tickets: $\ge 3$ scenarios, $>2$ modules, or `--split`) ([ORCH-03])**: The Pipeline Coordinator automatically decomposes Stage 1 into two decoupled micro-workers: Stage 1A (Red Worker / Test Builder) and Stage 1B (Green Worker / Code Builder). Proceeds to Step 2 (Path B) to guarantee a fresh context window for code implementation.

### Step 2: Milestone 1 Notifications & Stage 1 Builder Subagent Dispatch

Depending on the outcome of the Autonomous Complexity Assessment ([ORCH-03]), the Pipeline Coordinator executes either **Path A (Standard Single Builder)** or **Path B (Decomposed Red-Green Workers)**:

---

#### Path A: Standard Stage 1 Builder Subagent Dispatch (Lightweight Tickets: <3 Scenarios) ([ORCH-01])

1. **Single-Notification Stream Invariant & Silent Pre-Call Dispatch ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   - **Turn 1 (Silent Dispatch)**: Execute `invoke_subagent` silently without pre-call chat announcements, status chatter, or speculative progress text. Immediate UI feedback is provided exclusively by Antigravity's native background task card widget.
   - **Turn 2 (Post-Dispatch Milestone 1 Notification)**: Once `invoke_subagent` returns the confirmed subagent ID, emit exactly one concise, single-line blockquote notification to the chat:
     ```markdown
     > 🚀 **Stage 1 (Builder)**: Subagent `spec-implementer` active in background. Standing by for completion...
     ```
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have initiated Stage 1 of the implementation pipeline..."*, *"Here is the current status..."*) are strictly prohibited. The message must consist exclusively of the single blockquote line. Immediately conclude the turn in reactive standby.

2. **Autonomous Brief Construction & Dispatch ([ING-02])**:
   Autonomously construct the canonical 6-field **Structured Subagent Brief** internally from the extracted ticket metadata (`Context`, `Seam`, `Verification`, `Guardrails`) without prompting the operator for context strings, and dispatch the [`agents/spec-implementer.md`](../../agents/spec-implementer.md) subagent using `invoke_subagent` configured for fast local execution:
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

---

#### Path B: Decomposed Red-Green Micro-Worker Pipeline (Complex Tickets: $\ge 3$ Scenarios, $>2$ Modules, or `--split`) ([ORCH-03])

For complex tickets, the Pipeline Coordinator automatically decomposes Stage 1 into two decoupled micro-workers: Stage 1A (Red Worker) and Stage 1B (Green Worker). This guarantees that the implementation worker operates in a **fresh context window**, unencumbered by test-authoring history or large compiler dumps.

1. **Stage 1A: Test Builder (Red Worker) ([ORCH-03])**:
   - **Turn 1 (Silent Dispatch)**: Execute `invoke_subagent` silently without pre-call chat announcements.
   - **Turn 2 (Post-Dispatch Milestone 1A Notification)**: Once `invoke_subagent` returns the subagent ID, emit exactly one concise, single-line blockquote notification to chat:
     ```markdown
     > 🔴 **Stage 1A (Red Worker)**: Subagent `spec-implementer` active in background. Standing by for failing test proof...
     ```
     *No conversational preambles.* Conclude turn in reactive standby.
   - **Stage 1A Mandate & Structured Brief**:
     - **Subagent Role**: `"Red Worker / Test Builder (<ticket-id>)"` (`Workspace: "inherit"`).
     - Translates all Given/When/Then scenarios 1:1 into behavior-level test cases targeting the specified public architectural seam.
     - Runs targeted test execution (`[HYG-01]`, e.g. `npm test -- <test-file> -t "<tag>" --bail 1` or `pytest <test-file> -k "<tag>" --maxfail=1`).
     - **False Red Ban**: If the newly written test passes with exit code 0 before code changes, it fails to assert unbuilt behavior. Refactor assertions until legitimate failure occurs.
     - **Termination Rule**: As soon as the test fails with exit code != 0 for the expected reason (e.g. missing implementation, function not defined, assertion mismatch), Stage 1A terminates immediately. Its lifetime is compact (<10k tokens).
     - **Structured Brief Schema**:
       ````markdown
       <role_and_objective>
       Act as Stage 1A Red Worker / Test Builder for ticket <ticket-id>. Author failing behavior-level tests strictly translating all Given/When/Then scenarios at the specified public architectural seam, confirm test failure with exit code != 0, and terminate immediately.
       </role_and_objective>

       <context_pointers>
       - Ticket: <ticket-path>
       - Spec Section: docs/specs/<domain>/spec.md#Lxx-Lyy (or .scratch/<slug>/spec.md)
       - ADRs: docs/adr/0014-single-ticket-micro-swarm-orchestration.md, docs/adr/0017-swarm-ux-and-single-notification-stream.md, docs/adr/0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md
       - Seam: <tested-architectural-boundary>
       </context_pointers>

       <architectural_seam>
       Target module public API or entrypoint specified in ticket execution notes. Test strictly at the highest public boundary; do not test private/internal helpers.
       </architectural_seam>

       <verification_gate>
       Targeted test command ([HYG-01]): `<targeted-test-command>`. Expected result: exit code != 0 (failing assertion proving unbuilt behavior).
       </verification_gate>

       <strict_guardrails>
       - Zero production code implementation: Do NOT write the fix or feature logic.
       - 1:1 Scenario Binding: Every scenario tagged in the ticket MUST map 1:1 to an automated behavior test.
       - False Red Ban: If the test passes with exit code 0 before code changes, refactor assertions until legitimate failure occurs.
       - Terminal Output Hygiene: Run targeted test commands only; do not run full suite.
       - Termination Rule: As soon as the test fails for the expected reason with exit code != 0, terminate immediately.
       - Host execution protocol: Run terminal commands with `BypassSandbox: true`.
       </strict_guardrails>

       <completion_protocol>
       Report back via send_message with the Stage 1A Red Report:
       ### Stage 1A Red Report
       - **Test File**: `<path-to-test-file>`
       - **Scenarios Bound**: `[SCENARIO-01]`, `[SCENARIO-02]`, `[SCENARIO-03]`
       - **Failing Command**: `<targeted-test-command>`
       - **Exit Code**: 1 (Expected Test Failure)
       - **Failure Assertion**: `<failing-assertion-trace>`
       </completion_protocol>
       ````

2. **Stage 1B: Code Builder (Green Worker) ([ORCH-03])**:
   - **Turn 1 (Silent Dispatch with Fresh Context Window)**: Upon receiving Stage 1A's Red Report, the Pipeline Coordinator dispatches a brand new `spec-implementer` subagent with an entirely fresh context window. The green worker is shielded from all prior test-authoring back-and-forth.
   - **Turn 2 (Post-Dispatch Milestone 1B Notification)**: Once `invoke_subagent` returns the subagent ID, emit exactly one concise, single-line blockquote notification to chat:
     ```markdown
     > 🟢 **Stage 1B (Green Worker)**: Subagent `spec-implementer` active in background. Standing by for implementation...
     ```
     *No conversational preambles.* Conclude turn in reactive standby.
   - **Stage 1B Mandate & Structured Brief**:
     - **Subagent Role**: `"Green Worker / Code Builder (<ticket-id>)"` (`Workspace: "inherit"`).
     - Subagent Brief contains the ticket context pointer, target architectural seam, and the path to the newly written failing test file from Stage 1A.
     - Implements the minimal production code necessary to satisfy the failing tests at the seam.
     - Iterates with targeted test execution (`[HYG-01]`) and bounded file inspection (`[HYG-02]`) until all tests pass and `tsc --noEmit` reports 0 errors with zero `any`.
     - Completes and reports back via `send_message` adhering to the Skeptical Reporting Protocol (Skepticism Disclaimer and 3-Tier Verification Record).
     - **Structured Brief Schema**:
       ````markdown
       <role_and_objective>
       Act as Stage 1B Green Worker / Code Builder for ticket <ticket-id>. In a fresh context window, implement minimal production code to satisfy the newly authored failing test from Stage 1A until all tests pass and compiler checks exit code 0 with zero `any`.
       </role_and_objective>

       <context_pointers>
       - Ticket: <ticket-path>
       - Spec Section: docs/specs/<domain>/spec.md#Lxx-Lyy (or .scratch/<slug>/spec.md)
       - ADRs: docs/adr/0014-single-ticket-micro-swarm-orchestration.md, docs/adr/0017-swarm-ux-and-single-notification-stream.md, docs/adr/0018-hierarchical-subagent-orchestration-and-worker-context-hygiene.md
       - Seam: <tested-architectural-boundary>
       - Failing Test File (from Stage 1A): <path-to-failing-test-file>
       </context_pointers>

       <architectural_seam>
       Target module public API or handler specified in ticket execution notes. Satisfy the behavior tests at the highest public boundary.
       </architectural_seam>

       <verification_gate>
       Targeted test command ([HYG-01]): `<targeted-test-command>` and `./scripts/verify-build.sh` (or `tsc --noEmit && npm test`). Exit code 0 required.
       </verification_gate>

       <strict_guardrails>
       - Zero tolerance on `any` and blind type assertions (`as TargetType`).
       - Do NOT rewrite or weaken Stage 1A's behavior tests.
       - Minimal Implementation: Write only the code required to satisfy the public seam contract.
       - Terminal output hygiene: observe [HYG-01] (targeted test runs) and [HYG-02] (line-bounded file inspection).
       - Host execution protocol: Run terminal commands with `BypassSandbox: true`.
       </strict_guardrails>

       <completion_protocol>
       Report back via send_message adhering strictly to the Skeptical Reporting Protocol. Include the mandatory Skepticism Disclaimer and 3-Tier Verification Record (Deep, Shallow, Unverified).
       </completion_protocol>
       ````
   - Once Stage 1B reports green, execution advances immediately to Step 3 (Stage 2 Active Improvement Worker).

### Step 3: Milestone 2 Notification & Stage 2 Active Improvement Worker Dispatch

1. **Single-Notification Stream Invariant & Silent Pre-Call Dispatch ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   - **Turn 1 (Silent Dispatch)**: Execute `invoke_subagent` silently without pre-call chat announcements, status chatter, or speculative progress text.
   - **Turn 2 (Post-Dispatch Milestone 2 Notification)**: Once `invoke_subagent` returns the confirmed subagent ID, emit exactly one concise, single-line blockquote notification to the chat:
     ```markdown
     > 🔍 **Stage 2 (Improvement)**: Subagent `code-reviewer` active in background. Standing by for audit...
     ```
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"I have dispatched Stage 2..."*, *"Here is the current status..."*) are strictly prohibited. The message must consist exclusively of the single blockquote line. Immediately conclude the turn in reactive standby.

2. **Dispatch Active Improvement Worker**:
   Rather than a passive, read-only review, dispatch [`agents/code-reviewer.md`](../../agents/code-reviewer.md) as an **Active Improvement Worker**:
   - **`TypeName`**: `"self"` (or `"code-reviewer"`)
   - **`Role`**: `"Active Improvement Worker (<ticket-id>)"`
   - **`Workspace`**: `"inherit"` (Executes directly in the active workspace to patch issues in-place)
   - **`Prompt`**: Formatted with the Structured Subagent Brief containing `<original_task>` and `<prior_attempt>`:

     ````markdown
     <role_and_objective>
     Act as an Active Improvement Worker for ticket <ticket-id>. Understand independently, break the prior attempt, patch defects and code smells in-place on the active workspace, and re-verify the test suite.
     </role_and_objective>

     <original_task>
     - Ticket: <ticket-path>
     - Acceptance Criteria: <criteria-summary>
     - Public Seam: <architectural-seam>
     </original_task>

     <prior_attempt>
     - Builder Report & 3-Tier Verification Record: <builder-summary>
     - Staged Changes: Inspect git diff in the workspace
     </prior_attempt>

     <adversarial_mandate>
     1. Understand independently: Comprehend the required public seam behavior without assuming the Stage 1 implementation is correct.
     2. Break the prior attempt: Actively test hypotheses to find edge-case failures, unhandled error conditions, type flaws (`any`, loose casts), or Fowler code smells (especially Smell #13 Obvious Comments).
     3. Fix in-place: Directly modify code, tests, and types in-place on the active workspace (Workspace: "inherit").
     4. Re-verify: Re-execute the test suite and compiler checks (`./scripts/verify-build.sh` or `tsc --noEmit && npm test`) to confirm green exit status before reporting back.
     </adversarial_mandate>

     <completion_protocol>
     Report via send_message: clean review verdict, list of in-place fixes or enhancements made, and final verification status.
     </completion_protocol>
     ````

3. **Receive Improvement Report**:
   The improvement worker patches any minor defects, smell violations, or unverified edge cases in-place, verifies the build, and reports back via `send_message`. The primary session wakes up reactively.

### Step 4: Milestone 3 Notification & Double-Verification Gate

1. **Emit Milestone 3 Notification ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
   Output exactly one concise, single-line blockquote notification to the chat:
   ```markdown
   > 🛡️ **Stage 3 (Verification Gate)**: Running physical double-verification in primary session...
   ```
   - **Absolute Ban on Conversational Preambles**: Conversational introductions, polite status narration, and conversational preambles (e.g., *"Now running double verification..."*, *"Here is the current status..."*) are strictly prohibited. The notification must consist exclusively of the single blockquote line before executing the physical verification command.
2. **Execute Physical Double-Verification Command**:
   To enforce the **Anti-False-Green Invariant** and eliminate subagent hallucination risk, the primary orchestrator MUST independently execute the physical verification command in the primary terminal session:
   ```bash
   ./scripts/verify-build.sh
   ```
   *(or `tsc --noEmit && npm test` depending on project structure).*
3. **Verify Terminal Output as Ground Truth**:
   - The command must exit with status code 0 and zero diagnostic warnings.
   - **Prohibition of Premature Victory**: Verbal declarations of success without recent, verifiable tool execution output in the primary session are treated as hallucinations.
   - If the verification fails, do NOT declare completion. Diagnose the failure, dispatch a targeted fix, or escalate to the operator if an architectural contradiction is detected.

### Step 5: Completion Artifact & Branch Commit

1. **Commit Verified Changes**:
   Commit the verified changes to the current branch:
   ```bash
   git commit -m "feat(<scope>): <concise description of verified slice>"
   ```
   *Note*: `.scratch/` is intentionally git-ignored for local issue tracking and scratch work; do not attempt to stage `.scratch/` files. Only stage tracked repository code, tests, and configurations.
2. **Unified Ticket Resolution Mandate (`./scripts/resolve-ticket.sh`) ([RUN-01], [LIFE-02], [SUPP-01], [SIG-01], [GATE-01], [IDEMP-01])**:
   Immediately after the Stage 3 Double-Verification Gate exits with code 0 and the slice git commit is created, `/implement` MUST resolve the ticket on disk by executing `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` as a single command before rendering the completion artifact:
   ```bash
   ./scripts/resolve-ticket.sh <ticket-id> <commit-sha>
   ```
   - **Stage-Gated Single-Dispatch Invariant ([GATE-01])**: Primary worker sessions and subagents are **strictly prohibited** from updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh` during Stage 1, Stage 1A, Stage 1B, or Stage 2 before the Double-Verification Gate (Step 4) exits with code 0. Subagents report stage completion (`stage_status: "BUILDER_GREEN"`) without ticket-level resolution status. Ticket-level resolution and ConnectRPC signal dispatch are strictly stage-gated to Step 5.
   - **Idempotent Resolution & Duplicate Dispatch Prevention ([IDEMP-01])**: When `./scripts/resolve-ticket.sh` evaluates a ticket that is already marked `Status: resolved` on disk, it detects the existing resolution, records verified commits in `session.json` if needed, prevents redundant ConnectRPC completion signals to the Command Center, and outputs an idempotent confirmation message with exit code 0.
   - **Mandatory Single-Step Resolution Command ([RUN-01])**: The agent executes `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` as a single unified command, and MUST NOT perform separate manual edits to ticket markdown files or manual `agentapi_client.py send` calls.
   - **Autonomous On-Disk Resolution ([LIFE-02])**: The helper validates inputs, updates the ticket metadata to `Status: resolved` (e.g. `**Status:** resolved`), and atomically updates its on-disk status to `Status: resolved` on the ticket file (`.scratch/<feature-slug>/issues/<NN>-*.md`) before rendering the completion artifact.
   - **Last-Ticket Signal Suppression Invariant ([SUPP-01])**: The helper evaluates DAG completion. If all tickets in the DAG reach `Status: resolved`, it updates `session.json` (`activePhase: "code-review"`, records the commit) and autonomously suppresses ConnectRPC signal dispatch, preserving the Command Center in a dormant state while directing the developer directly to `/code-review` or `/pr`.
   - **ConnectRPC Cross-Conversation Signal Dispatch ([SIG-01])**: If uncompleted downstream tickets remain in the DAG, the helper reads `commandCenterConversationId` from `.scratch/<feature-slug>/session.json`, records the slice commit SHA, and dispatches the asynchronous completion notification via `agentapi_client.py send` to wake the Command Center autonomously:
     ```bash
     python3 /home/agyuser/.gemini/config/skills/agentapi-orchestration/scripts/agentapi_client.py send \
       <commandCenterConversationId> \
       "Ticket <NN> has been resolved and committed (commit: <commit-sha>). Status: resolved. Please re-scan disk, update the Task Dashboard, and emit the next frontier handoff command."
     ```
   - **Graceful Degradation Fallback ([SIG-02])**: If the session anchor is missing, or the ConnectRPC call encounters an unreachable language server, the helper catches the error, leaves on-disk resolution intact, and exits cleanly with instructions to report completion manually without crashing.
3. **Render Completion Artifact**:
   Render the [Completion Artifact](./resources/completion-artifact-template.md) for the user, detailing the verified criteria, 3-tier verification record, double-verification status, and signal dispatch status.
4. **Phase Boundary Transition (Report-Back Hygiene) & Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**:
   - **Single-Ticket Termination Invariant & Anti-Frontier-Draining ([TERM-01], [TERM-02])**:
     - Execution under `/implement <ticket-ref>` is strictly bounded to the assigned ticket.
     - Upon rendering the completion artifact with the handoff command for the next unblocked ticket, the orchestrator MUST immediately conclude its turn (**Recommend-and-Stop**) without invoking further tools or subagents.
     - The orchestrator is **strictly barred from recalculating the DAG frontier or claiming downstream tickets in the same session**.
     - Autonomous DAG frontier recalculation and multi-ticket worker dispatch is exclusively permitted under `/implement-spec` ([TERM-02]); single-ticket execution under `/implement` categorically rejects draining the frontier.
   - **Report-Back Instruction**:
     - **When all tickets in DAG are resolved ([SUPP-01])**: Direct the developer to downstream review phases:
       > *"🎉 All tickets in the feature DAG are resolved (100% complete)! Return to your terminal or review workflow to run `/code-review` or `/pr`."*
     - **When signal dispatch succeeded ([SIG-01])**: Inform the developer that the completion signal was automatically dispatched to the Command Center:
       > *"✅ Ticket `<NN>` completed and verified. Cross-conversation completion signal dispatched to Command Center. Return to your Command Center session (`/to-tickets`) to inspect the updated Task Dashboard and receive the next frontier handoff."*
     - **When signal dispatch was skipped or degraded ([SIG-02])**: Instruct the developer to return to the **Command Center session** (the original `/to-tickets` conversation) and report completion manually:
       > *"⚠️ Ticket `<NN>` completed and verified on disk, but signal dispatch was skipped or unreachable. Return to your Command Center session (`/to-tickets`) and report: `Ticket <NN> completed` manually to proceed."*
   - **No Downstream Prompt Generation**: Do NOT attempt to generate downstream ticket prompts or `/code-review` prompts from within this session. This preserves context window hygiene and ensures all subsequent prompts are synthesized by the Command Center agent holding complete architectural inception context.

---

## Common Rationalizations

When executing assigned tickets, models and agents frequently rationalize shortcuts that compromise system integrity. Recognize these rationalizations and reject them:

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"I'll use `as any` temporarily to unblock implementation and fix types later."* | **Zero tolerance on `any`.** Temporary `any` annotations are forgotten debt. Use `unknown` with runtime type narrowing, schema parsing, or generic constraints immediately. |
| *"The plan in the spec is sub-optimal; I should redesign the architecture now."* | **The plan is sealed.** `/implement` exists to deliver settled decisions. Reopening architectural debates mid-ticket destabilizes multi-ticket DAG execution. Deliver the agreed seam or report a blocker. |
| *"Running compiler checks after every change is slow; I'll run `tsc` at the end."* | **Compound error cascade.** Delaying compiler checks accumulates compounding type mismatches that become exponentially harder to isolate. Check types frequently (`tsc --noEmit`). |
| *"This ticket is minor, so we can skip the two-axis code review."* | **Every commit requires review.** Two-axis review ensures both Standards and Spec conformance. Unreviewed changes silently introduce code smells and scope drift. |
| *"I don't need to run the full test suite since my new test passes."* | **Cross-module regression risk.** Local green does not guarantee global green. Always verify the full test suite before committing changes to the branch. |
| *"I should ask the operator which API return shape or component style they prefer before writing code."* | **Empirical Question Gate.** Strictly prohibited from using `ask_question` for observable technical forks. Resolve empirical ambiguity through rapid prototyping (`/prototype`), test spikes, or benchmarks. Reserve user questioning solely for genuine business/product preferences. |
| *"I can just leave obsolete wrappers and dead code in place while adding new module layers to save time."* | **Subtract-Before-Add Invariant.** Never pile new abstractions over dead code. When executing a `[PRUNE]` or refactoring ticket, eliminating unreferenced exports and obsolete wrappers first prevents cognitive bloat, eliminates downstream confusion, and ensures a clean, verifiable baseline. |
| *"I can invent my own unit test cases rather than binding directly to the Given/When/Then scenarios in the spec."* | **Direct Scenario Binding.** Specification scenarios represent negotiated behavioral contracts. Inventing disconnected unit tests leaves public seam guarantees unverified and causes spec drift. Bind each scenario 1:1 to a failing behavior test first. |
| *"Since the Stage 1 builder reported green, I can skip Stage 2 review and commit immediately."* | **Two-Stage Micro-Swarm is mandatory.** Self-reported green from a builder subagent harbors anchoring bias and untested edge cases. Stage 2 adversarial improvement worker catches blind spots, missing assertions, and Fowler smells before commit. |
| *"I don't need to run the double-verification terminal command myself if the subagents reported passing tests."* | **Anti-False-Green Invariant & Double-Verification Gate.** Subagents may run in stubs or report false greens. The primary orchestrator must physically execute `./scripts/verify-build.sh` in the primary session and observe exit code 0. |
| *"I'll just write the code directly in this primary session instead of dispatching a subagent because it feels faster."* | **Anti-Monolithic Invariant.** Implementing code directly in the primary session floods the context window with raw traces and file edits, triggering rolling window amnesia. Always delegate to `spec-implementer` unless the user explicitly passed `--direct`. |
| *"The subagent failed twice; I'll let it retry in a loop until it passes."* | **Circuit Breaker Protocol.** 2 consecutive failing cycles means the fundamental premise or seam is flawed. Halt, attack the premise, and report the diagnostic to the developer. |
| *"This ticket has 5 scenarios, but I'll just run a single builder worker to save time."* | **Hybrid Adaptive Pipeline Invariant ([ORCH-03]).** Complex tickets with $\ge 3$ scenarios exhaust single worker context windows, leading to rolling truncation and hallucination. Decomposing into Stage 1A (Red Worker) and Stage 1B (Green Worker) guarantees a fresh context for implementation. |
| *"I should announce that I'm dispatching the subagent before calling the tool, and then send an update once started."* | **Single-Notification Stream Invariant ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md)).** Emitting pre-call chat announcements produces duplicate bubbles and UI stutter. Turn 1 executes silently, relying on Antigravity's native background task card, followed by strictly one verified milestone blockquote in Turn 2. Conversational preambles are strictly banned. |
| *"I should run the tests or check the compiler in the primary session before dispatching the subagent to see if the baseline passes."* | **Zero Primary Session Pre-Execution Invariant ([PRE-01]).** Running test runners, compilers, or build scripts in the primary session before dispatch pollutes the context window with heavy terminal traces and wastes orchestrator budget. All test execution across Red, Green, and Refactor phases belongs strictly in the background subagent. |
| *"I should inspect multiple source files and grep the codebase in the primary session to prepare a deeper prompt."* | **Bounded Pre-Flight File Reading & Fast Turn Dispatch ([PRE-02]).** The primary orchestrator is restricted to reading at most two files (the ticket Markdown and the anchored spec section) and must invoke `invoke_subagent` on Turn 1 or Turn 2. The background worker in `Workspace: "inherit"` performs deep code exploration. |
| *"Now that this ticket is done and unblocks downstream tickets, I should just recalculate the DAG frontier and implement the next ticket in this same session."* | **Single-Ticket Termination Invariant & Anti-Frontier-Draining ([TERM-01], [TERM-02]).** Execution under `/implement` is strictly bounded to the assigned ticket. Recalculating the DAG frontier and claiming downstream tickets in the same session is categorically forbidden; multi-ticket frontier draining is exclusively reserved for `/implement-spec`. Conclude its turn immediately (Recommend-and-Stop) with the next-ticket handoff command. |
| *"I can mark the ticket resolved or run `resolve-ticket.sh` as soon as the Stage 1 builder reports green."* | **Stage-Gated Single-Dispatch Invariant ([GATE-01]).** Subagents and intermediate stages are intermediate workers. Premature disk resolution or signal dispatch wakes the Command Center before independent double-verification passes, corrupting the feature DAG. Ticket resolution and signal dispatch are strictly reserved for Step 5 after Step 4 double-verification exits code 0. |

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
- Skipping the Stage 2 Active Improvement Worker or treating Stage 2 as passive read-only commentary instead of in-place remediation.
- Skipping Autonomous Complexity Assessment or failing to decompose complex tickets ($\ge 3$ scenarios, $>2$ modules, or `--split`) into Stage 1A (Red Worker) and Stage 1B (Green Worker).
- Allowing subagent retry loops after 2 consecutive failing test cycles instead of tripping the circuit breaker.
- Polling in a loop instead of relying on reactive wakeup via `send_message`.
- Emitting pre-call chat chatter or speculative progress text before tool execution, or adding conversational preambles to milestone blockquotes for Stage 1A (`🔴`), Stage 1B (`🟢`), Stage 1 (`🚀`), Stage 2 (`🔍`), or Stage 3 (`🛡️`) (violates the Single-Notification Stream Invariant).
- Calling `run_command` with terminal test runners, compilers, linters, or build scripts in the primary session prior to subagent dispatch (violates the Zero Primary Session Pre-Execution Invariant [PRE-01]).
- Reading more than two files (the ticket Markdown file and the anchored specification section) in the primary session before subagent dispatch, or delaying subagent dispatch beyond Turn 2 (violates Bounded Pre-Flight File Reading and Fast Turn Dispatch [PRE-02]).
- Recalculating the DAG frontier or autonomously claiming and executing downstream tickets after completing an assigned ticket in `/implement` (violates the Single-Ticket Termination Invariant and Anti-Frontier-Draining Invariant [TERM-01], [TERM-02]).
- Updating ticket status to `resolved` on disk or invoking `./scripts/resolve-ticket.sh` during Stage 1, Stage 1A, Stage 1B, or Stage 2 before the Double-Verification Gate exits code 0 (violates the Stage-Gated Single-Dispatch Invariant [GATE-01]).
- Subagents declaring ticket completion (`status: "COMPLETED"`) or attempting to resolve tickets on disk instead of reporting stage completion (`stage_status: "BUILDER_GREEN"`).
