# ADR 0035: Lean On-Disk Task Graph Protocol & Brain Mirroring Deprecation

## Status
Accepted (Amends and supersedes the Brain UI Artifact projection aspects of [ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md))

## Context
Following the implementation of the Dual-Layer Task Graph Cockpit ([ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md)), feature tracking was partitioned across the physical workspace filesystem (`.scratch/<feature-slug>/task-graph.md`) and the Antigravity Brain UI Artifact directory (`<appDataDir>/brain/<conversation-id>/task-graph.md`).

However, real-world multi-session swarms exposed critical operational failure modes in this dual-layer projection design:

1. **Accidental Complexity & Dual-State Drift**:
   Antigravity Brain directories are isolated per conversation ID (`af2405dc-15c5-...`). When an operator launches worker sessions in separate tabs to execute tickets via `/implement`, the worker session updates `.scratch/<slug>/task-graph.md` on the physical filesystem via `resolve-ticket.sh`. The Command Center session's brain artifact remains frozen in historical state until actively overwritten. Mirroring on-disk files into UI artifact cards created dual-state synchronization race conditions, inconsistent views, and false perceptions of stale state.
2. **Context Window Token Bloat**:
   Attempting to bridge this gap by dumping full Markdown progress tables and Mermaid DAG diagrams into chat transcripts severely inflates the transcript history. A single Mermaid DAG and 8-phase lifecycle table can consume 1,500–3,000 tokens per handoff. Across a 6-ticket feature, transcript dumping consumes 20,000+ unnecessary tokens, triggering context compaction, sliding-window amnesia, and degrading LLM reasoning.
3. **Redundant UI Surfaces**:
   Modern IDEs (VS Code, Cursor, Antigravity IDE) natively provide superior Markdown and Mermaid preview capabilities directly on workspace files. The operator can open `.scratch/<feature-slug>/task-graph.md` with a single click rather than relying on an ephemeral UI artifact card.

---

## Decision

We formally decide to establish the **Lean Filesystem-as-Truth Task Graph Protocol** and permanently deprecate Antigravity Brain UI artifact mirroring for task graphs:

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

    subgraph CommandCenterReturn["Command Center Rescan (/to-tickets return)"]
        WORKER_LEAN -.->|Operator returns & prompts| RESCAN_DISK["5. Rescan .scratch/... on disk"]
        RESCAN_DISK --> DISK_ONLY_UPDATE["6. Update .scratch/.../task-graph.md"]
        DISK_ONLY_UPDATE --> EMIT_LEAN_CC["7. Emit Lean 3-Line Summary & Stop"]
    end
```

### 1. Absolute Prohibition of Brain Task Graph Mirroring
- The engine, skills (`skills/to-tickets/`, `skills/implement/`), and internal scripts (`scripts/internal/verify_integrity.py`, `scripts/internal/resolve_ticket.py`) are **strictly prohibited** from creating, writing, editing, or mirroring `task-graph.md` into `<appDataDir>/brain/<conversation-id>/`.
- The Task Graph is never an Antigravity UI Artifact card.
- In `scripts/internal/verify_integrity.py`, `artifact_path` parameters in `write_canonical_task_dashboard`, `rescan_and_refresh_dashboard`, and `format_command_center_reaction` are formally deprecated and rendered into safe no-ops that never write to disk outside `.scratch/`.

### 2. Prohibition of Full Table & Mermaid Dumps in Chat
- Agents and CLI scripts are **strictly prohibited** from dumping raw Markdown lifecycle tables, ticket status progress tables, or Mermaid graph code blocks into conversational chat transcripts.
- Rich visualization belongs exclusively inside the persistent file `.scratch/<feature-slug>/task-graph.md` on the workspace filesystem.

### 3. The Lean 3-Line Summary Protocol
Every lifecycle status report or execution handoff across Command Center (`/to-tickets`), Worker Sessions (`/implement`), and the CLI resolution helper (`resolve-ticket.sh`) MUST strictly adhere to the standardized 3-line format:

```markdown
📊 **Progress**: `X/N resolved` *(Phase: <Phase Name>)*
🎯 **Active Frontier**: `/implement .scratch/<slug>/issues/<NN>-<name>.md`
📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///path/to/.scratch/<slug>/task-graph.md)
```

#### Protocol Nuances & Edge Cases:
- **Active Frontier (Single Ticket)**: Emits `/implement .scratch/<slug>/issues/<NN>-<name>.md`.
- **Active Frontier (Multi-Frontier)**: When multiple tickets are simultaneously unblocked, each executable command is emitted as a concise bullet item or pipe-separated item to preserve clean 1-click execution.
- **Standby State**: When all active frontier tickets have `Status: in-progress`, emits:
  `🎯 **Active Frontier**: ⏳ Standby (active tickets in-progress)`
- **All Tickets Resolved (100% DAG Milestone)**: When all tickets reach `Status: resolved`, the second line transitions to the downstream phase handoff:
  `🎯 **Next Phase**: /code-review`
- **Clickable File Link**: The third line MUST format a valid markdown link using the absolute `file://` URI scheme so that operators can click to open `.scratch/<feature-slug>/task-graph.md` directly in the IDE editor.

---

## Consequences

### Positive
- **Elimination of Dual-State Drift**: `.scratch/<feature-slug>/task-graph.md` is the single source of truth on disk. Any update by any session tab or CLI helper is immediately visible to all processes without stale artifact caching.
- **Drastic Context Window Savings**: Replacing 2,000-token Markdown/Mermaid transcript dumps with a 3-line summary (~50 tokens) preserves LLM attention, prevents memory degradation, and avoids premature context compaction.
- **Frictionless Operator Agency**: Clicking the `file://` link opens the full task graph in the native IDE editor where Markdown tables and Mermaid diagrams render with full syntax highlighting.
- **Architectural Purity**: Completely decouples task tracking from ephemeral conversation IDs (`brain/<conv-id>`), making task states 100% portable across tools, Git worktrees, and shell sessions.

### Negative
- **No Automatic Brain Sidebar Widget**: The task graph no longer automatically appears as an Antigravity Brain UI Artifact tab in the chat side-panel. (Mitigated by the direct, 1-click `file://` link in chat).
