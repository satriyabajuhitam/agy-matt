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
The Stage 2 improvement worker (`code-reviewer` in active mode) MUST independently understand the task from `<original_task>`, formulate falsifiable failure vectors to break the prior implementation, patch defects in-place on the active workspace (`Workspace: "inherit"`), expand the test suite, and report findings via structured failure lineage.

#### Scenario: [IMPR-01] Adversarial inspection and in-place defect remediation
- GIVEN a freshly spawned Stage 2 improvement worker receiving a Three-Tag handoff brief
- WHEN beginning its review and improvement cycle
- THEN the improvement worker actively tests hypotheses and writes new edge-case tests to break the prior attempt
- AND the improvement worker directly fixes discovered defects, race conditions, and code smells in-place on the workspace
- AND the improvement worker confirms all tests pass cleanly with exit code 0 before reporting completion

#### Scenario: [IMPR-02] Structured failure lineage and what the prior attempt got wrong reporting
- GIVEN the Stage 2 improvement worker has remediated code defects and expanded tests
- WHEN composing its completion report back to the coordinator
- THEN the report MUST contain a structured "What the prior attempt got wrong" section enumerating Input, Expected, Actual, and Root Cause for each resolved issue
- AND the report MUST include an explicit Skepticism Disclaimer and 3-tier Verification Record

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
The `/implement` execution engine SHALL strictly terminate execution upon completing its assigned ticket, enforcing the Anti-Frontier-Draining Invariant and barring autonomous continuation to downstream DAG tickets, while reserving multi-ticket frontier orchestration exclusively for `/implement-spawn` (and opt-in native `/swarm` composition) from the Command Center.

#### Scenario: [TERM-01] Mandatory single-ticket execution boundary and recommend-and-stop
- GIVEN a single-ticket implementation session under `/implement <ticket-ref>` that has marked the ticket `Status: resolved`
- WHEN the session prepares its final response
- THEN the orchestrator renders the completion artifact with the handoff command for the next unblocked ticket
- AND the orchestrator immediately concludes its turn without invoking further tools or subagents
- AND the orchestrator is strictly barred from recalculating the DAG frontier or claiming downstream tickets in the same session

#### Scenario: [TERM-02] Multi-ticket frontier draining restriction
- GIVEN a task graph DAG with multiple tickets
- WHEN evaluating autonomous frontier recalculation and multi-ticket worker dispatch across the DAG
- THEN multi-ticket frontier spawning and reactive auto-chaining are exclusively permitted from the Command Center via `/implement-spawn` (or opt-in native `/swarm` multi-frontier composition)
- AND single-ticket execution under `/implement` categorically rejects draining the frontier or referencing the decommissioned `/implement-spec` skill

#### Scenario: [ERR-TERM-01] Rejection of deprecated implement-spec invocation or in-tab frontier draining
- GIVEN a worker session completing `/implement <ticket-ref>` or an operator prompt attempting to drain subsequent DAG tickets inside the worker tab
- WHEN the worker evaluates post-resolution actions
- THEN the worker strictly refuses to invoke `/implement-spec` or claim downstream frontier tickets in-session
- AND the worker outputs its bounded completion confirmation directing the operator back to the Command Center under Recommend-and-Stop

#### Scenario: [EDGE-TERM-01] Final DAG ticket resolution boundary in worker tab without auto-transitioning to review
- GIVEN a worker session executing the final remaining ticket in `.scratch/<feature-slug>/task-graph.md` such that resolving the ticket brings the DAG to 100% completion
- WHEN `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>` marks the final ticket `Status: resolved`
- THEN the worker session still terminates strictly under the Single-Ticket Termination Invariant with its 2-line completion confirmation and Command Center return instruction
- AND the worker session does NOT autonomously execute `/code-review`, `/security-audit`, `/pr`, or `/implement-spec` from inside the worker tab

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

### Requirement: Structured Session Brief Generation
The Command Center session SHALL generate standardized, ultra-lean 1-line execution commands enclosed in 4-backtick bash code blocks for downstream evaluation and delivery phases (`/code-review --fix`, `/security-audit --fix`, `/pr`) with terminal Recommend-and-Stop directives, relying strictly on on-disk and Git anchors for autonomous context discovery and barring narrative multi-line prompt sediment.

#### Scenario: [BRIEF-01] Ultra-lean code-review starter command generation
- GIVEN a task graph DAG in the Command Center where all implementation tickets have reached `Status: resolved`
- WHEN the Command Center formats the downstream phase handoff for Phase 5 Code Review
- THEN it emits an ultra-lean 1-line execution command enclosed in a 4-backtick bash code block: `/code-review --fix`
- AND the fresh evaluation session autonomously resolves the base branch (`git merge-base main HEAD`), living specification, and delta specification from disk
- AND the emitted handoff excludes multi-line narrative boilerplate, Indonesian conversational text, and `Report-Back: agentapi_client.py send` instructions

#### Scenario: [BRIEF-02] Ultra-lean security-audit starter command generation
- GIVEN a code-review phase in the Command Center that reports `verdict: PASS` with modified attack surfaces
- WHEN the Command Center generates the handoff command for Phase 6 Security Audit
- THEN it emits an ultra-lean 1-line execution command enclosed in a 4-backtick bash code block: `/security-audit --fix`
- AND the fresh security audit session discovers modified attack surfaces and diff ranges autonomously from Git and filesystem inspection
- AND the emitted handoff excludes multi-line narrative boilerplate, Indonesian conversational text, and ConnectRPC instructions

#### Scenario: [LEAN-EVAL-01] Standardized pull request starter command generation
- GIVEN an evaluation workflow in the Command Center where all prior implementation, code review, and security audit phases have cleared with `verdict: PASS`
- WHEN the Command Center formats the downstream handoff for Phase 7 Delivery
- THEN it emits an ultra-lean 1-line execution command enclosed in a 4-backtick bash code block: `/pr`
- AND the pull request session autonomously resolves base branch, delta specification, and git commit history from disk and Git state
- AND the output contains zero narrative conversational text and zero prompt boilerplate

#### Scenario: [ERR-LEAN-EVAL-01] Unrecognized downstream evaluation phase string rejection
- GIVEN an invocation of downstream brief generation with an invalid or unknown phase identifier
- WHEN `format_evaluation_brief` evaluates the requested phase type
- THEN it rejects the unrecognized phase with an actionable validation diagnostic listing valid targets (`code-review`, `security-audit`, `pr`)
- AND no malformed slash command block is generated

#### Scenario: [ERR-LEAN-EVAL-02] Corrupted git diff state or detached HEAD detection
- GIVEN a repository working tree where the base branch cannot be resolved or git history is detached during evaluation brief synthesis
- WHEN the Command Center validates the git diff state for downstream evaluation handoff
- THEN it surfaces a git diff validation error directing the operator to verify branch tracking and merge-base
- AND it halts evaluation command emission until repository state is reconciled

#### Scenario: [ERR-LEAN-EVAL-03] Evaluation session tab prompt rejection for downstream PR handoff
- GIVEN an active evaluation session tab (`/code-review` or `/security-audit`) requesting `/pr` starter command generation
- WHEN the brief generator processes the caller session context
- THEN it strictly rejects direct `/pr` command drafting from the evaluation tab
- AND it outputs a redirect notice instructing the operator to return to the Command Center to evaluate release readiness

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
The Task Dashboard artifact and canonical on-disk file `.scratch/<feature-slug>/task-graph.md` SHALL be structured as a Dual-Layer Cockpit comprising Layer 1 (Macro Main Flow Lifecycle Tracker table covering the 8 official SDLC phases) and Layer 2 (Micro Ticket Dependency DAG organized into Mermaid clustered subgraphs: `S_RESOLVED`, `S_IN_PROGRESS`, `S_FRONTIER`, `S_BLOCKED` paired with a 5-column Markdown status table `| Ticket | Title | Blockers | Status | Verified Commit |`), dynamically migrating ticket nodes between semantic subgraphs upon ticket claiming and resolution while setting downstream evaluation phases to explicit readiness states.

#### Scenario: [RES-01] Atomic ticket resolution and subgraph node migration to S_RESOLVED
- GIVEN a valid ticket ID and commit SHA passed to `scripts/resolve-ticket.sh`
- WHEN the script executes
- THEN it updates the ticket frontmatter to `Status: resolved` in `.scratch/<feature-slug>/issues/`
- AND it updates `.scratch/<feature-slug>/task-graph.md` on disk by migrating the ticket node declaration out of `subgraph S_IN_PROGRESS` or `subgraph S_FRONTIER` into `subgraph S_RESOLVED` with node label `(Resolved)`
- AND it updates the status progress table row to `✅ resolved` with the verified commit SHA
- AND it advances the Layer 1 Phase 4 progress counter (e.g. `🟡 in-progress (K/N resolved)`)
- AND if all tickets are resolved, it marks Layer 1 Phase 4 as `✅ completed` and Phase 5 (`Two-Axis Code Review`) as `⏳ ready-for-review` (instead of `🟡 in-progress`)
- AND it exits with code 0 without invoking network IPC

#### Scenario: [RES-02] Resilient ticket resolution without network or IPC dependencies
- GIVEN an execution of `scripts/resolve-ticket.sh` on an isolated host or sandbox environment without network access or active language server daemons
- WHEN the script processes the ticket resolution
- THEN it successfully persists `Status: resolved` on disk
- AND it preserves the verified git commit on HEAD without error or timeout
- AND it exits cleanly with status code 0

#### Scenario: [DASH-01] Dual-Layer Cockpit with clustered Mermaid subgraphs and 5-column status table
- GIVEN a task graph generated or refreshed in `.scratch/<feature-slug>/task-graph.md`
- WHEN the visual dashboard markdown is rendered
- THEN Layer 1 MUST render the 8-phase Main Flow Lifecycle table tracking phase numbers, names, statuses, executing commands, and deliverables with live resolved ticket counters for Phase 4
- AND Layer 2 MUST render an interactive Mermaid DAG (`graph TD`) partitioned into clustered subgraphs (`subgraph S_RESOLVED["✅ Completed & Verified"]`, `subgraph S_IN_PROGRESS["🟡 In Progress"]`, `subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]`, and `subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]`)
- AND Layer 2 MUST render a 5-column Markdown status table mapping `| Ticket | Title | Blockers | Status | Verified Commit |`
- AND empty subgraphs contain clean comment markers (`%% None`)
- AND the task graph artifact MUST NOT contain raw starter prompt code blocks or `/implement` prompt sections

#### Scenario: [CLAIM-01] Atomic ticket claiming and subgraph node migration to S_IN_PROGRESS
- GIVEN an agent claiming a ticket via `scripts/claim-ticket.sh <ticket-id>` or `/implement <ticket-ref>`
- WHEN the claim command executes on Turn 1 before dispatching workers
- THEN the engine updates the ticket file frontmatter to `**Status:** in-progress`
- AND the engine updates `.scratch/<feature-slug>/task-graph.md` on disk by migrating the ticket node declaration out of `subgraph S_FRONTIER` into `subgraph S_IN_PROGRESS` with label annotation `(In Progress)`
- AND the engine updates the 5-column status table row to `🟡 in-progress`
- AND concurrent sessions reading `task-graph.md` immediately observe that the ticket is actively in-progress

#### Scenario: [ERR-DASH-CORRUPT] Self-healing and subgraph reconstruction on corrupted task-graph.md schema
- GIVEN an on-disk `task-graph.md` file corrupted by malformed Markdown table syntax, truncated lines, or damaged Mermaid subgraph fences
- WHEN `scripts/resolve-ticket.sh` or `scripts/claim-ticket.sh` executes
- THEN the engine detects the schema corruption via `validate_task_graph_schema`
- AND the engine outputs diagnostic `[ERR-DASH-01] Corrupted task-graph schema detected, initiating automatic on-disk recovery`
- AND the engine invokes `recover_malformed_dashboard` to reconstruct the complete Dual-Layer Clustered Subgraph Cockpit directly from authoritative ticket files in `.scratch/<feature-slug>/issues/`
- AND all verified commit SHAs, active frontier states, and macro phase progress counters are preserved without data loss

