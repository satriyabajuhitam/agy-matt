# ADR 0024: Unified Swarm Signal Protocol & Lifecycle Synchronization

## Status
Superseded by [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) (originally Accepted; superseded `[SUPP-01]` in ADR 0020 & ADR 0021)

## Context
In ADR 0020 and ADR 0021, the Autonomous Report-Back Loop was established to allow single-ticket worker sessions (`/implement <NN>`) to notify the Command Center (`/to-tickets`) upon completion via ConnectRPC (`agentapi_client.py send`).

However, several architectural flaws and ergonomic gaps emerged during real-world usage:

1. **The Dormant Command Center Trap (Legacy `[SUPP-01]` Contradiction)**:
   In ADR 0020/0021, a "Last-Ticket Signal Suppression" invariant (`[SUPP-01]`) was introduced in `scripts/internal/resolve_ticket.py`, which deliberately suppressed ConnectRPC signal dispatch when the resolved ticket was the final uncompleted ticket in the DAG.
   Subsequently, ADR 0022 established the Command Center as the **Full-Cycle Phase Orchestrator**, responsible for detecting 100% DAG completion, updating the visual Task Dashboard artifact in place, celebrating the milestone, and generating the Structured Session Brief for `/code-review`.
   Because `[SUPP-01]` suppressed the signal on the final ticket, the Command Center remained dormant and never woke up, leaving the Task Dashboard in an uncompleted state and forcing the human operator to manually bridge the gap back to the Command Center.

2. **Asymmetric Signal Formats (Prose vs Key-Value)**:
   Ticket resolution signals were previously sent as free-form English prose:
   `"Ticket 01 has been resolved and committed (commit: <sha>)... Please re-scan disk..."`
   In contrast, post-implementation phases (ADR 0022) used structured machine-readable blocks (`CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`). Free-form prose forces the Command Center LLM to perform probabilistic semantic parsing, making it susceptible to misinterpreting commit SHAs or failing to trigger downstream phase transitions.

3. **Single-Tab Self-Signaling Collision**:
   When developers executed tickets in a single conversation tab (running `/to-tickets` followed directly by `/implement 01` without opening a new tab), `commandCenterConversationId` in `session.json` matched the current active session. Calling `agentapi_client.py send` targeted the active conversation itself, injecting unexpected user turns and risking race conditions.

4. **Brittle Hardcoded Client Path Resolution**:
   Runbooks previously referenced hardcoded absolute user home paths (`/home/agyuser/.gemini/config/...`), causing failures when executed across different host environments, usernames, or container setups.

5. **State Machine Granularity & Fallback Clarity**:
   Uncertainty existed regarding whether individual ticket files needed mass-mutation upon review completion, and how RPC failures should be signaled without crashing the worker or rolling back verified code.

---

## Decision

We establish the **Unified Swarm Signal Protocol & Lifecycle Synchronization** as the binding standard across all Command Center and Worker interactions:

```mermaid
sequenceDiagram
    autonumber
    participant CC as 🧭 Command Center (/to-tickets)
    participant Disk as 💾 Workspace Disk (.scratch/)
    participant Worker as 🛠️ Worker Session (/implement <NN>)

    Worker->>Disk: 1. Complete Double-Verification & git commit
    Worker->>Disk: 2. scripts/resolve-ticket.sh updates ticket Status: resolved
    Worker->>Disk: 3. Read session.json to resolve commandCenterConversationId

    alt Single-Tab Workflow (target_conv_id == current_conv_id)
        Worker-->>Worker: 4a. Self-Conversation Guard: Bypass RPC dispatch
        Worker->>Worker: 4b. Refresh task dashboard & state in-place locally
    else Multi-Tab Workflow (target_conv_id != current_conv_id)
        Worker->>CC: 5. ConnectRPC dispatch: TICKET_RESOLVED_SIGNAL
        CC->>Disk: 6. Re-scan disk frontmatter & session.json
        CC->>CC: 7. In-place Task Dashboard refresh
        alt Unresolved tickets remain
            CC-->>CC: 8a. Emit 1-line handoff commands for next frontier (/implement <next>)
        else 100% DAG Complete (Final Ticket)
            CC-->>CC: 8b. Last-Ticket Full Wakeup: Render 100% celebration & /code-review brief
        end
    end
```

