# ADR 0049: Command Center Tab Spawner & One-Way Ticket Orchestration

## Status
Accepted — Extends [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md), [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md), and [ADR 0044](./0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md).

## Context

In [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md), we decommissioned complex cross-conversation IPC and restored the manual operator-controlled workflow. This eliminated non-deterministic ConnectRPC socket drops and restored complete operator agency. In [ADR 0037](./0037-operator-command-center-and-contextual-fresh-session-prompts.md) and [ADR 0044](./0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md), we established the Operator Command Center (CC) as the sole authority for evaluating DAG frontiers and emitting ultra-lean 1-line execution commands (`/implement .scratch/<slug>/issues/<NN>-<name>.md`).

However, during active development across large ticket DAGs (e.g. 10–20 tickets), mechanical friction remains in the operator's physical loop:
1. Operator inspects the unblocked frontier in Command Center.
2. Operator must manually open a new conversation tab in the Antigravity IDE.
3. Operator must copy and paste the 1-line `/implement` command into the new tab.
4. Operator waits for the worker to finish, inspects results, and returns to Command Center to report completion.

While this friction is intentional to prevent uninspected auto-advancement, the physical acts of opening tabs and copy-pasting prompt strings are purely mechanical overhead. The `agentapi` CLI binary bundled in Google Antigravity provides `agentapi new-conversation`, which programmatically opens new conversation tabs directly inside the active IDE project.

We need an ergonomic accelerator skill (`/implement-spawn`) that automates tab creation and prompt delivery on demand, without reviving the fragile cross-conversation IPC return loops that were rightfully deprecated in ADR 0030.

---

## Decision

We formally establish the **/implement-spawn Skill & One-Way Tab Spawning Architecture**:

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Bang Ben (Operator)
    participant CC as 🧭 Command Center (/implement-spawn)
    participant Disk as 💾 Filesystem & Git HEAD
    participant API as ⚡ agentapi CLI
    participant Worker as 🛠️ Fresh Worker Tab (New Conv)

    Note over CC: Unblocked Frontier: Tiket 06, 10
    User->>CC: /implement-spawn kerjakan tiket 06 (atau quote / --frontier)
    
    rect rgb(240, 248, 255)
        Note over CC: 1. Pre-Flight Reconcile & Validation Gate
        CC->>Disk: ./scripts/resolve-ticket.sh --reconcile (sync completed commits)
        CC->>Disk: Check .scratch/<slug>/issues/06-*.md (Blockers resolved?)
        CC->>Disk: ./scripts/claim-ticket.sh 06 (Status: in-progress)
    end
    
    rect rgb(255, 250, 240)
        Note over CC: 2. One-Way Tab Spawning (Fire-and-Forget)
        CC->>API: agentapi new-conversation --title="Tiket-06: ..." --model=flash "/implement ..."
        API-->>CC: Returns conversationId
        CC->>Disk: Refresh task-graph.md (mark 🟡 in-progress)
        CC->>User: Display clickable link conversation://<conv-id> & Concurrency Advisory
        CC->>CC: Conclude turn immediately under Recommend-and-Stop
    end

    Note over Worker: Worker executes in isolated tab
    Worker->>Disk: Two-Stage TDD Swarm + Double Verification + Git Commit
    Worker->>Disk: Update issue frontmatter (Status: resolved)
    Worker->>User: Concise Confirmation & Recommend-and-Stop (NO IPC send-message)
    
    User->>Worker: Inspect diff & tests manually
    User->>CC: Return to Command Center & launch next ticket (/implement-spawn 07)
