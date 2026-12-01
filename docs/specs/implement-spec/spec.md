# Spec: Guarded Autonomous Swarm Pipeline & Anti-Tautology Invariants

Domain: implement-spec
Status: Deprecated

> **Deprecated (`AUD-033`)**: `/implement-spec` was formally decommissioned by [ADR 0050-A](../../adr/0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md). Multi-ticket orchestration now uses native `/swarm` or `/implement-spawn` alongside single-ticket `/implement`. Retained solely as historical reference.

## Context & Motivation
Following [ADR 0030](../../adr/0030-return-to-manual-operator-controlled-main-flow.md), cross-conversation ConnectRPC signaling was formally deprecated, returning the `agy-matt` workflow to a manual, operator-controlled main flow. While this manual flow eliminated socket timeouts and preserved context windows, empirical usage across multi-ticket specifications introduced acute operator fatigue: human developers were forced to act as human couriers, repeatedly copying and pasting `/implement <NN>` commands, waiting for ticket completion, and manually invoking review and publish phases.

To resolve these hazards while eliminating operator fatigue, [ADR 0036](../../adr/0036-guarded-autonomous-pipeline.md) and [ADR 0035](../../adr/0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md) establish the **Guarded Autonomous Swarm Pipeline** (`/implement-spec`). It replaces the legacy cross-conversation ConnectRPC IPC and uncoordinated parallel worktree model with:
- An in-band single-session swarm orchestrated exclusively via Antigravity's native `invoke_subagent` primitive.
- Sequential Dependency Draining directly on integration branch HEAD, eliminating git merge conflicts.
- Strict Anti-Tautology Invariants requiring living spec scenario tags in test suites.
- Interactive Milestone Checkpoints (Checkpoint 1: Post-Implementation Gate; Checkpoint 2: Pre-PR Release Gate) plus `--auto` and `--step` flags.
- A Multi-Tier Circuit Breaker Protocol (2-cycle verification threshold, git collisions/dirty trees, blocking review/security findings).
- A Lean Progress Stream that updates `.scratch/<feature-slug>/task-graph.md` on disk with zero Antigravity Brain UI artifact mirroring and emits 2-line bounded notifications to chat transcripts.

## Requirements
### Requirement: Command Center-Scoped Swarm Ingestion
The `/implement-spec` engine SHALL operate strictly within an active Command Center session that houses an existing, verified task graph and clean git working tree, rejecting direct execution on uninspected specifications, missing anchors, or uncommitted workspace modifications.

#### Scenario: [INGEST-01] Valid task graph ingestion and guarded pipeline initialization
- GIVEN an active Command Center session with a verified task graph under `.scratch/<feature-slug>/task-graph.md` and issues under `.scratch/<feature-slug>/issues/`
- AND a valid session anchor at `.scratch/<feature-slug>/session.json` with a clean git working tree
- WHEN the operator invokes `/implement-spec` without arguments
- THEN the engine records `executionMode: "guarded-pipeline"` in `session.json`
- AND the engine verifies or creates the dedicated integration branch `feat/spec-<feature-slug>` from current HEAD
- AND the engine computes the topological DAG frontier to drain unblocked tickets sequentially on HEAD

#### Scenario: [INGEST-02] Rejection of uninspected direct execution or dirty git state
- GIVEN a session with no active task graph, missing `session.json`, or a dirty working tree containing uncommitted changes
- WHEN the operator invokes `/implement-spec`
- THEN the engine immediately halts with a structured rejection diagnostic
- AND the diagnostic instructs the operator to run `/to-tickets` first or commit/stash uncommitted changes before launching the pipeline

#### Scenario: [ERR-INGEST-01] Malformed session anchor schema or corrupted task graph rejection
- GIVEN a session directory with a malformed `session.json` (invalid JSON syntax or missing required schema fields) or an unparseable `task-graph.md`
- WHEN the operator invokes `/implement-spec`
- THEN the engine immediately aborts execution with exit code 1
- AND the engine outputs a schema validation diagnostic pinpointing the parse error line and location
- AND the engine refrains from initializing git branches or dispatching subagents

### Requirement: Atomic Integration Merge & Conflict Pause Invariant
The engine SHALL centrally merge completed worker branches into the integration branch in the Command Center terminal, enforcing non-fast-forward history, double-verification, and an immediate fail-fast halt on merge conflicts.