#### Scenario: [ERR-CLAIM-IO] Atomic write failure resilience and rollback during ticket claiming or resolution
- GIVEN a filesystem I/O error or permission denial encountered during atomic replacement of `.scratch/<feature-slug>/task-graph.md`
- WHEN `scripts/claim-ticket.sh` or `scripts/resolve-ticket.sh` attempts to write the updated task graph
- THEN the execution traps the filesystem error and exits with non-zero exit code
- AND the engine guarantees that no partial, zero-byte, or corrupted temporary files overwrite the target `task-graph.md`
- AND the ticket frontmatter state on disk remains consistent and uncorrupted

#### Scenario: [EDGE-CLAIM-RACE] Idempotent ticket claiming on already claimed or resolved ticket states
- GIVEN a ticket file in `.scratch/<feature-slug>/issues/` already marked as `Status: in-progress` or `Status: resolved`
- WHEN an agent or script invokes `scripts/claim-ticket.sh <ticket-id>` on that ticket
- THEN the command detects the existing terminal or active state
- AND the command outputs an informative diagnostic stating the ticket is already in-progress or resolved
- AND the command exits cleanly with exit code 0 idempotently without mutating verified commit SHAs or duplicating Mermaid subgraph nodes

#### Scenario: [EDGE-DASH-EMPTY-SUBGRAPH] Theme-safe rendering of empty clustered subgraphs with clean comment placeholders
- GIVEN a feature track state where one or more semantic clusters contain zero tickets (e.g. `S_IN_PROGRESS` before any ticket is claimed, or `S_BLOCKED` when all dependencies are satisfied)
- WHEN `resolve_ticket.py --render-dashboard` renders the Mermaid `graph TD` block
- THEN the engine outputs clean comment markers (`%% None`) inside the empty subgraph block
- AND the Mermaid diagram parses and renders without syntax errors or visual layout breakage across both Light and Dark IDE themes

### Requirement: Runbook Resolution Command Mandate in Implementation Flow
The `/implement` execution runbook at Step 5 SHALL mandate executing ticket resolution via a resilient path fallback mechanism supporting both direct repository scripts and workspace-scoped plugin scripts (`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> || .agents/plugins/agy-matt/scripts/resolve-ticket.sh <ticket-id> <commit-sha>`), displaying a concise Dual-Layer status confirmation snippet in chat, and terminating execution cleanly with Recommend-and-Stop without invoking ConnectRPC, background signaling daemons, or manual ticket file mutations.

#### Scenario: [RUN-01] Resilient plugin-aware resolution command in Step 5
- GIVEN a worker session reaching Step 5 after passing the Double-Verification Gate and creating the verified slice git commit
- WHEN the agent executes the ticket resolution procedure
- THEN the agent executes the resilient script resolution command (`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> || .agents/plugins/agy-matt/scripts/resolve-ticket.sh <ticket-id> <commit-sha>`)
- AND the resolution command executes successfully with exit code 0 regardless of whether the workspace is the plugin root or a consumer workspace
- AND the agent does NOT perform separate manual edits to ticket files
- AND the agent does NOT invoke ConnectRPC or background signaling daemons (`agentapi_client.py`)

#### Scenario: [RUN-02] Stage-gated ticket resolution clearance and state teardown
- GIVEN a worker session executing `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`
- WHEN the script resolves the ticket
- THEN it verifies that `execution-state.json` exists and records `activeStage: "STAGE_5_COMMIT_AND_RESOLVE"`
- AND it marks `5_commit_and_resolve: "COMPLETED"` in `execution-state.json`
- AND it preserves the completed execution record on disk for auditability

#### Scenario: [RUN-03] Terminal hand-off guidance and dual-layer sync confirmation
- GIVEN an implementation ticket successfully resolved on disk via `resolve-ticket.sh`
- WHEN the agent renders the completion response in the worker session
- THEN the agent emits a concise completion summary confirming on-disk update of `.scratch/<feature-slug>/task-graph.md`
- AND the agent outputs the next unblocked frontier ticket command (`/implement <next-ticket>`) or review phase recommendation (`/code-review`)
- AND the agent does NOT output any claim of dispatching cross-conversation signals to Command Center
- AND the agent terminates its turn immediately following Recommend-and-Stop discipline

### Requirement: Stage-Gated Single-Dispatch Invariant
The implementation engine SHALL enforce strict stage-gated boundaries prohibiting subagents and intermediate worker stages from resolving tickets, guaranteeing that `resolve-ticket.sh` is invoked exactly once per ticket at the final conclusion of Step 5 after the Double-Verification Gate exits with code 0, operating purely on disk with commit-based idempotency.

#### Scenario: [GATE-01] Prohibition of premature ticket resolution across intermediate stages
- GIVEN an active worker session executing Stage 1 (Builder) or Stage 2 (Active Improvement Worker)
- WHEN a subagent or intermediate stage receives its task brief
- THEN the brief's `<strict_guardrails>` explicitly forbids editing ticket markdown files in `.scratch/` or setting `Status: resolved`
- AND the subagent reports stage completion without ticket-level resolution status
- AND the primary Pipeline Coordinator is strictly barred from concluding its turn upon receiving `send_message`
- AND the primary Pipeline Coordinator independently executes the Double-Verification Gate and Step 5 `resolve-ticket.sh`

#### Scenario: [IDEMP-01] Commit-based ticket resolution idempotency without signal dispatch
- GIVEN a ticket resolution invocation via `scripts/resolve-ticket.sh <ticket-id> <commit-sha>`
- WHEN `scripts/resolve-ticket.sh` evaluates the resolution request
- THEN it inspects `session.json` to determine whether the exact `commit-sha` is already recorded in `reviewedCommits`
- AND if the commit SHA is already recorded, it outputs an idempotent confirmation message with exit code 0
- AND if the commit SHA is NOT yet recorded, it updates on-disk ticket status to `Status: resolved` and records the commit SHA in `session.json` without executing any network or ConnectRPC signaling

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

### Requirement: Security Decision Audit Trail and Transparency
The Command Center session SHALL output an explicit single-line log blockquote to chat during post-code-review phase routing, declaring whether the security audit phase was activated or bypassed based on evaluation against the Dual-Domain Attack Surface Matrix along with the exact file matches or clean evaluation reason, eliminating silent phase jumps.

#### Scenario: [ROUTE-03] Single-line audit trail emission on review phase routing
- GIVEN a review verdict evaluated against the Dual-Domain Attack Surface Matrix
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
The system SHALL provide a zero-dependency CLI executable `./scripts/report-phase.sh <phase> [verdict] [OPTIONS]` to deterministically claim phase start via `--start`, validate phase evaluation results, record phase completion in session metadata, print formatted evaluation findings directly to the terminal, and enforce a prominent STOP TURN directive without network IPC.

#### Scenario: [REPT-01] Local phase reporting and STOP TURN banner enforcement
- GIVEN an evaluation session (`/code-review` or `/security-audit`) concluding with a verified verdict (`PASS` or `FAIL`)
- WHEN `./scripts/report-phase.sh <phase> <verdict> --summary "<summary>"` is executed
- THEN it validates the phase and verdict parameters
- AND it prints a conspicuous STOP TURN banner directing the agent to conclude its turn immediately
- AND it prints the formatted evaluation summary and findings directly to the terminal stdout
- AND it exits with code 0 without invoking `agentapi_client.py` or attempting socket transmission

#### Scenario: [ERR-REPT-PARAM] Validation failure on missing or invalid phase or verdict arguments
- GIVEN an invocation of `./scripts/report-phase.sh` with missing positional arguments, an unsupported phase identifier, or an invalid verdict value
- WHEN the CLI argument parser validates the command line input
- THEN the command rejects the execution with exit code 1
- AND it outputs actionable usage diagnostics to stderr detailing valid phases (`code-review`, `security-audit`) and valid verdicts (`PASS`, `FAIL`)
- AND it guarantees that no state mutation occurs in `session.json` or `task-graph.md`

#### Scenario: [ERR-REPT-MISSING-SESSION] Missing session anchor handling during phase reporting
- GIVEN a repository state where `.scratch/<feature-slug>/session.json` is missing or corrupted
- WHEN `./scripts/report-phase.sh <phase> <verdict>` executes
- THEN the script traps the error condition safely
- AND it outputs an informative diagnostic error to stderr detailing the missing session anchor file
- AND it exits with exit code 1 without crashing or leaving half-written files

#### Scenario: [EDGE-REPT-LOCK] Git lock contention or filesystem IO error during phase verdict recording
- GIVEN an active Git lock file (`.git/index.lock`) or write-protected `session.json` during execution of `./scripts/report-phase.sh <phase> <verdict>` with `--remediated`
- WHEN the helper attempts atomic commit or session anchor update
- THEN it traps the lock contention or filesystem error safely
- AND it outputs a structured diagnostic warning detailing the active lock file or I/O failure
- AND it exits with non-zero exit code while preserving preceding repository state without marking the phase as `PASS`

### Requirement: Strict PR Airgap in Evaluation Phases
Evaluation sessions (`/code-review` and `/security-audit`) SHALL NOT draft pull request bodies, modify `.scratch/pr-body.md`, or execute `gh pr create`, isolating PR authoring exclusively to dedicated `/pr` sessions or Command Center delivery dispatchers, even when executing automated remediation via `--fix`.

#### Scenario: [AIRGAP-01] Strict ban on PR drafting in security audit session
- GIVEN an active `/security-audit` session completing its threat analysis
- WHEN the security audit report is rendered and `./scripts/report-phase.sh security-audit <verdict>` executes
- THEN the agent terminates its turn immediately with Recommend-and-Stop
- AND the agent does NOT create `.scratch/pr-body.md`
- AND the agent does NOT execute `gh pr create` or output a draft PR body in the audit session

#### Scenario: [AIRGAP-02] Strict PR airgap preservation during active remediation
- GIVEN an evaluation session executing with the `--fix` flag
- WHEN the coordinator commits the verified remediation slice
- THEN the agent terminates its turn immediately with Recommend-and-Stop
- AND the agent does NOT draft a PR body or execute `gh pr create`

### Requirement: Manual Operator Hand-Off and Terminal Recommendation
The ticket resolution and phase reporting engines SHALL format copy-pasteable 1-line execution recommendations directly in terminal standard output, empowering the human operator to manually steer transitions between tickets and SDLC phases.

#### Scenario: [HAND-01] Deterministic terminal hand-off recommendation for next unblocked ticket
- GIVEN a ticket resolved via `scripts/resolve-ticket.sh` where uncompleted downstream tickets exist in the feature DAG
- WHEN the script outputs its completion summary
- THEN it inspects the feature DAG to identify the next unblocked frontier ticket
- AND it prints an explicit copy-pasteable command (e.g. `/implement <next-ticket>`) to terminal stdout
- AND it directs the operator to execute the next ticket at their discretion

#### Scenario: [HAND-02] Final ticket resolution terminal routing to review phase
- GIVEN an execution of `scripts/resolve-ticket.sh` resolving the final pending ticket in the feature DAG
- WHEN the script evaluates overall completion
- THEN it detects that 100% of tickets in the DAG are resolved
- AND it prints a milestone completion banner to stdout
- AND it outputs the explicit copy-pasteable recommendation to proceed to `/code-review`

### Requirement: Ephemeral Worker Context and Session Isolation
The `/implement` execution engine SHALL execute sequential worker stages (Stage 1 Builder and Stage 2 Active Improvement Worker) in distinct, newly spawned subagent sessions possessing 100% clean conversation histories, and is strictly barred from reusing subagent conversation IDs across pipeline stages.

#### Scenario: [EPHM-01] Mandatory distinct subagent spawn for Stage 2 improvement worker
- GIVEN Stage 1 Builder execution has completed and produced staged changes
- WHEN the coordinator advances to Stage 2
- THEN the coordinator spawns a brand-new subagent instance via `invoke_subagent` with a clean conversation ID
- AND the new worker starts with zero token history from Stage 1 tool calls, compiler traces, or file reads

#### Scenario: [EPHM-02] Absolute prohibition of cross-stage session reuse
- GIVEN the primary Pipeline Coordinator in `/implement`
- WHEN transitioning between Stage 1 Builder and Stage 2 Active Improvement Worker
- THEN the coordinator is strictly prohibited from sending review instructions via `send_message` to the Stage 1 subagent ID
- AND all cross-stage communication is mediated exclusively by spawning fresh subagents with structured summaries

