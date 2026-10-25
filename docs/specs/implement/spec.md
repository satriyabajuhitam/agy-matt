# Spec: Single-Ticket Micro-Swarm Execution Engine

Domain: implement
Status: ready-for-agent

## Context & Motivation
In single-ticket implementations (`/implement`), execution previously operated in a monolithic single-agent thread. As test suites and iterative code editing expanded, raw terminal logs and tool outputs rapidly saturated LLM context windows, triggering Antigravity's rolling truncation warning ("This conversation grew too large..."). This resulted in amnesia of initial ticket acceptance criteria, subjective self-review bias, and instruction drift.

This specification introduces the **Single-Ticket Micro-Swarm Execution Engine**, directly imitating Antigravity's built-in `/boost` orchestration pattern. The primary session transitions into a lean Pipeline Coordinator that delegates heavy TDD execution to a background builder subagent (`spec-implementer`), subjects the staged diff to an adversarial Stage 2 improvement worker (`code-reviewer` in active mode), and locks final completion behind an empirical Double-Verification Gate.

## Requirements
### Requirement: Two-Stage Micro-Swarm Orchestration
The `/implement` execution engine SHALL concentrate Git commit authority exclusively in the primary Pipeline Coordinator during Stage 4 following successful Double-Verification Gate clearance, barring intermediate subagents (`spec-implementer` and `Active Improvement Worker`) in `Workspace: "inherit"` from creating intermediate git commits on HEAD.

#### Scenario: [ORCH-01] Single-hop subagent builder delegation on ticket execution
- GIVEN a valid implementation ticket assigned to the agent
- WHEN the user invokes `/implement <ticket-ref>` without flags
- THEN the primary orchestrator transitions to the Pipeline Coordinator persona
- AND the orchestrator dispatches a single `spec-implementer` subagent with `Workspace: "inherit"` to execute the full TDD Red-Green-Refactor loop in the background
- AND the primary chat session context window remains free from raw test runner logs and intermediate file edits, preventing Antigravity auto-compaction

#### Scenario: [ORCH-02] Single-turn direct execution escape hatch
- GIVEN a trivial ticket or 1-line maintenance task
- WHEN the user invokes `/implement <ticket-ref> --direct`
- THEN the primary agent executes the change directly within the primary session without spawning background subagents

#### Scenario: [ORCH-03] Coordinator commit authority on verified slices
- GIVEN a builder subagent or active improvement worker executing in `Workspace: "inherit"`
- WHEN the subagent completes its code and test changes
- THEN the subagent reports completion via `send_message` without executing `git commit` on HEAD
- AND the Pipeline Coordinator executes physical double-verification in the primary session
- AND the coordinator creates the single verified slice git commit in Stage 4 before advancing to Step 5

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
The primary orchestrator MUST independently execute physical targeted verification in the primary session scoped to the ticket seam and compiler check after the worker pipeline finishes and before declaring the ticket resolved.

#### Scenario: [GATE-01] Primary orchestrator targeted seam verification
- GIVEN worker execution has cleared either the Fast Path or the Escalation Path
- WHEN the orchestrator prepares to finalize the ticket
- THEN the orchestrator executes targeted test commands isolating the ticket seam combined with a TypeScript compiler check (`tsc --noEmit && npm test -- <targeted-test-file>`) via terminal command in the primary session
- AND the orchestrator verifies exit code 0 before updating ticket status to resolved
- AND full repository-wide regression suites are deferred to pull request creation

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

### Requirement: Pre-Flight Ticket Rejection Gate
The `/implement` execution engine SHALL validate ticket execution contracts deterministically upon ingestion, immediately halting with an actionable rejection diagnostic if the ticket is ambiguous or incomplete, and proceeding to dispatch only when all contracts are satisfied.

#### Scenario: [REJ-01] Rejection of tickets with missing or incomplete execution contracts
- GIVEN an implementation ticket file assigned to `/implement`
- WHEN the ticket lacks exact line anchors in `Context`, specifies a directory rather than an export symbol in `Seam`, contains a broad non-targeted `Verification` command, or omits Given/When/Then scenarios
- THEN the `/implement` orchestrator immediately halts execution with a structured rejection message
- AND the orchestrator refuses to explore the codebase, run test commands, or spawn subagents
- AND the rejection message instructs the operator to regenerate the ticket via `/to-tickets`

#### Scenario: [REJ-02] Clean gate clearance for fully-formed execution contracts
- GIVEN an implementation ticket with valid `Context` line anchors, a concrete `Seam` symbol, a targeted `Verification` command, and Given/When/Then scenarios
- WHEN `/implement` evaluates the ticket metadata
- THEN the pre-flight ticket validation clears with exit status 0
- AND the orchestrator immediately transitions to silent subagent dispatch

### Requirement: Zero Primary Session Pre-Execution Invariant
The primary orchestrator in `/implement` SHALL be strictly barred from executing terminal test runners, compilers, linters, or build scripts, and restricted to reading at most two files before dispatching `spec-implementer` via `invoke_subagent`.