#### Scenario: [MERGE-01] Centralized atomic merge and double verification
- GIVEN an active worker session finishes implementation and sends `TICKET_RESOLVED_SIGNAL`
- WHEN the Command Center receives the signal
- THEN the Command Center executes `git merge --no-ff ticket/<NN>-<slug>` into `feat/spec-<name>`
- AND the Command Center runs the Double-Verification Gate (`tsc --noEmit` and targeted test commands)
- AND upon exit code 0, the Command Center updates the ticket status to `Status: resolved` on disk
- AND the Command Center updates the Task Dashboard artifact (`task-graph.md`) in place

#### Scenario: [MERGE-02] Conflict pause and fail-fast swarm halt
- GIVEN an integration merge encounters unresolvable Git merge conflicts or regression test failures
- WHEN the failure occurs in the Command Center
- THEN the orchestrator activates the Conflict Pause Invariant and triggers Fail-Fast Swarm Halt
- AND the orchestrator suspends all further worker dispatches
- AND the orchestrator presents a structured conflict diagnostic report to the operator detailing conflicted files and git status

### Requirement: Full-Cycle Autonomous Phase Orchestration
The engine SHALL autonomously orchestrate the post-implementation pipeline upon 100% DAG ticket resolution, advancing through code review, conditional security audit, and bounded fix loops without human courier intervention.

#### Scenario: [PHASE-01] Autonomous code review phase transition
- GIVEN all tickets in the task graph DAG reach `Status: resolved`
- WHEN the final ticket merge and verification clear with exit code 0
- THEN the Command Center transitions `activePhase: "code-review"` in `session.json`
- AND the Command Center automatically spawns a `/code-review` conversation session via `agentapi new-conversation` auditing `main...feat/spec-<name>`
- AND the review prompt includes explicit ConnectRPC report-back instructions targeting the Command Center

#### Scenario: [PHASE-02] Bounded review fix loop on audit failure
- GIVEN a `/code-review` or `/security-audit` session returns a verdict of `FAIL`
- WHEN the Command Center receives the failure signal
- THEN the Command Center extracts the reported findings and spawns a single fix worker session
- AND upon fix worker resolution and merge, the Command Center re-triggers the review phase
- AND if the re-review fails a second time, the circuit breaker halts and escalates directly to the operator

#### Scenario: [PHASE-03] Conditional Trigger H security audit dispatch
- GIVEN the `/code-review` session returns a verdict of `PASS`
- WHEN the integrated diff touches public attack surface files (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, schemas)
- THEN the Command Center automatically spawns a `/security-audit` conversation session
- AND the engine waits for `SECURITY_AUDIT_RESULT` before proceeding to pull request generation

### Requirement: Pull Request Delivery & Swarm Teardown
The engine SHALL finalize feature delivery by reconciling living specifications, opening a remote draft pull request, and purging all ephemeral worktrees.

#### Scenario: [DELIV-01] Living specification reconciliation and draft PR creation
- GIVEN all preceding code review and security audit gates have passed
- WHEN the delivery phase executes
- THEN the delivery worker reconciles the living specification via `./scripts/verify-spec.sh --reconcile`
- AND the delivery worker stages the updated living specification alongside the code changes
- AND the delivery worker creates a remote draft pull request via `gh pr create --draft`
- AND the delivery worker dispatches `PR_RESULT` with the pull request URL back to the Command Center

#### Scenario: [DELIV-02] Autonomous swarm hygiene teardown
- GIVEN the pull request is confirmed open and verified
- WHEN the Command Center receives the completion signal
- THEN the Command Center executes `./scripts/prune-worktrees.sh --force`
- AND all ephemeral `.worktrees/ticket-*` directories and merged `ticket/*` branches are cleanly purged
- AND the Command Center renders the final delivery report and concludes execution

### Requirement: In-Band Two-Stage Ticket Swarm Execution
The engine SHALL execute each frontier ticket through an ephemeral, two-stage micro-swarm using native `invoke_subagent`, maintaining strict context window hygiene (0 prior tokens) between Stage 1 (Builder) and Stage 2 (Active Improvement Worker), enforcing the Coordinator Continuation Mandate, and executing Double-Verification prior to atomic ticket resolution.

