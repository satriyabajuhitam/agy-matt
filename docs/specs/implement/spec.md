# Spec: Single-Ticket Micro-Swarm Execution Engine

Domain: implement
Status: ready-for-agent

## Context & Motivation
In single-ticket implementations (`/implement`), execution previously operated in a monolithic single-agent thread. As test suites and iterative code editing expanded, raw terminal logs and tool outputs rapidly saturated LLM context windows, triggering Antigravity's rolling truncation warning ("This conversation grew too large..."). This resulted in amnesia of initial ticket acceptance criteria, subjective self-review bias, and instruction drift.

This specification introduces the **Single-Ticket Micro-Swarm Execution Engine**, directly imitating Antigravity's built-in `/boost` orchestration pattern. The primary session transitions into a lean Pipeline Coordinator that delegates heavy TDD execution to a background builder subagent (`spec-implementer`), subjects the staged diff to an adversarial Stage 2 improvement worker (`code-reviewer` in active mode), and locks final completion behind an empirical Double-Verification Gate.

## Requirements
### Requirement: Two-Stage Micro-Swarm Orchestration
The `/implement` execution engine SHALL operate as a Pipeline Coordinator, dynamically selecting between a fast Two-Stage Micro-Swarm for lightweight tickets and a Decomposed Red-Green Micro-Worker pipeline for complex tickets, while providing a direct execution escape hatch for trivial edits.

#### Scenario: [ORCH-01] Automatic micro-swarm delegation on single ticket invocation
- GIVEN a valid implementation ticket assigned to the agent
- WHEN the user invokes `/implement <ticket-ref>` without flags
- THEN the primary orchestrator transitions to the Pipeline Coordinator persona
- AND the orchestrator dispatches a `spec-implementer` subagent with `Workspace: "inherit"` to execute the TDD loop in the background
- AND the primary chat session context window remains free from raw test runner logs and intermediate file edits

#### Scenario: [ORCH-02] Single-turn direct execution escape hatch
- GIVEN a trivial ticket or 1-line maintenance task
- WHEN the user invokes `/implement <ticket-ref> --direct`
- THEN the primary agent executes the change directly within the primary session without spawning background subagents

#### Scenario: [ORCH-03] Adaptive Red-Green decomposition on complex tickets
- GIVEN an implementation ticket with 3 or more Given/When/Then scenarios, modifications touching more than 2 architectural modules, or the `--split` flag
- WHEN the user invokes `/implement <ticket-ref>`
- THEN the Pipeline Coordinator automatically decomposes Stage 1 into Stage 1A (Red Worker) and Stage 1B (Green Worker)
- AND Stage 1A authors the failing behavior test at the architectural seam and terminates upon exit code confirmation
- AND Stage 1B is dispatched with a fresh context window to implement minimal code until the test passes

### Requirement: Builder Subagent Skeptical Reporting Protocol
The `spec-implementer` builder subagent MUST report execution results back to the primary orchestrator using the Skeptical Reporting Protocol, explicitly providing a Skepticism Disclaimer and a 3-tier Verification Record.

#### Scenario: [SKEP-01] Skeptical report payload structure
- GIVEN the builder subagent has completed its TDD Red-Green-Refactor loop
- WHEN it dispatches its completion message via `send_message`
- THEN the message payload MUST contain a formatted `> [!WARNING] **Skepticism Disclaimer**`
- AND the payload MUST contain a 3-tier Verification Record categorizing results into Deep Verification, Shallow Verification, and Unverified hunks

#### Scenario: [SKEP-02] Circuit breaker activation on repeated failures
- GIVEN the builder subagent experiences 2 consecutive failing test cycles
- WHEN the circuit breaker trips
- THEN the subagent halts further retries and immediately sends a failure diagnostic message to the orchestrator for developer consultation

### Requirement: Active Improvement Worker Adversarial Review
The Stage 2 `code-reviewer` subagent MUST act as an Active Improvement Worker, receiving the ticket and `<prior_attempt>`, auditing code against standards and acceptance criteria, directly patching minor defects or code smells in-place (`Workspace: "inherit"`), and re-verifying the test suite.

