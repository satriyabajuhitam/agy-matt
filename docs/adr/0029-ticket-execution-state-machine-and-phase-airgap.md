# ADR 0029: Ticket Execution State Machine, State-Aware Stop Gate Disarm & Phase Reporting Airgap

## Status
Accepted

## Context
In [ADR 0020](0020-decentralized-ticket-lifecycle-and-anti-frontier-draining.md), [ADR 0024](0024-unified-swarm-signal-protocol-and-lifecycle-synchronization.md), [ADR 0026](0026-autonomous-cross-conversation-main-flow-engine.md), and [ADR 0027](0027-commit-based-idempotency-and-resilient-cross-conversation-signaling.md), we established the decentralized worker session architecture (`/implement <NN>`), ConnectRPC cross-conversation signaling (`TICKET_RESOLVED_SIGNAL`, `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`), and the auto-healing Stop gate fallback (`adaptive_gate.py#check_unsignaled_ticket_commits`).

However, real-world multi-session dogfooding across recent tracks revealed two critical failure modes in the Main Flow:

1. **Premature Ticket Resolution & Duplicate Signal Storms**:
   - In `/implement <NN>`, implementation runs through a multi-stage micro-swarm pipeline:
     - Stage 1: Builder (`spec-implementer`)
     - Stage 2: Adaptive Active Review (`code-reviewer` as Active Improvement Worker)
     - Stage 3: Double-Verification Gate (primary session terminal)
     - Stage 4: Verified Git Commit
     - Step 5: Atomic Ticket Resolution (`scripts/resolve-ticket.sh`)
   - However, in `agents/spec-implementer.md`, the builder subagent was instructed to execute `git commit` directly on the workspace HEAD in Step 5 before sending `send_message`.
   - When the builder's turn concluded, Antigravity's native `Stop` lifecycle hook fired (`adaptive-gate.sh` executing `adaptive_gate.py`).
   - The hook's `check_unsignaled_ticket_commits` detected the fresh commit in git HEAD that was not yet recorded in `session.json` (`reviewedCommits`). Misinterpreting this intermediate subagent commit as an abandoned/unsignaled ticket completion, the Stop hook **immediately executed `resolve_ticket_atomic()`**.
   - This prematurely updated the ticket on disk to `Status: resolved` and dispatched `TICKET_RESOLVED_SIGNAL` to the Command Center, causing the Command Center to mark the ticket as resolved on `task-graph.md` while the worker session was still evaluating Stage 2!
   - Subsequently, when Stage 2 (Active Improvement Worker) ran and made its own commit, the Stop hook fired a second time and dispatched a second `TICKET_RESOLVED_SIGNAL` for the exact same ticket.
   - Furthermore, the worker session lacked an explicit, persistent execution plan or task list on disk to track which stage of implementation was currently active.

2. **Phase Boundary Contamination & PR Drafting in Security Audit Sessions**:
   - Unlike ticket execution which has `./scripts/resolve-ticket.sh`, post-implementation evaluation phases (`/code-review` and `/security-audit`) lacked a dedicated CLI helper script.
   - The Command Center provided only prose instructions: `Report-Back: agentapi_client.py send <CC_ID> with payload format below`.
   - In `skills/security-audit/SKILL.md`, Step 5 stated: *"If clean/advisory: 'Security audit passed. You may proceed with /code-review or /pr.'"*
   - Because the security audit session lacked a deterministic completion command and a strict boundary airgap, the LLM agent frequently assumed the role of creating the Pull Request, drafting the PR body in the audit session or running `gh pr create --draft`, directly violating the single-responsibility principle of dedicated conversation tabs.

---

## Decision

We establish three binding architectural mechanisms to ensure 100% deterministic stage progression and clean phase isolation:

```mermaid
sequenceDiagram
    autonumber
    participant CC as 🧭 Command Center
    participant Worker as 🛠️ Worker Session (/implement 01)
    participant Disk as 💾 Disk (.scratch/execution-state.json)
    participant StopHook as 🛑 Stop Hook (adaptive_gate.py)
    participant Subagent as 🤖 Subagent (Stage 1 / Stage 2)

    Worker->>Disk: 1. Turn 1: Init execution-state.json (STAGE_1_PREFLIGHT -> STAGE_2_BUILDER)
    Worker->>Subagent: 2. Dispatch Stage 1 Builder (Workspace: inherit)
    Subagent->>Subagent: 3. Vertical Slice TDD Red-Green-Refactor
    Subagent-->>Worker: 4. send_message (stage_status: BUILDER_GREEN, no git commit)
    Note over StopHook: Stop Hook fires: checks execution-state.json -> activeStage != STAGE_5 -> DISARMED!
    Worker->>Disk: 5. Update execution-state.json -> STAGE_3_ADAPTIVE_REVIEW
    opt Risk Escalation Triggered
        Worker->>Subagent: 6. Dispatch Stage 2 Active Improvement Worker
        Subagent-->>Worker: 7. send_message (stage_status: REVIEW_GREEN)
        Note over StopHook: Stop Hook fires -> DISARMED!
    end
    Worker->>Worker: 8. Stage 3: Double-Verification Gate (exit code 0 in primary terminal)
    Worker->>Worker: 9. Stage 4: Coordinator creates single verified git commit
    Worker->>Disk: 10. Update execution-state.json -> STAGE_5_COMMIT_AND_RESOLVE
    Worker->>CC: 11. Step 5: scripts/resolve-ticket.sh -> TICKET_RESOLVED_SIGNAL (exactly once!)
```