### Requirement: Three-Tag Worker Handoff Contract
The `/implement` execution engine SHALL encapsulate state transitions between sequential subagents in a standardized Three-Tag Markdown enclosure (`<original_task>`, `<prior_attempt>`, `<instructions>`), prohibiting raw tool call traces or unconstrained conversational transcripts in handoff briefs.

#### Scenario: [TAG-01] Structured three-tag prompt enclosure formatting
- GIVEN the Pipeline Coordinator preparing the brief for the Stage 2 improvement worker
- WHEN formatting the prompt
- THEN the brief encapsulates the original ticket requirements verbatim within `<original_task>`
- AND the brief encapsulates the Stage 1 completion summary, modified files, and Skepticism Disclaimer within `<prior_attempt>`
- AND the brief encapsulates the active break-and-fix directives within `<instructions>`

#### Scenario: [TAG-02] Minimal semantic boundary passing without raw execution log dumps
- GIVEN state handoff between pipeline workers
- WHEN composing handoff messages
- THEN the coordinator passes only structured markdown summaries and file pointers
- AND the coordinator is strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs into the subagent prompt

### Requirement: Bounded Verification Output Invariant
The primary Pipeline Coordinator SHALL bound terminal test runner outputs displayed in the primary chat session during Stage 4 Double-Verification Gate clearance, emitting compressed status lines upon success and reserving verbose diagnostics exclusively for non-zero failures.

#### Scenario: [BND-01] Compressed summary output on successful double-verification clearance
- GIVEN the primary coordinator executing the Double-Verification Gate terminal commands (`tsc --noEmit && npm test ...`)
- WHEN the verification commands exit with code 0
- THEN the coordinator emits only a concise summary notification indicating test counts and clean exit status to the chat transcript
- AND the coordinator does NOT dump hundreds of lines of passing test traces into the primary context

#### Scenario: [BND-02] Verbose terminal log restriction to non-zero exit failures
- GIVEN the primary coordinator executing Double-Verification Gate commands
- WHEN any command fails with non-zero exit status
- THEN the coordinator prints the relevant error diagnostics and failing assertions to the chat transcript to facilitate debugging

### Requirement: Zero-IPC Filesystem-as-Truth Lifecycle Invariant
The plugin manifest validator and test suite MUST enforce the absolute prohibition of ConnectRPC cross-conversation signaling, validating that `skills/implement/SKILL.md`, `skills/to-tickets/SKILL.md`, and helper scripts contain zero references to `agentapi_client.py send`, `[SIG-01]`, `[SIG-02]`, or `commandCenterConversationId`.

#### Scenario: [ZERO-01] Integrity validation of zero-IPC lifecycle across skills
- GIVEN the plugin integrity validator running `scripts/internal/verify_integrity.py`
- WHEN evaluating `validate_signal_dispatch_invariants` and `validate_session_brief_content`
- THEN the validator verifies the absence of `agentapi_client.py` dispatch directives in `skills/implement/SKILL.md`
- AND the validator asserts that session briefs use local terminal Recommend-and-Stop directives instead of ConnectRPC report-back instructions
- AND any presence of cross-conversation IPC triggers a validation failure

#### Scenario: [ZERO-02] Session anchor schema purity without conversation identifiers
- GIVEN the creation or validation of `.scratch/<feature-slug>/session.json`
- WHEN inspecting the JSON keys
- THEN the schema contains `feature`, `createdAt`, `activePhase`, `fixLoopCount`, and `reviewedCommits`
- AND the schema contains zero occurrences of `commandCenterConversationId`

### Requirement: Resilient Phase Reporting Cascade
The `/code-review` and `/security-audit` execution engines SHALL mandate executing the resilient phase reporting cascade (`[ -f "./scripts/report-phase.sh" ] && ./scripts/report-phase.sh <phase> <verdict> --summary "<summary>" || .agents/plugins/agy-matt/scripts/report-phase.sh <phase> <verdict> --summary "<summary>"`), eliminating `Exit 127` failures across consumer workspaces and guaranteeing atomic synchronization of `activePhase` in `.scratch/<feature-slug>/session.json`.

#### Scenario: [CASC-01] Resilient phase reporting cascade execution in evaluation runbooks
- GIVEN an evaluation session (`/code-review` Step 6 or `/security-audit` Step 5) concluding an audit
- WHEN the agent formats and executes the terminal reporting command
- THEN it MUST execute the two-stage fallback cascade checking `./scripts/report-phase.sh` before `.agents/plugins/agy-matt/scripts/report-phase.sh`
- AND the command MUST update `.scratch/<feature-slug>/session.json` with `activePhase` set to the evaluated phase
- AND it MUST display the conspicuous STOP TURN banner directing turn conclusion with Recommend-and-Stop

#### Scenario: [CASC-02] Code-review phase completion synchronization
- GIVEN a `/code-review` session completing both Standards and Spec axes
- WHEN the review concludes with both axes passing or either axis failing
- THEN Step 6 MUST execute the resilient phase reporting command with phase `code-review` and corresponding verdict `PASS` or `FAIL`
- AND the agent MUST conclude the turn immediately with Recommend-and-Stop upon observing the STOP TURN banner

### Requirement: Evaluation Reviewer Ephemeral Prompting and Bounded Output
The `/code-review` and `/security-audit` orchestration engines SHALL dispatch reviewer subagents using the standardized Three-Tag enclosure (`<original_task>`, `<context_pointers>`, `<instructions>`) and enforce the Bounded Verification Output Invariant (`[BND-01]`, `[BND-02]`), persisting exhaustive findings to disk while bounding chat transcript summaries to 15 lines or fewer.

#### Scenario: [EVLP-01] Three-tag reviewer subagent prompt enclosure
- GIVEN `/code-review` or `/security-audit` spawning reviewer subagents via `invoke_subagent`
- WHEN constructing the subagent prompts
- THEN the prompt MUST enclose target diff boundaries or commits within `<original_task>`
- AND the prompt MUST enclose rules, standards pointers, or threat vector definitions within `<context_pointers>`
- AND the prompt MUST enclose review and reporting directives within `<instructions>`

#### Scenario: [EVLP-02] Bounded evaluation output in chat transcript
- GIVEN reviewer subagents returning evaluation findings with code evidence hunks
- WHEN synthesizing the review or security audit report
- THEN the authoritative detailed report MUST be written to disk in `.scratch/security/audit-<sha>.md` or `<artifact-dir>/code-review-<id>.md`
- AND the chat transcript MUST present only a bounded verdict summary table of 15 lines or fewer
- AND the primary coordinator context window remains protected from raw hunk flooding

### Requirement: Opt-In Evaluation Remediation Mode
The `/code-review` and `/security-audit` skills SHALL support an explicit opt-in `--fix` flag (e.g. `/code-review --fix`, `/security-audit --fix`), authorizing the coordinator to dispatch an Ephemeral Remediation Worker in `Workspace: "inherit"` to apply verified in-place patches and regression tests, execute the Double-Verification Gate, create an atomic fix commit, and record `remediated: true` in session metadata without violating the Strict PR Airgap.

#### Scenario: [REMD-01] Ephemeral remediation worker dispatch on blocking findings
- GIVEN an evaluation session invoked with the `--fix` flag detecting blocking violations (Standards/Spec failures or Critical/High security flaws)
- WHEN the audit report is synthesized
- THEN the orchestrator dispatches a freshly spawned Ephemeral Remediation Worker with clean context in `Workspace: "inherit"`
- AND the worker patches the identified defects in-place and adds regression tests
- AND all test suites and compiler checks pass cleanly with exit code 0

#### Scenario: [REMD-02] Atomic coordinator remediation commit and session sync
- GIVEN an Ephemeral Remediation Worker that has successfully patched defects and verified tests
- WHEN reporting back to the primary Pipeline Coordinator
- THEN the coordinator verifies exit code 0 at the Double-Verification Gate
- AND the coordinator creates an atomic git commit on HEAD (`fix(review): ...` or `fix(security): ...`)
- AND the coordinator executes the resilient phase reporting cascade recording `remediated: true` and the commit SHA in `session.json`
- AND the coordinator concludes the turn immediately with Recommend-and-Stop without creating a pull request

### Requirement: Dual-Domain Threat Scoping for Security Audit
The `/security-audit` skill SHALL autonomously evaluate changed files against both Domain A (Web APIs, routes, server actions, client-server boundaries) and Domain B (CLI scripts, subprocess callers, shell interpolation, path traversal, file permissions) to determine whether an audit is required.

#### Scenario: [DUDO-01] Automated Domain B attack surface detection
- GIVEN a feature branch or commit modifying CLI scripts (`*.sh`, `*.py`), subprocess invocations, or SQLite query logic
- WHEN `/security-audit` is invoked without arguments
- THEN it detects Domain B attack surface patterns
- AND it dispatches the `security-auditor` subagent with targeted Domain B threat vectors
- AND it does NOT skip the audit due to the absence of web routes

### Requirement: Dual-Layer Task Graph Cockpit Architecture
The Task Dashboard artifact and canonical on-disk file `.scratch/<feature-slug>/task-graph.md` SHALL be structured as a Dual-Layer Cockpit comprising Layer 1 (Macro Main Flow Lifecycle Tracker table covering the 8 official SDLC phases), Layer 2 (Micro Ticket Dependency DAG and Status Progress Table), and Layer 3 (Active Frontier and Next Action Handoff execution commands).

#### Scenario: [COCKPIT-01] Macro Main Flow Lifecycle Table Structure
- GIVEN a task graph initialized or refreshed in `.scratch/<feature-slug>/task-graph.md`
- WHEN the task dashboard markdown is rendered
- THEN it MUST contain a top-level `## 🧭 Main Flow Lifecycle` table listing all 8 phases: 1. Inception & Grilling, 2. Living / Delta Spec, 3. Ticket Decomposition, 4. Implementation Swarm, 5. Two-Axis Code Review, 6. Semantic Security Audit, 7. Pull Request & Sync, 8. Retrospective
- AND each phase row MUST display Phase Number, Phase Name, Status (`✅ completed`, `🟡 in-progress`, `🔄 fix-loop (attempt N/2)`, `⏭️ bypassed`, `⚠️ escalated-to-human`, or `⬜ pending`), Executing Command, and Primary Deliverable
- AND Phase 4 (Implementation Swarm) MUST display real-time resolved ticket counts (e.g. `🟡 in-progress (2/4 resolved)`)

#### Scenario: [COCKPIT-02] Micro Ticket Dependency DAG and Status Table Integration
- GIVEN a Dual-Layer Task Graph Cockpit in `.scratch/<feature-slug>/task-graph.md`
- WHEN inspecting Layer 2
- THEN it MUST render an interactive Mermaid Dependency Graph (`graph TD`) mapping ticket relationships, marking `(Resolved)` nodes and highlighting `(Frontier)` nodes
- AND it MUST render an uncluttered Markdown status progress table mapping Ticket ID, Title, Blockers, Status (`ready-for-agent`, `🟡 in-progress`, `✅ resolved`), and Verified Commit SHA
- AND it MUST eliminate raw starter prompt blocks or fenced `/implement` code blocks from the dashboard body

### Requirement: Conditional Evaluation Feedback Loops and Dynamic Phase Status
The Task Dashboard renderer and Command Center lifecycle coordinator SHALL dynamically represent evaluation feedback loops, remediation fix rows, attack surface bypasses, and circuit breaker escalations within the Main Flow Lifecycle Tracker table.

#### Scenario: [LOOP-01] Representation of evaluation fix loops and remediation sub-rows
- GIVEN an evaluation phase (`/code-review` or `/security-audit`) that reports findings requiring remediation without the `--fix` flag
- WHEN the Command Center updates `.scratch/<feature-slug>/task-graph.md`
- THEN it updates the active evaluation phase status to `🔄 fix-loop (attempt N/2)` where N is `fixLoopCount`
- AND it renders an indented remediation sub-row (`↳ Remediation Fix`) beneath the active phase with status `🟡 in-progress`, executing command `/implement fix`, and target fix scope

