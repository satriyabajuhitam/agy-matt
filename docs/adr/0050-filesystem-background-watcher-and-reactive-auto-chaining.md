# ADR 0050 (0050-B): Filesystem Background Watcher, Concurrency Claim Authorization, and Command Center Stop Hook Disarm

> **Numbering Disambiguation (`0050-B`)**: Two historical ADRs share prefix `0050-`. Per `DEC-04`, both filenames are preserved to keep existing cross-links valid. This record is **`0050-B`** (filesystem background watcher & claim tokens); the sibling record is **`0050-A`** ([`0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md`](./0050-decommission-implement-spec-and-swarm-main-flow-optimizations.md)).

## Status
Accepted — Extends [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) and [ADR 0049](./0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md).

## Context

During field testing of `/implement-spawn --auto` across multi-ticket workflows in external projects (such as `trading-labs`), three critical failure modes were identified:

1. **ConnectRPC Security Boundary Rejection (`PermissionDenied`)**:
   When worker tabs attempted to send ticket completion notifications back to the Command Center conversation via `agentapi send-message <commandCenterConvId> "DONE:<tid> commit=<sha>"`, the Antigravity Language Server rejected the call:
   ```text
   rpc error: code = PermissionDenied desc = permission_denied:
   source project_id "..." does not match target project_id "..."
   ```
   Cross-conversation ConnectRPC IPC is strictly gated by Antigravity's multi-project tenant isolation boundaries. Worker tabs spawned in different workspaces, submodules, or isolated paths cannot send inter-tab network messages.

2. **Self-Collision False Positive on Pre-Claimed Tickets (`[ERR-EXCL-03]`)**:
   To prevent multiple tabs from picking up the same ticket, `/implement-spawn` claims candidate tickets (`Status: in-progress`) prior to calling `agentapi new-conversation`. However, when the worker tab initialized and executed `resolve-ticket.sh --validate-concurrency <tid>` at Step 1, the concurrency validator saw `Status: in-progress` and mistakenly classified the ticket as "already claimed by another session", rejecting its own execution and aborting.

3. **Stop Hook Trapping Command Center in Infinite Polling Loops**:
   After spawning worker tabs, Command Center attempted to conclude its turn under Recommend-and-Stop. However, Antigravity's `Stop` lifecycle hook (`./scripts/adaptive-gate.sh`) ran and discovered active `in-progress` tickets under `.scratch/<feature>/issues/`. Because the worker was still writing the code, the in-progress ticket's unit tests failed. The Stop hook returned `decision: "continue"` ("Adaptive Quality Gate: Command failed"), blocking Command Center from concluding its turn. Trapped, the Command Center agent looped indefinitely, polling transcripts and git logs to find out why it could not terminate. Furthermore, when one worker finished, `_mark_execution_state_completed` unilaterally unlinked `.spawn_disarm`, exposing Command Center to the gate even while parallel tickets remained in flight.

---

## Decision

We formally establish the **Filesystem Background Watcher, Claim Authorization Token, and Command Center Stop Hook Disarm Architecture**:

```mermaid
flowchart TD
    subgraph CommandCenter ["🧭 Command Center Session"]
        CC_Start["/implement-spawn --frontier --auto"]
        CC_Claim["Atomic Pre-Claim + Token (.spawn_claim_<tid>)"]
        CC_Spawn["agentapi new-conversation (Worker Tab)"]
        CC_Watch["run_command: ./scripts/implement-spawn.sh --watch<br/>(Background Task: WaitMsBeforeAsync: 500)"]
        CC_Sleep["Recommend-and-Stop (Exempt from Stop Hook)"]
        CC_Wake["Native <SYSTEM_MESSAGE> Wakeup<br/>(Task Exited 0: Ticket Resolved)"]
        CC_Next["Auto-advance to Next Frontier Ticket"]
    end

    subgraph WorkerTab ["🛠️ Worker Tab (Independent Session)"]
        W_Start["/implement <ticket>.md"]
        W_Redeem["Redeem .spawn_claim_<tid> (Bypass ERR-EXCL-03)"]
        W_TDD["Execute TDD & Double-Verification Gate"]
        W_Commit["git commit -m 'feat(...): ...'"]
        W_Resolve["./scripts/resolve-ticket.sh <tid> <sha>"]
    end

    subgraph LocalDisk ["💾 Local Filesystem (.scratch/<feature>/)"]
        D_Claim[".spawn_claim_<tid> (Authorization Token)"]
        D_TG["task-graph.md (Status: resolved)"]
        D_Signal[".pending_signal_<tid>.json (Completion Token)"]
        D_Disarm[".spawn_disarm (Multi-ticket Gate Guard)"]
    end

    CC_Start --> CC_Claim
    CC_Claim --> D_Claim
    CC_Claim --> CC_Spawn
    CC_Spawn --> W_Start
    CC_Spawn --> CC_Watch
    CC_Watch --> CC_Sleep

    W_Start --> W_Redeem
    D_Claim -.-> W_Redeem
    W_Redeem --> W_TDD
    W_TDD --> W_Commit
    W_Commit --> W_Resolve
    W_Resolve --> D_TG
    W_Resolve --> D_Signal
    W_Resolve -.-> D_Disarm

    D_Signal -.->|"Detected within 2s"| CC_Watch
    CC_Watch -->|"Exit Code 0"| CC_Wake
    CC_Wake --> CC_Next
```

