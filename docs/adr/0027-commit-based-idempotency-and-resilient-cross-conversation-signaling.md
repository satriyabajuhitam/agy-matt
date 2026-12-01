# ADR 0027: Commit-Based Idempotency & Resilient Cross-Conversation Signaling

## Status
Superseded by [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) (originally Accepted)

## Context
In [ADR 0021](0021-autonomous-cross-conversation-signal-and-session-anchor.md), [ADR 0024](0024-unified-swarm-signal-protocol-and-lifecycle-synchronization.md), and [ADR 0026](0026-autonomous-cross-conversation-main-flow-engine.md), we established the cross-conversation signaling architecture enabling isolated worker sessions (`/implement <NN>`) to autonomously notify the Command Center (`/to-tickets`) upon ticket completion via ConnectRPC (`scripts/resolve-ticket.sh` executing `agentapi_client.py send`).

Empirical investigation of production worker sessions (e.g. conversation `a725263a-2d72-4d36-8d63-a9365f868f39` implementing Ticket 02) revealed three critical failure modes causing worker completion reports to be lost or suppressed before reaching the Command Center:

1. **Premature Status Mutation & The Idempotency Suppression Trap ([IDEMP-01])**:
   - The ticket resolution engine in `scripts/internal/resolve_ticket.py` implemented a stage-gated idempotency guard: if the target ticket markdown file already contained `Status: resolved`, ConnectRPC dispatch was unconditionally skipped (`suppressed=True`).
   - However, during Stage 1 implementation, worker orchestrators frequently instructed subagents to *"update ticket status to resolved on disk once verified"*, or subagents modified ticket files directly via `replace_file_content`.
   - Consequently, when the primary orchestrator reached Step 5 and executed `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`, the helper detected the premature `resolved` status on disk and silently suppressed the ConnectRPC signal. The Command Center was never notified.

2. **Primitive Boundary Confusion (`send_message` vs. `agentapi_client.py send`)**:
   - Antigravity's native `send_message` primitive is strictly scoped to **intra-conversation** communication between a parent orchestrator and child subagents within a single session hierarchy.
   - Cross-conversation signaling (Worker Tab $\rightarrow$ Command Center Tab) requires ConnectRPC (`agentapi_client.py send`).
   - When subagents concluded with `send_message(Recipient: parent)` and printed completion summaries in chat, human operators observed the subagent reporting in the thread, but without the primary coordinator triggering Step 5 ConnectRPC dispatch, the report never crossed conversation boundaries.

3. **Ephemeral Trajectory Loss & Stale Session Anchors**:
   - The session anchor (`.scratch/<feature-slug>/session.json`) stores `commandCenterConversationId` written during `/to-tickets`.
   - If the Command Center tab was closed, reloaded, or experienced trajectory garbage collection in the Language Server, subsequent ConnectRPC dispatch returned `HTTP 404: not_found: trajectory not found`.
   - `resolve_ticket.py` degraded this failure to a minimal terminal warning, leaving the Command Center dormant indefinitely.

---

## Decision

We establish three binding architectural mechanisms to ensure 100% reliable cross-conversation report delivery:

### 1. Commit-Based Idempotency (Superseding Naive Markdown Status Checks)
- In `scripts/internal/resolve_ticket.py`, idempotency evaluation is decoupled from mutable markdown frontmatter (`Status: resolved`).
- An invocation of `resolve_ticket_atomic(ticket_ref, commit_sha)` is considered an **idempotent duplicate strictly if and only if the exact commit SHA is already recorded in `reviewedCommits` within `session.json`**.
- If a ticket file was prematurely edited on disk (e.g. by a subagent or git merge) but `resolve-ticket.sh` is invoked with a valid verified commit SHA, the helper **MUST update/ensure disk resolution AND execute ConnectRPC dispatch to the Command Center**. Naive markdown status string matching no longer suppresses signals.

### 2. Pipeline Coordinator Exclusivity & Negative Subagent Guardrails ([GATE-01])
- **Single Source of Resolution Authority**: The primary orchestrator in `/implement` (the Pipeline Coordinator) retains sole authority over Stage 3 Double-Verification, commit creation, and Step 5 ticket resolution.
- **Strict Negative Guardrail Invariant**: Subagent prompt briefs generated in `skills/implement/SKILL.md` and `rules/subagent-orchestration.md` MUST include explicit negative guardrails forbidding subagents from modifying files in `.scratch/` or altering ticket status.
- **Guaranteed Coordinator Continuation**: The Pipeline Coordinator is strictly prohibited from ending its turn upon receiving a subagent's `send_message`; it MUST proceed directly to the physical Double-Verification Gate (Step 4) and execute `./scripts/resolve-ticket.sh` (Step 5) in the primary session.

### 3. Dynamic Session Health Check & Structural Discovery Fallback (Ban on Title Matching)
- **Rejection of Title-Based Discovery**: We explicitly reject matching conversation titles (such as `title LIKE 'CC%'`) because operators frequently leave sessions untitled, assign arbitrary names, or rely on non-deterministic system auto-summaries. Searching by title guarantees silent discovery misses.
- **Structural Discovery Cascade**: Before attempting ConnectRPC signal dispatch, `resolve_ticket.py` verifies the responsiveness of `commandCenterConversationId` via `agentapi_client.py metadata`. If the target conversation ID returns `HTTP 404`:
  1. *Artifact Fingerprint (Tier 1)*: The helper inspects local brain artifact paths (`<appDataDir>/brain/<id>/task-graph.md`) to discover the most recent active conversation that physically authored or updated the feature's Task Dashboard artifact for `<feature-slug>`.
  2. *Command History Inspection (Tier 2)*: If artifact resolution is ambiguous, the helper queries the SQLite full-text index (`conversations_fts`) for the most recent conversation in the same workspace executing `/to-tickets` or `/implement-spec` referencing `<feature-slug>`.
  3. *Self-Healing Anchor Update*: Upon discovering the authentic active Command Center conversation ID through structural evidence, the helper automatically updates `.scratch/<feature-slug>/session.json` and routes the ConnectRPC dispatch to the discovered session.
  4. *Conspicuous Manual Fallback (Tier 3)*: If no active Command Center session can be verified, the helper emits a prominent, copy-pasteable 1-line signal block in terminal and chat (`Ticket <NN> completed (commit: <sha>)`), enabling the operator to notify the Command Center manually without hunting for missing signals.

---

## Consequences

### Positive
- **Zero Lost Signals**: Premature ticket file mutations no longer cause silent ConnectRPC signal suppression.
- **Session Anchor Self-Healing**: Dynamic discovery heals broken session anchors when Command Center browser tabs are refreshed or reopened.
- **Architectural Clarity**: Clear separation between intra-conversation subagent reports (`send_message`) and cross-conversation fleet signals (`agentapi_client.py send`).

### Negative / Trade-offs
- `resolve_ticket.py` incurs a lightweight SQLite query fallback when target session IDs encounter HTTP 404.
