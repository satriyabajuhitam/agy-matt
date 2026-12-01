# ADR 0030: Return to Manual Operator-Controlled Main Flow & Deprecation of Cross-Conversation IPC

## Status
Accepted (Supersedes ADR 0021, ADR 0022, ADR 0024, ADR 0026, and ADR 0027)

## Context
In architectural tracks 19 through 26 ([ADR 0021](0021-autonomous-cross-conversation-signal-and-session-anchor.md), [ADR 0022](0022-full-cycle-phase-orchestrator-and-intelligent-routing.md), [ADR 0024](0024-unified-swarm-signal-protocol-and-lifecycle-synchronization.md), [ADR 0026](0026-autonomous-cross-conversation-main-flow-engine.md), [ADR 0027](0027-commit-based-idempotency-and-resilient-cross-conversation-signaling.md)), substantial effort was invested in building an autonomous cross-conversation coordination layer. This mechanism utilized ConnectRPC via `agentapi_client.py` and `agentapi new-conversation` to transmit signals (`TICKET_RESOLVED_SIGNAL`, `CODE_REVIEW_RESULT`, `SECURITY_AUDIT_RESULT`, `PR_RESULT`) between worker conversation tabs and a central Command Center session.

While technically sophisticated, empirical usage demonstrated fundamental operational friction points:

1. **Loss of Operator Agency & Visibility**:
   The human operator was displaced from the driver's seat. Background signals waking conversations, autonomous tab spawning, and speculative phase transitions obscured the development narrative. The operator was left guessing what the autonomous fleet was doing, creating anxiety rather than confidence.

2. **IPC Fragility & Infrastructure Overhead**:
   Cross-conversation signaling introduced non-deterministic failure modes: socket connection timeouts, port binding clashes, ConnectRPC version mismatches, and suppression retry loops. When a signal dropped or timed out, the system stalled silently despite verified git commits existing on disk.

3. **Violation of the Clean Single-Session Contract**:
   Attempting to coordinate decentralized conversation tabs programmatically diluted the power of Antigravity's focused context windows. The complexity of managing session anchors (`session.json`), conversation ID tracking, and wakeups outweighed the simple act of a human operator reviewing a diff and pasting a one-line command into the next tab.

---

## Decision

We formally decide to **return to the Manual Operator-Controlled Main Flow** and **deprecate all cross-conversation IPC and auto-waking mechanisms**:

```mermaid
flowchart TD
    User([👤 Operator / Bang Ben]) -->|1. /grill-with-docs| S1["Wawancara & Perbarui Glossary/ADR"]
    S1 -->|Recommend & Stop| User
    
    User -->|2. /to-spec| S2["Sintesis Spesifikasi (Living Spec / Delta)"]
    S2 -->|Recommend & Stop| User
    
    User -->|3. /to-tickets| S3["Dekonstruksi DAG Task Graph (.scratch/)"]
    S3 -->|Rekomendasikan /implement 01 & Stop| User
    
    User -->|4. /implement 01| S4["TDD Micro-Swarm + Double-Verification<br/>Update Status: resolved di disk + Commit"]
    S4 -->|Rekomendasikan /implement 02 & Stop| User
    
    User -->|5. Tiket berikutnya s/d 100%| S4
    
    User -->|6. /code-review| S5["Audit Diff (Standar & Spec Conformance)"]
    S5 -->|Recommend & Stop| User
    
    User -->|7. /security-audit| S6["Audit 5 Attack Surface Vectors (Trigger H)"]
    S6 -->|Recommend & Stop| User
    
    User -->|8. /pr| S7["Rekonsiliasi Living Spec & Buat Draft PR"]
    S7 -->|Recommend & Stop| User
    
    User -->|9. /retro| S8["Audit Friksi Sesi & Generator Hook/Check"]
    S8 -->|Recommend & Stop| User
```

### 1. Decommissioning of Cross-Conversation IPC
- The ConnectRPC client (`agentapi_client.py`) and background signaling logic are completely decoupled from the Main Flow toolchain.
- The execution engines `scripts/internal/resolve_ticket.py` and `scripts/internal/report_phase.py` *(later unified into [`scripts/agy_matt/`](../../scripts/agy_matt/) under [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md))* are stripped of all ConnectRPC dispatch, socket polling, suppression loops, and conversation-id lookups.
- Both scripts become pure, deterministic, zero-dependency CLI utilities operating strictly against the local filesystem and terminal standard streams.

### 2. Filesystem-as-Truth State Synchronization
- The single source of truth for all task graph progression, ticket lifecycle, and review results is the local filesystem:
  - Ticket lifecycle states (`ready-for-agent` $\to$ `in-progress` $\to$ `resolved`) are persisted directly in Markdown ticket frontmatter under `.scratch/<feature-slug>/issues/*.md`.
  - Feature progress is tracked deterministically in `.scratch/<feature-slug>/task-graph.md`.
  - Completed slices are anchored by verified Git commit SHAs on HEAD.
- No background memory engine, network daemon, or inter-process communication is required.

### 3. Canonical Ticket-by-Ticket Manual Flow & Recommend-and-Stop
- The authoritative path for feature development is the ticket-by-ticket loop via `/implement <NN>` (Sub-Trigger A2):
  1. The operator inspects the visual task dashboard in the Command Center (`/to-tickets`).
  2. The Command Center outputs a minimal, copy-pasteable 1-line execution command: `/implement 01`.
  3. The operator launches the ticket in the active thread or a fresh conversation tab.
  4. The implementation session executes the Two-Stage Micro-Swarm (Builder + Active Improvement Worker), enforces the physical Double-Verification Gate (`tsc --noEmit` + test suites exit code 0), commits the slice, updates the ticket to `Status: resolved` on disk, prints the next 1-line command, and **STOPS** (**Recommend-and-Stop** / Anti-Frontier-Draining Invariant).
  5. The operator retains full agency to inspect git logs, run manual checks, or launch the next ticket.
- Post-implementation phases ([`/code-review`](../../skills/code-review/SKILL.md), [`/security-audit`](../../skills/security-audit/SKILL.md), [`/pr`](../../skills/pr/SKILL.md), [`/retro`](../../skills/retro/SKILL.md)) are triggered explicitly and manually by the operator.

### 4. Purge of Autonomous Main Flow Drafts
- All exploratory, unmerged draft artifacts representing the autonomous cross-conversation fleet engine (including untracked drafts `docs/adr/0026-autonomous-cross-conversation-main-flow-engine.md`, `docs/specs/implement-spec/`, and `.scratch/autonomous-main-flow-engine/`) are formally abandoned and purged from the repository.

---

## Consequences

### Positive
- **Complete Operator Control**: The human developer remains in full control at every phase boundary, deciding when to start, review, and ship.
- **Zero IPC Flakiness**: Eliminates all socket connection errors, port discovery issues, and timeout suppressions.
- **Pristine Zero-Dependency Execution**: The plugin requires nothing beyond standard Git, Bash, and Python 3 stdlib.
- **Context Hygiene**: Running tickets in separate tabs manually when needed keeps token usage well within the model's smart zone (<150k tokens) without auto-compaction.
- **Predictable Observability**: Every state change is visible as a git commit or markdown file edit on disk.

### Negative
- **Manual Tab Handoff**: The operator must copy-paste the 1-line `/implement <NN>` or review commands across tabs. (However, this intentional friction ensures thorough human-in-the-loop validation).