#### Scenario: [PRE-01] Absolute prohibition of primary session test runners
- GIVEN the primary orchestrator session in `/implement` prior to subagent dispatch
- WHEN evaluating pre-flight steps
- THEN the orchestrator is strictly prohibited from invoking `run_command` with test runners, compilers, or build scripts
- AND all test execution across Red, Green, and Refactor phases is exclusively delegated to the background `spec-implementer` subagent

#### Scenario: [PRE-02] Bounded pre-flight file reading and fast turn dispatch
- GIVEN the primary orchestrator preparing subagent dispatch
- WHEN inspecting files from the repository
- THEN the orchestrator reads at most two files: the ticket Markdown file and the anchored specification section
- AND the orchestrator executes `invoke_subagent` on Turn 1 or Turn 2 of the session

### Requirement: Upstream Ticket Generation Standards
The `/to-tickets` deconstruction engine SHALL enforce concrete seam anchors, targeted verification commands, and a strict tracer-bullet scenario budget on all generated ticket files.

#### Scenario: [UP-01] Enforcement of concrete seams and targeted test commands
- GIVEN a technical specification being deconstructed into tickets via `/to-tickets`
- WHEN the ticket generator writes implementation ticket files
- THEN each ticket's `Seam:` key MUST declare a concrete file path and target symbol or handler
- AND each ticket's `Verification:` key MUST declare a targeted test command isolating the specific test file or scenario tag

#### Scenario: [UP-02] Tracer-bullet slicing ceiling enforcement
- GIVEN a feature specification containing multiple acceptance scenarios
- WHEN `/to-tickets` deconstructs the specification into task tickets
- THEN each ticket is strictly bounded to a maximum of 2 Given/When/Then scenarios
- AND any logical slice exceeding 2 scenarios is automatically split into distinct sequential tickets

### Requirement: Decentralized Ticket Lifecycle State Machine
The `/implement` execution engine SHALL mutate the on-disk ticket lifecycle status directly from the worker session, transitioning the assigned ticket to `in-progress` on ingestion and to `resolved` upon successful double-verification and commit.

#### Scenario: [LIFE-01] Autonomous ticket claiming on ingestion
- GIVEN a valid implementation ticket file with status `ready-for-agent`
- WHEN the primary orchestrator ingests the ticket and clears the Pre-Flight Ticket Rejection Gate
- THEN the orchestrator updates the ticket metadata to `Status: in-progress` before dispatching background subagents
- AND the updated status is immediately persisted to the ticket file on disk

#### Scenario: [LIFE-02] Autonomous ticket resolution on commit
- GIVEN an active implementation ticket with status `in-progress`
- WHEN the Stage 3 Double-Verification Gate exits with code 0 and the slice commit is created
- THEN the orchestrator updates the ticket metadata to `Status: resolved`
- AND the orchestrator updates the ticket file on disk before rendering the completion artifact

### Requirement: Single-Ticket Termination Invariant
The `/implement` execution engine SHALL strictly terminate execution upon completing its assigned ticket, enforcing the Anti-Frontier-Draining Invariant and barring autonomous continuation to downstream DAG tickets.

#### Scenario: [TERM-01] Mandatory single-ticket execution boundary and recommend-and-stop
- GIVEN a single-ticket implementation session under `/implement <ticket-ref>` that has marked the ticket `Status: resolved`
- WHEN the session prepares its final response
- THEN the orchestrator renders the completion artifact with the handoff command for the next unblocked ticket
- AND the orchestrator immediately concludes its turn without invoking further tools or subagents
- AND the orchestrator is strictly barred from recalculating the DAG frontier or claiming downstream tickets in the same session

#### Scenario: [TERM-02] Multi-ticket frontier draining restriction
- GIVEN a task graph DAG with multiple tickets
- WHEN evaluating autonomous frontier draining across multiple tickets
- THEN autonomous frontier recalculation and multi-ticket worker dispatch is exclusively permitted under `/implement-spec`
- AND single-ticket execution under `/implement` categorically rejects draining the frontier

### Requirement: Command Center Dynamic Frontier Filtering
The `/to-tickets` Command Center and DAG status engines SHALL inspect on-disk ticket files, display `in-progress` indicators in the progress dashboard, and dynamically filter out active tickets from chat stream handoff recommendations.

#### Scenario: [DASH-03] In-progress ticket filtering in Command Center recommendations
- GIVEN a task graph DAG where one or more unblocked frontier tickets have `Status: in-progress`
- WHEN the Command Center session formats active frontier recommendations in chat
- THEN tickets with `Status: in-progress` or `Status: resolved` are strictly excluded from the copy-pasteable 1-line execution commands
- AND the visual status progress table displays `in-progress` for active tickets
- AND if all active frontier tickets are `in-progress`, the Command Center outputs a standby notification awaiting worker completion

