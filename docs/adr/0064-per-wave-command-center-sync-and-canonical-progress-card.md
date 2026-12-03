# ADR 0064: Per-Wave Command Center Sync, Ticket Conversation Persistence, and Canonical Progress Card

## Status
Accepted — Extends [ADR 0054](./0054-json-first-unidirectional-state-and-modular-runtime.md), [ADR 0061](./0061-spec-drift-hygiene-spawner-parity-and-sandbox-test-transport.md), and [ADR 0063](./0063-native-antigravity-progress-telemetry-and-milestone-retirement.md).

## Context
Real-world operation of `/implement-spawn --frontier --auto` from the Command Center exposed four observability and synchronization defects causing inconsistent progress output and stale ticket reporting (displaying Ticket 01 even while Ticket 05 was actively executing in another session):

1. **Frozen Command Center Transcript During Long-Running Multi-Wave Loops**:
   - Executing `agy-matt spawn --frontier --auto` as a single multi-wave background process kept Antigravity's Command Center tab asleep from Wave 1 until `DAG_COMPLETE`. Wave 1 flushed Ticket 01's `conversationId` before backgrounding, whereas downstream waves (`_spawn_wave()` in `scripts/agy_matt/spawner.py`) spawned Tickets 02..N silently without waking the Command Center or emitting `[WAVE_SPAWNED]` / `[TICKET_RESOLVED]` lifecycle events.
2. **Missing `conversationId` Persistence on `TicketState`**:
   - `TicketState` in `scripts/agy_matt/state.py` did not persist the spawned worker tab's `conversationId`. When the Command Center inspected status mid-flight, the only `conversation://<uuid>` link in its context remained Wave 1's stale link.
3. **Opaque `agy-matt status` Output**:
   - `_cmd_status` in `scripts/agy_matt/cli.py` emitted only a numeric `in-progress` count without listing active ticket IDs, titles, or `conversation://<uuid>` links, and mixed `in-progress` tickets into `Active Frontier`.
4. **Inconsistent Ad-Hoc Progress Formatting & CommonMark Line Collapse**:
   - `skills/implement-spawn/SKILL.md` lacked both an explicit "query live state before reporting" rule and a canonical Markdown layout. Moreover, non-bullet 3-line status blocks collapse into a single wrapped paragraph under CommonMark / Antigravity's Markdown renderer.

---

## Decision

We establish **Per-Wave Command Center Sync** and the **Canonical CC Progress Card**:

### 1. Persist `conversationId` on `TicketState` (`state.py` & `spawner.py`)
- Extend `TicketState` in `scripts/agy_matt/state.py` with an optional, backward-compatible field `conversationId: str | None = None` (parsed and validated as optional string in `load_state()`, preserved across `claim_ticket()` / `resolve_ticket()` / `reconcile_feature()`, and cleared to `None` on `unclaim_ticket()`).
- Whenever `spawner.py` spawns a worker tab (both Wave 1 in `spawn_main()` and subsequent waves in `_execute_wave_spawn()`), immediately persist `conversationId` onto that ticket in `state.json`.

### 2. Structured Wave Lifecycle Logs & Live `agy-matt status` Telemetry (`spawner.py` & `cli.py`)
- In `run_multi_wave_loop()` (`scripts/agy_matt/spawner.py`):
  - Emit `[WAVE_SPAWNED] Wave <W> | Ticket <NN> | conv=<uuid> | progress=<R>/<T> resolved` upon dispatching downstream wave tickets.
  - Emit `[TICKET_RESOLVED] Ticket <NN> | progress=<R>/<T> resolved` when a tracked active ticket resolves.
  - Preserve existing `[PROGRESS] Ticket <NN> | stage=<stage> | last_tool=<N>s ago | elapsed=<M>m` heartbeat format verbatim for backward compatibility.
- In `agy-matt status` (`scripts/agy_matt/cli.py`):
  - Extend `--json` output (while preserving all existing keys `feature`, `title`, `branch`, `featureDir`, `workspaceRoot`, `activePhase`, `progress`, `frontier`, `phases`, `reviewedCommits`) with:
    - `inProgress`: ordered list of `{id, title, conversationId}` objects for currently `in-progress` tickets.
    - `readyFrontier`: ordered list of unblocked `ready-for-agent` ticket IDs (excluding `in-progress`).
  - Extend plain-text `agy-matt status` output to display explicit `Active In-Progress:` entries (including `conversation://<uuid>` when persisted) and `Ready Frontier:`.

### 3. Per-Wave Wakeup Chaining in Command Center (`implement-spawn/SKILL.md`)
- Inside an Antigravity Command Center session (`ANTIGRAVITY_AGENT=1`), `/implement-spawn --frontier --auto` executes per-wave reactive chaining via:
  ```bash
  .agents/plugins/agy-matt/scripts/agy-matt spawn --frontier --auto --single-wave --feature <feature-slug>
  ```
  with `BypassSandbox: true` and `WaitMsBeforeAsync: 5000`.
- When each wave exits `0` (`SINGLE_WAVE_COMPLETE`), Antigravity automatically wakes the Command Center, which queries live state via `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <feature-slug>`, updates native `update_steps` (1 item per ticket: `done` / `in_progress` / `pending`, plain imperative titles) + `update_focus`, renders the **Canonical CC Progress Card**, and immediately invokes the next wave until `DAG_COMPLETE` (then transitions to `/code-review --fix`).
- Standalone terminal invocations (`agy-matt spawn --frontier --auto` without `--single-wave`) remain untouched as unattended multi-wave loops, now enriched with `[WAVE_SPAWNED]` and `[TICKET_RESOLVED]` logs.

### 4. Always-Live State Rule & Canonical 3-Bullet CC Progress Card
- Every time the Command Center reports spawn status, wave transitions, or responds to an operator progress check (`skills/implement-spawn/SKILL.md` and `skills/to-tickets/references/command-center-routing-and-cockpit.md`), it MUST:
  1. Run `.agents/plugins/agy-matt/scripts/agy-matt status --json --feature <feature-slug>` first (prohibited from recycling ticket IDs or `conversation://` links from earlier chat turns).
  2. Synchronize native `update_steps` and `update_focus` from the live ticket list.
  3. Emit strictly the 3-bullet Markdown list (guaranteed 3 separate rendered lines with zero CommonMark paragraph collapse):
     ```markdown
     - 📊 **Progress**: `X/N resolved` · `Y in-progress`
     - 🛠️ **Active**: [`<NN>: <Title>`](conversation://<uuid>) *(or `None` when complete)*
     - 📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///<abs-path>/.scratch/<slug>/task-graph.md)
     ```

---

## Consequences

### Positive
- Command Center live checklist (`update_steps`) and active worker `conversation://` links advance deterministically wave-by-wave (`01` $\to$ `02` $\to$ ... $\to$ `05`), eliminating frozen Ticket-01 displays.
- Consistent, zero-drift 3-bullet status card renders cleanly as 3 distinct lines across all Markdown renderers.
- Backward-compatible `state.json` (`conversationId: null` default) and `agy-matt status --json` schema preserve full compatibility with existing consumers and tests.

### Trade-offs & Migration
- Per-wave wakeup incurs one lightweight Command Center turn per completed wave (~1–2k tokens) in exchange for live real-time native UI accuracy and always-current worker links.
- Existing `state.json` files without `conversationId` load seamlessly with `conversationId=None`.