#### Scenario: [SWARM-01] In-band two-stage micro-swarm ticket execution
- GIVEN an unblocked ticket claimed from the DAG frontier via `scripts/claim-ticket.sh`
- WHEN the Command Center dispatches ticket execution
- THEN the Command Center invokes Stage 1 Builder (`spec-implementer`) via native `invoke_subagent` with `Workspace: "inherit"` and a pristine context window
- AND upon Stage 1 completion, the Command Center invokes Stage 2 Active Worker (`code-reviewer`) via native `invoke_subagent` using the Three-Tag Contract (`<original_task>`, `<prior_attempt>`, `<instructions>`)
- AND all subagents communicate results back strictly via `send_message` to the Command Center without cross-conversation IPC

#### Scenario: [SWARM-02] Coordinator continuation mandate and atomic ticket resolution
- GIVEN Stage 2 Active Worker reports completion via `send_message`
- WHEN the Command Center receives the worker report
- THEN the primary coordinator does NOT conclude its turn prematurely
- AND the coordinator independently executes the Double-Verification Gate (`tsc --noEmit` and test suite)
- AND upon clean verification exit code 0, the coordinator invokes `scripts/resolve-ticket.sh <ticket-id> <commit-sha>` to commit changes to HEAD and update `.scratch/<feature-slug>/task-graph.md` on disk

#### Scenario: [ERR-SWARM-01] Ephemeral subagent crash or git working tree index lock handling
- GIVEN Stage 1 Builder or Stage 2 Active Worker experiences an unhandled subagent exception or encounters transient git `.git/index.lock` contention
- WHEN the Command Center receives the subagent failure notification or detects the index lock
- THEN the Command Center safely aborts the active ticket cycle without corrupting the working tree
- AND the Command Center releases any stale file locks and retries the stage up to 1 time before tripping the verification circuit breaker
- AND the pristine context window isolation between stages remains uncompromised

### Requirement: Post-Implementation Evaluation Handoff & Checkpoints
The engine SHALL govern post-implementation evaluation transitions through interactive milestone checkpoints and execution flags (`--auto`, `--step`), presenting diff summaries before proceeding to review or pull request publication.

#### Scenario: [CHECK-01] Checkpoint 1 post-implementation gate pause
- GIVEN all tickets in the task graph reach `Status: resolved` under default `/implement-spec` invocation
- WHEN the final ticket commits to the integration branch HEAD
- THEN the engine pauses execution at Checkpoint 1 (Post-Implementation Gate)
- AND the engine displays a concise diff summary of cumulative changes across all resolved tickets
- AND the engine requests operator sign-off before advancing to `/code-review` and `/security-audit`

#### Scenario: [CHECK-02] Full autonomous pipeline advancement under auto flag
- GIVEN `/implement-spec --auto` is invoked by the operator
- WHEN 100% of DAG tickets reach `Status: resolved` and pass Double-Verification Gate
- THEN the engine automatically advances without pausing at Checkpoint 1 to execute Two-Axis Code Review (`/code-review`)
- AND if the integrated diff touches public attack surfaces, the engine executes Semantic Security Audit (`/security-audit`)
- AND upon successful audit clearance, the engine reconciles living specifications via `scripts/verify-spec.sh --reconcile`
- AND the engine pauses at Checkpoint 2 (Pre-PR Release Gate) awaiting final operator confirmation before `gh pr create`

#### Scenario: [CHECK-03] Single-step ticket execution under step flag
- GIVEN `/implement-spec --step` is invoked by the operator
- WHEN the engine claims the next unblocked ticket from the DAG frontier
- THEN the engine executes the two-stage micro-swarm and Double-Verification Gate for exactly that single ticket
- AND the engine atomically resolves the ticket on disk via `scripts/resolve-ticket.sh`
- AND the engine concludes execution immediately with Recommend-and-Stop without claiming subsequent frontier tickets

#### Scenario: [EDGE-CHECK-01] Operator rejection at Checkpoint 1 post-implementation gate
- GIVEN the pipeline pauses at Checkpoint 1 (Post-Implementation Gate) presenting cumulative diff statistics
- WHEN the operator rejects the implementation or requests manual architectural revisions
- THEN the engine halts execution cleanly without advancing to `/code-review` or `/security-audit`
- AND the engine leaves the integration branch HEAD intact with all verified ticket commits preserved
- AND the engine displays instructions for manual operator inspection or running `/implement <NN>` hotfixes

