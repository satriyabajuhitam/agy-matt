---
name: implement-spawn
description: >-
  Programmatic one-way tab spawner and ticket orchestration engine for the Command Center.
  Initializes fresh conversation tabs via agentapi new-conversation, enforces pre-flight reconcile,
  blocker validation gates, atomic claiming, seam collision guards, and mechanical hook-gated auto-chaining.
  Use when spawning isolated worker conversation tabs for unblocked tickets from the Command Center.
---

# Implement-Spawn: Command Center Tab Spawner & One-Way Orchestration Engine

Programmatic one-way tab spawner and ticket orchestration engine executing exclusively from the Command Center session. Eliminates operator "clipboard fatigue" by automating fresh conversation tab creation and starter prompt delivery via `agentapi new-conversation`, while preserving pristine worker context windows and zero-IPC isolation.

---

## Architecture Overview

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Operator
    participant CC as 🧭 Command Center (/implement-spawn)
    participant Disk as 💾 Filesystem & Git HEAD
    participant API as ⚡ agentapi CLI
    participant Worker as 🛠️ Fresh Worker Tab (New Conv)

    Note over CC: Unblocked Frontier: Ticket 06, 10
    User->>CC: /implement-spawn 06 (or quote / --frontier)

    rect rgb(240, 248, 255)
        Note over CC: 1. Pre-Flight Reconcile & Validation Gate
        CC->>Disk: ./scripts/resolve-ticket.sh --reconcile
        CC->>Disk: Verify .scratch/<slug>/issues/06-*.md (Blockers resolved?)
        CC->>Disk: ./scripts/claim-ticket.sh 06 (Status: in-progress)
    end

    rect rgb(255, 250, 240)
        Note over CC: 2. One-Way Tab Spawning (Fire-and-Forget)
        CC->>API: agentapi new-conversation --title="Ticket-06: ..." --model=flash "/implement ..."
        API-->>CC: Returns conversationId
        CC->>Disk: Refresh task-graph.md (mark 🟡 in-progress)
        CC->>User: Clickable link conversation://<conv-id> & Concurrency Advisory
        CC->>CC: Recommend-and-Stop
    end

    Note over Worker: Worker executes in isolated tab
    Worker->>Disk: Two-Stage TDD Swarm + Double Verification + Git Commit
    Worker->>Disk: Update issue frontmatter (Status: resolved)
    Worker->>User: 2-line summary & Recommend-and-Stop (NO IPC send-message)
```

---

## Operational Invariants

1. **One-Way Tab Spawning (Fire-and-Forget)**: Worker tabs are launched via `agentapi new-conversation` with an ultra-lean starter prompt (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`). Worker tabs execute independently and terminate under Recommend-and-Stop without emitting cross-conversation IPC signals to the Command Center.
2. **Pre-Flight Reconcile**: Before validating or launching any ticket, the engine executes `./scripts/resolve-ticket.sh --reconcile` (or `resolve_ticket.py --reconcile`) to verify completed Git commits on HEAD, update on-disk issue frontmatter to `Status: resolved`, and refresh the active DAG frontier.
3. **Blocker Validation Gate**: All upstream dependencies declared in a ticket's `Blocked by:` / `Blockers:` frontmatter must be verified on disk as `Status: resolved`. Spawning is deterministically rejected for tickets with unresolved dependencies or detected topological cycles.
4. **Atomic Claiming Protocol**: Candidate tickets are transitioned on disk to `Status: in-progress` using `./scripts/claim-ticket.sh <ticket-id>` before tab spawning. `task-graph.md` is updated synchronously. If spawning fails, an atomic unclaim rollback resets frontmatter to `Status: ready-for-agent`.
5. **Seam Collision Guard**: When spawning multi-ticket batches, the engine inspects candidate tickets' `**Seam:**` metadata. If two or more tickets declare overlapping file paths, simultaneous dispatch is rejected (`🛑 [ERR-SEAM-COLLISION]`), automatically falling back to sequential execution of the primary ticket to prevent workspace git lock contention.
6. **Concurrency Advisory**: When spawning multiple concurrent worker tabs, the engine emits a prominent Concurrency Advisory alerting the operator to shared working tree risks (git lock contention, simultaneous file modification). Safe concurrency defaults to single-ticket execution, with a hard advisory ceiling of 5 parallel tabs.
7. **Reactive Auto-Chaining**: Signal tokens (`.pending_signal_<ticket-id>.json`) are written by `resolve-ticket.sh` upon verified Git commit creation and dispatched mechanically by the `adaptive-gate.sh` Stop Hook only after certified exit code 0 (`decision: "allow"`), waking the Command Center to safely advance the unblocked DAG frontier.

