---
name: implement-spawn
description: >-
  Programmatic one-way tab spawner and ticket orchestration engine for the Command Center.
  Initializes fresh conversation tabs via agentapi new-conversation, enforces pre-flight reconcile,
  blocker validation gates, atomic claiming, seam collision guards, and mechanical hook-gated auto-chaining.
  Use when spawning isolated worker conversation tabs for unblocked tickets from the Command Center.
disable-model-invocation: true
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
        CC->>Disk: .agents/plugins/agy-matt/scripts/agy-matt reconcile --feature <slug>
        CC->>Disk: Verify .scratch/<slug>/issues/06-*.md (Blockers resolved?)
        CC->>Disk: .agents/plugins/agy-matt/scripts/agy-matt claim 06 --feature <slug> (Status: in-progress)
    end

    rect rgb(255, 250, 240)
        Note over CC: 2. One-Way Tab Spawning & Unified In-Process Auto-Watch
        CC->>API: agentapi new-conversation --title="Ticket-06: ..." "/implement ..."
        API-->>CC: Returns conversationId
        CC->>Disk: Refresh task-graph.md (mark 🟡 in-progress)
        alt --auto / --watch / --native-watch (Unified In-Process Auto-Watch)
            CC->>CC: Enter in-process run_multi_wave_loop() (WaitMsBeforeAsync: 5000 -> Antigravity backgrounds task)
        else Manual Spawn
            CC->>User: Clickable link conversation://<conv-id> & Recommend-and-Stop
        end
    end

    Note over Worker: Worker executes in isolated tab
    Worker->>Disk: Two-Stage TDD Swarm + Double Verification + Git Commit
    Worker->>Disk: Update issue frontmatter (Status: resolved)
    Worker->>User: 2-line summary & Recommend-and-Stop (NO IPC send-message)
```

---

## Operational Invariants

1. **One-Way Tab Spawning (Fire-and-Forget)**: Worker tabs are launched via `agentapi new-conversation` with an ultra-lean starter prompt (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`). Worker tabs execute independently and terminate under Recommend-and-Stop without emitting cross-conversation IPC signals to the Command Center.
2. **Pre-Flight Reconcile**: Before validating or launching any ticket, the engine executes `.agents/plugins/agy-matt/scripts/agy-matt reconcile --feature <slug>` to verify completed Git commits on HEAD, update on-disk issue frontmatter to `Status: resolved`, and refresh the active DAG frontier.
3. **Blocker Validation Gate**: All upstream dependencies declared in a ticket's `Blocked by:` / `Blockers:` frontmatter must be verified on disk as `Status: resolved`. Spawning is deterministically rejected for tickets with unresolved dependencies or detected topological cycles.
4. **Atomic Claiming Protocol**: Candidate tickets are transitioned on disk to `Status: in-progress` using `.agents/plugins/agy-matt/scripts/agy-matt claim <ticket-id> --feature <slug>` before tab spawning. `task-graph.md` is updated synchronously. If spawning fails, an atomic unclaim rollback resets frontmatter to `Status: ready-for-agent`.
5. **Seam Collision Guard**: When spawning multi-ticket batches, the engine inspects candidate tickets' `**Seam:**` metadata. If two or more tickets declare overlapping file paths, simultaneous dispatch is rejected (`🛑 [ERR-SEAM-COLLISION]`), automatically falling back to sequential execution of the primary ticket to prevent workspace git lock contention.
6. **Safe Shared-Tree Concurrency Default**: On a single shared working tree without worktree isolation, safe concurrency defaults to `concurrency=1` (serial execution). Dispatching `> 1` concurrent worker tabs on a shared working tree requires explicit `--allow-shared-tree` opt-in (hard advisory ceiling: 5 parallel tabs), emitting a Concurrency Advisory alerting the operator to git lock and file contention risks.
7. **Reactive Auto-Chaining & Multi-Wave Watch**: Signal tokens (`.pending_signal_<ticket-id>.json`) are written by `.agents/plugins/agy-matt/scripts/agy-matt resolve` upon verified Git commit creation and dispatched mechanically by the `adaptive-gate.sh` Stop Hook only after certified exit code 0 (`decision: "allow"`), waking the Command Center to advance the unblocked DAG frontier. `--frontier --auto` / `--native-watch` executes true in-process multi-wave auto-chaining with `[PROGRESS]` inactivity observability (`stall_timeout=600s`) unless `--single-wave` is passed.
8. **Dual-Engine Multi-Ticket Orchestration & Lazy Verifier Activation ([DUAL-ENG-01], [DUAL-ENG-02], [EDGE-DUAL-ENG-01], [SWARM-COMP-01], [ERR-SWARM-COMP-01], [EDGE-SWARM-COMP-01])**:
   - **Frontier Size 1**: Routes directly to `/implement` (1-turn `invoke_subagent` micro-swarm).
   - **Native `/swarm` (`workspace: "share"`) — Primary Engine for Parallel Waves (`>= 2` orthogonal tickets)**: Spawns parallel `@author` workers in isolated Git worktrees (`workspace: "share"`) with explicit `Owns` (`**Seam:**`) and `Must Not Touch` boundaries, live Swarm UI observability, dynamic model switching, and sibling fault isolation. Enforces **Lazy Verifier Activation**: `@verifier` is NOT added via `swarm{action: "add"}` on Turn 1 alongside `@author` (preventing premature wakeups wasting ~16,000 input tokens), scaling 1 `@verifier` per 2–4 `@author` workers.
   - **Hardened `/implement-spawn` (`.agents/plugins/agy-matt/scripts/agy-matt spawn --feature <slug>`) — Standalone Sidebar-Tab Engine**: Used when operators want persistent top-level sidebar tabs or standalone shared-tree execution (`/implement-spawn --feature <slug> --frontier --auto` at serial `concurrency=1`, `--allow-shared-tree` opt-in for `> 1`, `--single-wave` opt-in, `[PROGRESS]` `stall_timeout=600s`).
   - **`run_workflow` — Strictly Read-Only Discovery & Evaluation Fan-Outs**: Restricted exclusively to read-only research and evaluation fan-outs (e.g., parallel codebase research, 2-axis code review + security audit aggregation). Documented constraints: (a) each workflow agent follows the active permission preset and pauses to request ungranted approvals in its own conversation until answered, and (b) any single failure inside `parallel()` cancels all sibling agents. Mutable multi-ticket implementation waves MUST NOT be routed to `run_workflow`.

