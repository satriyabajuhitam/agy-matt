# ADR 0033: Dual-Layer Task Graph Cockpit & Cross-Session Filesystem Synchronization

## Status
Superseded by [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md) and [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md) (originally Accepted)

## Context
Following the return to the Manual Operator-Controlled Main Flow ([ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md)), development work is distributed across distinct conversation tabs: a central Command Center session managing inception, specification, ticket decomposition, and review coordination, and focused Worker Sessions executing single tickets via `/implement`.

However, empirical usage revealed critical operational friction in cross-session state synchronization and macro lifecycle visibility:

1. **Session-Bound Artifact Isolation & Stale Views**:
   When `/to-tickets` deconstructs a specification, the visual task graph was frequently rendered solely as an ephemeral Antigravity Brain UI Artifact (`<appDataDir>/brain/<conversation-id>/task-graph.md`). Because Antigravity isolates brain directories per conversation ID, Worker Sessions executing `/implement` in separate tabs have zero visibility into or mutation access to the Command Center's artifact. When a worker completes a ticket and commits changes to git, the Command Center's dashboard remains stale and outdated upon return.
2. **Absence of Macro Main Flow Lifecycle Monitoring**:
   Existing task graphs exclusively tracked micro-level implementation tickets (`01`, `02`, `03`...), lacking visibility into the overarching 8-phase Main Flow lifecycle (`/grill-with-docs` $\to$ `/to-spec` $\to$ `/to-tickets` $\to$ `/implement` $\to$ `/code-review` $\to$ `/security-audit` $\to$ `/pr` $\to$ `/retro`). The human operator was forced to mentally track which high-level SDLC phase was currently active.
3. **Passive Command Center Ingestion**:
   Because Antigravity tabs do not run background daemons or passive polling when idle, returning to an existing Command Center tab presents a frozen UI state unless the agent proactively re-scans the filesystem and rewrites its local UI artifact in-place upon receiving the operator's next input.

---

## Decision

We formally decide to establish the **Dual-Layer Task Graph Cockpit** and **Filesystem-as-Truth Synchronization Protocol**:

```mermaid
flowchart TD
    subgraph CommandCenter["Command Center Session (Tab 1)"]
        SPEC["/to-spec & /to-tickets"] --> WRITE_DISK["1. Persist Canonical On-Disk Cockpit<br/>.scratch/<feature-slug>/task-graph.md"]
        WRITE_DISK --> MIRROR_UI["2. Mirror to Brain UI Artifact<br/>write_file / edit_file (brain/...)"]
        MIRROR_UI --> HANDOFF["3. Recommend /implement 01 & Stop"]
    end

    subgraph WorkerSession["Worker Session (Tab 2)"]
        HANDOFF -.->|Operator launches tab| WORKER["/implement 01"]
        WORKER --> DOUBLE_VERIF["Double-Verification Gate & Git Commit"]
        DOUBLE_VERIF --> RESOLVE["4. resolve-ticket.sh 01 <sha><br/>Updates .scratch/.../task-graph.md on disk"]
        RESOLVE --> STOP_WORKER["5. Output Status Snippet & Recommend-and-Stop"]
    end

    subgraph CommandCenterReturn["Return to Command Center (Tab 1)"]
        STOP_WORKER -.->|Operator returns & sends input| RESCAN["6. Autonomous On-Disk Re-Scan<br/>rescan_and_refresh_dashboard"]
        RESCAN --> REFRESH_UI["7. In-Place UI Artifact Refresh<br/>edit_file / write_file (brain/...)"]
        REFRESH_UI --> NEXT_HANDOFF["8. Recommend /implement 02 & Stop"]
    end
```

### 1. Dual-Layer Task Graph Cockpit Architecture
The canonical task graph file `.scratch/<feature-slug>/task-graph.md` must be structured into three cohesive layers:

