# Spec: Command Center Tab Spawner & One-Way Ticket Orchestration Engine

Domain: implement-spawn
Status: ready-for-agent

## Context & Motivation

In [ADR 0030](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0030-return-to-manual-operator-controlled-main-flow.md), the system decommissioned fragile cross-conversation IPC signaling (ConnectRPC sockets, background daemons, and automatic wake-up loops) in favor of the **Manual Operator-Controlled Main Flow**. This change restored complete developer agency, eliminated socket dropouts and non-deterministic port collisions, and anchored execution to the **Filesystem-as-Truth Lifecycle**.

Subsequently, in [ADR 0037](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0037-operator-command-center-and-contextual-fresh-session-prompts.md), [ADR 0044](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0044-command-center-prompt-exclusivity-and-worker-termination-protocol.md), and [ADR 0047](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0047-ultra-lean-command-center-handoff-and-sediment-elimination.md), the system established **Command Center Prompt Exclusivity** and the **Ultra-Lean Handoff Architecture**. The Operator Command Center (CC) session acts as the sole authoritative hub for calculating DAG frontiers and emitting copy-pasteable 1-line execution commands (`/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`), while workers run in fresh, isolated sessions and terminate under **Recommend-and-Stop** without cross-conversation IPC.

However, during active implementation across large ticket DAGs (e.g., 5 to 20 tickets), mechanical friction remains in the operator's loop:
1. The operator reads the unblocked frontier in the Command Center.
2. The operator manually clicks or keys to open a new conversation tab in the Antigravity IDE.
3. The operator copies and pastes the 1-line `/implement` command into the new tab.
4. The operator monitors worker execution, inspects the completed diff and test suite, and returns to the Command Center to report completion or request the next ticket.

While preserving human oversight and manual phase transition is deliberate and non-negotiable, the physical actions of creating tabs and pasting prompt strings are purely mechanical overhead ("clipboard fatigue").

Google Antigravity bundles the official `agentapi` CLI binary, providing `agentapi new-conversation`. This binary can programmatically initialize a new conversation tab inside the active workspace and deliver an initial prompt payload.

Codified in [ADR 0049](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0049-command-center-tab-spawner-and-one-way-ticket-orchestration.md), this specification establishes the **Implement-Spawn Engine** (`/implement-spawn`) and **One-Way Tab Spawning Architecture**. Operating exclusively from the Command Center, the engine combines **Autonomous Pre-Flight Reconcile**, strict **Ticket Ingestion & Blocker Validation Gate**, atomic disk-state claiming, and fire-and-forget programmatic tab creation via `agentapi new-conversation`. By strictly adhering to One-Way Tab Spawning (zero return IPC, zero background daemons), the system eliminates manual clipboard overhead while maintaining pristine worker context windows, zero socket fragility, and complete human operator agency.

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
        CC->>Disk: ./scripts/resolve-ticket.sh --reconcile (sync completed commits)
        CC->>Disk: Verify .scratch/<slug>/issues/06-*.md (Blockers resolved?)
        CC->>Disk: ./scripts/claim-ticket.sh 06 (Status: in-progress)
    end
    
    rect rgb(255, 250, 240)
        Note over CC: 2. One-Way Tab Spawning (Fire-and-Forget)
        CC->>API: agentapi new-conversation --title="Ticket-06: ..." --model=flash "/implement ..."
        API-->>CC: Returns conversationId
        CC->>Disk: Refresh task-graph.md (mark 🟡 in-progress)
        CC->>User: Display clickable link conversation://<conv-id> & Concurrency Advisory
        CC->>CC: Conclude turn immediately under Recommend-and-Stop
    end

    Note over Worker: Worker executes in isolated tab
    Worker->>Disk: Two-Stage TDD Swarm + Double Verification + Git Commit
    Worker->>Disk: Update issue frontmatter (Status: resolved)
    Worker->>User: 2-line summary & Recommend-and-Stop (NO IPC send-message)
    
    User->>Worker: Inspect diff & tests manually
    User->>CC: Return to Command Center & launch next ticket (/implement-spawn 07)