---

## Dual-Engine Multi-Ticket Orchestration Matrix ([DUAL-ENG-01], [DUAL-ENG-02], [EDGE-DUAL-ENG-01])

| Scenario / Frontier State | Selected Engine | Execution Contract & Constraints |
| :--- | :--- | :--- |
| **Frontier Size `1`** (Single Ticket) | `/implement` | Single-ticket 1-turn `invoke_subagent` micro-swarm; avoids multi-agent board overhead. |
| **Parallel Wave (`>= 2` orthogonal tickets)** | **Native `/swarm`** (`workspace: "share"`) *(Primary)* | Isolated Git worktrees (`workspace: "share"`), live Swarm UI, dynamic model switching, sibling fault isolation, Lazy Verifier Activation (`[SWARM-COMP-01]`). |
| **Standalone Sidebar Tabs / Shared Tree** | **`/implement-spawn`** (`.agents/plugins/agy-matt/scripts/agy-matt spawn --feature <slug>`) | Persistent sidebar tabs; safe default `concurrency=1` (`--allow-shared-tree` opt-in for `> 1`), `--frontier --auto` / `--native-watch` multi-wave loop (`--single-wave` opt-in), `[PROGRESS]` (`stall_timeout=600s`). |
| **Read-Only Discovery & Evaluation Fan-Out** | **`run_workflow`** *(Read-Only Only)* | Research or 2-axis review + security audit aggregation only. Constraints: workflow agents follow the permission preset (pausing in their own conversation for ungranted approvals); any single failure inside `parallel()` cancels all sibling agents. Mutable implementation waves strictly barred. |

## Native /swarm Multi-Frontier Composition Protocol ([SWARM-COMP-01])

When an unblocked DAG frontier contains multiple orthogonal tickets, the operator may opt into Antigravity's native `swarm` tool as an alternative to separate conversation tabs:

1. **Frontier Size Gating ([EDGE-SWARM-COMP-01])**:
   - **Frontier Size 1 (Single Ticket)**: The router directs execution to `/implement` (1-turn `invoke_subagent` micro-swarm) rather than incurring multi-agent `/swarm` board overhead.
   - **Frontier Size >= 2 (Multi-Ticket Frontier)**: Compose a native `/swarm` session spanning orthogonal unblocked tickets.

2. **Swarm Roster Composition & Worktree Isolation ([SWARM-COMP-01])**:
   - **Parallel `@author` Workers**: Each parallel `@author` worker executes in an isolated Git worktree via `workspace: "share"`, sharing the underlying object store while keeping branches independent.
   - **Boundary Ownership Contracts**: Each `@author` is assigned its ticket's explicit `Owns` (`**Seam:**`) target and the `Must Not Touch` exclusion list enumerating sibling active-frontier files, preventing concurrent file collision.
   - **Verifier Scaling Ratio ([EDGE-SWARM-COMP-01])**: Scale verification at 1 `@verifier` per 2–4 `@author` workers. The shared verifier sequentially validates each completed author's worktree branch and test suite using zero-copy `#seq` board pointers before integration.

3. **Lazy Verifier Activation Invariant ([SWARM-COMP-01], [ERR-SWARM-COMP-01])**:
   - **Premature Spawning Prohibition ([ERR-SWARM-COMP-01])**: The coordinator is strictly prohibited from calling `swarm{action: "add"}` for `@verifier` simultaneously with `@author` on Turn 1. Spawning `@verifier` prematurely wakes the verifier on an empty working tree and exhausts ~16,000 input tokens.
   - **Lazy Activation Sequence**: The `@verifier` worker is added or awakened ONLY after at least one `@author` worker has committed code to its worktree branch and posted task completion on the swarm board.

---

## Unified In-Process Auto-Watch Protocol

Whenever `/implement-spawn` is invoked with `--auto`, `--watch`, `--watcher`, or `--native-watch` alongside `--frontier` or explicit ticket targets—uniformly across BOTH Antigravity Command Center (`ANTIGRAVITY_AGENT=1`) and standalone terminals:
1. After spawning target tab(s), the spawner immediately flushes spawned tab diagnostics to `stdout` and enters in-process `run_multi_wave_loop()` (never forking background OS processes).
2. Inside an Antigravity Command Center session, execute `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>` with `BypassSandbox: true` and `WaitMsBeforeAsync: 5000` so Antigravity transitions the in-process `run_multi_wave_loop()` into a native background task.
3. Explicit ticket targets combined with `--auto` (e.g., `.agents/plugins/agy-matt/scripts/agy-matt spawn 01 --auto --feature <slug>`) automatically run in single-wave mode (`spawn_wave_fn=None`, `single_wave=True`), monitoring only the explicitly spawned ticket(s) and exiting `0` (`SINGLE_WAVE_COMPLETE` or `DAG_COMPLETE`) without spawning unrequested downstream waves.
4. Once `run_command` moves to the background in Antigravity, immediately output the spawned worker tab link(s) to the operator and **end your turn** (call no more tools, no polling). Antigravity will reactively wake this Command Center tab when `run_multi_wave_loop()` exits on `DAG_COMPLETE`, `SINGLE_WAVE_COMPLETE`, `STALL_DETECTED`, or hard error.

---

## Operator CLI Runbook

### Primary Entrypoint

```bash
.agents/plugins/agy-matt/scripts/agy-matt spawn [TICKETS...] [OPTIONS]
```

### Usage Modes