#### Scenario: [ERR-CHECK-01] Mutually exclusive CLI flag combination rejection
- GIVEN the operator invokes `/implement-spec --auto --step`
- WHEN the CLI argument parser evaluates input flags
- THEN the engine rejects the command with exit code 1
- AND the engine outputs an error message explaining that `--auto` (full lifecycle cruise control) and `--step` (single-ticket pause) are mutually exclusive

### Requirement: Sequential Dependency Draining Invariant
The `/implement-spec` engine MUST process unblocked DAG frontier tickets strictly sequentially directly against the integration branch HEAD, ensuring that each completed ticket is fully verified, committed, and recorded before any downstream ticket execution commences.

#### Scenario: [DRAIN-01] Sequential ticket execution directly on integration branch HEAD
- GIVEN a task graph DAG with multiple unblocked frontier tickets
- WHEN the engine initiates ticket implementation
- THEN the engine selects tickets sequentially along the frontier and executes Ticket N directly on the integration branch HEAD
- AND Ticket N+1 begins implementation strictly after Ticket N has verified clean exit code 0, executed Double-Verification, and committed its changes to HEAD
- AND the engine provisions zero parallel worktrees or speculative divergent branches

#### Scenario: [DRAIN-02] Topological dependency ordering enforcement
- GIVEN a ticket DAG with explicit prerequisite dependencies (`blocked-by: [ticket-A]`)
- WHEN evaluating candidate tickets for execution
- THEN dependent tickets remain locked in `BLOCKED` status until all prerequisite tickets have reached `Status: resolved` on disk
- AND the engine never dispatches a ticket whose dependencies are unresolved

#### Scenario: [ERR-DRAIN-01] Circular dependency detection in task graph DAG
- GIVEN a task graph DAG containing a cyclical dependency loop (e.g. Ticket 02 blocked-by Ticket 03, and Ticket 03 blocked-by Ticket 02)
- WHEN `/implement-spec` computes the topological sort for frontier draining
- THEN the engine detects the cycle before any subagent dispatch
- AND the engine halts immediately with exit code 1, emitting a cycle diagnostic detailing the involved ticket nodes
- AND zero tickets are claimed or executed

### Requirement: Anti-Tautology Invariant & Scenario Traceability
All automated tests authored or updated during ticket execution MUST explicitly reference valid Living Specification scenario identifiers, and the Double-Verification Gate SHALL reject any ticket whose tests lack traceability or assert self-referential tautologies.

#### Scenario: [TAUT-01] Mandatory living spec scenario tagging in test implementations
- GIVEN a worker implementing a ticket for a living specification
- WHEN authoring or modifying test files in the test suite
- THEN every newly added or modified test case MUST explicitly include a living specification scenario tag (e.g. `// Scenario: [AUTH-01]`) in test comments or test block descriptions
- AND the test assertions must exercise the observable external behavior defined in that scenario rather than internal implementation state

#### Scenario: [TAUT-02] Double-Verification Gate rejection of untagged or tautological test suites
- GIVEN a completed ticket submitted to the Double-Verification Gate
- WHEN the coordinator validates test suite changes against declared living spec scenarios
- THEN the gate scans modified test files for valid `[TAG-xx]` scenario identifiers matching the target specification
- AND if any test file lacks living spec scenario tags or contains self-referential tautological assertions, the Double-Verification Gate rejects the ticket with exit code 1
- AND the ticket is returned to the Stage 2 Active Worker for correction

#### Scenario: [ERR-TAUT-01] Rejection of hallucinated or non-existent living spec scenario tags
- GIVEN a worker submits test modifications tagged with a scenario identifier (e.g. `// Scenario: [NONEXISTENT-99]`) that does not exist in the target living specification
- WHEN the Double-Verification Gate validates test traceability against the living specification AST
- THEN the gate flags the unrecognized scenario tag as an invalid traceability reference
- AND the Double-Verification Gate rejects the ticket with exit code 1, logging the unmatched tag and living specification path
- AND the ticket is returned to the Stage 2 Active Worker for correction

