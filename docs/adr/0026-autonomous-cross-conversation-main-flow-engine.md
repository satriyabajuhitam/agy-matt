# ADR 0026: Autonomous Cross-Conversation Main Flow Engine (`implement-spec`)

## Status
Superseded by [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) and [ADR 0050-A](./0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md) (originally Accepted)

## Context
In previous architectural iterations ([ADR 0014](0014-single-ticket-micro-swarm-orchestration.md), [ADR 0020](0020-decentralized-ticket-lifecycle-and-anti-frontier-draining.md), [ADR 0021](0021-autonomous-cross-conversation-signal-and-session-anchor.md), [ADR 0022](0022-full-cycle-phase-orchestrator-and-intelligent-routing.md), [ADR 0024](0024-unified-swarm-signal-protocol-and-lifecycle-synchronization.md)), single-ticket execution was decoupled into isolated worker sessions (`/implement <NN>`), and cross-conversation signaling via ConnectRPC (`TICKET_RESOLVED_SIGNAL`, `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`) allowed workers to report back to the Command Center (`/to-tickets`) automatically.

However, two major friction points remained in multi-ticket delivery:

1. **The "Human Courier" Tab Opening Burden**:
   In the semi-automated Main Flow, the human operator was still required to act as a courier for every phase transition:
   - When the Command Center emitted `/implement 01`, the human opened a new tab and pasted the prompt.
   - When Ticket 01 completed, the Command Center woke up and emitted `/implement 02`, requiring the human to open another tab.
   - When all tickets completed, the Command Center emitted `/code-review`, requiring another manual tab, followed by `/security-audit` and `/pr`.
   For a feature with 5–8 tickets, this introduced repeated context-switching and manual friction.

2. **The Legacy `implement-spec` In-Session Worktree Loop**:
   The original implementation of `skills/implement-spec/SKILL.md` attempted to run all tickets within a single chat session via subagent worktrees (`Workspace: "share"`). This pattern:
   - Flooded the primary session token budget with raw build traces, compiler logs, and merge output, triggering premature Antigravity auto-compaction.
   - Lacked modern pre-flight ticket rejection gates, skeptical reporting protocols, and adaptive review gates.
   - Suffered from uncoordinated git working tree race conditions and brittle merge conflict recovery.

With the verified capabilities of `agentapi-orchestration` (`agentapi new-conversation` and `agentapi_client.py new`), top-level Antigravity conversation sessions can be spawned programmatically from within an active session.

---

## Decision

We establish the **Autonomous Cross-Conversation Main Flow Engine** as the comprehensive, ground-up refactor of `/implement-spec`.