| Invocation Pattern | Purpose |
| :--- | :--- |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn 06 --feature <slug>` | Explicit numeric mode: validates blockers, claims ticket 06, and spawns tab. |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn 06 10 --feature <slug>` | Multi-ticket mode: spawns multiple tabs with Seam Collision Guard and Concurrency Advisory. |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn "kerjakan tiket #06" --feature <slug>` | Conversational / Quote Mode: regex-extracts ticket target from transcript context. |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --feature <slug>` | Frontier Mode: discovers all unblocked DAG frontier tickets and queues for spawn. |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn --unclaim 06 --feature <slug>` | Unclaim / Reset Mode: resets ticket 06 frontmatter to `ready-for-agent` and updates task graph. |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>` | **Unified In-Process Auto-Watch**: spawns frontier tickets, flushes worker links immediately, and enters in-process `run_multi_wave_loop()` uniformly across Antigravity (`WaitMsBeforeAsync: 5000`) and standalone terminals (`stall_timeout=600s`, `[PROGRESS]` heartbeats). |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --native-watch --feature <slug>` | Explicit alias for Unified In-Process Auto-Watch: spawns frontier tabs, flushes worker URLs immediately, and enters in-process `run_multi_wave_loop()` (`stall_timeout=600s`, `[PROGRESS]` heartbeats). |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn --watch --feature <slug>` (or `--watcher`) | Filesystem Watcher: standalone in-process `run_multi_wave_loop()` when called alone; when combined with `--frontier` or ticket IDs, spawns first and then enters in-process watch. |
| `.agents/plugins/agy-matt/scripts/agy-matt spawn --signal "DONE:10 commit=04fc660" --auto --feature <slug>` | Reactive Signal Mode: processes inbound completion signal, marks ticket resolved, and auto-spawns next frontier ticket. |

### CLI Options Reference

- `--feature <slug>`: Explicit target feature directory under `.scratch/<slug>/`.
- `--frontier`: Automatically discover and queue all unblocked tickets on the active DAG frontier.
- `--concurrency <N>`, `--limit <N>`, `--batch-size <N>`: Maximum concurrent worker tabs (safe default `concurrency=1` on shared working trees; `> 1` requires `--allow-shared-tree`, advisory ceiling: 5).
- `--allow-shared-tree`: Explicit opt-in authorizing `concurrency > 1` on a single shared working tree.
- `--force`: Bypass safe concurrency threshold (>5 parallel worker tabs).
- `--unclaim <NN>`, `--reset <NN>`: Atomically unclaim a claimed ticket, restoring `Status: ready-for-agent`.
- `--auto`: Enable **Unified In-Process Auto-Watch** across waves (`.agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --feature <slug>`). Uniformly flushes spawned tab diagnostics and enters in-process `run_multi_wave_loop()` across both Antigravity Command Center (`ANTIGRAVITY_AGENT=1`, run with `WaitMsBeforeAsync: 5000` so Antigravity backgrounds the task and wakes CC on completion) and standalone terminals. Explicit ticket targets (e.g., `spawn 01 --auto`) monitor only the spawned ticket(s) in single-wave mode; standalone `--auto` without `--frontier` or explicit targets fails fast with `[ERR-PARSE-EMPTY]`.
- `--native-watch`: Alias for Unified In-Process Auto-Watch; spawns target/frontier tabs, flushes worker links, and enters `run_multi_wave_loop()` in-process (`stall_timeout=600s`, `[PROGRESS]` observability) for deterministic Antigravity background task wakeup.
- `--single-wave`: Opt-in flag limiting watch mode to the initial wave instead of multi-wave auto-chaining.
- `--watch`, `--watcher`: Run filesystem background watcher to detect worker completion tokens (`.pending_signal_*.json`). When combined with `--frontier` or ticket IDs, spawns tabs first and then watches in-process.
- `--stall-timeout <sec>`: Inactivity stall threshold in seconds (default: `600s`, emitting `[PROGRESS]` heartbeats).
- `--timeout <sec>`: Legacy watcher timeout alias in seconds.
- `--signal <msg>`: Process inbound reactive completion signal string (e.g. `DONE:16 commit=...`).
- `--model <name>`: Optional LLM model override for spawned worker tab (precedence: CLI `--model` > `AGY_WORKER_MODEL` env var > `inherit`; `--model` is omitted on `agentapi new-conversation` by default).
- `--root <path>`: Explicit repository/workspace root override.
- `-h`, `--help`: Display CLI usage instructions and exit.

---

## Error Handling & Recovery Runbook

### 1. `agentapi` CLI Failure or Missing Binary (`[ERR-SPAWN-01]`)
- **Symptom**: `agentapi` is not installed on PATH or daemon socket returns non-zero exit code.
- **Engine Recovery**:
  1. Atomically rolls back claimed ticket frontmatter via `.agents/plugins/agy-matt/scripts/agy-matt claim <NN> --unclaim --feature <slug>`.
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