#### Scenario: [LOOP-02] Representation of attack surface bypass and circuit breaker escalation
- GIVEN an evaluation phase transition in the Command Center
- WHEN diff evaluation against the Dual-Domain Attack Surface Matrix detects 0 attack surface files
- THEN Phase 6 (Semantic Security Audit) is marked as `⏭️ bypassed (0 attack surface files detected)` and Phase 7 is unblocked
- AND if `fixLoopCount` exceeds 2 for any evaluation phase, the phase status is updated to `⚠️ escalated-to-human` and automated retries halt awaiting operator intervention

### Requirement: Canonical On-Disk Task Graph Persistence
The `/to-tickets` task deconstruction engine SHALL strictly bar LLM agents from free-text markdown drafting of `task-graph.md`, mandating the programmatic invocation of `python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>` upon writing ticket files to disk, verifying or establishing the dedicated feature branch `feat/<feature-slug>`, and automatically upgrading legacy flat Mermaid task graphs into Clustered Subgraphs on rescan.

#### Scenario: [DISK-01] Mandatory deterministic CLI task graph scaffolding on ticket deconstruction
- GIVEN an active Command Center session deconstructing a specification via `/to-tickets`
- WHEN implementation ticket files are written to `.scratch/<feature-slug>/issues/`
- THEN the LLM agent is strictly barred from free-text markdown drafting or editing of `task-graph.md`
- AND the agent MUST invoke `python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>`
- AND the scaffolding engine scans ticket frontmatter from disk, validates topological acyclicity, and writes the canonical Dual-Layer Clustered Subgraph Cockpit to `.scratch/<feature-slug>/task-graph.md`
- AND the resulting task graph contains Phase 1, Phase 2, and Phase 3 marked as `✅ completed`, Phase 4 as `🟡 in-progress (0/N resolved)`, and review phases as `⬜ pending`
- AND the Command Center handoff verifies or establishes the dedicated feature branch `feat/<feature-slug>` before launching worker sessions
- AND any `/implement` execution command emitted in chat handoffs MUST be labeled with its ticket title and enclosed within a dedicated single-line markdown code block for one-click copy ergonomics

#### Scenario: [DISK-02] Brain UI Artifact mirrored projection from canonical on-disk state
- GIVEN an on-disk canonical file created at `.scratch/<feature-slug>/task-graph.md`
- WHEN the Command Center renders the user-facing task dashboard in Antigravity
- THEN the agent mirrors the exact content of `.scratch/<feature-slug>/task-graph.md` into the conversation artifact directory (`<appDataDir>/brain/<conversation-id>/task-graph.md`) via `write_file` or `edit_file`
- AND Worker Sessions in other tabs treat `.scratch/<feature-slug>/task-graph.md` as the authoritative persistence target

#### Scenario: [BAN-01] Absolute Ban on Brain Task Graph Mirroring
- GIVEN an active Command Center or Worker session running any engineering skill or script
- WHEN generating, updating, or refreshing task graph state
- THEN the session and scripts are strictly barred from invoking `write_file` or `edit_file` on `<appDataDir>/brain/<conversation-id>/task-graph.md`
- AND all task graph state is maintained exclusively within `.scratch/<feature-slug>/task-graph.md` on the physical workspace filesystem

#### Scenario: [ERR-DISK-01] IO failure and read-only filesystem error handling during on-disk persistence
- GIVEN a feature directory `.scratch/<feature-slug>/` on a read-only filesystem or with restricted write permissions
- WHEN `/to-tickets` or `write_canonical_task_dashboard` attempts to persist `task-graph.md`
- THEN the engine raises a deterministic `IOError` or `PermissionError` with an actionable failure message specifying the unwriteable file path
- AND the engine strictly refuses to silently fall back to conversation brain UI artifacts or in-memory volatile storage

#### Scenario: [EDGE-DISK-01] Automated parent directory creation for deeply nested or uninitialized feature paths
- GIVEN a feature slug where `.scratch/<feature-slug>/` or its parent directory does not yet exist
- WHEN `write_canonical_task_dashboard` is invoked with the target path
- THEN the persistence engine automatically creates all necessary parent directories using `parents=True, exist_ok=True`
- AND the canonical on-disk `task-graph.md` is successfully written without directory traversal or existence errors

#### Scenario: [EDGE-UPGRADE-01] In-place upgrade of legacy flat Mermaid graphs to clustered subgraphs
- GIVEN an existing pre-ADR-0040 feature directory containing a legacy `task-graph.md` with flat unclustered Mermaid nodes or CSS classes
- WHEN `resolve_ticket.py --render-dashboard` or `recover_malformed_dashboard` executes on the directory
- THEN the engine parses the existing ticket states and commit SHAs without data loss
- AND the engine rewrites the Mermaid block using native Clustered Subgraphs (`S_RESOLVED`, `S_IN_PROGRESS`, `S_FRONTIER`, `S_BLOCKED`)
- AND all existing verified commit SHAs, lifecycle overrides, and ticket statuses are preserved

#### Scenario: [ERR-SCAFFOLD-EMPTY] Deterministic scaffolding rejection when issues directory is missing or empty
- GIVEN a command invocation `python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>` for a feature slug lacking ticket files
- WHEN the `.scratch/<feature-slug>/issues/` directory does not exist or contains zero `.md` ticket files
- THEN the scaffolding engine aborts with exit code 1
- AND the engine outputs diagnostic `[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/<feature-slug>/issues/. Deconstruct spec before rendering dashboard.`
- AND the engine strictly refuses to synthesize an empty or hallucinated `task-graph.md` file

#### Scenario: [EDGE-UPGRADE-CONFLICT] Seamless preservation of historical phase overrides and commit evidence during legacy upgrade
- GIVEN an existing legacy flat `task-graph.md` containing manual Phase status overrides (e.g. `Phase 1: bypassed`) and historical verified commit SHAs
- WHEN `python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>` executes the upgrade to Clustered Subgraphs
- THEN the upgrade engine extracts and preserves all historical commit SHAs in the 5-column status table
- AND the engine preserves all existing phase status annotations and deliverable paths in Layer 1
- AND the resulting clustered dashboard accurately reflects all completed historical work without resetting progress

### Requirement: In-Place Command Center Dashboard Refresh
The Command Center agent SHALL automatically re-scan `.scratch/<feature-slug>/task-graph.md` and `.scratch/<feature-slug>/issues/` on disk via `rescan_and_refresh_dashboard`, update `.scratch/<feature-slug>/task-graph.md` directly on the workspace filesystem without writing to `<appDataDir>/brain/`, render downstream evaluation phases in explicit readiness states when upstream stages complete, and emit the standardized Lean 3-Line Summary handoff whenever the operator provides input or reports ticket resolution.

#### Scenario: [REFRESH-01] Autonomous on-disk re-scan and task-graph.md refresh upon operator input
- GIVEN an operator returning to the Command Center session tab after executing a ticket in a worker session
- WHEN the operator sends an update message or prompt to the Command Center
- THEN the Command Center agent immediately re-scans `.scratch/<feature-slug>/task-graph.md` and `.scratch/<feature-slug>/issues/` on disk via `rescan_and_refresh_dashboard`
- AND the agent writes the updated state directly to `.scratch/<feature-slug>/task-graph.md` on the workspace filesystem
- AND the agent does NOT invoke `write_file` or `edit_file` to create or update any file in `<appDataDir>/brain/<conversation-id>/`

#### Scenario: [REFRESH-02] Dynamic frontier recalculation and Lean 3-Line Summary handoff
- GIVEN an in-place refreshed task dashboard in `.scratch/<feature-slug>/task-graph.md`
- WHEN formatting the chat handoff response in the Command Center
- THEN the agent recalculates unblocked active frontier tickets from the refreshed on-disk state
- AND the agent emits the standardized Lean 3-Line Summary (`📊 **Progress**`, `🎯 **Active Frontier**`, `📁 **Task Graph**` with a clickable `file://` link) to the chat transcript
- AND if all active frontier tickets are `in-progress`, the second line displays `🎯 **Active Frontier**: ⏳ Standby (active tickets in-progress)`
- AND if all tickets in the DAG are resolved, Phase 4 is marked `✅ completed` and Phase 5 (`Two-Axis Code Review`) is rendered as `⏳ ready-for-review` in `task-graph.md`, while `session.json` records target `activePhase` as `"code-review"`
- AND the second line transitions to `🎯 **Next Phase**: /code-review`

#### Scenario: [ERR-REFRESH-01] Resilient regeneration when on-disk task-graph.md is corrupt, empty, or missing
- GIVEN an active Command Center session triggered to refresh its dashboard upon operator input
- WHEN `.scratch/<feature-slug>/task-graph.md` is deleted, empty, or contains corrupted non-markdown content
- THEN `rescan_and_refresh_dashboard` reconstructs the entire Dual-Layer Task Graph Cockpit directly from valid ticket markdown files in `.scratch/<feature-slug>/issues/`
- AND the engine safely regenerates and rewrites `.scratch/<feature-slug>/task-graph.md` in-place on the workspace filesystem
- AND the Command Center emits the refreshed Lean 3-Line Summary without crashing the session

#### Scenario: [EDGE-REFRESH-01] Concurrency resilience during simultaneous worker resolution and dashboard refresh
- GIVEN a worker session currently executing `resolve-ticket.sh` while the Command Center session simultaneously processes operator input
- WHEN a ticket file in `.scratch/<feature-slug>/issues/` is temporarily mid-write or partially flushed
- THEN the dashboard refresh engine validates ticket YAML frontmatter completeness before computing the active frontier
- AND if partial content is detected, the engine retries the file read with exponential backoff or maintains preceding valid state
- AND no race condition corrupts `.scratch/<feature-slug>/task-graph.md` or duplicates active frontier tickets

#### Scenario: [EDGE-REFRESH-02] Stale or missing session anchor metadata fallback during dashboard refresh
- GIVEN a feature directory where `.scratch/<feature-slug>/session.json` is missing, unparseable, or contains a stale `activePhase`
- WHEN `rescan_and_refresh_dashboard` or `format_command_center_reaction` evaluates the feature state
- THEN the engine derives the accurate macro phase directly from ticket status counts in `.scratch/<feature-slug>/issues/`
- AND the engine re-synthesizes a valid default session anchor on disk without raising unhandled exceptions

### Requirement: Lean 3-Line Summary Protocol
The Command Center (`/to-tickets`), Worker Sessions (`/implement`), and CLI resolution helper (`scripts/resolve-ticket.sh`) SHALL strictly emit concise 3-line status and handoff notifications in chat, preserving LLM context windows and eliminating diagram transcript bloat.

#### Scenario: [SUMM-01] Standardized 3-line chat notification format
- GIVEN any lifecycle status report or execution handoff across Command Center, Worker Sessions, or CLI helpers
- WHEN formatting the chat notification response
- THEN the output MUST strictly adhere to the standardized 3-line format: Line 1 `📊 **Progress**: \`X/N resolved\` *(Phase: <Phase Name>)*`, Line 2 `🎯 **Active Frontier**: /implement .scratch/<slug>/issues/<NN>-<name>.md`, and Line 3 ``📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///absolute/path/to/.scratch/<slug>/task-graph.md)``
- AND Line 3 MUST format a valid markdown link using the absolute `file://` URI scheme pointing to the on-disk task graph

#### Scenario: [SUMM-02] Prohibition of full table and Mermaid DAG dumps in chat transcripts
- GIVEN an agent generating a progress report, ticket handoff, or completion notice
- WHEN composing the chat response
- THEN the agent is strictly prohibited from emitting Markdown lifecycle tables, ticket status progress tables, or Mermaid graph blocks (`graph TD`) in the chat transcript
- AND all tabular tracking and visual Mermaid dependency graphs reside exclusively inside `.scratch/<feature-slug>/task-graph.md` on the workspace filesystem

#### Scenario: [SUMM-03] Multi-frontier formatting as copy-pasteable bullet list
- GIVEN a task graph state where multiple independent tickets are simultaneously unblocked on the active frontier
- WHEN the agent formats the `🎯 **Active Frontier**` section of the lean summary
- THEN each unblocked ticket command (`/implement .scratch/<slug>/issues/<NN>-<name>.md`) is emitted as a concise bullet item or pipe-separated item
- AND each item provides a clean, copy-pasteable 1-line execution command for the operator