### Requirement: Multi-Tier Circuit Breaker Protocol
The engine MUST immediately halt autonomous execution, record diagnostic state, and surrender control to the human operator upon encountering verification failure thresholds, git merge collisions, or blocking evaluation findings.

#### Scenario: [BREAKER-01] Two-cycle verification failure circuit breaker
- GIVEN a ticket executing within the in-band swarm
- WHEN the ticket fails the Double-Verification Gate after 2 consecutive cycles (Stage 1 Builder and Stage 2 Active Worker)
- THEN the engine activates Circuit Breaker 1 and halts the pipeline immediately
- AND the engine records `ESCALATION_VERIFICATION_FAILURE` in `session.json`
- AND the engine outputs an error diagnostic detailing the compiler or test failure and surrenders control to the operator

#### Scenario: [BREAKER-02] Git merge collision and dirty working tree circuit breaker
- GIVEN the pipeline running ticket execution or rebase operations
- WHEN an unexpected git merge conflict, uncommitted working tree collision, or index lock is detected
- THEN the engine activates Circuit Breaker 2 and halts immediately without attempting speculative rebases
- AND the engine preserves local workspace state and prompts the operator to inspect and resolve git conflicts manually

#### Scenario: [BREAKER-03] Blocking evaluation findings circuit breaker
- GIVEN post-implementation `/code-review` or `/security-audit` phases
- WHEN the audit reports a `FAIL` verdict containing un-remediated `CRITICAL` or `HIGH` severity findings after the bounded fix loop
- THEN the engine activates Circuit Breaker 3 and halts feature progression
- AND the engine prohibits pull request generation (`gh pr create`)
- AND the engine presents the blocking findings to the operator for manual remediation

#### Scenario: [EDGE-BREAKER-01] Idempotent state preservation and resumption on circuit breaker trip
- GIVEN the pipeline halts due to an activated circuit breaker (Circuit Breaker 1, 2, or 3)
- WHEN the operator investigates the failure, resolves the blocker, and re-invokes `/implement-spec`
- THEN the engine inspects `.scratch/<feature-slug>/session.json` and `.scratch/<feature-slug>/task-graph.md`
- AND the engine resumes draining strictly from the remaining unresolved frontier tickets without re-executing or re-verifying already resolved tickets
- AND all previously committed ticket SHAs on the integration branch HEAD are preserved

### Requirement: Lean Progress Stream & On-Disk Task Graph Sync
The coordinator MUST emit progress notifications strictly as token-bounded 2-line summaries with clickable links, maintaining all state directly on the local filesystem without Antigravity Brain UI artifact mirroring.

#### Scenario: [LEAN-01] Bounded 2-line chat progress stream notifications
- GIVEN the pipeline draining tickets or transitioning phases
- WHEN emitting progress notifications to the primary conversation chat
- THEN the coordinator emits strictly a 2-line bounded summary containing ticket resolution status, commit SHA, and a clickable `file://` link to the on-disk task graph
- AND the coordinator is strictly barred from dumping raw compiler traces, Markdown task tables, or Mermaid diagrams into transcripts

#### Scenario: [LEAN-02] Authoritative on-disk task graph synchronization without brain mirroring
- GIVEN any ticket state change, frontier recalculation, or phase transition
- WHEN updating project state
- THEN the engine updates `.scratch/<feature-slug>/task-graph.md` and `.scratch/<feature-slug>/session.json` directly on the local workspace filesystem
- AND the engine permanently refrains from creating Antigravity Brain UI artifacts (`ArtifactMetadata` to `<appDataDir>/brain/`)
- AND all downstream inspection queries read state directly from the on-disk filesystem

#### Scenario: [ERR-LEAN-01] Filesystem write failure or permissions denial handling
- GIVEN an active pipeline attempt to synchronize ticket status in `.scratch/<feature-slug>/task-graph.md` or `.scratch/<feature-slug>/session.json`
- WHEN the local filesystem encounters an IO error, read-only permissions denial, or storage exhaustion
- THEN the engine immediately halts with exit code 1 and logs `ESCALATION_IO_ERROR`
- AND the engine is strictly barred from falling back to Antigravity Brain UI artifact creation
- AND the engine outputs the exact file path and system error to the operator for intervention