- **Layer 1: Macro Main Flow Lifecycle Tracker**:
  A structured Markdown table tracking the 8 official SDLC phases:
  ```markdown
  ## 🧭 Main Flow Lifecycle
  | # | Phase | Status | Command | Deliverable |
  | :-: | :--- | :---: | :--- | :--- |
  | 1 | Inception & Grilling | ✅ completed | `/grill-with-docs` | `GLOSSARY.md`, `docs/adr/` |
  | 2 | Living / Delta Spec | ✅ completed | `/to-spec` | `.scratch/<slug>/spec.md` |
  | 3 | Ticket Decomposition | ✅ completed | `/to-tickets` | `.scratch/<slug>/issues/*.md` |
  | 4 | Implementation Swarm | 🟡 in-progress (1/3 resolved) | `/implement <NN>` | Verified Commits on HEAD |
  | 5 | Two-Axis Code Review | ⬜ pending | `/code-review` | `.scratch/<slug>/code-review.md` |
  | 6 | Semantic Security Audit | ⬜ pending | `/security-audit` | `.scratch/<slug>/security-audit.md` |
  | 7 | Pull Request & Sync | ⬜ pending | `/pr` | Draft PR & Spec Reconciliation |
  | 8 | Retrospective | ⬜ optional | `/retro` | Automated Checks & Hooks |
  ```
  *Allowed Phase Status Vocabulary*:
  - `✅ completed`: Phase successfully passed or verified.
  - `🟡 in-progress`: Phase actively executing.
  - `🔄 fix-loop (attempt N/2)`: Remediation loop in progress following review/audit findings.
  - `⏭️ bypassed (0 attack surface)`: Phase legitimately skipped (e.g. Trigger H evaluates to 0 attack surfaces).
  - `⚠️ escalated-to-human`: Circuit breaker tripped after 2 failed fix attempts (`fixLoopCount > 2`), requiring operator intervention.
  - `⬜ pending`: Phase queued and not yet active.

- **Layer 2: Micro Ticket Dependency DAG & Status Table**:
  - Interactive Mermaid Dependency Graph (`graph TD`) mapping ticket relationships, marking `(Resolved)` nodes and highlighting `(Frontier)` nodes.
  - Granular ticket status progress table mapping Ticket ID, Title, Blockers, Status (`ready-for-agent`, `🟡 in-progress`, `✅ resolved`), and Verified Commit SHA.

- **Layer 3: Active Frontier & Next Action Handoff**:
  Minimal, copy-pasteable 1-line execution commands for all currently unblocked frontier tickets (`/implement .scratch/<slug>/issues/<NN>-<slug>.md`).

### 2. Canonical On-Disk Persistence as Single Source of Truth
- When `/to-tickets` generates the task graph, it **MUST write `.scratch/<feature-slug>/task-graph.md` directly to disk** on the workspace filesystem before creating or mirroring it into the Antigravity Brain UI Artifact directory.
- All subsequent sessions and CLI utilities treat `.scratch/<feature-slug>/task-graph.md` as the authoritative persistence anchor. Brain UI artifacts are strictly treated as ephemeral local projections.

### 3. Atomic Worker Resolution & Disk Synchronization
- Step 5 of `/implement` executes `./scripts/resolve-ticket.sh <ticket-id> <commit-sha>`.
- The resolution script updates both `.scratch/<feature-slug>/issues/<ticket>.md` and `.scratch/<feature-slug>/task-graph.md`:
  1. Updates the ticket row to `✅ resolved` with the verified commit SHA.
  2. Updates the Mermaid node label to `(Resolved)`.
  3. Recalculates unblocked downstream tickets and marks them `(Frontier)`.
  4. Updates Layer 1 progress counter (e.g. `🟡 in-progress (2/4 resolved)`). When all tickets are resolved, transitions Layer 1 Phase 4 to `✅ completed` and Phase 5 (`Two-Axis Code Review`) to `🟡 in-progress`.
- The worker session renders a concise status summary in its completion artifact before terminating turn with Recommend-and-Stop.

### 4. In-Place Command Center Dashboard Refresh
- When the human operator returns to the Command Center session and provides input (e.g., *"ticket 01 resolved"* or requests status), the Command Center agent MUST:
  1. Re-scan `.scratch/<feature-slug>/task-graph.md` and `.scratch/<feature-slug>/issues/` on disk via `rescan_and_refresh_dashboard`.
  2. Rewrite the local Antigravity Brain UI Artifact (`edit_file` / `write_file`) in-place so that the UI panel immediately displays the live on-disk state.
  3. Emit copy-pasteable 1-line commands for the newly unblocked active frontier.

### 5. Conditional Evaluation Feedback Loops & Dynamic Phase Lifecycle
The software delivery lifecycle is inherently iterative rather than purely linear. The Task Graph Cockpit accommodates evaluation feedback loops across review and audit stages:

- **Dual Remediation Execution Paths (ADR 0032)**:
  - *Fast In-Place Remediation (`--fix`)*: Running `/code-review --fix` or `/security-audit --fix` dispatches an Ephemeral Remediation Worker to patch defects in-place, execute the Double-Verification Gate, and commit `fix(review): ...` or `fix(security): ...` atomically within the active session. The task dashboard updates directly to `✅ completed` with zero tab switching.
  - *Decoupled Fix Sessions (`activePhase: "fix"`)*: When executed without `--fix` and reporting `FAIL`, the Command Center logs `activePhase: "fix"`, increments `fixLoopCount` in `session.json`, appends a `↳ Remediation Fix` row under the active evaluation phase in Layer 1, and emits a targeted `/implement fix` handoff command.
- **Dynamic Trigger H Security Scoping**:
  - If committed diffs touch Domain A (API, auth, schema) or Domain B (CLI scripts, subprocesses), Phase 6 activates (`🟡 in-progress`).
  - If committed diffs touch 0 attack surfaces, Phase 6 dynamically transitions to `⏭️ bypassed (0 attack surface files detected)`, proceeding directly to `/pr` without token waste.
- **Circuit Breaker Ceiling (`fixLoopCount <= 2`)**:
  - If an evaluation phase experiences 2 consecutive failed remediation cycles (`fixLoopCount > 2`), the Command Center trips the circuit breaker, sets phase status to `⚠️ escalated-to-human`, halts automated retries, and requests developer guidance.

---

## Consequences

### Positive
- **Zero Cross-Session Staleness**: Eliminates outdated task graph views across separate conversation tabs through deterministic filesystem synchronization.
- **Holistic Observability**: The Dual-Layer Cockpit provides immediate, clear visibility over both macro feature progress and micro implementation details in a single document.
- **Preserved Clean Architecture**: Operates 100% on standard Markdown and local files with zero background daemon overhead, zero sockets, and zero ConnectRPC IPC.
- **Predictable Operator Agency**: Bang Ben always knows exactly what phase the feature is in, which tickets are complete, and what single command to execute next.

### Negative
- **On-Disk File Management**: Requires creating and maintaining `.scratch/<feature-slug>/task-graph.md` in addition to ticket files. (Mitigated by automated updates in `resolve-ticket.sh` and `verify_integrity.py`).