#### Scenario: [SUMM-04] 100% DAG completion and standby active frontier state handling
- GIVEN an evaluation of active frontier tickets during lean summary formatting
- WHEN all active frontier tickets currently have `Status: in-progress`
- THEN Line 2 emits `🎯 **Active Frontier**: ⏳ Standby (active tickets in-progress)`
- AND WHEN all tickets in the DAG reach `Status: resolved`
- THEN Line 2 transitions to `🎯 **Next Phase**: /code-review` and directs the operator to the downstream review phase

#### Scenario: [ERR-SUMM-01] Strict enforcement and stripping of prohibited transcript diagram and table dumps
- GIVEN an agent, skill, or formatting helper attempting to output a chat response containing raw Mermaid blocks (````mermaid` or `graph TD`) or Markdown status tables
- WHEN formatting the chat notification under the Lean 3-Line Summary Protocol
- THEN the formatting engine strips or rejects the diagram and table blocks from the chat output
- AND the output is strictly bounded to the standardized 3-line summary containing the clickable `file://` link to `.scratch/<feature-slug>/task-graph.md`

#### Scenario: [EDGE-SUMM-01] Graceful handoff formatting when no tickets exist or issues directory is empty
- GIVEN a task graph initialized with an empty issue tracker directory containing zero ticket files
- WHEN the agent or helper formats the chat handoff notification
- THEN Line 1 reports `📊 **Progress**: \`0/0 resolved\` *(Phase: Inception & Grilling)*`
- AND Line 2 reports `🎯 **Active Frontier**: ⚠️ No executable tickets found in task graph`
- AND Line 3 provides a valid clickable `file://` link to the initialized on-disk `.scratch/<feature-slug>/task-graph.md`

#### Scenario: [EDGE-SUMM-02] Multiple simultaneous unblocked frontier tickets formatting with mixed status
- GIVEN a task graph with 3 unblocked frontier tickets where 1 ticket has `Status: in-progress` and 2 tickets have `Status: ready-for-agent`
- WHEN the agent formats the `🎯 **Active Frontier**` section of the lean summary
- THEN the in-progress ticket is filtered out from executable handoff commands per Dynamic Frontier Filtering
- AND Line 2 lists copy-pasteable 1-line `/implement` commands exclusively for the 2 remaining unassigned tickets
- AND the total resolved count in Line 1 accurately excludes in-progress tickets

### Requirement: Internal Python Task Dashboard API Backward Compatibility
The internal task dashboard and integrity validation modules in `scripts/internal/verify_integrity.py` and `scripts/internal/resolve_ticket.py` SHALL maintain backward-compatible function signatures while deprecating brain artifact writes as safe no-ops and enforcing zero-brain-mirroring and lean chat handoff rules.

#### Scenario: [API-01] Safe no-op deprecation of artifact_path parameter
- GIVEN callers invoking `write_canonical_task_dashboard`, `rescan_and_refresh_dashboard`, or `format_command_center_reaction` with an explicit `artifact_path` argument
- WHEN these functions execute
- THEN they persist or refresh `.scratch/<feature-slug>/task-graph.md` on disk
- AND they safely ignore `artifact_path` without throwing exceptions or writing any files to `<appDataDir>/brain/`
- AND existing downstream callers and tests pass without breaking signature incompatibilities

#### Scenario: [API-02] Chat handoff formatting engine compliance
- GIVEN `format_chat_handoff`, `format_command_center_reaction`, or `format_operator_handoff` generating chat output
- WHEN formatting completion or handoff strings
- THEN the output conforms to the Lean 3-Line Summary Protocol containing progress metrics, active frontier commands, and absolute `file://` links to `.scratch/<feature-slug>/task-graph.md`
- AND the output contains zero raw Markdown status tables or Mermaid graph code blocks

#### Scenario: [API-03] Integrity validator enforcement of zero brain mirroring and 3-line summary
- GIVEN the plugin integrity validator running `validate_ticket_deconstruction_invariants` and `validate_command_center_refresh_invariants`
- WHEN evaluating `skills/to-tickets/SKILL.md`, `skills/implement/SKILL.md`, and helper scripts
- THEN the validator asserts that task graphs persist exclusively to `.scratch/<feature-slug>/task-graph.md` with zero references to Brain UI Artifact mirroring
- AND the validator asserts that chat handoff and reaction runbooks adhere strictly to the Lean 3-Line Summary format and prohibition of transcript diagram dumps

#### Scenario: [ERR-API-01] Malformed ticket frontmatter handling in tracker scan
- GIVEN an issue ticket in `.scratch/<feature-slug>/issues/` with missing closing `---` delimiters or invalid YAML syntax
- WHEN `scan_tickets_from_tracker` or `rescan_and_refresh_dashboard` parses the issues directory
- THEN the parser catches `FrontmatterParseError` for the malformed file
- AND the parser logs a diagnostic warning and skips the corrupt ticket without crashing the overall task graph scan for remaining valid tickets

#### Scenario: [EDGE-API-01] Non-existent feature directory or invalid ticket path resolution
- GIVEN a caller passing a non-existent directory path or broken ticket file reference to `_resolve_feature_dir` or `rescan_and_refresh_dashboard`
- WHEN the helper function attempts to resolve the feature root
- THEN the function raises a descriptive `FileNotFoundError` or returns safe default values (`("", [], False)`)
- AND the engine prevents creating orphaned files or writing outside the workspace `.scratch/` boundary

### Requirement: Two-Axis Code Review On-Disk Reporting & Brain Artifact Deprecation
The `/code-review` engine SHALL persist detailed two-axis review reports directly and exclusively to `.scratch/<feature-slug>/code-review.md` on the physical workspace filesystem, permanently barring the use of Antigravity Brain UI Artifact cards and emitting a token-bounded chat summary with a clickable `file://` link.

#### Scenario: [REV-01] Two-Axis Code Review on-disk report persistence
- GIVEN an active code review session executing `/code-review`
- WHEN synthesizing the final two-axis review report
- THEN the agent writes the complete review markdown directly to `.scratch/<feature-slug>/code-review.md` on the workspace filesystem using `write_file` without `ArtifactMetadata`
- AND the agent is strictly prohibited from writing or mirroring the report into `<appDataDir>/brain/<conversation-id>/`
- AND zero Antigravity Brain UI Artifact cards are created for code review reports

#### Scenario: [REV-02] Code review lean chat summary with direct file link
- GIVEN a completed two-axis code review
- WHEN presenting the review completion response in the chat transcript
- THEN the agent emits a concise, token-bounded summary displaying the axis verdicts, summary of findings, and a clickable `file://` link pointing directly to `.scratch/<feature-slug>/code-review.md`
- AND the agent is strictly prohibited from dumping the full multi-page code review report into the chat transcript

#### Scenario: [ERR-REV-01] Resilient fallback directory resolution for standalone review runs
- GIVEN a code review executed outside of an active feature branch or where `.scratch/<feature-slug>/` cannot be resolved
- WHEN persisting the review report
- THEN the engine writes the report to `.scratch/reports/code-review-<timestamp>.md` on the workspace filesystem
- AND the agent emits a valid clickable `file://` link to the fallback report path without writing to `<appDataDir>/brain/`

### Requirement: Semantic Security Audit On-Disk Reporting & Brain Artifact Deprecation
The `/security-audit` engine SHALL persist detailed security audit reports directly and exclusively to `.scratch/<feature-slug>/security-audit.md` on the physical workspace filesystem, permanently barring the use of Antigravity Brain UI Artifact cards and emitting a token-bounded chat summary with a clickable `file://` link.

#### Scenario: [SEC-01] Semantic Security Audit on-disk report persistence
- GIVEN an active security audit session executing `/security-audit`
- WHEN synthesizing the final security audit report
- THEN the agent writes the complete audit markdown directly to `.scratch/<feature-slug>/security-audit.md` on the workspace filesystem using `write_file` without `ArtifactMetadata`
- AND the agent is strictly prohibited from writing or mirroring the report into `<appDataDir>/brain/<conversation-id>/`
- AND zero Antigravity Brain UI Artifact cards are created for security audit reports

#### Scenario: [SEC-02] Security audit lean chat summary with direct file link
- GIVEN a completed semantic security audit
- WHEN presenting the audit completion response in the chat transcript
- THEN the agent emits a concise, token-bounded summary displaying the overall gate verdict, critical/high findings count, and a clickable `file://` link pointing directly to `.scratch/<feature-slug>/security-audit.md`
- AND the agent is strictly prohibited from dumping the full multi-page security report into the chat transcript

#### Scenario: [ERR-SEC-01] Resilient fallback directory resolution for standalone audit runs
- GIVEN a security audit executed outside of an active feature branch or where `.scratch/<feature-slug>/` cannot be resolved
- WHEN persisting the security report
- THEN the engine writes the report to `.scratch/security/security-audit-<sha>.md` on the workspace filesystem
- AND the agent emits a valid clickable `file://` link to the fallback report path without writing to `<appDataDir>/brain/`

### Requirement: Atomic Ticket Claiming & Concurrency-Safe Frontier Handoff
The `/implement` execution engine and ticket resolution helper (`scripts/resolve-ticket.sh`) SHALL atomically synchronize ticket claiming (`Status: in-progress`) directly to both the ticket markdown file and `.scratch/<feature-slug>/task-graph.md` on disk, and strictly filter out in-progress tickets from downstream execution handoffs to prevent duplicate dispatch across concurrent sessions.

#### Scenario: [CLAIM-01] Atomic on-disk ticket claiming across issue and task-graph
- GIVEN an agent starting work on a ticket via `/implement <ticket-ref>` in a worker session
- WHEN the agent claims the ticket on Turn 1 before dispatching background subagents
- THEN the engine updates the ticket file frontmatter to `**Status:** in-progress`
- AND the engine updates `.scratch/<feature-slug>/task-graph.md` on disk to mark the ticket row as `🟡 in-progress` and the Mermaid node as `(In Progress)`
- AND concurrent sessions reading `task-graph.md` or the issue tracker immediately observe that the ticket is actively being worked on

#### Scenario: [CLAIM-02] Worker session next-step frontier filtering (Anti-Duplicate-Dispatch)
- GIVEN a worker session completing a ticket and running `resolve-ticket.sh`
- WHEN formatting the downstream next-steps execution handoff
- THEN `format_operator_handoff` inspects on-disk ticket statuses and strictly filters out any ticket that is already `in-progress` in another session
- AND the handoff command emits `/implement` commands exclusively for unworked tickets (`Status: ready-for-agent`)
- AND if all unblocked frontier tickets are currently in-progress in other sessions, the handoff emits `> ⏳ Standby: All active frontier tickets are currently in-progress in other sessions.`

#### Scenario: [ERR-CLAIM-01] Safe fallback when task-graph.md is missing during ticket claiming
- GIVEN a worker session claiming a ticket in a project or branch where `task-graph.md` does not yet exist
- WHEN executing the ticket claim procedure
- THEN the engine successfully updates the ticket markdown file to `**Status:** in-progress`
- AND the engine safely skips `task-graph.md` update without throwing unhandled exceptions or crashing the session

### Requirement: Topological DAG Integrity Gate & Kahn's Algorithm Validation
The `/to-tickets` deconstruction engine and task graph renderer SHALL execute topological sorting and cycle detection via Kahn's algorithm across all issue blocker definitions prior to writing or refreshing `.scratch/<feature-slug>/task-graph.md`, immediately rejecting circular dependencies or orphan blockers with an actionable error.

#### Scenario: [DAG-01] Topological sorting and acyclicity verification on ticket deconstruction
- GIVEN a set of decomposed tickets in `.scratch/<feature-slug>/issues/` with valid acyclic blocking relationships
- WHEN the deterministic scaffolding engine or `resolve_ticket.py` processes the dependency graph
- THEN the engine executes Kahn's algorithm to compute the topological sort order
- AND the engine verifies the graph is a directed acyclic graph (DAG) with zero cycles
- AND the engine writes or refreshes `.scratch/<feature-slug>/task-graph.md` with accurately partitioned subgraphs and frontier tickets

#### Scenario: [ERR-DAG-CYCLE] Immediate rejection with exit code 1 when circular blocking dependency is detected
- GIVEN a set of tickets containing a circular blocking cycle (e.g. Ticket 02 blocked by Ticket 03, and Ticket 03 blocked by Ticket 02, or self-referential blockers)
- WHEN `resolve_ticket.py --render-dashboard` or topological validation executes
- THEN the engine aborts immediately with exit code 1
- AND the engine outputs an actionable error diagnostic `[ERR-DAG-CYCLE] Deadlock detected: Circular dependency detected involving ticket(s): <cycle-ticket-ids>. Please resolve blockers.`
- AND the engine strictly refuses to commit, persist, or activate deadlocked task graph artifacts

#### Scenario: [ERR-DAG-ORPHAN] Handling invalid or non-existent blocker references
- GIVEN a ticket declaring a blocker reference that does not correspond to any existing ticket ID in the feature issues directory
- WHEN `resolve_ticket.py` or the task graph scaffolding engine evaluates graph dependencies
- THEN the engine detects the orphan blocker reference
- AND the engine outputs an explicit diagnostic warning identifying the missing blocker ticket ID and dependent ticket
- AND the engine prevents the orphan reference from corrupting Mermaid arrow syntax or stalling the active frontier calculation

#### Scenario: [EDGE-DAG-SELF-REF] Immediate detection and rejection of self-referential blocker dependencies
- GIVEN a ticket markdown file declaring its own ticket identifier in its blockers frontmatter (e.g. Ticket 02 blocked by Ticket 02)
- WHEN `resolve_ticket.py --render-dashboard` or topological sort validation executes
- THEN the engine detects the immediate self-loop cycle
- AND the engine immediately halts with exit code 1
- AND the engine outputs actionable diagnostic `[ERR-DAG-CYCLE] Deadlock detected: Self-referential blocker loop detected for ticket 02. A ticket cannot block itself.`
- AND the engine strictly prevents corrupt task graph generation on disk

### Requirement: On-Disk Task Graph Template Contract
The `/to-tickets` skill SHALL maintain an authoritative on-disk visual template at `skills/to-tickets/resources/task-graph-template.md` defining the exact markdown structure for Layer 1 Lifecycle table, Layer 2 Clustered Subgraph Mermaid diagram, and the 5-column ticket status table, serving as the canonical structural contract for deterministic generation and manual review.

#### Scenario: [TMPL-01] Authoring and maintaining task-graph-template.md as canonical visual contract
- GIVEN the `/to-tickets` skill assets and resources
- WHEN inspecting `skills/to-tickets/resources/task-graph-template.md`
- THEN the template file MUST define the canonical Dual-Layer Task Graph Cockpit structure containing Layer 1 (Macro 8-phase Lifecycle Tracker table), Layer 2 (Clustered Subgraphs in Mermaid `graph TD` with `S_RESOLVED`, `S_IN_PROGRESS`, `S_FRONTIER`, `S_BLOCKED`), and the 5-column status table (`| Ticket | Title | Blockers | Status | Verified Commit |`)
- AND the template MUST contain zero raw starter prompt code blocks or Layer 3 code fences
- AND downstream generators and schema validators align with this physical template contract

#### Scenario: [ERR-TMPL-CORRUPT] Automated rejection of schema drift and corrupted structure in task-graph-template.md
- GIVEN an unauthorized alteration to `skills/to-tickets/resources/task-graph-template.md` that drops mandatory table columns, mangles Markdown table pipes, or removes required clustered subgraphs (`S_RESOLVED`, `S_IN_PROGRESS`, `S_FRONTIER`, `S_BLOCKED`)
- WHEN template validation or repository integrity verification (`scripts/verify-plugin-integrity.sh`) audits the template file
- THEN the validator rejects the altered template with exit code 1
- AND the validator reports an explicit error `[ERR-TMPL-CORRUPT] task-graph-template.md violates canonical Dual-Layer Cockpit schema contract`
- AND downstream ticket deconstruction is prevented from scaffolding invalid dashboards

#### Scenario: [EDGE-TMPL-PROMPT-FENCE] Static verification rejecting forbidden prompt code fences in template contract
- GIVEN an edit to `skills/to-tickets/resources/task-graph-template.md` attempting to re-introduce raw starter prompt code fences or `## Layer 3` handoff blocks
- WHEN the template file is audited against `[DASH-01]` and `[SUMM-02]` dashboard rules
- THEN the validator detects the forbidden triple-backtick prompt code fences or Layer 3 header
- AND the validator raises diagnostic `[ERR-TMPL-PROMPT-FENCE] task-graph-template.md must remain purely visual and contain zero raw starter prompt code blocks`
- AND the check fails with exit code 1 until prompt fences are removed

#### Scenario: [ERR-TMPL-IO] Graceful handling of missing or inaccessible template file
- GIVEN a clean workspace where `skills/to-tickets/resources/task-graph-template.md` is deleted, unreadable, or missing prior to Ticket 01 scaffolding
- WHEN an automated tool or operator attempts to read the template file
- THEN the tool traps the missing file condition with diagnostic `[ERR-TMPL-NOT-FOUND] Canonical task graph template missing at skills/to-tickets/resources/task-graph-template.md`
- AND the scaffolding runner falls back to built-in programmatic template strings in `resolve_ticket.py` without throwing unhandled exceptions

### Requirement: Ultra-Lean Worker Starter Command Generation
The Command Center session SHALL emit minimal, copy-pasteable single-line execution commands wrapped in 4-backtick bash code blocks (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`) for unblocked tickets on the active DAG frontier, completely eliminating conversational narrative boilerplate, hardcoded Indonesian text, and redundant metadata sediment while supporting both single-ticket and multi-frontier presentation.

#### Scenario: [LEAN-WORKER-01] Single unblocked ticket 1-line command generation
- GIVEN a single unblocked active frontier ticket in the Command Center
- WHEN the Command Center formats the worker starter handoff
- THEN it emits a minimal 1-line execution command wrapped in a 4-backtick bash code block using the explicit ticket path: `/implement .scratch/<feature-slug>/issues/01-<slug>.md`
- AND the emitted command contains zero conversational narrative text, no Indonesian boilerplate ("Saya ingin...", "Instruksi Pengerjaan:"), and no redundant Context or Verification line copies

#### Scenario: [LEAN-WORKER-02] Multi-frontier parallel worker starter command generation
- GIVEN multiple unblocked active frontier tickets on the DAG in the Command Center
- WHEN the Command Center formats active frontier recommendations in chat
- THEN it emits distinct, copy-pasteable 1-line execution commands wrapped in 4-backtick bash code blocks for each unblocked ticket (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`)
- AND each command is copy-pasteable into independent parallel worker tabs without prompt sediment or clipboard fatigue

#### Scenario: [LEAN-WORKER-03] Final frontier worker starter command generation without narrative warnings
- GIVEN the final remaining unblocked ticket on the DAG prior to full DAG resolution
- WHEN the Command Center generates the starter command for the final ticket
- THEN it emits the standardized 1-line execution command enclosed in a 4-backtick bash code block (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`)
- AND all legacy narrative final frontier warnings and Indonesian completion directives are completely purged from the generated command block

#### Scenario: [ERR-LEAN-WORKER-01] Malformed ticket path or missing ticket identifier rejection
- GIVEN a ticket input with an unresolvable path, missing identifier, or malformed YAML frontmatter
- WHEN the Command Center formats the worker starter handoff via `format_worker_brief`
- THEN validation fails and prompt generation for that invalid ticket is halted with a structured diagnostic alert
- AND no invalid or empty execution command block is emitted into the chat stream

#### Scenario: [ERR-LEAN-WORKER-02] Missing ticket file on disk or filesystem permission denial
- GIVEN an active frontier ticket reference whose file is missing from `.scratch/<feature-slug>/issues/` or inaccessible due to filesystem read permission denial
- WHEN the Command Center attempts to format the worker starter handoff
- THEN the generator flags the missing file error without crashing the Command Center session
- AND it emits an actionable diagnostic advising the operator to inspect `.scratch/<feature-slug>/issues/` or re-scaffold tickets

#### Scenario: [EDGE-LEAN-WORKER-01] Standby notification on zero unblocked frontier tickets
- GIVEN a task graph where all active frontier tickets are currently marked in-progress or blocked by unresolved upstream dependencies
- WHEN the Command Center evaluates the active frontier for worker starter command generation
- THEN it suppresses the emission of `/implement` command blocks
- AND it outputs an informational standby status notification directing the operator to wait for in-flight worker completion

### Requirement: Phase Start Claim Protocol and Readiness State Transitions
The phase reporting infrastructure SHALL support explicit phase start claiming via `./scripts/report-phase.sh <phase> --start`, atomically transitioning evaluation phases from readiness (`⏳ ready-for-<phase>`) to active execution (`🟡 in-progress`) in `.scratch/<feature-slug>/task-graph.md`, validating upstream prerequisites, cascading downstream readiness upon `PASS` verdicts, and safely handling race conditions or I/O lock contentions.

#### Scenario: [PHASE-START-01] Explicit phase start claim via report-phase.sh --start
- GIVEN a feature workflow where an evaluation phase (`code-review` or `security-audit`) is in readiness state (`⏳ ready-for-review` or `⏳ ready-for-audit`) in `.scratch/<feature-slug>/task-graph.md`
- WHEN `./scripts/report-phase.sh <phase> --start` is executed at Step 1 of the evaluation runbook
- THEN the script validates that upstream prerequisites are satisfied
- AND it atomically updates `.scratch/<feature-slug>/task-graph.md` on disk, converting the phase status from `⏳ ready-for-<phase>` to `🟡 in-progress`
- AND it updates `activePhase` in `.scratch/<feature-slug>/session.json` to reflect `<phase>`
- AND it exits cleanly with exit code 0 and prints a phase start confirmation message to stdout without invoking network IPC

#### Scenario: [PHASE-PASS-01] Downstream readiness cascade on PASS verdict
- GIVEN an evaluation phase completing with verdict `PASS` via `./scripts/report-phase.sh <phase> PASS [OPTIONS]`
- WHEN the report phase helper records the successful evaluation
- THEN if Phase 5 (`code-review`) passes, it marks Phase 5 as `✅ completed` and transitions Phase 6 (`security-audit`) from `⬜ pending` to `⏳ ready-for-audit` in `task-graph.md`
- AND if Phase 6 (`security-audit`) passes (or is marked bypassed with 0 attack surface files detected), it marks Phase 6 as `✅ completed` (or `⏭️ bypassed`) and transitions Phase 7 (`pr`) from `⬜ pending` to `⏳ ready-for-pr` in `task-graph.md`
- AND when Phase 7 (`pr`) completes, it marks Phase 7 as `✅ completed`
- AND `task-graph.md` accurately reflects unblocked downstream phases as ready rather than false in-progress

#### Scenario: [ERR-PHASE-START-01] Premature phase start rejection on unfulfilled prerequisites
- GIVEN a feature directory where upstream phase prerequisites are not satisfied (e.g. attempting `--start` on `code-review` when Phase 4 tickets remain unresolved, or attempting `--start` on `security-audit` when `code-review` has not cleared with `PASS`)
- WHEN `./scripts/report-phase.sh <phase> --start` is executed
- THEN the execution halts and rejects the phase start claim
- AND it outputs an actionable diagnostic error to stderr detailing the unfulfilled upstream prerequisite
- AND `.scratch/<feature-slug>/task-graph.md` remains unmodified on disk without corrupting preceding phase states
- AND the command exits with exit code 1

#### Scenario: [EDGE-PHASE-START-01] Idempotent phase start on already active phase
- GIVEN a feature workflow where `<phase>` in `.scratch/<feature-slug>/task-graph.md` is already marked `🟡 in-progress`
- WHEN `./scripts/report-phase.sh <phase> --start` is executed repeatedly on that same phase
- THEN the script detects that the phase is already actively in-progress
- AND it logs an informational diagnostic indicating the phase is already in-progress
- AND it preserves the existing `task-graph.md` and `session.json` state without duplicating rows or corrupting markdown tables
- AND it exits cleanly with exit code 0

#### Scenario: [EDGE-PHASE-START-LOCK] Git lock contention or filesystem IO errors during phase start
- GIVEN an active Git lock file (`.git/index.lock`) or filesystem I/O permission error during execution of `./scripts/report-phase.sh <phase> --start`
- WHEN the helper attempts atomic write or state updates
- THEN it traps the error condition safely without truncating or zero-byte corrupting `.scratch/<feature-slug>/task-graph.md`
- AND it outputs a structured error diagnostic detailing the lock contention or filesystem failure
- AND it exits with non-zero exit code while preserving preceding on-disk state

#### Scenario: [ERR-PHASE-START-INVALID-PHASE] Rejection of invalid or unsupported phase identifier with --start
- GIVEN an invocation of `./scripts/report-phase.sh <phase> --start` with an invalid, unsupported, or empty phase identifier (e.g. `to-tickets`, `implementation`, or `invalid-phase`)
- WHEN the CLI argument parser parses and validates the arguments
- THEN the command rejects the phase start claim
- AND it outputs a clear diagnostic error to stderr detailing the permitted evaluation phases for `--start` (`code-review`, `security-audit`, `pr`)
- AND it preserves all existing `task-graph.md` and `session.json` states without mutation
- AND it exits with exit code 1

#### Scenario: [EDGE-PHASE-START-RACE] Concurrent phase start claims on the same feature track
- GIVEN two concurrent evaluation sessions attempting to execute `./scripts/report-phase.sh <phase> --start` simultaneously for the same feature
- WHEN the atomic file replacement operations execute against `.scratch/<feature-slug>/task-graph.md`
- THEN the helper executes atomic file replacement via temporary files with unique process IDs and random UUIDs
- AND the final `task-graph.md` state reflects `🟡 in-progress` without line corruption, truncated tables, or lost phase rows
- AND both processes exit cleanly with exit code 0

### Requirement: Canonical 25-Skill Suite Restoration and Decommissioned Skill Rejection
The plugin manifest (`plugin.json`), integrity validator (`scripts/internal/verify_integrity.py#ManifestValidator`), lexical routing evaluator (`scripts/internal/verify_routing.py#RoutingEngine`), and orchestration rules (`rules/AGENTS.md`, `rules/orchestration/trigger-a-spec-and-implementation.md`) MUST permanently decommission `/implement-spec` (`skills/implement-spec/`, `evals/cases/implement-spec.json`, and `Sub-Trigger A1`), enforce the canonical 25-skill suite, reclaim expanded rule byte budget in `rules/AGENTS.md`, and deterministically reject any lingering or reintroduced references to `implement-spec` or `Sub-Trigger A1`.

#### Scenario: [DECOM-01] Verification of canonical 25-skill manifest and zero implement-spec artifacts
- GIVEN the plugin repository after executing the `/implement-spec` decommissioning slice
- WHEN `scripts/internal/verify_integrity.py#ManifestValidator` audits `plugin.json`, `skills/`, `evals/cases/`, `skills/ask-matt/SKILL.md`, and `skills/to-tickets/SKILL.md`
- THEN `plugin.json` declares exactly the canonical 25 skills with zero entries for `./skills/implement-spec` or `/implement-spec` in `suggestedPrompts`
- AND neither `skills/implement-spec/` nor `evals/cases/implement-spec.json` exists on disk
- AND `skills/ask-matt/SKILL.md` and `skills/to-tickets/SKILL.md` route multi-ticket DAG execution exclusively to `/implement-spawn` and opt-in native `/swarm`

#### Scenario: [DECOM-02] Routing evaluation and rule budget clearance without Sub-Trigger A1
- GIVEN `rules/orchestration/trigger-a-spec-and-implementation.md` and `rules/AGENTS.md` with `Sub-Trigger A1` excised
- WHEN `./scripts/verify-plugin-integrity.sh` executes manifest validation, expanded rule byte budget checks, and `scripts/internal/verify_routing.py#run_routing_evaluation`
- THEN the expanded byte size of `rules/AGENTS.md` is strictly below `MAX_EXPANDED_RULE_BYTES` (20,000 bytes) with reclaimed headroom
- AND `run_routing_evaluation` loads 25 skills and 25 evaluation case files with 0 collision errors and $\ge 95\%$ Rank-1 routing accuracy

#### Scenario: [ERR-DECOM-01] Integrity validator rejection on stale implement-spec or Sub-Trigger A1 reference
- GIVEN a regression or stale edit that reintroduces `./skills/implement-spec` in `plugin.json`, leaves `skills/implement-spec/` on disk, or references `Sub-Trigger A1` in `rules/orchestration/trigger-a-spec-and-implementation.md`
- WHEN `scripts/internal/verify_integrity.py#ManifestValidator` runs repository integrity checks
- THEN the validator detects the forbidden decommissioned skill reference or orphan artifact
- AND the validator fails with exit code 1 and emits a structured `ValidationError` pinpointing the offending file path

#### Scenario: [EDGE-DECOM-01] Idempotent cleanup verification when skills/implement-spec directory is already absent
- GIVEN a workspace where `skills/implement-spec/` and `evals/cases/implement-spec.json` have already been removed
- WHEN `./scripts/verify-plugin-integrity.sh` is executed repeatedly across consecutive verification runs
- THEN the validator completes cleanly with exit code 0 without raising `FileNotFoundError` on removed paths
- AND all 25 remaining skill bundles pass frontmatter, naming, and reference navigation validation idempotently

### Requirement: First-Attempt Unsandboxed Execution Discipline on Linux Hosts
All subagent task briefs and execution runbooks across `/implement` (`skills/implement/SKILL.md`), `/to-spec` (`skills/to-spec/SKILL.md`), `/code-review` (`skills/code-review/SKILL.md`), `/security-audit` (`skills/security-audit/SKILL.md`), and `rules/orchestration/trigger-a-spec-and-implementation.md` MUST mandate passing `BypassSandbox: true` on the very first `run_command` invocation on Linux hosts, eliminating the 2-turn `readonly /etc/*: globs not supported` sandbox-retry penalty across background workers.

#### Scenario: [SANDBOX-01] First-attempt BypassSandbox true execution in background worker run_command calls
- GIVEN a background subagent (`spec-implementer`, Active Improvement Worker, Spec Drafter, Adversarial Spec Auditor, `code-reviewer`, or `security-auditor`) dispatched on a Linux host
- WHEN the subagent executes its very first terminal command via `run_command` (such as targeted test runners, `./scripts/verify-spec.sh`, or git diff inspection)
- THEN the subagent brief's `<strict_guardrails>` explicitly mandates passing `BypassSandbox: true` on the first `run_command` call without attempting `BypassSandbox: false` first
- AND the command executes in a single tool turn with zero wasted `readonly /etc/*: globs not supported` retry turns

#### Scenario: [ERR-SANDBOX-01] Integrity check failure when subagent brief template omits first-attempt BypassSandbox mandate
- GIVEN a modification to `skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`, or `rules/orchestration/trigger-a-spec-and-implementation.md` that omits the First-Attempt Unsandboxed Execution directive (`BypassSandbox: true`)
- WHEN `scripts/internal/verify_integrity.py#ManifestValidator` validates orchestration and skill runbook invariants
- THEN the integrity check flags the missing sandbox guardrail as a validation error
- AND verification exits with non-zero status until the first-attempt `BypassSandbox: true` directive is restored

#### Scenario: [EDGE-SANDBOX-01] Atomic unsandboxed command execution without chaining shell wrappers
- GIVEN a subagent or coordinator executing a command under `BypassSandbox: true` on a Linux host
- WHEN constructing the `CommandLine` string for `run_command`
- THEN the agent invokes focused, atomic commands (such as `./scripts/verify-spec.sh --validate <path> --strict` or `python3 -m unittest <test-module>`) without wrapping them in `env`, `sudo`, `eval`, or multi-stage shell pipelines
- AND prefix-based command approval compatibility is preserved

### Requirement: Zero-Copy On-Disk Stage Handoff Protocol
In `/implement` (`skills/implement/SKILL.md` and `rules/orchestration/trigger-a-spec-and-implementation.md`), Stage 1 Builder (`spec-implementer`) MUST write its Skeptical Reporting Protocol summary (Skepticism Disclaimer, 3-Tier Verification Record, retry iteration count, and modified file list) directly to `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk, and the Pipeline Coordinator MUST pass only the on-disk file pointer `.scratch/<feature-slug>/stage1-<ticket-id>.md` inside `<prior_attempt>` when dispatching the Stage 2 Active Improvement Worker, strictly prohibiting copy-pasting or summarizing Stage 1 reports in chat memory.

#### Scenario: [ZCOPY-01] Stage 1 on-disk report persistence and zero-copy pointer handoff to Stage 2
- GIVEN an active `/implement` execution where Stage 1 Builder (`spec-implementer`) completes its Red-Green-Refactor loop for ticket `<ticket-id>`
- WHEN Stage 1 prepares its completion handoff
- THEN Stage 1 writes its full Skeptical Reporting Protocol report (Skepticism Disclaimer, 3-Tier Verification Record, and modified files) to `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk and notifies the coordinator via `send_message` with the file path
- AND when Stage 2 Active Improvement Worker escalation triggers, the Pipeline Coordinator passes only the on-disk file pointer `.scratch/<feature-slug>/stage1-<ticket-id>.md` inside `<prior_attempt>` without copy-pasting or summarizing the report text in the prompt

#### Scenario: [ERR-ZCOPY-01] Rejection of missing or empty Stage 1 on-disk report prior to Stage 2 escalation
- GIVEN a Stage 1 Builder subagent that returns `BUILDER_GREEN` via `send_message` but fails to write `.scratch/<feature-slug>/stage1-<ticket-id>.md` or writes a zero-byte file
- WHEN the Pipeline Coordinator inspects the Stage 1 handoff artifact before Adaptive Review Gate routing
- THEN the coordinator detects the missing or empty `.scratch/<feature-slug>/stage1-<ticket-id>.md` artifact on disk
- AND the coordinator halts blind Stage 2 dispatch and requires Stage 1 artifact persistence or escalates via the failure circuit breaker

#### Scenario: [EDGE-ZCOPY-01] Overwrite idempotency of stage1 report file across builder retry cycles
- GIVEN a ticket where `.scratch/<feature-slug>/stage1-<ticket-id>.md` already exists from an earlier interrupted run or retry cycle
- WHEN Stage 1 Builder writes the latest Skeptical Reporting Protocol report to `.scratch/<feature-slug>/stage1-<ticket-id>.md`
- THEN the file is overwritten atomically (`Overwrite: true`) with the latest verification record and modified file list
- AND Stage 2 reads the fresh on-disk state without stale artifact corruption

### Requirement: Backward-Compatible Boundary Ownership and Must Not Touch Guardrails
Ticket deconstruction in `/to-tickets` (`skills/to-tickets/SKILL.md`, `skills/to-tickets/resources/ticket-template-local.md`, `skills/to-tickets/resources/ticket-template-github.md`), template integrity validation (`scripts/internal/verify_integrity.py#ManifestValidator.validate_ticket_templates`), and worker dispatch in `/implement` (`skills/implement/SKILL.md`) MUST preserve `**Seam:**` as the canonical owned-file (`Owns`) declaration—maintaining 100% backward compatibility with `scripts/internal/implement_spawn.py#detect_seam_collisions`—while enforcing an explicit `**Must Not Touch:**` metadata field listing sibling active-frontier files in multi-ticket DAGs and binding `<strict_guardrails>` in `/implement` subagent briefs to prohibit modifying any file listed under `Must Not Touch`.

#### Scenario: [OWN-01] Backward-compatible Seam as Owns and Must Not Touch sibling frontier declaration
- GIVEN a specification deconstructed into a multi-ticket DAG via `/to-tickets` with concurrent unblocked frontier tickets
- WHEN `/to-tickets` writes ticket files to `.scratch/<feature-slug>/issues/<NN>-<slug>.md` (conforming to `ticket-template-local.md` and `ticket-template-github.md` verified by `ManifestValidator.validate_ticket_templates`) and `/implement` constructs the 6-field subagent brief
- THEN each ticket retains `**Seam:** <path/to/file#symbol>` as its canonical `Owns` target so `detect_seam_collisions` in `scripts/internal/implement_spawn.py` parses it without breaking
- AND each ticket declares `**Must Not Touch:**` enumerating the physical file paths owned by sibling active-frontier tickets
- AND `/implement` injects both the owned `**Seam:**` boundary and the `**Must Not Touch:**` exclusion list into `<architectural_seam>` and `<strict_guardrails>` for Stage 1 and Stage 2 workers

#### Scenario: [ERR-OWN-01] Worker guardrail violation rejection on modifying Must Not Touch sibling frontier files
- GIVEN a background worker executing a ticket whose brief specifies sibling frontier files under `**Must Not Touch:**`
- WHEN the Pipeline Coordinator executes the Double-Verification Gate and inspects `git status --porcelain` / `git diff --name-only` before committing
- THEN if any file listed in `**Must Not Touch:**` was modified by the worker, the coordinator rejects the commit with a boundary ownership violation diagnostic
- AND the unauthorized modification to the sibling file is reverted before slice commit creation

#### Scenario: [EDGE-OWN-01] Single-ticket frontier with empty sibling set defaults Must Not Touch to none
- GIVEN a ticket in `.scratch/<feature-slug>/issues/` that is the sole unblocked ticket on the active DAG frontier (zero concurrent sibling frontier tickets)
- WHEN `/to-tickets` generates the ticket metadata or `/implement` ingests the ticket
- THEN `**Must Not Touch:**` is set to `None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)`
- AND pre-flight ingestion clears with exit status 0 without requiring non-existent sibling file paths

### Requirement: Coordinator Model Inheritance Across Main Flow Subagents and Tab Spawner
Main Flow skills (`skills/code-review/SKILL.md`, `skills/security-audit/SKILL.md`, `skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`) MUST standardize subagent dispatch on `Model: "inherit"` (eliminating hardcoded `"Model": "flash"` overrides), and `scripts/internal/implement_spawn.py` (`resolve_worker_model`, `spawn_conversation_tab`, `handle_reactive_signal`, `SpawnTabResult`, `SpawnExitStatus`, `build_parser`) together with `scripts/implement-spawn.sh#show_usage` MUST remove all hardcoded `flash` defaults so spawned worker tabs—both on initial dispatch and reactive `--auto` chaining—inherit the operator's active conversation model by default unless explicitly overridden via `--model <name>` or `AGY_WORKER_MODEL`.

#### Scenario: [MODEL-01] Subagent Model inherit standardization and tab spawner default model inheritance
- GIVEN the Main Flow skill runbooks (`skills/code-review/SKILL.md`, `skills/security-audit/SKILL.md`, `skills/implement/SKILL.md`, `skills/to-spec/SKILL.md`) and `scripts/internal/implement_spawn.py`
- WHEN subagents are dispatched via `invoke_subagent` or worker tabs are spawned via `./scripts/implement-spawn.sh` (including reactive `--auto` follow-up spawns in `handle_reactive_signal`) without `--model` or `AGY_WORKER_MODEL`
- THEN `invoke_subagent` calls across Main Flow runbooks specify `"Model": "inherit"` with zero hardcoded `"Model": "flash"` overrides
- AND `resolve_worker_model`, `handle_reactive_signal`, `SpawnTabResult`, and `SpawnExitStatus` in `scripts/internal/implement_spawn.py` default to `"inherit"` (omitting `--model=flash` when invoking `agentapi new-conversation`) so workers run on the coordinator's active model

#### Scenario: [MODEL-02] Explicit CLI --model flag and AGY_WORKER_MODEL environment override precedence
- GIVEN an operator invoking `./scripts/implement-spawn.sh 01 --model pro` or setting `AGY_WORKER_MODEL=flash` in the environment
- WHEN `scripts/internal/implement_spawn.py#resolve_worker_model` resolves the target worker model
- THEN an explicit `--model` CLI argument takes highest precedence over `AGY_WORKER_MODEL`, which in turn takes precedence over the default `"inherit"` policy
- AND `spawn_conversation_tab` passes `--model=<resolved_model>` to `agentapi new-conversation` when an explicit model name (non-`"inherit"`) is resolved

#### Scenario: [ERR-MODEL-01] Rejection of empty or whitespace-only --model argument in implement_spawn
- GIVEN an invocation of `resolve_worker_model` or `validate_worker_model` with an explicit empty or whitespace-only string (`--model ""` or `--model "   "`)
- WHEN `scripts/internal/implement_spawn.py` validates the model configuration
- THEN `validate_worker_model` raises a `ValueError` and `implement_spawn_entrypoint` returns exit code 1 with diagnostic `🛑 [ERR-CONFIG-FAILED] Invalid model configuration`
- AND no worker tab is spawned with a malformed `--model=` flag

#### Scenario: [EDGE-MODEL-01] Omission of --model flag in agentapi new-conversation when inheriting coordinator model
- GIVEN `resolve_worker_model` returning `"inherit"` (when neither `--model` nor `AGY_WORKER_MODEL` is specified, or `--model inherit` is passed explicitly)
- WHEN `scripts/internal/implement_spawn.py#spawn_conversation_tab` constructs the `agentapi new-conversation` command vector
- THEN the command vector omits the `--model=...` CLI flag (or passes only `--title=<title>` and `<prompt>`) so `agentapi new-conversation` natively inherits the active session's model without passing an unsupported literal `--model=inherit` flag to the CLI binary
- AND `SpawnTabResult.model` and `SpawnExitStatus.model` record `"inherit"` for deterministic status tracking across initial and `--auto` reactive spawns

### Requirement: Stateful Worker Stall Detection and Alert Circuit Breaker in Implement-Spawn Watcher
The `/implement-spawn` background watcher (`scripts/internal/implement_spawn.py#watch_for_signals`, `scripts/internal/implement_spawn.py#auto_fork_background_watcher`, `scripts/internal/implement_spawn.py#implement_spawn_entrypoint`, and `scripts/internal/implement_spawn.py#build_parser`) MUST support a configurable `--stall-timeout <sec>` flag (defaulting to `300` seconds / 5 minutes and forwarded automatically to detached `--auto` background watchers) that monitors on-disk activity timestamps for `in-progress` tickets across `execution-state.json`, git working tree / HEAD modifications, and `.scratch/<feature-slug>/` artifacts, distinguishing active progress from stalled workers and waking the Command Center with `[STALL_DETECTED]` bounded by a maximum of 3 alerts per stall with a cooldown interval.

#### Scenario: [STALL-01] Detection of stalled in-progress worker after 300s inactivity threshold
- GIVEN an `in-progress` ticket monitored by `scripts/internal/implement_spawn.py#watch_for_signals` with `--stall-timeout 300` (default or forwarded via `auto_fork_background_watcher`)
- WHEN 300 seconds elapse without any completion signal (`.pending_signal_*.json`), ticket status transition, `execution-state.json` mtime update, `stage1-<tid>.md` write, or git working tree / HEAD activity
- THEN the watcher emits a structured `[STALL_DETECTED]` diagnostic identifying the stalled ticket ID, elapsed inactivity seconds, and recommended recovery action (`--unclaim` or tab inspection)
- AND the watcher increments the stall alert counter for that ticket and wakes the Command Center with exit code 0

#### Scenario: [STALL-02] Suppression of stall alerts when active worker updates execution-state or git working tree
- GIVEN a long-running `in-progress` worker ticket that takes more than 300 seconds to complete
- WHEN the worker actively updates `.scratch/<feature-slug>/execution-state.json`, writes `.scratch/<feature-slug>/stage1-<tid>.md`, or modifies tracked source/test files in the git working tree within the `--stall-timeout` window
- THEN the watcher refreshes the ticket's last-activity timestamp to the latest observed modification time
- AND zero false-positive `[STALL_DETECTED]` alerts are emitted while the worker is actively progressing

#### Scenario: [ERR-STALL-01] Stall alert circuit breaker after 3 consecutive alerts for the same stalled worker
- GIVEN a persistently stalled `in-progress` worker ticket that has already triggered 3 `[STALL_DETECTED]` alerts without any intervening filesystem or git activity
- WHEN subsequent stall check intervals elapse for that same stalled ticket
- THEN the watcher trips the 3-alert circuit breaker (`max_stall_alerts = 3`) and suppresses further duplicate `[STALL_DETECTED]` wakeups for that stall episode
- AND the watcher logs `[STALL_CIRCUIT_BREAKER]` in `.watcher.log` advising manual operator intervention or `./scripts/implement-spawn.sh --unclaim <tid>`

#### Scenario: [EDGE-STALL-01] Invalid or non-positive --stall-timeout CLI parameter validation and detached watcher forwarding
- GIVEN an operator or caller invoking `./scripts/implement-spawn.sh --watch --stall-timeout 0` or `--stall-timeout -10`, or invoking `--auto --stall-timeout <sec>` where `auto_fork_background_watcher` spawns a detached watcher process
- WHEN `scripts/internal/implement_spawn.py` validates watcher CLI arguments and constructs the detached watcher command vector
- THEN non-positive `--stall-timeout` values (`<= 0`) are rejected with exit code 1 and an actionable diagnostic message so the watcher never enters an infinite zero-second stall alert loop
- AND valid `--stall-timeout <sec>` values are preserved and forwarded by `auto_fork_background_watcher` to the detached `--watch` daemon while transient `OSError` / missing `.scratch` file checks degrade gracefully without crashing the watcher loop

### Requirement: Native Swarm Multi-Frontier Composition Protocol and Lazy Verifier Activation
The `/implement-spawn` (`skills/implement-spawn/SKILL.md`) and `/ask-matt` (`skills/ask-matt/SKILL.md`) runbooks MUST document and enforce the opt-in Native `/swarm` Multi-Frontier Composition Protocol for executing multi-ticket unblocked frontiers via Antigravity's native `swarm` tool, mandating `workspace: "share"` Git worktree isolation for parallel `@author` workers, a verifier ratio of 1 `@verifier` per 2–4 `@author` workers, and **Lazy Verifier Activation** so verifiers are added or awakened only after author deliverables exist on disk.

#### Scenario: [SWARM-COMP-01] Opt-in native swarm multi-frontier execution with workspace share and lazy verifier activation
- GIVEN a task graph DAG with multiple orthogonal unblocked frontier tickets where the operator selects native `/swarm` execution
- WHEN composing the swarm roster according to `skills/implement-spawn/SKILL.md` and `skills/ask-matt/SKILL.md`
- THEN each parallel `@author` worker is spawned with `workspace: "share"` (isolated Git worktree sharing the repository object store) and assigned an explicit `Owns` (`**Seam:**`) and `Must Not Touch` boundary
- AND the coordinator enforces **Lazy Verifier Activation**: `@verifier` is NOT added via `swarm{action: "add"}` on Turn 1 alongside `@author`, but is spawned or awakened only after at least one `@author` has committed and posted completion on the board

#### Scenario: [ERR-SWARM-COMP-01] Prohibition of premature Turn 1 verifier spawning before author deliverables exist
- GIVEN a multi-frontier native `/swarm` orchestration runbook audit in `skills/implement-spawn/SKILL.md` and `skills/ask-matt/SKILL.md`
- WHEN evaluating the documented `/swarm` dispatch sequence
- THEN the protocol explicitly forbids calling `swarm{action: "add"}` for `@verifier` simultaneously with `@author` on Turn 1 (which would wake `@verifier` immediately on an empty state and waste ~16,000 input tokens)
- AND integrity verification in `scripts/internal/verify_integrity.py` asserts that the Lazy Verifier Activation invariant and `workspace: "share"` worktree rule are documented in both `skills/implement-spawn/SKILL.md` and `skills/ask-matt/SKILL.md`

#### Scenario: [EDGE-SWARM-COMP-01] Verifier scaling ratio enforcement across 2 to 4 concurrent author workers
- GIVEN an unblocked multi-ticket frontier containing between 2 and 4 concurrent `@author` workers in native `/swarm` mode
- WHEN provisioning verification coverage for completed author slices
- THEN a single shared `@verifier` worker (`1 @verifier per 2–4 @author workers`) sequentially verifies each author's worktree branch and test suite via zero-copy `#seq` board pointers before merge
- AND for a single unblocked ticket (frontier size 1), the router directs execution to `/implement` (1-turn `invoke_subagent`) rather than incurring multi-agent `/swarm` board overhead