---

## Operator CLI Runbook

### Primary Entrypoint

```bash
./scripts/implement-spawn.sh [TICKETS...] [OPTIONS]
```

### Usage Modes

| Invocation Pattern | Purpose |
| :--- | :--- |
| `./scripts/implement-spawn.sh 06` | Explicit numeric mode: validates blockers, claims ticket 06, and spawns tab. |
| `./scripts/implement-spawn.sh 06 10` | Multi-ticket mode: spawns multiple tabs with Seam Collision Guard and Concurrency Advisory. |
| `./scripts/implement-spawn.sh "kerjakan tiket #06"` | Conversational / Quote Mode: regex-extracts ticket target from transcript context. |
| `./scripts/implement-spawn.sh --frontier` | Frontier Mode: discovers all unblocked DAG frontier tickets and queues for spawn. |
| `./scripts/implement-spawn.sh --unclaim 06` | Unclaim / Reset Mode: resets ticket 06 frontmatter to `ready-for-agent` and updates task graph. |
| `./scripts/implement-spawn.sh --auto` | Auto-Chaining Mode: spawns frontier tickets and automatically auto-forks a detached background watcher daemon (`[AUTO-SPAWN-BG-01]`). |
| `./scripts/implement-spawn.sh --watch` | Standalone Filesystem Watcher: optional foreground watcher monitoring for completion tokens (`.pending_signal_*.json`). |
| `./scripts/implement-spawn.sh --signal "DONE:10 commit=04fc660" --auto` | Reactive Signal Mode: processes inbound completion signal, marks ticket resolved, and auto-spawns next frontier ticket. |

### CLI Options Reference

- `--frontier`: Automatically discover and queue all unblocked tickets on the active DAG frontier.
- `--limit <N>`, `--batch-size <N>`: Maximum number of frontier tickets to spawn concurrently (default ceiling: 5).
- `--force`: Bypass safe concurrency threshold (>5 parallel worker tabs).
- `--unclaim <NN>`, `--reset <NN>`: Atomically unclaim a claimed ticket, restoring `Status: ready-for-agent`.
- `--auto`: Enable autonomous reactive auto-chaining (automatically launches detached background watcher daemon).
- `--watch`: Run standalone filesystem background watcher in Command Center to reactively detect worker completion tokens (`.pending_signal_*.json`).
- `--timeout <sec>`: Watcher timeout in seconds (default: 3600s with 300s heartbeats).
- `--signal <msg>`: Process inbound reactive completion signal string (e.g. `DONE:16 commit=...`).
- `--model <name>`: LLM model for spawned worker tab (default: `flash`, or `AGY_WORKER_MODEL` env var).
- `--root <path>`: Explicit repository/workspace root override.
- `-h`, `--help`: Display CLI usage instructions and exit.

---

## Error Handling & Recovery Runbook

### 1. `agentapi` CLI Failure or Missing Binary (`[ERR-SPAWN-01]`)
- **Symptom**: `agentapi` is not installed on PATH or daemon socket returns non-zero exit code.
- **Engine Recovery**:
  1. Atomically rolls back claimed ticket frontmatter via `./scripts/claim-ticket.sh <NN> --unclaim`.
  2. Emits an actionable manual fallback block enclosed in 4 backticks:
     ````markdown
     ```bash
     /implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
     ```
     ````
  3. Directs operator to open tab manually and paste command without corrupting task graph state.

### 2. Blocked Ticket Launch Attempt (`[ERR-GATE-01]`)
- **Symptom**: Operator requests spawning of ticket with unresolved dependencies.
- **Engine Recovery**:
  - Rejects spawn request with diagnostic listing unresolved blocker tickets and required prerequisite states.
  - Leaves ticket in `Status: ready-for-agent` without mutating disk or task-graph.

### 3. Physical Seam Collision (`[ERR-SEAM-COLLISION]`)
- **Symptom**: Two candidate tickets declare identical files in `**Seam:**`.
- **Engine Recovery**:
  - Identifies collision path and conflicting ticket IDs.
  - Spawns only the first unblocked ticket; retains second ticket in `Status: ready-for-agent`.
  - Notifies operator to await primary ticket commit before dispatching dependent slice.

### 4. Task Graph Schema Corruption (`[ERR-FEED-01]`)
- **Symptom**: `.scratch/<feature-slug>/task-graph.md` is corrupted or write-locked.
- **Engine Recovery**:
  - Invokes `recover_malformed_dashboard` to reconstruct DAG projection from issue files.
  - Renders clickable `conversation://<conv-id>` URI to operator so worker tab is never orphaned.