### Requirement: Command Center Session Anchor Persistence
The `/to-tickets` task deconstruction engine SHALL persist a session anchor file capturing the active Command Center conversation identifier and feature metadata, enabling downstream worker sessions to resolve cross-conversation notification targets without coupling ticket definitions to ephemeral session IDs.

#### Scenario: [ANCH-01] Persistent session anchor creation on ticket deconstruction
- GIVEN an active Command Center session executing `/to-tickets`
- WHEN task tickets are deconstructed and written to `.scratch/<feature-slug>/issues/`
- THEN the engine writes `.scratch/<feature-slug>/session.json` containing `commandCenterConversationId` set to the active `$ANTIGRAVITY_CONVERSATION_ID`, `feature` set to `<feature-slug>`, and a creation timestamp
- AND individual ticket markdown files remain clean domain specifications without hardcoded conversation identifiers

### Requirement: ConnectRPC Cross-Conversation Signal Dispatch
The `/implement` execution engine SHALL execute the atomic resolution helper `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` upon Stage 3 Double-Verification clearance and commit creation, resolving the Command Center session anchor and dispatching an asynchronous completion notification via ConnectRPC only when downstream tickets remain unblocked.

#### Scenario: [SIG-01] Unified ticket resolution via atomic helper
- GIVEN an active worker session executing `/implement <NN>` that has achieved exit code 0 on the Double-Verification Gate and created the slice git commit
- WHEN the worker session concludes Step 5
- THEN the worker executes `./scripts/resolve-ticket.sh <NN> <commit-sha>`
- AND the helper atomically marks the ticket `Status: resolved` on disk
- AND the helper evaluates DAG frontier status, dispatching `agentapi_client.py send <commandCenterConversationId>` if uncompleted tickets remain
- AND the worker session immediately enforces the Single-Ticket Termination Invariant (Recommend-and-Stop)

#### Scenario: [SIG-02] Graceful degradation on unreachable language server or missing anchor
- GIVEN a worker session where `.scratch/<feature-slug>/session.json` is missing or the ConnectRPC call returns a non-zero exit code
- WHEN the worker attempts cross-conversation signal dispatch
- THEN the worker catches the error without throwing an uncaught exception
- AND the git commit and on-disk `Status: resolved` state remain intact
- AND the worker outputs a fallback message in chat instructing the operator to report completion manually to the Command Center

### Requirement: Command Center Autonomous Reaction and Task Dashboard Refresh
The Command Center session SHALL process inbound worker completion signals by re-scanning on-disk ticket statuses, refreshing the visual Task Dashboard artifact in place, and emitting unblocked frontier execution handoffs.

#### Scenario: [REACT-01] Autonomous disk re-scan and Task Dashboard artifact update
- GIVEN a Command Center session receiving an injected `USER_INPUT` completion signal from a worker session
- WHEN the Command Center model planner processes the turn
- THEN it re-scans `.scratch/<feature-slug>/issues/` on disk to inspect updated ticket statuses
- AND it updates the Task Dashboard artifact (`task-graph.md`), marking the completed ticket as `✅ resolved` in the progress table and updating the Mermaid DAG
- AND it recalculates the active unblocked frontier tickets

#### Scenario: [REACT-02] Dynamic frontier handoff or completion celebration
- GIVEN a refreshed Task Dashboard in the Command Center session
- WHEN the Command Center formats its chat response
- THEN if unblocked frontier tickets exist, it emits copy-pasteable 1-line execution commands (`/implement <NN>`) for all active frontier tickets simultaneously ([DASH-02])
- AND if all tickets in the DAG have `Status: resolved`, it updates the Task Dashboard to 100% complete and directs the operator to `/code-review` or `/pr`

### Requirement: Structured Session Brief Generation
The Command Center session SHALL generate a context-rich Structured Session Brief (including spec line references, delta spec path, commit SHAs, target architectural seams, and ConnectRPC report-back instructions) whenever initiating downstream phases (`/code-review`, `/security-audit`, `/implement fix`, `/pr`).

#### Scenario: [BRIEF-01] Structured code-review session brief generation on all tickets resolved
- GIVEN a task graph DAG in the Command Center where all implementation tickets have reached `Status: resolved`
- WHEN the Command Center formats the downstream phase handoff
- THEN it generates a complete Structured Session Brief containing target spec line anchors, delta spec path, reviewed commit SHAs, architectural seams, and ConnectRPC report-back instructions targeting `$ANTIGRAVITY_CONVERSATION_ID`
- AND it does NOT output a bare 1-line command without context pointers

#### Scenario: [BRIEF-02] Structured security-audit session brief generation on Dual-Domain Trigger H match
- GIVEN a code-review phase that reports `verdict: PASS`
- WHEN the Command Center evaluates the committed diff against the Dual-Domain Attack Surface Matrix and detects modified attack surfaces
- THEN the Command Center generates a Structured Session Brief for `/security-audit` containing the audited commit range, the detected attack surface file paths (including shell scripts, subprocess callers, or web endpoints) as the seam, and ConnectRPC report-back instructions targeting `$ANTIGRAVITY_CONVERSATION_ID`