### 1. Ticket Execution State Machine & Pre-Implementation Task List
On Turn 1 of `/implement <NN>` (and before dispatching background subagents), the Pipeline Coordinator MUST initialize a persistent state machine at `.scratch/<feature-slug>/execution-state.json`:

```json
{
  "ticketId": "01",
  "activeStage": "STAGE_2_BUILDER",
  "stages": {
    "1_preflight": "COMPLETED",
    "2_builder": "IN_PROGRESS",
    "3_adaptive_review": "PENDING",
    "4_double_verification": "PENDING",
    "5_commit_and_resolve": "PENDING"
  },
  "updatedAt": "2026-10-24T23:00:00Z"
}
```

- **Coordinator Navigation**: Receiving `send_message` from Stage 1 Builder transitions `2_builder: "COMPLETED"` and `activeStage: "STAGE_3_ADAPTIVE_REVIEW"`. The coordinator knows with 100% mechanical certainty that it must evaluate the Adaptive Review Gate, and is strictly barred from invoking `resolve-ticket.sh`.
- **Coordinator Commit Authority**: Git commit creation is strictly stripped from intermediate subagents (`spec-implementer` and `Active Improvement Worker`). All slice commits are created exclusively by the Pipeline Coordinator in Stage 4 after the Double-Verification Gate exits 0.

### 2. State-Aware Stop Gate Disarm
In `scripts/internal/adaptive_gate.py`:
- `check_unsignaled_ticket_commits` inspects `.scratch/<feature-slug>/execution-state.json` (or ticket metadata).
- If `execution-state.json` exists and `activeStage != "STAGE_5_COMMIT_AND_RESOLVE"`, the auto-healing Stop gate **MUST actively disarm** (`disarmed=True`). It returns `{ "healed": False, "reason": "Ticket execution pipeline actively in progress (stage: <activeStage>)" }` with zero ConnectRPC dispatch.
- Auto-healing is strictly restricted to recovering genuine abandoned sessions after Stage 4 commit creation.

### 3. Dedicated Phase Reporting CLI (`scripts/report-phase.sh`) & Strict PR Airgap
We introduce a zero-dependency CLI helper `scripts/report-phase.sh` mirroring `resolve-ticket.sh`:

```bash
# Sesi /code-review
./scripts/report-phase.sh code-review PASS --summary "Standards and Spec conformant"

# Sesi /security-audit
./scripts/report-phase.sh security-audit PASS --summary "0 Critical, 0 High findings"
```

- **Deterministic Execution**:
  1. Validates phase name (`code-review`, `security-audit`) and verdict (`PASS`, `FAIL`).
  2. Resolves `commandCenterConversationId` from `.scratch/<feature-slug>/session.json`.
  3. Formulates the standardized Key-Value payload (`CODE_REVIEW_RESULT` or `SECURITY_AUDIT_RESULT`).
  4. Dispatches the signal via `agentapi_client.py send`.
  5. Updates `activePhase` in `session.json`.
  6. Emits a conspicuous **STOP TURN** banner directing the agent to conclude its turn immediately.
- **Strict PR Airgap Invariant**:
  - Evaluation sessions (`/code-review`, `/security-audit`) are strictly forbidden from writing `.scratch/pr-body.md` or executing `gh pr create`.
  - Pull request creation is exclusively reserved for the `/pr` skill session or autonomous Command Center delivery.

---

## Consequences

### Positive
- **Elimination of Premature Resolution**: Stop gate cannot misfire on intermediate stages; tickets are resolved exactly once per lifecycle.
- **Flawless Coordinator Transitions**: The persistent execution state machine guarantees the coordinator advances through Stage 2 review and Double-Verification without stage-skipping.
- **Symmetric CLI Tooling**: `report-phase.sh` provides the same deterministic, auto-healing ConnectRPC ergonomics for review and security phases that `resolve-ticket.sh` provides for tickets.
- **Clean Context Windows**: Enforcing the PR airgap prevents token bloat and role confusion in security audit sessions.

### Negative / Trade-offs
- Adds a small JSON file (`.scratch/<feature-slug>/execution-state.json`) managed during single-ticket implementation.
- Requires updating subagent prompt briefs in `agents/spec-implementer.md` to remove premature git commits.
