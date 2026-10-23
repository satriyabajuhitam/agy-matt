# ADR 0020: Decentralized Ticket Lifecycle Management & Anti-Frontier-Draining Invariant

## Status
Accepted

## Context
In previous architectural iterations ([ADR 0014](0014-single-ticket-micro-swarm-orchestration.md), [ADR 0015](0015-ticket-centric-metadata-and-lean-flow-ergonomics.md), [ADR 0017](0017-swarm-ux-and-single-notification-stream.md), [ADR 0019](0019-pre-flight-ticket-rejection-gate-and-zero-pre-execution-invariant.md)), single-ticket execution was decoupled into isolated worker sessions (`/implement <NN>`), while task graph decomposition and DAG management were centralized in the Command Center session (`/to-tickets`).

However, two critical operational failure modes emerged in real-world multi-conversation workflows (as observed in production projects such as `agy-memory`):

1. **Pipeline Coordinator Overreach / Autonomous Frontier Draining**:
   When an assigned ticket (e.g. Ticket 06) completed its Stage 3 Double-Verification Gate and committed its changes, the foundation model acting as Pipeline Coordinator noticed that downstream tickets in the DAG (e.g. Tickets 07 and 08) were now unblocked. Erroneously assuming that its task was to drain the DAG frontier until the entire specification was finished, the agent autonomously claimed and executed Tickets 07 and 08 without operator authorization or instruction. This violated the single-ticket execution contract and the Recommend-and-Stop invariant.

2. **Centralized Ticket Status Lag & Command Center Redundancy**:
   Because ticket status updates were previously deferred until the operator manually returned to the Command Center session to report completion (*"Ticket 01 completed"*), tickets actively being worked on in external conversation tabs remained marked as `ready-for-agent` (or `open`) on disk. Consequently:
   - When the operator switched back to the Command Center session to check progress or assign the next task, the Command Center had zero visibility into active work across other tabs.
   - The Command Center continued to recommend `/implement 01` in chat even though another agent was already executing it, causing duplicate work, race conditions, and git branch collision.

---

## Decision

We establish **Decentralized Ticket Lifecycle Management** paired with the **Single-Ticket Termination Invariant (Anti-Frontier-Draining Invariant)**:

```mermaid
flowchart TD
    subgraph CommandCenter["1. Command Center Session (/to-tickets)"]
        CC_DAG["Task Graph DAG (.scratch/<slug>/)"] --> CC_SCAN["Scan On-Disk Ticket Statuses"]
        CC_SCAN --> CC_FILTER{"Filter Status?"}
        CC_FILTER -- "ready-for-agent" --> CC_REC["Emit 1-Line Execution Command ([DASH-02])"]
        CC_FILTER -- "in-progress" --> CC_HIDE["🟡 Render in Table, HIDE from Chat Stream"]
        CC_FILTER -- "resolved" --> CC_DONE["✅ Mark Resolved in Table"]
    end

    subgraph WorkerSession["2. Dedicated Worker Session (/implement <NN>)"]
        W_START["/implement <NN> Turn 1"] --> W_CLAIM["Mutate Ticket: Status: in-progress"]
        W_CLAIM --> W_TDD["Execute TDD Micro-Swarm (Stages 1 & 2)"]
        W_TDD --> W_GATE["Stage 3: Double-Verification Gate"]
        W_GATE --> W_COMMIT["Git Commit Verified Slice"]
        W_COMMIT --> W_RESOLVE["Mutate Ticket: Status: resolved"]
        W_RESOLVE --> W_STOP["🛑 MANDATORY STOP (Anti-Frontier-Draining Invariant)<br/>Render Completion Artifact & Wait for Human"]
    end
```

### 1. Canonical 3-State Ticket Lifecycle
Standardize ticket status across local Markdown trackers (`.scratch/<feature-slug>/issues/*.md`) and remote issue trackers (`gh issue`) to three canonical states:
- `ready-for-agent`: Ticket is unblocked, fully specified, and eligible to be claimed by a worker session.
- `in-progress`: Ticket has been ingested and is actively being executed in a dedicated worker session.
- `resolved`: Ticket has passed Stage 3 Double-Verification, changes are committed, and slice is delivered.

### 2. Decentralized Worker Session Ownership (Turn 1 Claim $\to$ Turn 5 Resolve)
The worker session (`/implement <NN>`) owns the physical lifecycle mutation of its assigned ticket on disk:
- **Turn 1 (Claim on Ingestion)**: Immediately upon passing the Pre-Flight Ticket Rejection Gate ([REJ-01], [REJ-02]), the primary orchestrator updates the ticket status on disk:
  `Status: in-progress`
  (Optionally recording `Started: <ISO-8601-timestamp>`).
- **Step 5 (Resolve on Commit)**: Immediately upon Double-Verification Gate clearance (exit code 0) and git commit creation, the orchestrator updates the ticket status on disk:
  `Status: resolved`
  (Recording `Resolved: <ISO-8601-timestamp>`).

### 3. Single-Ticket Termination Invariant (Anti-Frontier-Draining Invariant)
- **Strict Single-Ticket Execution Boundary**: In `/implement <ticket-ref>` (Sub-Trigger A2), execution is strictly locked to the single assigned ticket.
- **Categorical Prohibition on Frontier Draining**: Recalculating the DAG frontier to drain downstream unblocked tickets within the same session is **strictly and categorically forbidden**.
- **Mandatory Recommend-and-Stop**: Once the ticket is marked `Status: resolved`, the orchestrator MUST conclude its turn immediately. It renders the Completion Artifact, recommends the exact handoff command for the next frontier ticket, and **STOPS**. Under no circumstances may it advance to downstream tickets.
- **Sub-Trigger A1 Exclusivity**: Autonomous frontier draining across multiple tickets is **strictly and exclusively reserved** for `/implement-spec` (Sub-Trigger A1), where the operator explicitly delegated the entire multi-ticket specification.

### 4. Command Center Dynamic Frontier Filtering ([DASH-03])
When the operator returns to the Command Center session (`/to-tickets`):
- **Visual Dashboard Indicator**: The status progress table renders active tickets with the badge `🟡 in-progress`.
- **Active Frontier Chat Filtering**: The Command Center inspects on-disk ticket statuses. It **strictly filters out** any tickets with status `in-progress` or `resolved` from the copy-pasteable 1-line execution recommendations (`[DASH-02]`).
- **All-Frontiers-Claimed Standby**: If all unblocked frontier tickets are currently `in-progress`, the Command Center explicitly notifies the operator:
  > *"All active frontier tickets are currently in-progress in worker sessions. Standing by for completion."*
  It never outputs duplicate commands for tickets under active development.

---

## Consequences

### Positive
- **Zero Coordinator Overreach**: Guarantees that `/implement` never touches unassigned tickets or drains frontiers autonomously.
- **Real-Time Cross-Session Awareness**: Command Center always knows the true live state of all tickets on disk without manual human reporting synchronization.
- **Zero Collision Risk**: Multiple worker sessions can run concurrently in separate Antigravity chat tabs without claiming the same ticket.

### Negative
- **On-Disk Metadata Mutation**: Requires `/implement` to perform two lightweight markdown edits on `.scratch/` ticket files (at Step 1 and Step 5). Because `.scratch/` is git-ignored, this does not pollute git commit histories.