### Requirement: Machine-Readable Verdict Signal Parsing and Routing State Machine
The Command Center session SHALL parse structured verdict payloads (`CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`) received via ConnectRPC (`agentapi_client.py send`), transition through the Phase Routing State Machine, and determine the next action deterministically using the Dual-Domain Attack Surface Matrix.

#### Scenario: [ROUTE-01] Deterministic phase transition on review PASS with Dual-Domain Attack Surface Matrix
- GIVEN a Command Center session receiving an injected `CODE_REVIEW_RESULT` payload with `verdict: PASS`
- WHEN the Command Center model planner evaluates the verdict against the Dual-Domain Attack Surface Matrix
- THEN it evaluates both Domain A (Web & Application Endpoints: `api/`, `routes/`, `server-actions/`, `*.action.ts`, `middleware.ts`, `auth/`, `'use server'`) and Domain B (CLI, Tooling & Platform Infrastructure: `scripts/**/*.sh`, `scripts/internal/**/*.py` using `subprocess` or `sqlite3`, `hooks.json`, `hooks/**/*.sh`, and `agentapi_client.py`)
- AND if any modified files match Domain A or Domain B, it transitions `activePhase` to `security-audit` and outputs the security audit brief
- AND if modified files are strictly confined to non-attack surfaces (documentation, living specs, ADRs, glossary, skills, or pure test files), it transitions `activePhase` to `pr` and outputs the `/pr` brief

#### Scenario: [ROUTE-02] Non-blocking fallback parser on malformed verdict payloads
- GIVEN an inbound review or audit payload that deviates from standard key-value formatting
- WHEN the Command Center parses the message content
- THEN it executes a regex fallback scanner to identify `PASS` or `FAIL` tokens
- AND if the verdict remains unresolved after fallback scanning, it presents the raw report to the human operator for 1-click confirmation without crashing

### Requirement: Automated Fix Loop and Circuit Breaker
The Command Center session SHALL generate a targeted Fix Brief for a worker session when a review or audit returns `verdict: FAIL`, route back to the failing phase once the fix is committed, and enforce a circuit breaker ceiling (`fixLoopCount > 2`).

#### Scenario: [FIX-01] Automated Fix Brief synthesis on review failure
- GIVEN an inbound review or audit signal reporting `verdict: FAIL` with specific findings
- WHEN the Command Center processes the failure
- THEN it increments `fixLoopCount` in `.scratch/<feature-slug>/session.json`
- AND it synthesizes a Fix Brief containing the findings as Given/When/Then acceptance criteria, the failing commit SHA, and the target seam
- AND it outputs a 1-line handoff command for a fresh worker session

#### Scenario: [FIX-02] Fix loop circuit breaker escalation
- GIVEN a Command Center session where `fixLoopCount` exceeds 2 for the same evaluation phase
- WHEN an inbound signal reports `verdict: FAIL`
- THEN the Command Center trips the circuit breaker and halts automated fix loop dispatch
- AND it emits a high-priority diagnostic alert in chat requesting operator intervention

### Requirement: Phase State Persistence in Session Anchor
The Command Center session SHALL persist its active phase, commit tracking list, and fix loop counters directly in `.scratch/<feature-slug>/session.json`.

#### Scenario: [STATE-01] Phase state synchronization across session anchor
- GIVEN a Command Center session transitioning between SDLC phases
- WHEN a new phase is initiated or a verdict signal is processed
- THEN the Command Center updates `.scratch/<feature-slug>/session.json` with `activePhase`, `fixLoopCount`, and `reviewedCommits`
- AND the updated state is persisted on disk immediately

### Requirement: Atomic Ticket Resolution CLI Helper
The system SHALL provide a dedicated executable CLI helper (`scripts/resolve-ticket.sh`) that executes ticket status updates, session anchor resolution, Dynamic Client Discovery, and standardized ConnectRPC signal dispatch in a single atomic invocation (`./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`).

#### Scenario: [RES-01] Atomic ticket status update and structured signal dispatch
- GIVEN a valid ticket ID and commit SHA passed to `scripts/resolve-ticket.sh` where uncompleted downstream tickets remain in the feature DAG
- WHEN the script executes
- THEN it marks the ticket `Status: resolved` in `.scratch/<feature-slug>/issues/` preserving metadata formatting
- AND it resolves `commandCenterConversationId` from `.scratch/<feature-slug>/session.json`
- AND it dispatches `agentapi_client.py send <commandCenterConversationId>` with the standardized `TICKET_RESOLVED_SIGNAL` payload (`dag_complete: false`)
- AND it outputs confirmation to stdout with exit code 0

#### Scenario: [RES-02] Non-blocking graceful degradation on missing anchor or unreachable server
- GIVEN a ticket resolution invocation where `.scratch/<feature-slug>/session.json` is missing or ConnectRPC returns a non-zero exit code or timeout
- WHEN `scripts/resolve-ticket.sh` executes
- THEN it persists the `Status: resolved` update on disk without failing the script exit code
- AND it preserves the created git commit without rollback
- AND it outputs a clear terminal message instructing the operator to report completion manually to the Command Center

