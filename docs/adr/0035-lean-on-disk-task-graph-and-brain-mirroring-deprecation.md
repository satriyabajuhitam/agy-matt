# ADR 0035: Universal Lean On-Disk Lifecycle Protocol & Brain Mirroring Deprecation

## Status
Accepted (Amends and supersedes the Brain UI Artifact projection aspects of [ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md) and evaluation phase artifact generation in [ADR 0032](./0032-evaluation-phase-resilience-and-ephemeral-remediation.md))

## Context
Following the implementation of the Dual-Layer Task Graph Cockpit ([ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md)) and evaluation phase reporting ([ADR 0032](./0032-evaluation-phase-resilience-and-ephemeral-remediation.md)), development deliverables were partitioned across the physical workspace filesystem (`.scratch/`) and the Antigravity Brain UI Artifact directory (`<appDataDir>/brain/<conversation-id>/`).

However, multi-session swarms and evaluation workflows exposed critical operational failure modes in this dual-layer projection design:

1. **Accidental Complexity & Dual-State Drift**:
   Antigravity Brain directories are isolated per conversation ID (`af2405dc-15c5-...`). When an operator launches worker sessions in separate tabs to execute tickets via `/implement`, worker sessions update `.scratch/<slug>/task-graph.md` on the physical filesystem via `resolve-ticket.sh`. The Command Center session's brain artifact remains frozen in historical state until actively overwritten. Mirroring on-disk files into UI artifact cards created dual-state synchronization race conditions, inconsistent views, and false perceptions of stale state.
2. **Evaluation Phase Brain Card Proliferation**:
   Similarly, when `/code-review` and `/security-audit` run, they historically synthesized Antigravity Brain UI Artifact cards (`<appDataDir>/brain/<conversation-id>/code-review.md` and `security-audit.md`) using `write_file` with `ArtifactMetadata`. This forced unwanted sidebar/tab cards into the operator's workspace while isolating the reports to specific conversation IDs instead of persisting them centrally in the project workspace where other tools and sessions can inspect them.
3. **Context Window Token Bloat**:
   Dumping full Markdown progress tables, Mermaid DAG diagrams, and exhaustive multi-axis review reports into chat transcripts severely inflates transcript history. A single Mermaid DAG or full audit report can consume 1,500–3,500 tokens. Across an entire feature lifecycle, transcript dumping consumes 25,000+ unnecessary tokens, triggering context compaction, sliding-window amnesia, and degrading LLM reasoning.
4. **Redundant UI Surfaces**:
   Modern IDEs (VS Code, Cursor, Antigravity IDE) natively provide superior Markdown and Mermaid preview capabilities directly on workspace files. The operator can open `.scratch/<feature-slug>/task-graph.md`, `code-review.md`, or `security-audit.md` with a single click rather than relying on ephemeral UI artifact cards.

---

## Decision

We formally decide to establish the **Universal Lean On-Disk Lifecycle Protocol** and permanently deprecate Antigravity Brain UI artifact mirroring and card generation across all SDLC phases (Task Graph, Two-Axis Code Review, and Semantic Security Audit):

```mermaid
flowchart TD
    subgraph CommandCenter["Command Center Session (/to-tickets)"]
        DECONSTRUCT["Deconstruct Tickets"] --> WRITE_DISK["1. Persist Canonical Task Graph<br/>.scratch/<feature-slug>/task-graph.md"]
        WRITE_DISK --> BAN_MIRROR["❌ Ban Brain Mirroring<br/>Zero write_file to brain/"]
        BAN_MIRROR --> EMIT_LEAN["2. Emit Lean 3-Line Summary<br/>with clickable file:// link"]
    end

    subgraph WorkerSession["Worker Session (/implement)"]
        EMIT_LEAN -.->|Operator launches tab| WORKER["Execute /implement"]
        WORKER --> DOUBLE_VERIF["Double-Verification Gate & Commit"]
        DOUBLE_VERIF --> RESOLVE_SCRIPT["3. resolve-ticket.sh<br/>Updates .scratch/.../task-graph.md on disk"]
        RESOLVE_SCRIPT --> WORKER_LEAN["4. Emit Lean 3-Line Summary & Stop"]
    end

    subgraph EvaluationPhase["Evaluation Phase (/code-review & /security-audit)"]
        WORKER_LEAN -.->|Operator runs review/audit| EVAL["Execute Evaluation Phase"]
        EVAL --> WRITE_EVAL_DISK["5. Persist Report Directly to Disk<br/>.scratch/<slug>/code-review.md<br/>.scratch/<slug>/security-audit.md"]
        WRITE_EVAL_DISK --> BAN_EVAL_BRAIN["❌ Ban Brain Artifact Cards<br/>Zero ArtifactMetadata / brain writes"]
        BAN_EVAL_BRAIN --> EMIT_EVAL_LEAN["6. Emit Lean Chat Summary & file:// link<br/>Report Phase & Recommend-and-Stop"]
    end
```