```

### 1. Skill Identity & Ecosystem Categorization
- The skill is canonically named **`/implement-spawn`**.
- It is packaged under the **`main-flow`** category in `skills/implement-spawn/` as the primary ergonomic bridge connecting specification deconstruction (`/to-tickets`) with ticket execution (`/implement`).
- The name `/implement-spawn` is selected to explicitly describe programmatic tab spawning and avoid semantic collisions with Antigravity's native `/swarm` and the in-band subagent swarm in `/implement-spec`.

### 2. Supported Ingestion & Invocation Modes
The `/implement-spawn` parser supports three ergonomic invocation patterns:
1. **Quote Mode**: Operator quotes ticket recommendation text from chat and types:
   ```text
   /implement-spawn kerjakan tiket ini
   ```
2. **Explicit Target Mode**: Operator specifies one or multiple ticket identifiers:
   ```text
   /implement-spawn kerjakan tiket 06, 10
   /implement-spawn 06 10
   ```
3. **Frontier Mode**: Operator launches all currently unblocked tickets simultaneously:
   ```text
   /implement-spawn --frontier
   ```

### 3. Autonomous Pre-Flight Reconcile & Blocker Validation Gate
Before spawning any new tab, `/implement-spawn` deterministically executes:
1. **Autonomous Pre-Flight Reconcile**: Executes `./scripts/resolve-ticket.sh --reconcile` to scan Git commit history on HEAD and ticket frontmatter, self-healing any newly resolved tickets and refreshing the DAG frontier.
2. **Target Extraction & Normalization**: Extracts ticket numbers via strict regular expressions (`(?:tiket|ticket|#)?\s*(\d{1,3})` or file paths), deduplicating references.
3. **Existence & Blocker Verification**: Verifies that each target ticket file exists under `.scratch/<feature-slug>/issues/`, is currently in `ready-for-agent` state, and has all prerequisite blocker tickets marked `Status: resolved`. If any ticket is blocked, `/implement-spawn` aborts that ticket and warns the operator.
4. **Atomic Claiming Protocol**: Atomically executes `./scripts/claim-ticket.sh <ticket-id>` to transition the ticket frontmatter to `Status: in-progress` and mark the task graph, preventing duplicate or accidental re-spawns.

### 4. One-Way Tab Spawning Contract (Fire-and-Forget)
- Tabs are launched via the official Antigravity CLI binary:
  ```bash
  agentapi new-conversation \
    --title="Tiket-<NN>: <Title>" \
    --model=flash \
    "/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md"
  ```
- **Zero Cross-Conversation IPC**: The worker tab does **NOT** execute `agentapi send-message` or attempt to signal the Command Center upon completion. The tab executes strictly under ADR 0044, commits to Git, marks the ticket `resolved` on disk, prints a 2–3 line summary, and stops under Recommend-and-Stop.
- **Manual Operator Verification**: The human operator inspects the worker tab directly. When satisfied, the operator returns to the Command Center.

### 5. Multi-Tab Concurrency & Workspace Safety
- Because `agentapi new-conversation` opens conversations in the active IDE workspace directory, all spawned tabs operate on the same local repository copy.
- **Single-Ticket Safe Default**: Spawning one ticket at a time is the safest, recommended default.
- **Multi-Tab Advisory**: When operator requests multi-ticket spawning (e.g. `/implement-spawn 06, 10` or `--frontier`), the system launches the tabs and explicitly emits a **Concurrency Advisory** in Command Center chat:
  > ⚠️ **Concurrency Advisory**: Spawned N worker tabs in the active workspace. Ensure that concurrent tickets operate on orthogonal module seams to prevent Git working tree contention or index locking.

### 6. Command Center Feedback & Recommend-and-Stop
Upon spawning the requested tab(s), `/implement-spawn`:
1. Renders direct clickable conversation URIs (`conversation://<conv-id>`) in the Command Center chat for easy operator navigation.
2. Updates `.scratch/<feature-slug>/task-graph.md` on disk (showing newly claimed tickets as `🟡 in-progress`).
3. Concludes its turn immediately under **Recommend-and-Stop**, awaiting the operator's next explicit instruction.

---

## Consequences

### Positive
- **Zero Clipboard Fatigue**: Eliminates manual browser tab opening, file path lookups, and copy-pasting of prompt text.
- **Absolute Operator Agency**: The human operator decides exactly when each ticket is launched and retains complete authority over phase progression.
- **Zero IPC Fragility**: By strictly adopting One-Way Spawning (no return signaling), the system is immune to socket timeouts, port binding collisions, or dropped RPC notifications.
- **Pristine Worker Context**: Each worker begins in a fresh tab with 0 token overhead, maximizing model intelligence.
- **Acyclic Dependency Safety**: Prevents launching blocked or invalid tickets through the deterministic Blocker Validation Gate.

### Negative
- **Same-Workspace Concurrency Caution**: Spawning multiple parallel tabs on non-orthogonal tickets requires operator discretion to avoid Git file conflicts.
- **Manual Verification Step**: The operator must navigate to the worker tab to inspect results before triggering subsequent tickets in Command Center (though this deliberate friction maintains code quality).