### Requirement: Runbook Resolution Command Mandate in Implementation Flow
The `/implement` execution runbook at Step 5 SHALL mandate `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` verifying that `execution-state.json` has reached `STAGE_5_COMMIT_AND_RESOLVE` and updating the state record to completed.

#### Scenario: [RUN-01] Mandatory single-step resolution command in Step 5
- GIVEN a worker session reaching Step 5 after passing Double-Verification Gate and creating the slice git commit
- WHEN the agent executes the ticket resolution procedure
- THEN the agent executes `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` as a single command
- AND the agent does NOT perform separate manual edits to ticket files or manual `agentapi_client.py send` calls

#### Scenario: [RUN-02] Stage-gated ticket resolution clearance and state teardown
- GIVEN a worker session executing `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`
- WHEN the script resolves the ticket
- THEN it verifies that `execution-state.json` exists and records `activeStage: "STAGE_5_COMMIT_AND_RESOLVE"`
- AND upon successful disk mutation and signal dispatch, it marks `5_commit_and_resolve: "COMPLETED"`
- AND it preserves the completed execution record for auditability

### Requirement: Auto-Healing Stop Gate Signal Fallback
The Antigravity lifecycle Stop gate (`scripts/internal/adaptive_gate.py`) SHALL inspect on-disk ticket commits and session anchor status before session conclusion, and autonomously dispatch any missing ConnectRPC completion signal using the standardized `TICKET_RESOLVED_SIGNAL` format, including waking the Command Center when all tickets are resolved.

#### Scenario: [HEAL-01] Auto-healing signal dispatch on unsignaled ticket commit
- GIVEN a worker session concluding execution where a slice commit for an active ticket exists in git HEAD but the ticket remains unsignaled to the Command Center
- WHEN the Stop hook in `scripts/internal/adaptive_gate.py` evaluates the session state
- THEN it detects the unsignaled ticket commit
- AND it verifies whether unresolved downstream tickets remain in the DAG
- AND if downstream tickets remain, it autonomously dispatches `TICKET_RESOLVED_SIGNAL` (`dag_complete: false`) to the Command Center
- AND if all tickets are resolved, it dispatches `TICKET_RESOLVED_SIGNAL` (`dag_complete: true`) conforming to the Last-Ticket Full Wakeup Invariant

### Requirement: Stage-Gated Single-Dispatch Invariant
The implementation engine SHALL enforce strict stage-gated signal boundaries prohibiting subagents and intermediate worker stages from resolving tickets or dispatching ConnectRPC completion signals, guaranteeing that `./scripts/resolve-ticket.sh` and completion signals are invoked exactly once per ticket at the final conclusion of Step 5 after the Double-Verification Gate exits with code 0.

#### Scenario: [GATE-01] Prohibition of premature ticket resolution and signal dispatch across intermediate stages
- GIVEN an active worker session executing Stage 1 (Builder) or Stage 2 (Active Improvement Worker)
- WHEN a subagent or intermediate stage receives its task brief
- THEN the brief's `<strict_guardrails>` explicitly forbids editing ticket markdown files in `.scratch/` or setting `Status: resolved`
- AND the subagent reports stage completion without ticket-level resolution status
- AND the primary Pipeline Coordinator is strictly barred from concluding its turn upon receiving `send_message`
- AND the primary Pipeline Coordinator independently executes the Double-Verification Gate and Step 5 `resolve-ticket.sh`

#### Scenario: [IDEMP-01] Commit-based ticket resolution idempotency and duplicate dispatch prevention
- GIVEN a ticket resolution invocation via `scripts/resolve-ticket.sh <ticket-id> <commit-sha>`
- WHEN `scripts/resolve-ticket.sh` evaluates the resolution request
- THEN it inspects `session.json` to determine whether the exact `commit-sha` is already recorded in `reviewedCommits`
- AND if the commit SHA is already recorded, it skips ConnectRPC signal dispatch and outputs an idempotent confirmation message with exit code 0
- AND if the commit SHA is NOT yet recorded, it updates on-disk ticket status to `Status: resolved`, records the commit SHA in `session.json`, and executes ConnectRPC signal dispatch to the Command Center even if the ticket file on disk was already marked resolved

### Requirement: Adaptive Review Gate
The `/implement` execution engine SHALL autonomously evaluate empirical risk signals from builder completion reports and ticket metadata to route execution between a Fast Path (skipping Stage 2 review for clean leaf tickets) and an Escalation Path, dispatching Stage 2 `code-reviewer` as an Active Improvement Worker using `TypeName: "self"` with `Workspace: "inherit"` to inherit full write capabilities for in-place patching while keeping `agents/code-reviewer.md` strictly read-only for passive audits.

