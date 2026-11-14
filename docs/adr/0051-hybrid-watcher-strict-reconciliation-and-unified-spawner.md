# ADR 0051: Hybrid Watcher, Strict Commit Reconciliation, and Unified Spawner Auto-Backgrounding

## Status
Accepted — Extends [ADR 0049](./0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md) and [ADR 0050](./0050-filesystem-background-watcher-and-reactive-auto-chaining.md).

## Context

Field dogfooding of `/implement-spawn --frontier --auto` across multi-ticket brownfield specifications identified two critical failure modes in the autonomous execution loop:

1. **Heuristic Seam False Positives during Reconciliation**:
   When a worker completed a ticket (e.g. Ticket 01) with a descriptive commit subject that did not contain an explicit ticket number (e.g. `feat(ind-bbma): scaffold hotkey parameter`), `resolve-ticket.sh --reconcile` employed heuristic fallback matching. Because the commit modified a shared core file (e.g. `ind-bbma.mq4`), the reconciler falsely inferred that subsequent unresolved tickets (Tickets 02, 03, 04) that declared the same physical seam in `**Seam:**` were also resolved by that same commit. This caused the DAG engine to prematurely mark pending tickets as `✅ resolved` and skip directly to unblocked downstream tickets (e.g. Ticket 05) without ever executing Tickets 02–04.

2. **Watcher Activation Gap & Rigid Hard Timeouts**:
   In [ADR 0050](./0050-filesystem-background-watcher-and-reactive-auto-chaining.md), the Command Center was expected to run `./scripts/implement-spawn.sh --watch` as a secondary background tool call. In practice, LLM orchestrators frequently concluded turns immediately after spawning worker tabs, omitting the watcher invocation and leaving the session stalled. Furthermore, the watcher's default 600-second (10-minute) hard timeout forced premature exits on complex tickets requiring 15–30 minutes, interrupting autonomous chaining.

---

## Decision

We formally establish the **Strict Commit Reconciliation, Hybrid Watcher, and Unified Spawner Auto-Backgrounding Architecture**:

```mermaid
flowchart TD
    subgraph CommandCenter ["🧭 Command Center Session"]
        CC_Cmd["/implement-spawn --frontier --auto"]
        CC_Reconcile["Strict Pre-Flight Reconcile<br/>(Zero Seam-Only Inference)"]
        CC_Spawn["agentapi new-conversation (Worker Tab)"]
        CC_AutoWatch["CLI Auto-Forks Background Watcher<br/>(Detached & Unbounded with Heartbeat)"]
        CC_Sleep["Recommend-and-Stop (Sleep 0 Tokens)"]
        CC_Wake["Native <SYSTEM_MESSAGE> Wakeup<br/>(Task Exited 0 on Ticket Completion)"]
    end

    subgraph HybridWatcher ["👁️ Hybrid Watcher Process (scripts/implement-spawn.sh --watch)"]
        HW_Poll["Fast Polling Loop (Every 2.0s)"]
        HW_Heartbeat["5-Minute Periodic Heartbeat Log<br/>(Non-disruptive, 0 LLM Tokens)"]
        HW_Signal[".pending_signal_<tid>.json Detected"]
        HW_Exit["Exit 0 Immediately (Latency <= 2s)"]
    end

    subgraph WorkerTab ["🛠️ Worker Tab (Independent Session)"]
        W_Exec["Execute TDD Implementation"]
        W_Commit["git commit -m 'feat(02): ...' (Explicit Ticket ID Required)"]
        W_Resolve["./scripts/resolve-ticket.sh 02 <sha>"]
    end

    CC_Cmd --> CC_Reconcile
    CC_Reconcile --> CC_Spawn
    CC_Spawn --> CC_AutoWatch
    CC_AutoWatch --> CC_Sleep
    CC_AutoWatch -.-> HW_Poll

    HW_Poll --> HW_Heartbeat
    HW_Heartbeat --> HW_Poll

    CC_Spawn --> W_Exec
    W_Exec --> W_Commit
    W_Commit --> W_Resolve
    W_Resolve -.-> HW_Signal

    HW_Signal --> HW_Exit
    HW_Exit --> CC_Wake
```

### 1. Strict Commit Reconciliation (Zero Seam-Only Inference)
- **Elimination of Heuristic Seam Fallback**: In `resolve_ticket.py::_verify_commit_evidence` and `batch_reconcile_tickets`, matching a commit to a ticket purely based on touched files in `associated_paths` / `**Seam:**` is **strictly prohibited**.
- **Mandatory Ticket Identifiers**: A Git commit matches a ticket if and only if the commit subject or body contains an explicit ticket identifier:
  - Keyword pattern: `rf"(?i)\b(?:ticket|issue|tiket)\s*#?\s*(?:0*{num_id}|{tid})\b"`
  - Delimited bracket patterns: `[{tid}]`, `({tid})`, `#{tid}`
  - Standard conventional commit scope with ticket number: `feat({tid}):`, `fix({tid}):`
- Bare numbers in commit messages (e.g. `Merge pull request #4`, `EMA 200`, `v2`) are rejected unless preceded by explicit ticket markers. Commits modifying seam files without ticket markers leave ticket frontmatter unmutated.

### 2. Hybrid Watcher Architecture (2s Event-Driven + 5m Heartbeat Logging)
- **Low-Latency Completion Detection**: The watcher continues to poll the filesystem every 2.0 seconds for `.pending_signal_<tid>.json` or `task-graph.md` updates, guaranteeing that downstream tickets spawn within $\le 2$ seconds of worker commit.
- **Extended Timeout Horizon (3600s)**: The default timeout is extended from 600s to 3600s (1 hour) to accommodate long-running builds, comprehensive end-to-end tests, and complex multi-file tickets without premature termination.
- **Periodic Heartbeat Logging**: Every 300 seconds (5 minutes), the watcher emits a non-disruptive heartbeat log to its output stream:
  ```text
  [HEARTBEAT] Watching for active tickets in feature '<slug>' (elapsed: 15m, timeout: 60m)...
  ```
  This proves watcher health without interrupting the Command Center or consuming LLM context tokens.

### 3. Unified Spawner Auto-Backgrounding
- When `./scripts/implement-spawn.sh --frontier --auto` (or `--auto`) is invoked, the CLI script automatically spawns and detaches the background watcher process natively in the host environment (redirecting logs to `.scratch/<slug>/.watcher.log`).
- This eliminates the secondary orchestrator tool-dispatch requirement, preventing agent memory lapses from stalling the autonomous loop.

---

## Consequences

### Positive
- **Elimination of Skipped Tickets**: Prevents false-positive ticket resolutions and cascading DAG skips caused by shared physical file seams.
- **Robust Long-Running Ticket Support**: Tickets taking 15–45 minutes run to completion without tripping false watcher timeouts.
- **Zero Token Overhead**: Command Center remains completely asleep during worker execution, burning 0 LLM tokens while preserving instant wakeups.
- **Frictionless Operator Experience**: Single command invocation (`/implement-spawn --frontier --auto`) drives the entire lifecycle reliably.

### Negative
- **Strict Commit Message Discipline**: Developers and agents authoring commits outside the automated swarm must include explicit ticket identifiers (e.g. `ticket 02` or `feat(02):`) for reconciliation to recognize their commits.