#### Scenario: [IMPR-01] Adversarial inspection and in-place defect remediation
- GIVEN the builder subagent has completed Stage 1 with staged code changes
- WHEN the orchestrator invokes the Stage 2 improvement worker with the ticket and `<prior_attempt>`
- THEN the improvement worker actively tests hypotheses to break the prior implementation
- AND the improvement worker directly fixes any discovered Fowler code smells, type flaws, or missing edge-case assertions in-place on the active workspace
- AND the improvement worker re-executes the test suite to confirm green exit status before reporting back

### Requirement: Double-Verification Terminal Gate
The primary orchestrator MUST independently execute the physical project verification command in the primary session after the worker pipeline finishes and before declaring the ticket resolved.

#### Scenario: [GATE-01] Primary orchestrator physical verification
- GIVEN the Stage 2 improvement worker has reported completion and clean review verdict
- WHEN the orchestrator prepares to finalize the ticket
- THEN the orchestrator executes `./scripts/verify-build.sh` (or `tsc --noEmit && npm test`) via terminal command in the primary session
- AND the orchestrator verifies exit code 0 before updating ticket status to resolved

### Requirement: Token-Preserving Milestone Notification Stream
The primary orchestrator MUST emit sparse single-line progress notifications upon each phase transition, informing the developer of pipeline progress without polluting the context window.

#### Scenario: [UX-01] Phase transition progress updates
- GIVEN an active micro-swarm execution across Stage 1, Stage 2, and the Double-Verification Gate
- WHEN each stage commences or finishes
- THEN the orchestrator outputs exactly one concise milestone notification in chat
- AND the output contains zero raw compiler dumps or test runner standard output

### Requirement: Hierarchical Subagent Delegation and Depth Limit
The `spec-implementer` subagent MUST have access to `invoke_subagent` in its manifest and is authorized to delegate bounded diagnostic tasks to `bug-diagnoser` or `primary-researcher`, strictly bounded to a maximum delegation depth of Level 2.

#### Scenario: [HIER-01] Delegating test failure diagnosis to bug-diagnoser
- GIVEN a builder subagent experiencing more than 1 consecutive failing test cycle or unexpected runtime flakiness
- WHEN the subagent identifies a complex error trace requiring multi-file investigation
- THEN it invokes `bug-diagnoser` with `Workspace: "inherit"` in a child context to isolate the root cause
- AND the builder subagent ingests only the distilled root-cause diagnosis and recommended patch from `send_message`

#### Scenario: [DEPTH-01] Strict Level-2 depth limit enforcement
- GIVEN a running `spec-implementer` subagent executing at Level 1 of the orchestration tree
- WHEN it evaluates subagent delegation targets
- THEN it is strictly barred from invoking another `spec-implementer` subagent
- AND any child specialist subagent spawned at Level 2 is strictly barred from invoking further subagents

### Requirement: Terminal Output Hygiene Protocol
Subagents executing build and test commands MUST enforce strict context budgeting by running targeted test scopes, bounding terminal error output, and using line-bounded file inspections.

#### Scenario: [HYG-01] Targeted test runner execution
- GIVEN a subagent executing tests during the Red or Green phase
- WHEN running test commands in the terminal
- THEN the subagent executes only the targeted scenario or file using flags such as `-t "<scenario-tag>"` and `--bail 1`
- AND the subagent avoids running the full repository test suite until final pre-completion synchronization

#### Scenario: [HYG-02] Bounded file inspection
- GIVEN a subagent inspecting existing source code files
- WHEN reading files exceeding 100 lines of code
- THEN the subagent uses line-bounded reads (`read_file` with `StartLine` and `EndLine`)
- AND the subagent avoids dumping entire unconstrained file buffers into its conversational trajectory

### Requirement: Phase Boundary Specification Routing
The `grill-with-docs` skill and router documentation MUST route post-grilling outcomes for brownfield domains with existing living specifications strictly to `/to-spec --delta <domain>` before ticketing or implementation.

#### Scenario: [ROUT-01] Mandatory delta specification routing for living specs
- GIVEN a completed grilling session in `grill-with-docs` affecting a domain with an existing living specification in `docs/specs/<domain>/spec.md`
- WHEN presenting downstream recommendations
- THEN the agent recommends running `/to-spec --delta <domain>`
- AND the agent does NOT recommend jumping directly to `/implement` or `/to-tickets` without delta specification reconciliation