```

---

## Requirements

### Requirement: Input Ingestion & Ticket Resolution Modes
The `/implement-spawn` engine MUST parse, normalize, and resolve target implementation tickets from operator input across three distinct ergonomic modes: explicit numeric arguments, quoted chat text extraction (Quote Mode), and autonomous active frontier discovery (`--frontier`), rejecting unresolvable references deterministically.

#### Scenario: [ING-01] Explicit numeric target ingestion
- GIVEN an active Command Center session with an existing task graph under `.scratch/<feature-slug>/issues/`
- WHEN the operator invokes `/implement-spawn` with one or more numeric ticket targets (e.g. `/implement-spawn 06` or `/implement-spawn 06 10` or `/implement-spawn kerjakan tiket 06, 10`)
- THEN the engine normalizes the arguments into padded ticket identifiers (e.g. `06`, `10`)
- AND resolves the corresponding issue files on disk matching `.scratch/<feature-slug>/issues/<NN>-*.md`
- AND deduplicates any redundant ticket references prior to validation

#### Scenario: [ING-02] Quoted text ticket extraction (Quote Mode)
- GIVEN an operator quoting a recommendation or ticket block from the chat transcript (e.g. `> /implement .scratch/my-feature/issues/03-auth-seam.md`)
- WHEN the operator invokes `/implement-spawn` with conversational intent (e.g. `/implement-spawn kerjakan tiket ini` or `/implement-spawn run this ticket`)
- THEN the engine inspects the quoted text payload using regex patterns for issue file paths and ticket identifiers (`(?:tiket|ticket|#)?\s*(\d{1,3})`)
- AND extracts the target ticket identifier without requiring manual numeric re-typing by the operator

#### Scenario: [ING-03] Autonomous active frontier resolution (--frontier)
- GIVEN an active task graph with one or more unblocked tickets currently in `Status: ready-for-agent`
- WHEN the operator invokes `/implement-spawn --frontier`
- THEN the engine queries the task graph DAG on disk to identify all tickets whose upstream blocker dependencies are fully resolved
- AND automatically queues all unblocked frontier tickets for sequential validation and spawning

#### Scenario: [EDGE-ING-01] Mixed argument formatting and prefix normalization
- GIVEN an operator invoking `/implement-spawn` with heterogeneous ticket formats containing hashes, prefixes, or arbitrary leading zeros (e.g. `/implement-spawn #06 ticket-10 007`)
- WHEN the input ingestion parser evaluates the raw input strings
- THEN the engine strips `#`, `ticket-`, `issue-`, and leading zeros to normalize each target into a canonical two-digit identifier (`06`, `10`, `07`)
- AND resolves them to their matching issue files on disk without rejecting non-standard human phrasing

#### Scenario: [ERR-ING-01] Malformed or unresolvable ticket reference handling
- GIVEN an operator invocation providing non-existent ticket numbers, non-numeric garbage, or an empty input where no quote context is detected
- WHEN the input ingestion parser evaluates the target arguments
- THEN the engine halts execution with exit code 1
- AND outputs an actionable diagnostic error message detailing the unresolvable reference and displaying valid invocation patterns (`/implement-spawn <NN>`, `/implement-spawn --frontier`, or quote mode)

---

### Requirement: Autonomous Pre-Flight Reconcile & Blocker Validation Gate
The `/implement-spawn` engine MUST execute an autonomous pre-flight reconciliation against Git commit evidence on HEAD and verify topological blocker dependencies on disk before launching any worker tab, deterministically rejecting blocked tickets, cyclic dependencies, or in-progress collisions.

#### Scenario: [GATE-01] Autonomous commit and disk state reconciliation
- GIVEN an active Command Center session before any tab spawning occurs
- WHEN `/implement-spawn` is invoked under any mode
- THEN the engine executes `./scripts/resolve-ticket.sh --reconcile` (or equivalent `resolve_ticket.py --reconcile`)
- AND audits Git commit messages on HEAD (`feat(<slug>): ... [NN]`) and updates on-disk issue frontmatter to `Status: resolved` for any completed tickets
- AND refreshes the active DAG frontier on disk to ensure validation reflects current physical repository truth

#### Scenario: [GATE-02] Upstream blocker resolution check
- GIVEN a candidate ticket identifier that has explicit upstream blockers declared in its `Blockers:` frontmatter list
- WHEN the validation gate evaluates the ticket prerequisites
- THEN the engine inspects each prerequisite issue file under `.scratch/<feature-slug>/issues/`
- AND permits ticket spawning ONLY IF every declared blocker ticket is currently marked `Status: resolved`

#### Scenario: [EDGE-GATE-01] Duplicate claim and in-progress ticket collision rejection
- GIVEN a ticket that is already claimed by an active worker (`Status: in-progress`) or already completed (`Status: resolved`)
- WHEN `/implement-spawn` evaluates the target ticket
- THEN the engine halts spawning for that ticket
- AND alerts the operator that the ticket is currently in-progress or already resolved
- AND prevents duplicate worker tab allocation or accidental re-execution

#### Scenario: [ERR-GATE-01] Blocked ticket launch rejection and diagnostic reporting
- GIVEN a candidate ticket whose upstream dependencies are still `Status: ready-for-agent` or `Status: in-progress`
- WHEN the blocker validation gate inspects the ticket
- THEN the engine rejects the spawning request for that ticket
- AND emits an explicit diagnostic listing the unresolved blocker tickets, their current statuses, and the prerequisite actions needed
- AND leaves the blocked ticket file in `Status: ready-for-agent` without mutating disk state

#### Scenario: [ERR-GATE-02] Circular dependency detection in ticket blocker DAG
- GIVEN an active feature task graph containing cyclic dependency references (e.g., Ticket 02 blocks Ticket 03, while Ticket 03 blocks Ticket 02)
- WHEN the blocker validation gate performs topological cycle detection
- THEN the engine detects the cyclic dependency before initiating any ticket claim
- AND halts spawning with exit code 1
- AND outputs a diagnostic highlighting the cycle participants to prevent indefinite execution deadlocks

---

### Requirement: Atomic Ticket Claiming Protocol
The `/implement-spawn` engine MUST execute atomic ticket claiming on disk to transition target issue frontmatter to `Status: in-progress` and synchronize `task-graph.md` prior to tab launching, providing safe unclaim, idempotent release, and rollback capabilities on error or cancellation.

#### Scenario: [CLAIM-01] Atomic disk claim and task-graph synchronization
- GIVEN a validated, unblocked ticket in `Status: ready-for-agent`
- WHEN the engine approves the ticket for spawning
- THEN it executes `./scripts/claim-ticket.sh <ticket-id>` (or equivalent `resolve_ticket.py --claim`)
- AND atomically updates the ticket frontmatter to `Status: in-progress`
- AND updates the Layer 1 and Layer 2 representations in `.scratch/<feature-slug>/task-graph.md` to reflect `🟡 in-progress`

#### Scenario: [CLAIM-02] Unclaim and release protocol on abortion or reset
- GIVEN a ticket that was claimed or an operator requesting claim cancellation (e.g. `/implement-spawn --unclaim <NN>` or `--reset <NN>`)
- WHEN the unclaim protocol is triggered
- THEN the engine executes `./scripts/claim-ticket.sh <ticket-id> --unclaim`
- AND resets the issue frontmatter back to `Status: ready-for-agent`
- AND updates `task-graph.md` to restore `⏳ ready-for-agent`, releasing the ticket for future execution

#### Scenario: [EDGE-CLAIM-01] Idempotent unclaim handling on already-released or ready tickets
- GIVEN an operator triggering an unclaim request for a ticket that is already in `Status: ready-for-agent`
- WHEN the unclaim protocol evaluates the target ticket
- THEN the engine detects that the ticket is already released
- AND completes idempotently with exit code 0
- AND notifies the operator that no frontmatter mutation was required

#### Scenario: [ERR-CLAIM-01] Missing ticket file or unparseable frontmatter during claim
- GIVEN a ticket target whose underlying markdown file does not exist on disk or contains malformed, unparseable YAML frontmatter
- WHEN the claiming engine executes the claim transaction
- THEN the engine aborts the claim with exit code 1
- AND emits an actionable diagnostic detailing the missing path or YAML parsing exception
- AND leaves `task-graph.md` and repository Git status completely unmodified

---

### Requirement: One-Way Tab Spawning Contract (Fire-and-Forget)
The `/implement-spawn` engine MUST spawn new conversation tabs using the `agentapi new-conversation` CLI binary with an ultra-lean starter prompt payload, operating under a strict fire-and-forget contract where worker tabs execute independently and terminate without cross-conversation IPC.

#### Scenario: [SPAWN-01] Programmatic conversation tab initialization via agentapi
- GIVEN a claimed, validated ticket on disk
- WHEN the engine performs the spawning step
- THEN it invokes `agentapi new-conversation` with `--title="Ticket-<NN>: <Title>"`, `--model=flash` (or operator-configured model), and the execution command payload
- AND captures the resulting `conversationId` from the standard output of the command
- AND establishes zero persistent network sockets or return listener daemons

#### Scenario: [SPAWN-02] Ultra-lean starter prompt payload generation
- GIVEN a ticket file located at `.scratch/<feature-slug>/issues/<NN>-<slug>.md`
- WHEN the engine synthesizes the prompt argument for `agentapi new-conversation`
- THEN it passes strictly the ultra-lean 1-line execution command: `/implement .scratch/<feature-slug>/issues/<NN>-<slug>.md`
- AND excludes all narrative prompt sediment, conversational Indonesian text, and duplicated metadata blocks per [ADR 0047](file:///srv/agy-workspaces/booster/agy-matt/docs/adr/0047-ultra-lean-command-center-handoff-and-sediment-elimination.md)

#### Scenario: [SPAWN-03] Worker termination without cross-conversation IPC
- GIVEN a worker tab executing the spawned `/implement` command
- WHEN the worker completes implementation, verification, and Git commit creation on HEAD
- THEN the worker marks the ticket `Status: resolved` on disk
- AND outputs a concise 2-to-3 line confirmation summary directing the operator to return to the Command Center
- AND terminates immediately under Recommend-and-Stop without executing `agentapi send-message` or emitting IPC signals to the Command Center

#### Scenario: [EDGE-SPAWN-01] Custom model parameter propagation and environment override
- GIVEN an operator specifying an alternative model via `--model=<name>` (e.g. `--model=pro` or `--model=inherit`) or the `AGY_WORKER_MODEL` environment variable
- WHEN the engine invokes `agentapi new-conversation`
- THEN it forwards the specified model parameter to the CLI invocation instead of the default `flash` model
- AND validates that the model argument is a non-empty string

#### Scenario: [ERR-SPAWN-01] agentapi CLI execution failure or binary missing fallback
- GIVEN an environment where `agentapi` is not installed on PATH or fails with a non-zero exit code (e.g. daemon unreachable)
- WHEN `/implement-spawn` attempts tab spawning
- THEN the engine catches the CLI error without crashing the Command Center session
- AND rolls back any claimed ticket status via the unclaim protocol
- AND emits an actionable fallback diagnostic displaying the copy-pasteable 1-line `/implement` command enclosed in a 4-backtick bash code block for manual tab creation

---

### Requirement: Multi-Tab Concurrency & Workspace Safety
The `/implement-spawn` engine MUST default to safe single-ticket execution and enforce explicit Concurrency Advisory warnings and capacity limits whenever multiple worker tabs are spawned simultaneously within the shared workspace repository.

#### Scenario: [CONC-01] Single-ticket default safe execution
- GIVEN an operator invocation targeting a single ticket
- WHEN the engine executes tab spawning
- THEN exactly one fresh conversation tab is created
- AND the Command Center reports the single tab launch cleanly without concurrency contention warnings

#### Scenario: [CONC-02] Multi-ticket spawning with Concurrency Advisory notice
- GIVEN an invocation targeting multiple tickets (e.g. `/implement-spawn 06 10` or `/implement-spawn --frontier`)
- WHEN the engine successfully spawns multiple conversation tabs in the active repository workspace
- THEN it outputs a prominent Concurrency Advisory notice in the Command Center chat
- AND the advisory explicitly alerts the operator that concurrent workers share the same physical working tree and git index, recommending that parallel tickets touch orthogonal module seams to prevent git lock contention

#### Scenario: [EDGE-CONC-01] Concurrent claim race condition handling across parallel spawners
- GIVEN two concurrent `/implement-spawn` invocations or parallel processes attempting to claim the same unblocked ticket
- WHEN both processes evaluate and attempt disk claiming simultaneously
- THEN the atomic frontmatter claim mechanism ensures only one process transitions the ticket to `Status: in-progress`
- AND the second process detects that the ticket is already in-progress (`ℹ️ [EDGE-CLAIM-RACE]`)
- AND safely bypasses spawning for that ticket while logging a race condition notification without crashing

#### Scenario: [ERR-CONC-01] Excessive parallel worker tab batch rejection
- GIVEN an operator invoking `/implement-spawn --frontier` on a large task graph where the unblocked frontier exceeds the safe concurrency threshold (e.g. more than 5 parallel tickets)
- WHEN the concurrency governor evaluates the frontier batch
- THEN the engine halts automatic unbounded spawning
- AND emits a diagnostic warning alerting the operator to excessive concurrency risks (git index lock contention and workspace thrashing)
- AND requires explicit batching or operator override before launching more than 5 concurrent tabs in the same repository

#### Scenario: [ERR-CONC-02] Physical seam file collision rejection on parallel multi-ticket spawn
- GIVEN an invocation targeting multiple tickets (e.g. `/implement-spawn 06 07` or `/implement-spawn --frontier`)
- WHEN the engine evaluates candidate tickets and detects that two or more tickets declare identical target file paths in their `**Seam:**` metadata
- THEN the engine strictly rejects simultaneous multi-tab dispatch for those colliding tickets
- AND emits an actionable collision error `🛑 [ERR-SEAM-COLLISION]` detailing the conflicting ticket numbers and shared file path
- AND advises the operator that concurrent editing of the same file causes workspace thrashing and git lock contention
- AND automatically falls back to sequential execution by launching only the primary ticket and leaving the colliding ticket in `ready-for-agent`

---

### Requirement: Command Center Feedback & Recommend-and-Stop Handoff
The `/implement-spawn` engine MUST provide direct clickable conversation navigation links in chat, refresh task graph artifacts, report partial failure states gracefully, and immediately conclude its turn under Recommend-and-Stop without auto-advancing into implementation or subsequent phases.

#### Scenario: [FEED-01] Clickable conversation URI emission and task graph refresh
- GIVEN successful programmatic creation of one or more worker tabs with returned `conversationId` values
- WHEN the engine outputs its completion feedback in the Command Center
- THEN it emits clickable conversation links formatted as `[Ticket-<NN>: <Title>](conversation://<conversation-id>)`
- AND updates `.scratch/<feature-slug>/task-graph.md` to reflect current claimed states
- AND provides a concise, structured status table of spawned tickets

#### Scenario: [EDGE-FEED-01] Partial tab spawn failure reporting in multi-ticket launch
- GIVEN a multi-ticket spawn request (e.g. `/implement-spawn 06 10`) where ticket 06 spawns successfully via `agentapi` but ticket 10 fails due to an external CLI error or process timeout
- WHEN the engine synthesizes the Command Center feedback
- THEN it outputs the clickable conversation link for ticket 06 (`conversation://<conv-id>`)
- AND rolls back ticket 10 back to `Status: ready-for-agent` via the unclaim protocol
- AND emits a structured partial-success report detailing the launched ticket alongside the manual fallback command for the failed ticket
- AND concludes under Recommend-and-Stop without raising an uncaught exception

#### Scenario: [ERR-FEED-01] Corrupted task-graph write failure during dashboard refresh
- GIVEN successful tab spawning via `agentapi`
- WHEN the engine attempts to synchronize `.scratch/<feature-slug>/task-graph.md` on disk
- BUT the task graph file is write-protected, locked, or contains a corrupted schema
- THEN the engine emits an automated recovery warning (`[ERR-DASH-01]`)
- AND attempts automatic schema healing
- AND still renders the clickable conversation URI to the operator so that the active worker tab is not orphaned

#### Scenario: [TERM-01] Strict Command Center turn conclusion under Recommend-and-Stop
- GIVEN the Command Center feedback has been rendered in chat
- WHEN the engine completes the spawning transaction
- THEN the Command Center session concludes its turn immediately under **Recommend-and-Stop**
- AND makes zero subsequent tool calls, executes no code edits, and awaits the operator's explicit return after worker inspection

---

### Requirement: Mechanical Hook-Gated Signaling & Reactive Auto-Chaining
The `/implement-spawn` orchestration pipeline MUST decouple signal dispatch from LLM agent decision-making, binding ticket completion detection exclusively to mechanical on-disk signals, filesystem background watchers (`--watch`), and Antigravity native task wakeups, automatically advancing the unblocked DAG frontier without fragile network IPC or cross-project permission boundaries.

#### Scenario: [HOOK-TOKEN-01] Pending signal token generation upon verified ticket commit
- GIVEN a worker session resolving a ticket at Step 5 of `/implement`
- WHEN `resolve-ticket.sh <ticket-id> <commit-sha>` verifies physical commit existence on HEAD and marks the ticket `resolved`
- THEN the script writes a temporary signal token `.scratch/<feature-slug>/.pending_signal_<ticket-id>.json` containing `ticketId`, `commitSha`, and `commandCenterConvId`
- AND updates `task-graph.md` on disk to `Status: resolved`

#### Scenario: [WATCH-01] Filesystem background watcher for worker completion signals
- GIVEN the Command Center session in standby state awaiting worker completion
- WHEN Command Center launches `./scripts/implement-spawn.sh --watch` as a background task
- THEN the watcher polls local disk every 2.0 seconds for `.pending_signal_*.json`, `task-graph.md` resolved updates, or 100% DAG resolution
- AND upon detecting a completion token or status change, unlinks the token and exits with code 0
- AND Antigravity delivers a native `<SYSTEM_MESSAGE>` into the Command Center context to reactively wake the session

#### Scenario: [CLAIM-AUTH-01] One-time claim authorization token preventing self-collision false positives
- GIVEN a ticket transition to `Status: in-progress` during `/implement-spawn` pre-claiming
- WHEN `/implement-spawn` claims candidate tickets prior to worker conversation creation
- THEN the engine writes a one-time authorization token `.scratch/<feature-slug>/.spawn_claim_<ticket-id>`
- AND WHEN the spawned worker runs `resolve-ticket.sh --validate-concurrency <ticket-id>`, the presence of `.spawn_claim_<ticket-id>` redeems the claim, deletes the token, and bypasses `[ERR-EXCL-03]`, permitting worker execution

#### Scenario: [DISARM-CC-01] Command Center session exemption from Adaptive Quality Gate
- GIVEN a Command Center session concluding its turn under Recommend-and-Stop
- WHEN the Antigravity `Stop` lifecycle hook (`scripts/adaptive-gate.sh`) executes
- THEN the gate inspects `session.json` and exempts the session if `payload.conversationId == commandCenterConvId`
- AND if git status indicates no uncommitted modifications to source files outside `.scratch/`, the gate skips in-progress ticket verification
- AND returns `{}` (`decision: "allow"`), guaranteeing Command Center can never be trapped by in-progress worker tests

#### Scenario: [REAC-SPAWN-01] Command Center reactive wakeup and automatic next-ticket frontier spawn
- GIVEN the Command Center session in standby state awaiting worker completion
- WHEN the background watcher task exits 0 and Antigravity delivers the `<SYSTEM_MESSAGE>` completion notification
- THEN the Command Center awakens, verifies the commit on HEAD, updates the on-disk task graph (`Status: resolved`), and calculates the newly unblocked active frontier
- AND if `--auto` mode is enabled, immediately spawns the next unblocked frontier ticket via `agentapi new-conversation` without manual operator re-prompting

---

## User Stories

- **As an Operator in the Command Center**, I want to spawn a fresh, isolated worker tab for an unblocked ticket with a single short command (`/implement-spawn 06`), so that I eliminate the manual friction of opening new tabs and copy-pasting prompt strings.
- **As an Operator quoting recommendations**, I want to paste a ticket reference block and type `/implement-spawn kerjakan tiket ini`, so that the system autonomously extracts the ticket number and handles validation without manual retyping.
- **As an Operator managing multi-ticket frontiers**, I want the option to spawn all unblocked frontier tickets at once (`/implement-spawn --frontier`) while receiving an explicit Concurrency Advisory, so that I can accelerate independent slices safely.
- **As an Operator experiencing partial failures or CLI issues**, I want clear diagnostics and automatic claim rollbacks, so that my task graph never remains stuck in a corrupted `in-progress` state and I receive a manual fallback command.
- **As an Operator seeking fully hands-off pipeline flow**, I want completion signals to be dispatched mechanically by the Stop Hook only after all tests and compiler checks pass 100% green, so that the Command Center auto-chains to the next ticket without premature wakeups or broken states.
- **As a System Maintainer**, I want tab spawning to be immune to LLM hallucination and premature signal loops, so that completion tokens are physically verified against Git HEAD before any IPC notification occurs.
- **As a Quality Custodian**, I want all candidate tickets to pass an autonomous pre-flight reconciliation and blocker validation gate before spawning, so that no worker tab is ever launched on a blocked, duplicate, or stale ticket.

---

## Testing Seams

The following physical seams in the codebase are exercised and verified by this specification:

### Primary Interface & CLI Seam
- `scripts/implement-spawn.sh`: Greenfield new public interface contract requiring vertical slice scaffolding in Ticket 01. Executable entrypoint wrapping Python core logic, resolving workspace root, and providing standard CLI options (`--frontier`, `--auto`, `--unclaim`, `--reset`, `--model`, `--root`). Internal helper mocking is strictly rejected in accordance with [SEAM-01] and [SEAM-02].

### Core Orchestration Logic Seam
- `scripts/internal/implement_spawn.py`: Greenfield new public interface contract requiring vertical slice scaffolding in Ticket 01. Implements target parsing, Quote Mode regex extraction, blocker DAG inspection, atomic claim dispatch, `agentapi` CLI execution, Concurrency Advisory formatting, and reactive auto-advance loop. Internal helper mocking is strictly rejected in accordance with [SEAM-01] and [SEAM-02].

### Mechanical Hook-Gated Signaling Seams
- `scripts/resolve-ticket.sh` and `scripts/internal/resolve_ticket.py`: Existing physical ticket resolution seams. Enhanced to generate pending signal token files upon verified commit verification on HEAD.
- `scripts/adaptive-gate.sh` and `scripts/internal/adaptive_gate.py`: Existing physical Adaptive Quality Gate seams. Enhanced to inspect pending signal tokens and dispatch `agentapi send-message` strictly upon certified exit code 0 (`decision: "allow"`).


### Verification & Unit Test Seam
- `tests/test_implement_spawn.py`: Greenfield test runner contract to be created in Ticket 01 exercising argument parsing, quote extraction, blocker validation gates, agentapi fallback handling, and task graph synchronization under Python unittest.

### Existing Supporting Infrastructure Seams
- `scripts/claim-ticket.sh`: Existing physical CLI helper executing atomic ticket claims (`--claim`) and unclaims (`--unclaim`, `--reset`) on disk.
- `scripts/resolve-ticket.sh`: Existing physical CLI helper executing autonomous pre-flight reconciliation against Git commit evidence on HEAD (`--reconcile`).
- `scripts/internal/resolve_ticket.py`: Existing physical Python helper managing issue frontmatter updates, task graph rendering, cycle detection, and frontier discovery.