### 1. Absolute Prohibition of Brain Artifacts for Task Graphs & Evaluation Reports
- The engine, skills (`skills/to-tickets/`, `skills/implement/`, `skills/code-review/`, `skills/security-audit/`), and internal scripts (`scripts/internal/verify_integrity.py`, `scripts/internal/resolve_ticket.py`) are **strictly prohibited** from creating, writing, editing, or mirroring reports into `<appDataDir>/brain/<conversation-id>/`.
- Neither Task Graphs, Code Review reports, nor Security Audit reports may be rendered as Antigravity UI Artifact cards. All writes to disk must be standard file operations without `ArtifactMetadata` outside the brain directory.
- Deliverables are strictly standardized on the workspace filesystem:
  - Task Graph: `.scratch/<feature-slug>/task-graph.md`
  - Two-Axis Code Review: `.scratch/<feature-slug>/code-review.md` (or `.scratch/reports/code-review-<id>.md` when outside a feature branch)
  - Semantic Security Audit: `.scratch/<feature-slug>/security-audit.md` (or `.scratch/security/security-audit-<sha>.md`)
- In `scripts/internal/verify_integrity.py`, `artifact_path` parameters in `write_canonical_task_dashboard`, `rescan_and_refresh_dashboard`, and `format_command_center_reaction` are formally deprecated and rendered into safe no-ops that never write to disk outside `.scratch/`.

### 2. Prohibition of Full Table, Mermaid, and Audit Dumps in Chat
- Agents and CLI scripts are **strictly prohibited** from dumping raw Markdown lifecycle tables, ticket status progress tables, Mermaid graph code blocks, or full multi-page code review / security audit reports into conversational chat transcripts.
- Detailed content belongs exclusively inside persistent markdown files under `.scratch/<feature-slug>/` on the workspace filesystem.

### 3. The Lean Chat Notification Protocol
Every lifecycle status report or execution handoff across Command Center (`/to-tickets`), Worker Sessions (`/implement`), CLI resolution helpers (`resolve-ticket.sh`), Code Review (`/code-review`), and Security Audit (`/security-audit`) MUST strictly emit token-bounded summaries with direct, clickable `file://` scheme links:

#### Task Graph 3-Line Summary:
```markdown
📊 **Progress**: `X/N resolved` *(Phase: <Phase Name>)*
🎯 **Active Frontier**: `/implement .scratch/<slug>/issues/<NN>-<name>.md`
📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///path/to/.scratch/<slug>/task-graph.md)
```

#### Evaluation Phase Lean Summary:
```markdown
🛡️ **Security Audit**: `PASS` *(0 Critical, 0 High findings)*
📁 **Audit Report**: [`.scratch/<slug>/security-audit.md`](file:///path/to/.scratch/<slug>/security-audit.md)
🎯 **Next Phase**: `/pr`
```

---

## Consequences

### Positive
- **Elimination of Dual-State Drift**: All state lives exclusively on the workspace filesystem in `.scratch/`. Any update by any session tab or CLI helper is immediately visible to all processes without stale artifact caching.
- **Unified Architectural Consistency**: 100% of the Main Flow phases (tickets, implementation, code review, security audit) follow the exact same filesystem-as-truth and lean notification discipline.
- **Drastic Context Window Savings**: Replacing multi-thousand-token Markdown tables, Mermaid DAGs, and multi-page review reports with concise 3-line summaries (~50 tokens) preserves LLM attention, prevents memory degradation, and avoids premature context compaction.
- **Frictionless Operator Agency**: Clicking the `file://` link opens the full task graph or audit report in the native IDE editor with full markdown rendering.
- **Architectural Purity**: Completely decouples task and report tracking from ephemeral conversation IDs (`brain/<conv-id>`), making deliverables 100% portable across tools, Git worktrees, and shell sessions.

### Negative
- **No Automatic Brain Sidebar Widgets**: Neither task graphs nor review/audit reports appear as Antigravity Brain UI Artifact tabs in the chat side-panel. (Mitigated by direct, 1-click `file://` links in chat).