#### Scenario: [ADAPT-01] Fast path bypass of Stage 2 review for clean leaf tickets
- GIVEN a builder subagent that has completed implementation of an isolated leaf ticket
- WHEN the builder reports 100% Deep Verification with zero Unverified warnings and required at most 2 test iterations, and the diff touches no public attack surfaces
- THEN the Pipeline Coordinator automatically skips Stage 2 review
- AND the coordinator advances directly to the Double-Verification Gate and ticket resolution within 2 to 3 minutes

#### Scenario: [ADAPT-02] Autonomous review escalation on risk signals
- GIVEN an implementation ticket where staged changes modify public attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, schema mutations), or the builder report contains Unverified edge cases, or the builder required 3 or more retry cycles
- WHEN the Pipeline Coordinator evaluates post-builder routing
- THEN the coordinator automatically dispatches Stage 2 `code-reviewer` as an Active Improvement Worker using `TypeName: "self"` with `Workspace: "inherit"`
- AND the improvement worker inherits full write and modification tools to stress-test the implementation, patch defects in-place, and re-verify tests before completion
- AND `agents/code-reviewer.md` remains strictly read-only for passive diff audits

### Requirement: Last-Ticket Full Wakeup Invariant
The ticket resolution engine SHALL dispatch a full ConnectRPC completion signal (`dag_complete: true`) to the Command Center upon resolving the final ticket in a task graph DAG, enabling the Command Center to autonomously update the Task Dashboard artifact to 100% complete, celebrate the milestone, and generate the Structured Session Brief for `/code-review`.

#### Scenario: [WAKE-01] Full ConnectRPC signal dispatch on DAG completion
- GIVEN an active worker session resolving the final ticket in `.scratch/<feature-slug>/issues/` such that all tickets in the feature DAG reach `Status: resolved`
- WHEN `scripts/resolve-ticket.sh` processes ticket resolution
- THEN it updates the ticket status on disk to `Status: resolved`
- AND it detects that zero uncompleted tickets remain in the DAG (`dag_complete: true`)
- AND it dispatches `agentapi_client.py send <commandCenterConversationId>` with the `TICKET_RESOLVED_SIGNAL` payload indicating `dag_complete: true`
- AND the Command Center awakens, updates `task-graph.md` to 100% complete, transitions `activePhase: "code-review"` in `session.json`, and outputs the Structured Session Brief for `/code-review`

### Requirement: Standardized Swarm Signal Protocol
All cross-conversation ticket completion notifications dispatched via ConnectRPC MUST conform strictly to the standardized machine-readable Key-Value block format (`TICKET_RESOLVED_SIGNAL`).

#### Scenario: [SIG-01] Structured Key-Value ticket resolution payload
- GIVEN a worker session resolving a ticket via `scripts/resolve-ticket.sh`
- WHEN the ConnectRPC signal payload is generated
- THEN it strictly formats the message as a Key-Value block starting with header `TICKET_RESOLVED_SIGNAL`
- AND it includes `ticket_id:`, `commit_sha:`, `branch:`, `dag_complete:`, and `summary:` fields
- AND the Command Center parses these fields deterministically without free-form natural language ambiguity

### Requirement: Self-Conversation Guard
The ticket resolution engine SHALL inspect target and current conversation IDs to detect single-tab workflows, automatically bypassing ConnectRPC dispatch when `target_conv_id == current_conv_id` while updating ticket status and session state on disk in-place.

#### Scenario: [GUARD-01] Single-tab execution ConnectRPC bypass
- GIVEN an active worker session where `commandCenterConversationId` matches the current session ID (`target_conv_id == current_conv_id`)
- WHEN `scripts/resolve-ticket.sh` evaluates signal dispatch
- THEN it detects single-tab execution and bypasses ConnectRPC invocation
- AND it updates ticket status on disk to `Status: resolved` and records commits in `session.json` locally
- AND it outputs confirmation with exit code 0 without injecting external turns into itself

### Requirement: Dynamic Client Discovery
The ticket resolution engine SHALL employ a 3-tier cascade resolution order (`--client-path` argument $\to$ `AGENTAPI_CLIENT_PATH` environment variable $\to$ standard user home path expansion) to locate `agentapi_client.py` across diverse host environments without hardcoding user home paths.

#### Scenario: [DISC-01] 3-tier cascade resolution of ConnectRPC client
- GIVEN an invocation of `scripts/resolve-ticket.sh` on an arbitrary host environment
- WHEN the script resolves the location of `agentapi_client.py`
- THEN it checks the `--client-path` CLI option first
- AND if not provided, it checks the `AGENTAPI_CLIENT_PATH` environment variable second
- AND if not set, it checks `Path.home() / ".gemini/config/skills/agentapi-orchestration/scripts/agentapi_client.py"` third
- AND it executes the client cleanly without requiring hardcoded `/home/agyuser/` path declarations

### Requirement: Macro Phase Synchronization
The system SHALL decouple micro-level ticket resolution on disk (`Status: resolved`) from macro-level feature phase progression (`implementation` $\to$ `code-review` $\to$ `security-audit` $\to$ `pr`), recording phase transitions exclusively in `.scratch/<feature-slug>/session.json`.