### 1. Filesystem Background Watcher (`./scripts/implement-spawn.sh --watch`)
- We completely deprecate reliance on network ConnectRPC IPC (`agentapi send-message`) for inter-session completion signaling.
- Command Center executes `./scripts/implement-spawn.sh --watch` as a standard background command (`WaitMsBeforeAsync: 500`).
- The watcher polls local disk every 2.0 seconds for:
  1. `.scratch/<feature>/.pending_signal_<tid>.json` tokens written by `resolve-ticket.sh`.
  2. Status transitions to `✅ resolved` in `task-graph.md`.
  3. 100% DAG resolution across all issues in `.scratch/<feature>/issues/`.
- Upon detecting any completion signal, the watcher unlinks the signal file, prints `SIGNAL_RECEIVED: Ticket <tid> completed (commit: <sha>)`, and exits 0.
- Antigravity natively delivers a high-priority `<SYSTEM_MESSAGE>` into the Command Center context, waking the agent reactively without polling chat, wasting tokens, or causing permission errors.

### 2. Claim Authorization Tokens (`.spawn_claim_<tid>`)
- When `implement_spawn.py` claims candidate tickets, it atomically writes a one-time authorization token `.scratch/<feature>/.spawn_claim_<tid>`.
- In `resolve_ticket.py::_validate_ticket_concurrency`, if a ticket is marked `in-progress` but its `.spawn_claim_<tid>` token exists on disk:
  1. The validator recognizes that the current worker was dispatched by Command Center for this ticket.
  2. The validator atomically consumes (unlinks) `.spawn_claim_<tid>`.
  3. Sets `is_conflict = False`, `is_valid = True`, permitting worker execution and completely eliminating `[ERR-EXCL-03]` false positives.

### 3. Command Center Stop Hook Disarm & Multi-Ticket Retention
- **Anchor Exemption**: `adaptive_gate.py` checks `session.json` for `commandCenterConvId`. If `payload.get("conversationId") == commandCenterConvId`, the Stop hook immediately returns `{}` (allowed to stop), recognizing Command Center as an orchestrator that does not author code.
- **Dirty Source Files Guard**: `adaptive_gate.py` evaluates `_has_dirty_source_files(repo_dir)`. If `git status --porcelain` contains no uncommitted changes outside `.scratch/`, `_discover_active_ticket_verification` skips running in-progress ticket tests.
- **Multi-Ticket Disarm Retention**: In `resolve_ticket.py::_mark_execution_state_completed`, `.spawn_disarm` is retained as long as other spawned tickets remain in flight or any ticket in `issues/` is `in-progress`. It is unlinked only when all tickets in the swarm are resolved.

---

## Consequences

### Positive
- **100% Offline & Reliable**: Eliminates all ConnectRPC `PermissionDenied` errors, network socket drops, and port collisions.
- **Zero Token Waste**: Command Center stays completely asleep while workers implement tickets, eliminating transcript polling loops.
- **Zero False-Positive Collisions**: Worker tabs seamlessly take ownership of pre-claimed tickets without self-collision errors.
- **Guaranteed Turn Conclusion**: Command Center can never be trapped by the Stop hook on incomplete worker implementations.
- **Deterministic Reactive Wakeup**: Antigravity's background task completion event acts as the authoritative trigger to advance the DAG frontier.

### Negative
- **Background Task Presence**: A background watcher process runs during active implementation (costing virtually 0 CPU cycles via 2-second sleep intervals).
