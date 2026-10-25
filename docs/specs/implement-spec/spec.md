# Spec: Autonomous Cross-Conversation Main Flow Engine

Domain: implement-spec
Status: ready-for-agent

## Context & Motivation
The manual Main Flow in `agy-matt` decouples task graph planning from worker execution to preserve context window hygiene and prevent Antigravity auto-compaction. In this semi-automated model, however, the human operator acts as a "human courier": manually opening fresh conversation tabs for each frontier ticket, pasting `/implement <NN>` prompts, waiting for completion signals, switching tabs to inspect the Command Center, and repeating the process through `/code-review`, `/security-audit`, and `/pr`.

This specification introduces the **Autonomous Cross-Conversation Main Flow Engine** as a total refactor of `/implement-spec`. Transforming the Command Center session into an **Autonomous Fleet Dispatcher**, it programmatically provisions isolated Git worktrees, spawns concurrent worker conversations via ConnectRPC (`agentapi new-conversation`), continuously merges verified slices with a fail-fast circuit breaker, and drives the full lifecycle through code review, security audit, and draft pull request publication with zero human courier friction.

## Architecture & Seams
The engine operates across five primary seams:
1. **Command Center Ingestion & State Seam**: `.scratch/<feature-slug>/session.json` and `.scratch/<feature-slug>/issues/`, anchoring autonomous execution mode and tracking active worker conversations.
2. **Worktree Provisioning Seam**: `scripts/setup-worktree-env.sh` and `git worktree add .worktrees/ticket-<NN>`, creating isolated file trees, independent Git indexes, and replicated test environments.
3. **Dispatch & IPC Seam**: `scripts/agentapi_client.py` and `agentapi new-conversation`, spawning top-level Antigravity conversations with structured briefs and receiving ConnectRPC signals (`TICKET_RESOLVED_SIGNAL`, `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, `PR_RESULT`).
4. **Integration Merge Seam**: `git merge --no-ff ticket/<NN>-<slug>` into `feat/spec-<name>` within the Command Center terminal, backed by the Double-Verification Gate and the Conflict Pause Invariant.
5. **Teardown & Reconciliation Seam**: `scripts/verify-spec.sh --reconcile` and `scripts/prune-worktrees.sh --force`, updating living specifications and purging ephemeral worktree registrations.

## Requirements

### Requirement: Command Center-Scoped Swarm Ingestion
The `/implement-spec` engine SHALL operate strictly within an active Command Center session that houses an existing, verified task graph, rejecting direct execution on uninspected specifications.

#### Scenario: [INGEST-01] Valid task graph ingestion and swarm initialization
- GIVEN an active Command Center session with a verified task graph under `.scratch/<feature-slug>/issues/`
- AND a valid session anchor at `.scratch/<feature-slug>/session.json`
- WHEN the user invokes `/implement-spec` without arguments
- THEN the engine updates `session.json` to record `executionMode: "autonomous"`
- AND the engine verifies or creates the integration branch `feat/spec-<feature-slug>`
- AND the engine proceeds to compute the active DAG frontier for immediate worker dispatch

#### Scenario: [INGEST-02] Rejection of uninspected direct execution
- GIVEN a session with no active task graph or missing `session.json`
- WHEN the user invokes `/implement-spec`
- THEN the engine immediately halts with a structured rejection diagnostic
- AND the diagnostic instructs the operator to run `/to-tickets` first to establish and review the task graph

### Requirement: Dynamic Swarm Worker Pool & Worktree Isolation
The engine SHALL maintain a dynamic concurrency-bounded pool of at most 2–3 active parallel worker conversation tabs, isolating each worker in a dedicated Git worktree.

#### Scenario: [POOL-01] Concurrency-capped parallel worker dispatch
- GIVEN a task graph DAG with multiple unblocked frontier tickets
- WHEN the orchestrator dispatches workers for the active frontier
- THEN the orchestrator provisions an isolated Git worktree at `.worktrees/ticket-<NN>` on branch `ticket/<NN>-<slug>` for each ticket
- AND the orchestrator spawns top-level conversation sessions using `agentapi new-conversation` up to the concurrency cap of 2 workers
- AND each worker conversation prompt receives the 6-field Structured Subagent Brief pointing directly to its isolated worktree directory

#### Scenario: [POOL-02] Dynamic pool slot replenishment
- GIVEN the active worker pool is operating at the concurrency cap
- WHEN one active worker completes its implementation and signals completion
- THEN the orchestrator clears that worker's slot in the active pool
- AND the orchestrator immediately dispatches the next unblocked frontier ticket into the vacated pool slot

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

## User Stories

### Story 1: Hands-Free Multi-Ticket Feature Delivery
As an engineer using Antigravity,
I want to invoke `/implement-spec` inside my Command Center session,
So that all DAG tickets are implemented across parallel isolated worktrees and merged without me manually opening new tabs or pasting prompts.

### Story 2: Fail-Fast Protection on Merge Contention
As an engineer overseeing an autonomous swarm,
I want the orchestrator to halt immediately if two concurrent tickets produce a merge conflict,
So that my codebase is never left in an unverified, half-merged, or corrupted state.

### Story 3: Continuous Quality & Security Gating
As an engineering lead,
I want completed multi-ticket branches to automatically undergo two-axis code review and attack surface security audits before PR creation,
So that autonomous speed never compromises code quality or introduces security regressions.

## Verification & Testing Strategy
Correctness of the Autonomous Cross-Conversation Main Flow Engine is verified through:
1. **Mechanical Integrity Validation**: `./scripts/verify-spec.sh --validate docs/specs/implement-spec/spec.md --strict` confirming 100% grammar and scenario formatting compliance.
2. **Behavioral Suite Integration**: Comprehensive automated tests exercising `resolve_ticket.py`, `is_dag_completed`, worktree provisioning, and dynamic pool slot replenishment.
3. **End-to-End Simulation**: Dry-run integration simulating multi-ticket dispatch, reactive wakeup, atomic merge, and teardown under test environments.