Under this model, `/implement-spec` transforms the Command Center session into an **Autonomous Fleet Dispatcher** that manages the entire lifecycle—from task graph execution through code review, security audit, and draft pull request delivery—without human courier intervention:

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Operator
    participant CC as 🧭 Command Center (/implement-spec)
    participant LS as ⚡ ConnectRPC Language Server Hub
    participant W1 as 🛠️ Worker Tab: Ticket 01 (.worktrees/01)
    participant W2 as 🛠️ Worker Tab: Ticket 02 (.worktrees/02)
    participant CR as 🔍 Review Tab: /code-review
    participant SA as 🛡️ Audit Tab: /security-audit
    participant PR as 🚀 Delivery Tab: /pr

    User->>CC: Trigger /implement-spec
    CC->>CC: Verify active task graph (.scratch/<slug>/) & create integration branch (feat/spec-*)
    
    rect rgb(30, 40, 60)
        note over CC,W1: Dynamic Frontier Dispatch (Concurrency Cap: 2)
        CC->>LS: agentapi new-conversation (Worker Ticket 01 in .worktrees/01)
        CC->>LS: agentapi new-conversation (Worker Ticket 02 in .worktrees/02)
        LS->>W1: Spawn Sesi Worker 01
        LS->>W2: Spawn Sesi Worker 02
        W1->>W1: TDD Micro-Swarm + Double-Verification
        W1->>LS: resolve-ticket.sh -> TICKET_RESOLVED_SIGNAL
        LS->>CC: Reactive Wakeup!
    end

    CC->>CC: Atomic Integration Merge (ticket/01 into feat/spec-*)
    CC->>CC: Run Double-Verification Gate (exit 0) -> Mark Ticket 01 resolved
    CC->>CC: Recalculate Frontier -> Dispatch Ticket 03 to open worker slot

    note over CC,W2: Sesi Worker 02 finishes & merges
    W2->>LS: resolve-ticket.sh -> TICKET_RESOLVED_SIGNAL
    LS->>CC: Reactive Wakeup -> Merge Ticket 02 -> Mark resolved

    note over CC: 100% DAG Resolved! Advance to Post-Implementation

    rect rgb(50, 40, 30)
        note over CC,CR: Autonomous Phase: Code Review
        CC->>LS: agentapi new-conversation (/code-review feat/spec-*)
        LS->>CR: Audit Standards & Spec Conformance
        CR->>LS: ConnectRPC CODE_REVIEW_RESULT (verdict: PASS)
        LS->>CC: Reactive Wakeup!
    end

    opt Trigger H: Public Attack Surface Modified
        rect rgb(60, 30, 30)
            note over CC,SA: Autonomous Phase: Security Audit
            CC->>LS: agentapi new-conversation (/security-audit)
            LS->>SA: 5 Threat Vectors Audit
            SA->>LS: ConnectRPC SECURITY_AUDIT_RESULT (verdict: PASS)
            LS->>CC: Reactive Wakeup!
        end
    end

    rect rgb(40, 30, 50)
        note over CC,PR: Autonomous Phase: PR Delivery
        CC->>LS: agentapi new-conversation (/pr)
        LS->>PR: Living Spec Reconciliation + gh pr create --draft
        PR->>LS: ConnectRPC PR_RESULT (url: https://github.com/...)
        LS->>CC: Reactive Wakeup!
    end

    CC->>CC: Swarm Hygiene Teardown (prune-worktrees.sh --force)
    CC-->>User: 🏁 Full-Cycle Specification Delivery Complete!
```

---

### Core Architectural Invariants

#### 1. Command Center-Scoped Ingestion Gate
- `/implement-spec` is strictly invoked within an active Command Center session that already houses an inspected and verified task graph (`.scratch/<feature-slug>/issues/` and `session.json`).
- Specification deconstruction remains the explicit responsibility of `/to-tickets`, ensuring the operator has validated slicing granularity and DAG blocking edges before autonomous execution begins.

#### 2. Git Worktree Isolation per Worker Tab
- Every concurrent worker session operates within an isolated Git worktree (`.worktrees/ticket-<NN>`) on a dedicated branch (`ticket/<NN>-<slug>`) branched from `feat/spec-<name>`.
- Worktrees are provisioned via `scripts/setup-worktree-env.sh` (replicated `.env.test`, symlinked `node_modules`, isolated test databases) before the conversation is spawned.
- Guaranteed zero index locking, zero file contention, and zero test interference across parallel worker tabs.

#### 3. Dynamic Swarm Worker Pool (Concurrency Cap: 2–3)
- The Command Center orchestrator computes the unblocked DAG frontier and enforces a strict pool concurrency limit:
  - Default: **2 concurrent worker tabs** (configurable up to 3).
  - When the frontier contains $>2$ unblocked tickets, CC dispatches the first 2. As soon as one worker completes, merges, and unblocks new dependencies, the open pool slot is immediately filled with the next unblocked frontier ticket.

#### 4. Atomic Integration Merge & Conflict Pause Invariant
- The Command Center session maintains the integration branch (`feat/spec-<name>`).
- When a worker signals completion via `TICKET_RESOLVED_SIGNAL`:
  1. CC merges the worker branch: `git merge --no-ff ticket/<NN>-<slug>`.
  2. CC executes the Double-Verification Gate (`tsc --noEmit` + targeted tests).
  3. If merge succeeds and verification exits 0: ticket is marked `resolved` on disk, the worktree is scheduled for pruning, and the frontier is refreshed.
  4. If a merge conflict or verification failure occurs: the **Conflict Pause Invariant** triggers an immediate **Fail-Fast Swarm Halt**. CC halts further worker dispatches, preserves all branch states, and alerts the operator with conflicted file paths.

#### 5. Full-Cycle Post-Implementation State Machine
Upon 100% DAG ticket resolution, the Command Center transitions macro phases autonomously:
1. **Code Review Phase**:
   - CC spawns `/code-review` tab via `agentapi new-conversation` with the complete branch diff (`main...feat/spec-*`).
   - The review session runs parallel 2-axis subagents and reports `CODE_REVIEW_RESULT`.
   - **Bounded Review Fix Loop**: If review yields `FAIL`, CC spawns at most 1 fix worker tab. If re-review still fails, CC halts and escalates to the operator.
2. **Security Audit Phase (Trigger H)**:
   - If diff touches public attack surfaces (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, schemas), CC spawns `/security-audit` tab.
   - Security auditor reports `SECURITY_AUDIT_RESULT`.
3. **Pull Request Phase**:
   - CC spawns `/pr` tab.
   - The session executes `./scripts/verify-spec.sh --reconcile`, stages updated living specs, and opens a Draft PR via `gh pr create --draft`.
   - Reports `PR_RESULT` back to CC.

#### 6. Autonomous Swarm Hygiene Teardown
- Upon receiving `PR_RESULT` or verifying PR creation:
  - CC executes `./scripts/prune-worktrees.sh --force` to atomically prune all merged `.worktrees/ticket-*` registrations and delete merged temporary worker branches (`ticket/*`).
  - CC renders the final delivery report with the PR URL and concludes turn (**Recommend-and-Stop**).

---

## Consequences

### Positive
- **Zero Human Courier Friction**: Eliminates repetitive copy-pasting of prompt blocks across multiple tabs throughout the entire development lifecycle.
- **Pure Context Hygiene**: Every ticket, review, and PR session runs in a fresh top-level conversation window with zero token bloat or auto-compaction.
- **Deterministic Concurrency**: Worktree isolation guarantees zero file or git index collisions during parallel execution.
- **Fail-Fast Safety**: Instant halt on merge conflicts or test failures prevents speculative code corruption.

### Negative
- **Language Server & ConnectRPC Dependency**: Requires the local Antigravity Language Server hub (`agentapi`) to be active for opening conversations and transmitting signals.
- **Resource Footprint**: Running 2 concurrent Antigravity worker tabs with isolated worktrees consumes more memory than sequential in-session execution. Governed by the strict concurrency cap of 2.