### 1. Last-Ticket Full Wakeup Invariant (Retirement of `[SUPP-01]`)
- The legacy `[SUPP-01]` signal suppression is **officially retired**.
- Resolving the final ticket in a DAG MUST dispatch the standard completion signal to the Command Center, passing `dag_complete: true`.
- Upon receiving the final ticket signal, the Command Center:
  1. Re-scans disk to verify all tickets have `Status: resolved`.
  2. Updates `task-graph.md` to reflect `100% complete`.
  3. Transitions `activePhase: "code-review"` in `session.json`.
  4. Emits a completion milestone celebration and generates the **Structured Session Brief for `/code-review`** directly in chat.

### 2. Standardized `TICKET_RESOLVED_SIGNAL` Protocol
All cross-conversation ticket completion notifications dispatched via ConnectRPC must conform strictly to the standardized Key-Value block format:

```text
TICKET_RESOLVED_SIGNAL
ticket_id: <NN>
commit_sha: <commit-sha>
branch: <branch-name>
dag_complete: false | true
summary: <concise 1-sentence description>
```

This ensures identical parsing semantics alongside `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, and `PR_RESULT`.

### 3. Self-Conversation Guard (Single-Tab Safe)
Within `scripts/internal/resolve_ticket.py`, the resolution engine inspects the current conversation context:
```python
current_conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "")
if target_conv_id and current_conv_id and target_conv_id == current_conv_id:
    # Single-tab execution detected: Bypass ConnectRPC
    return 0, "Same-session execution detected. ConnectRPC dispatch bypassed."
```
- During single-tab execution, the script bypasses ConnectRPC completely.
- Ticket status and `session.json` are mutated on disk, allowing the single session to update its local context without receiving an injected external turn.

### 4. Macro Phase Synchronization
- Individual ticket markdown files (`.scratch/<feature-slug>/issues/*.md`) strictly represent micro-level implementation units, locking to `Status: resolved` once verified.
- Macro feature progression (`implementation` $\to$ `code-review` $\to$ `security-audit` $\to$ `pr`) is tracked exclusively in `.scratch/<feature-slug>/session.json` under `activePhase`.

### 5. Dynamic Client Discovery (Zero Hardcoded Home Paths)
`scripts/internal/resolve_ticket.py` and `scripts/resolve-ticket.sh` employ a 3-tier cascade to locate `agentapi_client.py`:
1. Explicit CLI argument (`--client-path <path>`).
2. Environment variable (`AGENTAPI_CLIENT_PATH`).
3. Standard home expansion: `Path.home() / ".gemini" / "config" / "skills" / "agentapi-orchestration" / "scripts" / "agentapi_client.py"`.
Runbooks and skills must strictly mandate invoking the single CLI entrypoint (`./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`), prohibiting inline Python shell calls with hardcoded paths.

### 6. Non-Blocking Graceful Degradation
- ConnectRPC signals are strictly non-blocking ergonomic accelerators.
- If the Antigravity Language Server is unreachable, the resolution script catches the exception, logs a clear warning directing the developer to manual reporting, and exits with code 0.
- Under no circumstances does an IPC failure invalidate resolved tickets or revert git commits.

---

## Consequences

### Positive
- **Seamless Full-Cycle Transition**: Eliminates the dormant Command Center trap; the transition from ticket implementation to `/code-review` is 100% automated and zero-click.
- **Deterministic Signal Parsing**: Replacing prose with `TICKET_RESOLVED_SIGNAL` eliminates LLM interpretation ambiguity and parsing hallucinations.
- **Universal Session Topology**: Fully supports both multi-tab worker workflows and single-tab iterative workflows without race conditions or self-injection crashes.
- **Environment Portability**: Dynamic client discovery eliminates hardcoded `/home/agyuser/` paths across host environments.
- **Fault-Tolerant Reliability**: Non-blocking degradation guarantees developer work is never lost during language server restarts.

### Negative
- **Minor Token Consumption**: Waking the Command Center on the final ticket consumes one model turn, which is fully justified by eliminating manual human courier handoffs and generating the complete `/code-review` brief automatically.