#### Scenario: [SYNC-01] Macro phase progression recorded in session anchor
- GIVEN a feature workflow progressing across implementation, review, audit, and PR phases
- WHEN a phase transition occurs in the Command Center
- THEN individual ticket markdown files remain locked at `Status: resolved` without mass status mutation
- AND the Command Center updates `activePhase` in `.scratch/<feature-slug>/session.json` to reflect the active macro phase

### Requirement: Fail-Safe Escalation Degradation
The `/implement` execution engine SHALL handle Stage 2 review worker dispatch timeouts, rate limit exhaustion, or token quota errors gracefully, recording an escalation bypass warning and advancing directly to the primary terminal Double-Verification Gate rather than deadlocking the pipeline in infinite retry loops.

#### Scenario: [ESC-01] Graceful escalation bypass on Stage 2 timeout or quota exhaustion
- GIVEN an escalated implementation ticket where Stage 2 Active Review worker dispatch encounters an IPC timeout, rate limit error, or model quota exhaustion
- WHEN the Pipeline Coordinator handles the subagent dispatch failure
- THEN the coordinator marks the escalation status as `ESCALATION_BYPASSED_TIMEOUT`
- AND the coordinator appends an explicit risk advisory to the ticket completion record
- AND the coordinator advances directly to the Stage 3 Double-Verification Gate in the primary terminal (`./scripts/verify-build.sh` or targeted test command)
- AND the coordinator does NOT execute unbounded retry loops or downgrade to low-reasoning models

### Requirement: Dynamic Session Health and Structural Discovery
The ticket resolution engine SHALL actively verify the health of the target Command Center conversation ID via ConnectRPC metadata inspection and autonomously discover active Command Center sessions using structural evidence rather than fragile conversation titles if the target conversation ID returns HTTP 404.

#### Scenario: [DISC-01] Brain artifact fingerprint discovery on stale session anchor
- GIVEN an active worker session executing `resolve-ticket.sh <ticket-id> <commit-sha>` where `commandCenterConversationId` in `session.json` returns HTTP 404
- WHEN the helper initiates ConnectRPC signal dispatch
- THEN the helper inspects local brain artifact paths (`<appDataDir>/brain/<id>/task-graph.md`) to discover the most recent active conversation that physically authored or updated the feature task dashboard
- AND the helper automatically updates `commandCenterConversationId` in `.scratch/<feature-slug>/session.json` with the discovered ID
- AND the helper dispatches `agentapi_client.py send <discovered_id>` with the completion signal payload

#### Scenario: [DISC-02] Command history inspection fallback and conspicuous manual banner
- GIVEN a worker session resolving a ticket where `commandCenterConversationId` returns HTTP 404 and no matching brain artifact is discoverable
- WHEN the helper evaluates structural discovery fallbacks
- THEN the helper queries the SQLite full-text index (`conversations_fts`) for the most recent conversation executing `/to-tickets` or `/implement-spec` in the same workspace
- AND if structural discovery succeeds, it updates `session.json` and routes dispatch to the discovered session
- AND if all structural discovery attempts fail, it prints a conspicuous copy-pasteable manual report block in the terminal and chat without throwing unhandled exceptions

### Requirement: Security Decision Audit Trail and Transparency
The Command Center session SHALL output an explicit single-line log blockquote to chat during post-code-review phase routing, declaring whether the security audit phase was activated or bypassed along with the exact file matches or clean evaluation reason, eliminating silent phase jumps.

#### Scenario: [ROUTE-03] Single-line audit trail emission on review phase routing
- GIVEN a Command Center session evaluating an inbound `CODE_REVIEW_RESULT` payload with `verdict: PASS`
- WHEN the Command Center determines the next downstream phase (`security-audit` or `pr`)
- THEN it emits an explicit single-line blockquote log in chat stating whether the security gate was bypassed or activated
- AND if bypassed, the log explicitly states that 0 attack surface files were detected before advancing to `/pr`
- AND if activated, the log lists the detected attack surface files before advancing to `/security-audit`
- AND it does NOT execute a silent phase transition without chat logging

### Requirement: Explicit Manual Audit Override
The Command Center session SHALL support deterministic manual override mechanisms that force Trigger H evaluation to positive, guaranteeing `/security-audit` execution regardless of automated pattern matching.

#### Scenario: [ROUTE-04] Manual security audit enforcement via payload or CLI flag
- GIVEN a code review evaluation in the Command Center
- WHEN the inbound review signal payload specifies `audit_required: true` OR the Command Center is invoked with `--audit` or `--force-audit`
- THEN the Trigger H evaluation unconditionally sets `trigger_matched = True`
- AND the Command Center transitions `activePhase` to `security-audit` regardless of file pattern matches
- AND the emitted audit trail log notes that the audit was explicitly requested via manual override

