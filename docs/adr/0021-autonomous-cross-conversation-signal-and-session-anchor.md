# ADR 0021: Autonomous Cross-Conversation Signal & Command Center Session Anchor

## Status
Superseded by [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) (originally Accepted)

## Context
In ADR 0015 and ADR 0020, single-ticket execution was decoupled into isolated worker sessions (`/implement <NN>`), while task graph decomposition and DAG tracking remained centralized in the Command Center session (`/to-tickets`). Under this model, worker sessions mutate physical ticket files on disk (`Status: in-progress` $\to$ `Status: resolved`), preventing race conditions and keeping worker context windows unpolluted.

However, an ergonomic gap remained in the **Report-Back Loop**:
When a worker session finished implementing and committing a ticket, the operator was required to act as a human courier—switching tabs back to the Command Center session and manually reporting completion (*"Ticket 01 completed"*). Without this human intervention, the Command Center remained passive, unaware that the frontier had moved forward until the user initiated a new turn.

With the empirical verification of the `agentapi-orchestration` skill and the Antigravity ConnectRPC Language Server API (`SendUserCascadeMessage`), agents can programmatically inject user turns into other conversations within the active IDE workspace.

---

## Decision

We establish the **Autonomous Report-Back Loop** powered by **Command Center Session Anchors** and **ConnectRPC Cross-Conversation Signaling**:

```mermaid
sequenceDiagram
    autonumber
    participant CC as 🧭 Command Center Session (/to-tickets)
    participant Disk as 💾 Workspace Disk (.scratch/)
    participant Worker as 🛠️ Worker Session (/implement <NN>)

    CC->>Disk: 1. Generate tickets & persist session.json (capture CC conversationId)
    CC->>CC: 2. Render initial Task Dashboard Artifact
    Note over CC,Worker: Operator launches worker session in new tab (/implement <NN>)
    Worker->>Disk: 3. Read ticket, transition Status: in-progress, execute TDD micro-swarm
    Worker->>Disk: 4. Double-verification PASS & git commit -> transition Status: resolved
    Worker->>Disk: 5. Read session.json to resolve Command Center conversationId
    Worker->>CC: 6. ConnectRPC dispatch via agentapi_client.py send <CC_ID>
    Note over Worker: 7. Worker concludes turn immediately (Single-Ticket Termination Invariant)
    CC->>Disk: 8. CC wakes up, re-scans .scratch/ ticket statuses ([DASH-03])
    CC->>CC: 9. Refresh Task Dashboard Artifact (mark resolved, unblock downstream)
    CC-->>CC: 10. Emit 1-line execution command for next frontier ticket (/implement <next>)
```

### 1. Command Center Session Anchor (`session.json`)
When `/to-tickets` decomposes a specification into tickets under `.scratch/<feature-slug>/issues/`, it autonomously writes a session anchor file to disk:
`.scratch/<feature-slug>/session.json`

```json
{
  "feature": "<feature-slug>",
  "commandCenterConversationId": "<ANTIGRAVITY_CONVERSATION_ID>",
  "createdAt": "<ISO-8601-timestamp>"
}
```
* **Decoupled Architecture**: Ticket markdown files remain clean, portable domain artifacts without coupling to ephemeral conversation IDs.
* **Feature Scope Binding**: All tickets belonging to the same `<feature-slug>` share the identical session anchor.

### 2. ConnectRPC User Turn Injection (`agentapi_client.py send`)
At Step 5 of `/implement` (after Stage 3 Double-Verification passes with exit code 0, git commit is created, and ticket status is updated to `resolved` on disk):
1. The worker session reads `.scratch/<feature-slug>/session.json` to extract `commandCenterConversationId`.
2. The worker session dispatches an asynchronous completion signal via ConnectRPC:
   ```bash
   python3 /home/agyuser/.gemini/config/skills/agentapi-orchestration/scripts/agentapi_client.py send \
     <commandCenterConversationId> \
     "Ticket <NN> has been resolved and committed (commit: <commit-sha>). Please re-scan disk, update the Task Dashboard, and emit the next frontier handoff command."
   ```
3. Because `agentapi_client.py send` injects a `USER_INPUT` turn into the Command Center conversation, it triggers the model planner in the Command Center immediately, without requiring human operator typing.

### 3. Command Center Autonomous Reaction Protocol
Upon receiving the injected completion message, the Command Center:
1. Re-scans on-disk ticket frontmatter in `.scratch/<feature-slug>/issues/` ([DASH-03]).
2. Updates the **Task Dashboard Artifact** in place:
   - Marks the completed ticket as `✅ resolved` in the progress table.
   - Updates the Mermaid DAG to reflect resolved state and newly unblocked dependencies.
3. Computes the active unblocked frontier:
   - If downstream tickets are unblocked, emits the copy-pasteable 1-line execution command (`/implement <next-NN>`) in chat ([DASH-02]).
   - If ALL tickets in the DAG are resolved, emits a completion celebration and directs the operator to `/code-review` or `/pr`.

### 4. Non-Blocking Graceful Degradation Fallback
The cross-conversation notification is treated as an ergonomic enhancement, never a hard execution blocker:
* If `session.json` is missing (e.g. ad-hoc single ticket execution without a parent `/to-tickets` DAG), or if the ConnectRPC call encounters a network/daemon error, the worker session catches the error gracefully.
* The worker session outputs a standard completion message with manual report-back instructions:
  > *"✅ Ticket `<NN>` completed and verified. Return to your Command Center session (`/to-tickets`) to proceed."*
* Under no circumstances does a notification dispatch failure revert git commits or invalidate resolved ticket status.

---

## Consequences

### Positive
* **Zero-Click Ergonomics**: Completely eliminates human copy-paste courier friction between worker tabs and the Command Center.
* **Instant Dashboard Synchronization**: The Task Dashboard is refreshed the moment code is committed, providing live progress visibility.
* **Context Budget Preservation**: Worker sessions remain strictly bounded to single tickets and terminate immediately; Command Center retains overarching task graph context.
* **High Reliability**: Decoupled via `session.json` with a bulletproof fallback to manual reporting if the Language Server is unreachable.

### Negative
* **Language Server Dependency**: Requires the local Antigravity Language Server hub to be active for automated RPC turn injection.
* **File Anchor Persistence**: Introduces one small ephemeral json file (`session.json`) in `.scratch/`, which is already git-ignored.