### Requirement: Ticket Execution State Machine and Pre-Implementation Task List
The `/implement` execution engine SHALL initialize a persistent execution state machine at `.scratch/<feature-slug>/execution-state.json` on Turn 1 before dispatching background subagents, tracking stage-by-stage progression (`STAGE_1_PREFLIGHT` $\to$ `STAGE_2_BUILDER` $\to$ `STAGE_3_ADAPTIVE_REVIEW` $\to$ `STAGE_4_DOUBLE_VERIFY` $\to$ `STAGE_5_COMMIT_AND_RESOLVE`), updating stage statuses deterministically across transitions, and barring subagents from mutating execution state.

#### Scenario: [STATE-01] Initializing execution state machine on ticket ingestion
- GIVEN a worker session starting execution of ticket `<NN>`
- WHEN the Pipeline Coordinator completes Pre-Flight ingestion on Turn 1
- THEN it persists `.scratch/<feature-slug>/execution-state.json` containing `ticketId`, `activeStage: "STAGE_2_BUILDER"`, and stage statuses (`1_preflight: "COMPLETED"`, `2_builder: "IN_PROGRESS"`, `3_adaptive_review: "PENDING"`, `4_double_verification: "PENDING"`, `5_commit_and_resolve: "PENDING"`)
- AND it does NOT invoke subagent dispatch before `execution-state.json` is written to disk

#### Scenario: [STATE-02] Stage transition upon subagent message arrival
- GIVEN an active worker session where `execution-state.json` has `activeStage: "STAGE_2_BUILDER"`
- WHEN the coordinator receives `send_message` with `stage_status: "BUILDER_GREEN"`
- THEN the coordinator updates `execution-state.json` to `activeStage: "STAGE_3_ADAPTIVE_REVIEW"` and `2_builder: "COMPLETED"`
- AND the coordinator evaluates the Adaptive Review Gate without invoking `resolve-ticket.sh`

### Requirement: State-Aware Stop Gate Disarm
The lifecycle Stop hook in `scripts/internal/adaptive_gate.py#check_unsignaled_ticket_commits` SHALL inspect `.scratch/<feature-slug>/execution-state.json` before checking unsignaled commits, actively disarming auto-healing signal dispatch whenever `activeStage != "STAGE_5_COMMIT_AND_RESOLVE"`.

#### Scenario: [DISARM-01] Auto-healing Stop gate disarmed during active pipeline stages
- GIVEN a turn concluding in a worker session or subagent where git HEAD contains a new commit
- WHEN `scripts/internal/adaptive_gate.py#check_unsignaled_ticket_commits` executes
- THEN it reads `.scratch/<feature-slug>/execution-state.json`
- AND if `activeStage` is not `"STAGE_5_COMMIT_AND_RESOLVE"` (such as `STAGE_2_BUILDER`, `STAGE_3_ADAPTIVE_REVIEW`, or `STAGE_4_DOUBLE_VERIFY`)
- THEN it disarms auto-healing, returns `healed: false` with reason `"Ticket execution pipeline actively in progress"`, and skips ConnectRPC dispatch
- AND the ticket on disk remains unchanged and unnotified to Command Center

### Requirement: Dedicated Phase Reporting CLI Helper
The system SHALL provide a zero-dependency CLI executable `./scripts/report-phase.sh <phase> <verdict> [OPTIONS]` to deterministically validate phase results, formulate standardized Key-Value payloads (`CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`), dispatch ConnectRPC signals to the Command Center, update `activePhase` in `session.json`, and enforce a mandatory STOP TURN directive.

#### Scenario: [REPT-01] Deterministic phase result dispatch via report-phase.sh
- GIVEN an evaluation session (`/code-review` or `/security-audit`) concluding with a verified verdict (`PASS` or `FAIL`)
- WHEN `./scripts/report-phase.sh <phase> <verdict> --summary "<summary>"` is executed
- THEN it reads `commandCenterConversationId` from `.scratch/<feature-slug>/session.json`
- AND it formats the standardized Key-Value payload (`CODE_REVIEW_RESULT` or `SECURITY_AUDIT_RESULT`)
- AND it dispatches the ConnectRPC signal via `agentapi_client.py send`
- AND it updates `activePhase` in `session.json`
- AND it prints a conspicuous STOP TURN banner directing the agent to conclude turn immediately

### Requirement: Strict PR Airgap in Evaluation Phases
Evaluation sessions (`/code-review` and `/security-audit`) SHALL NOT draft pull request bodies, modify `.scratch/pr-body.md`, or execute `gh pr create`, isolating PR authoring exclusively to dedicated `/pr` sessions or Command Center delivery dispatchers.

#### Scenario: [AIRGAP-01] Strict ban on PR drafting in security audit session
- GIVEN an active `/security-audit` session completing its threat analysis
- WHEN the security audit report is rendered and `./scripts/report-phase.sh security-audit <verdict>` executes
- THEN the agent terminates its turn immediately with Recommend-and-Stop
- AND the agent does NOT create `.scratch/pr-body.md`
- AND the agent does NOT execute `gh pr create` or output a draft PR body in the audit session
