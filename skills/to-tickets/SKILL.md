---
name: to-tickets
description: >-
  Deconstruct a technical specification or plan into a Directed Acyclic Graph (DAG)
  of independent, tracer-bullet vertical slice tickets with explicit blocking edges.
  Prepares tickets for single-session execution or parallel subagent swarms.
  Use when deconstructing a technical specification into a Directed Acyclic Graph (DAG) of tracer-bullet tickets.
---

# To-Tickets: Tracer-Bullet DAG Decomposer (Antigravity Edition)

Deconstruct a plan, technical specification (`spec.md`), or architecture conversation into a clean set of **tracer-bullet tickets**, each declaring its **blocking edges** in a Directed Acyclic Graph (DAG).

---

## Core Invariants

### 1. Vertical Slices (Tracer Bullets) & Foundation-First Slicing
- **Vertical Slices by Default**: Standard feature work cuts a thin, complete slice through the stack (*schema $\to$ logic $\to$ API $\to$ tests $\to$ UI/CLI*).
- **Foundation-First Slicing (Full-Stack Relational Systems)**: When building applications backed by relational databases (e.g., Prisma, Drizzle, PostgreSQL, SQLite), **Ticket 01 (Foundation Horizontal)** is explicitly authorized to establish core domain models, initial database migrations, base layouts, and authentication context boundaries. This establishes a stable schema foundation and prevents migration collisions across parallel Git worktrees.
- **Strict Prohibition on Pure Horizontal Layering**: Outside of Ticket 01 foundation, never decompose a spec into purely horizontal technical layers (e.g., Ticket 02 = all endpoints, Ticket 03 = all UI). All downstream tickets (**Ticket 02+**) must remain strict tracer-bullet vertical slices.
- **Self-Contained & Verifiable**: Every finished ticket is demonstrable and verifiable on its own.
- **Context Sizing**: Every ticket must be sized to fit within a single fresh context window (~150k token smart zone).

### 2. Wide Refactors: The Expand–Contract Pattern
If a change has a wide blast radius that touches dozens or hundreds of call sites across the codebase:
1. **Ticket 1 (Expand)**: Introduce the new symbol/interface alongside the old one. Nothing breaks; CI stays green.
2. **Tickets 2..N (Migrate)**: Migrate call sites in batches (per package/module). Each batch is an independent ticket blocked by the Expand ticket.
   - **Codemod Automation**: For wide mechanical call site migrations across dozens or hundreds of files, authorize using [`/codemod`](../codemod/SKILL.md) to author and execute targeted TypeScript AST migrations in $<2$ seconds under automated rollback safety, eliminating tedious, error-prone manual editing tickets.
3. **Final Ticket (Contract)**: Remove the deprecated old form once all callers have migrated. Blocked by all Migrate tickets.

### 3. Existing Module Refactors & Delta Specs: The Subtract-Before-Add Step
When decomposing a specification or plan that modifies, refactors, or replaces existing codebase modules or interfaces:
- **Mandatory Ticket 01 `[PRUNE]` or `[SUBTRACT]`**: Ticket 01 must be designated with a `[PRUNE]` (or `[SUBTRACT]`) prefix and strictly scoped to eliminating dead code, unreferenced exports, obsolete wrapper functions, unused dependencies, and redundant abstractions *before* new abstractions, adapters, or feature slices are layered on top.
- **Delta Slicing Rule (Delta Specifications)**: When deconstructing a Delta Specification (`.scratch/<feature-slug>/spec.md`), all entries declared under `## REMOVED Requirements` MUST automatically form **Ticket 01 `[PRUNE]`** (or `[SUBTRACT]`), reinforcing the Subtract-Before-Add invariant. Deprecated features, dead endpoints, unreferenced utilities, and obsolete tests must be excised and verified green before implementing any `ADDED` or `MODIFIED` requirement slices.
- **Accretion Anti-Pattern Rebuttal**: Agents and models naturally pile new layers and wrappers on top of obsolete legacy structures without first deleting dead code, compounding cognitive load, bloating bundle sizes, and obscuring bugs. Pruning first creates a clean, reduced baseline.
- **Prune-to-Target Function Parity Invariant**: When decoupling or refactoring a monolithic module where Ticket 01 excises core domain calculations via `[PRUNE]`, the ticket decomposition MUST explicitly map the migrated calculation algorithms into dedicated implementation tickets for the target module. Decomposing only the boundary/interface layers (buffers, styling, IPC, serialization) while leaving the core calculation engine unassigned or stubbed is strictly prohibited.
- **Verification Gate**: Ticket 01 has a strict verification gate: `tsc --noEmit` and the existing test suite must pass with 0 errors on the cleaner, reduced baseline without any new feature logic introduced yet.

### 4. Agent-Ready By Construction
Tickets produced by `/to-tickets` are already fully specified and tagged with `ready-for-agent`. **Never run `/triage` on them**—triage is reserved exclusively for raw incoming bug reports and external requests.

### 5. The Zero-Click Push Invariant
- **No Confirmation Round-Trips**: Never ask *"Would you like me to generate the starter prompt?"* or require opt-in permission before displaying executable commands.
- **Immediate Actionability & Lean Ergonomics**: Automatically provide immediate execution handoffs without prompting. In accordance with ADR 0015, enforce strict separation of concerns between visual reporting and chat interaction:
  - **Visual Task Dashboard Artifact [DASH-01]**: Dedicated exclusively to visual progress tracking (interactive Mermaid DAG and status progress table). Prohibit raw starter prompt code blocks in artifacts.
  - **Command Center Chat Stream [DASH-02]**: Delivers conversational context, frontier progress updates, and minimal, copy-pasteable 1-line execution commands using the explicit ticket path (e.g., `/implement .scratch/<feature-slug>/issues/01-<slug>.md` rather than bare shorthand `/implement 01` to prevent ticket collisions when multiple Command Center sessions are open). Under **Multi-Frontier Handoff**, when the DAG yields multiple unblocked frontier tickets, Command Center MUST emit 1-line execution commands for ALL active frontier tickets simultaneously, enabling immediate parallel worker session execution. Prohibits multi-line prompt blocks with redundant Context, Seam, or Verification lines in chat.

### 6. Upstream Ticket Generation Standards & Tracer-Bullet Slicing Ceiling ([UP-01], [UP-02])
Every ticket produced by `/to-tickets` must declare unambiguous, binding execution contracts and strictly adhere to the tracer-bullet slicing ceiling to ensure downstream worker subagents in `/implement` execute immediately without exploratory hesitation:
- **Concrete Seam Anchors as Owned Boundaries ([UP-01], [OWN-01])**: The `**Seam:**` metadata key MUST declare an exact, concrete file path and target symbol, class, or handler anchor (format: `path/to/file.ts#symbol_or_handler`). Serves as the canonical owned-file (`Owns`) declaration, maintaining 100% backward compatibility with `detect_seam_collisions`. Specifying broad directories (e.g., `src/auth/` or `components/`) or ambiguous module paths is strictly prohibited.
- **Must Not Touch Sibling Frontier Declarations ([OWN-01], [EDGE-OWN-01])**: The `**Must Not Touch:**` metadata key MUST declare the physical file paths owned by sibling active-frontier tickets in multi-ticket DAGs to establish strict boundary isolation during concurrent execution. In a single-ticket frontier (zero concurrent sibling frontier tickets), default to `None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)`.
- **Targeted Verification Commands ([UP-01])**: The `**Verification:**` metadata key MUST declare a targeted test command isolating specific test files, test suites, or scenario tags (e.g., `npm test -- tests/auth.test.ts -t "valid session" --bail 1` or `pytest <file> -k "<tag>" --maxfail=1`). Specifying broad repository test suites, whole-workspace build checks, or global verification scripts (`npm test`, `./scripts/verify-build.sh`) in ticket execution contracts is strictly prohibited.
- **Tracer-Bullet Slicing Ceiling ([UP-02])**: Every generated ticket is strictly bounded to a maximum of 2 Given/When/Then scenarios. Any requirement slice or feature specification containing 3 or more acceptance scenarios MUST be automatically partitioned and decomposed into multiple distinct sequential tracer-bullet tickets (e.g., Ticket N for scenarios 1–2, Ticket N+1 for scenarios 3–4, chained with `Blocked by: N`).
- **Physical Seam Mutual Exclusion Invariant ([SEAM-MUTEX-01])**: When establishing DAG blocking edges, the agent MUST evaluate physical file resource contention across tickets. Two or more tickets declaring the same physical source file path in their `**Seam:**` metadata (e.g. both targeting `watcher.py` or `implement_spawn.py`) MUST NEVER occupy the active unblocked frontier simultaneously. If multiple tickets touch the same source file, the downstream ticket MUST declare an explicit `Blocked by:` dependency on the upstream ticket (e.g. Ticket 03 must declare `Blocked by: 02`), serializing execution to prevent working tree contention, test pollution, and `.git/index.lock` collisions. The active unblocked frontier of a DAG MUST ONLY contain tickets targeting completely orthogonal, distinct physical files.


---

## Execution Runbook

### Step 1: Gather Context & Inspect Prefactoring
1. Read the source specification from `spec.md`, issue reference, or current conversation.
2. Check for prefactoring, foundational, and dead-code pruning opportunities: *"Make the change easy, then make the easy change."*
   - **Delta Specifications (Delta Slicing Rule)**: When decomposing a Delta Specification (`.scratch/<feature-slug>/spec.md`), all deprecations under `## REMOVED Requirements` must automatically form **Ticket 01 `[PRUNE]`** (or `[SUBTRACT]`), reinforcing the Subtract-Before-Add invariant.
   - **Existing Module Refactors & Migrations**: Apply the **Subtract-Before-Add Step** by scheduling Ticket `01` with `[PRUNE]` or `[SUBTRACT]` to eliminate dead code, obsolete wrapper functions, and unreferenced exports before layering new abstractions.
   - **Standalone Libraries & Utilities**: Ticket `01` should ideally establish clean seams, types, or prefactor modules before feature logic is added.
   - **Full-Stack Relational Applications**: Apply **Foundation-First Slicing** by assigning Ticket `01` to core schemas, database migrations, base layouts, and auth boundaries to unblock parallel worktree swarms without schema churn.

### Step 2: Establish the DAG & Blocking Edges
1. Formulate tracer-bullet tickets numbered sequentially (`01`, `02`, ...).
   - If refactoring or replacing existing modules, or if the source Delta Specification defines `## REMOVED Requirements`, ensure Ticket `01` is designated `[PRUNE]` or `[SUBTRACT]`.
2. **Apply Tracer-Bullet Slicing Ceiling ([UP-02])**:
   - Audit the acceptance criteria of each candidate ticket.
   - Strictly cap every ticket at a maximum of 2 Given/When/Then scenarios.
   - If any requirement slice or user story contains 3 or more scenarios, split it into distinct sequential tickets with explicit blocking edges.
3. Explicitly declare **`Blocked by`** dependencies for each ticket (downstream feature tickets are blocked by `[PRUNE]`).
4. **Enforce Physical Seam Mutual Exclusion ([SEAM-MUTEX-01])**: Audit candidate unblocked frontier tickets for physical file overlap. If two or more unblocked tickets target the same physical file in `**Seam:**`, serialize them by adding a blocking edge (`Blocked by:`) to the downstream ticket. The resulting active frontier MUST contain only tickets with mutually exclusive, orthogonal file seams.
5. Identify **The Frontier**: Tickets with no blockers (or whose blockers are already resolved), mathematically guaranteed free of physical file seam collisions. These are immediately executable.

### Step 3: Interactive Validation via Antigravity Artifacts
1. **Mandatory Deterministic CLI Scaffolding & Prohibition of Brain Mirroring ([DISK-01], [DISK-02], [BAN-01], [ERR-SCAFFOLD-EMPTY])**:
   - **Absolute Ban on Free-Text Markdown Drafting of `task-graph.md` ([DISK-01])**:
     The LLM agent is strictly barred from free-text markdown drafting or manual synthesized editing of `task-graph.md`.
   - **Mandatory CLI Scaffolding Invocation ([DISK-01])**:
     Immediately upon writing deconstructed ticket files to `.scratch/<feature-slug>/issues/`, the agent MUST invoke:
     ```bash
     python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>
     ```
     The scaffolding engine scans ticket frontmatter from disk, validates topological acyclicity, and writes the canonical Modular Four-Stage Task Graph Cockpit directly and exclusively to `.scratch/<feature-slug>/task-graph.md` on the workspace filesystem:
     - **Stage I: Inception & Architecture (Command Center)**: Phases 1-3 (`/grill-with-docs`, `/to-spec`, `/to-tickets`) with commands, deliverables, and completion statuses.
     - **Stage II: Implementation Swarm**: Real-time progress count, text-based Active Frontier with relative links (`[NN: Title](issues/NN-...md)`), and granular 5-column status progress table (`| Ticket | Title | Blockers | Status | Verified Commit |`) with direct links to issue markdown files.
     - **Stage III: Verification & Delivery (Evaluation Pipeline)**: Phases 5-7 (`/code-review`, `/security-audit`, `/pr`) with status and explicit `(optional / attack-surface dependent)` indicator for Security Audit.
     - **Stage IV: Retrospective**: Phase 8 (`/retro`) with automated checks & hooks deliverable.
     - **Mermaid DAG Pruning & Zero Prompt Blocks ([MOD-COCKPIT-01], [DASH-01], [TMPL-01])**: Prunes the bulky Mermaid `graph TD` block by default for clean terminal rendering across all themes (while supporting interactive Mermaid `graph TD` subgraphs when explicitly enabled), and strictly prohibits raw starter prompt code blocks in artifacts. Handoff execution commands are delivered exclusively via the Command Center chat stream ([DASH-02]).
   - **Deterministic Scaffolding Rejection Gate ([ERR-SCAFFOLD-EMPTY])**:
     If `.scratch/<feature-slug>/issues/` does not exist or contains zero `.md` ticket files, the scaffolding engine strictly aborts with exit code 1, emitting diagnostic `[ERR-SCAFFOLD-EMPTY] No ticket files found in .scratch/<feature-slug>/issues/. Deconstruct spec before rendering dashboard.`, strictly refusing to synthesize an empty or hallucinated `task-graph.md` file.
   - **Absolute Ban on Brain UI Artifact Mirroring ([DISK-02], [BAN-01])**:
     Per ADR 0035, mirroring task graphs into conversation brain artifact directories (`<appDataDir>/brain/<conversation-id>/task-graph.md`) is permanently deprecated and prohibited. Task graph state is maintained exclusively on the workspace filesystem at `.scratch/<feature-slug>/task-graph.md`. Sessions and scripts are strictly barred from invoking `write_file` or `edit_file` to create or update task graph files in `<appDataDir>/brain/`.
     Worker sessions running in separate conversation tabs treat `.scratch/<feature-slug>/task-graph.md` as the authoritative persistence target on the workspace filesystem.

2. **Render Clean Modular Four-Stage Task Cockpit Artifact [DASH-01], [MOD-COCKPIT-01]**:
   Persist and render the canonical task graph cockpit directly to `.scratch/<feature-slug>/task-graph.md` on disk (banning raw starter prompt code blocks) containing exclusively the clean, terminal-friendly 4-stage modular cockpit:
   - **Top-Level Feature Context & Mission Brief**:
     ```markdown
     # 🧭 Task Graph: <Feature Title>

     > **Mission**: <Feature description / core objective>
     > **Current Stage**: Stage I — Inception & Architecture
     ```
   - **Four Modular Stage Structure**:
     - **Stage I: Inception & Architecture (Command Center)**: Phases 1-3 mapping commands and deliverables.
     - **Stage II: Implementation Swarm**: Real-time progress count, Active Frontier list with relative links (`- [01: Title](issues/01-...md)`), and 5-column Markdown status progress table with direct issue links:
       ```markdown
       | Ticket | Title | Blockers | Status | Verified Commit |
       | :--- | :--- | :--- | :--- | :--- |
       | [01](issues/01-core.md) | [PRUNE] Eliminate Legacy Wrappers | None (Frontier) | ready-for-agent | - |
       | [02](issues/02-engine.md) | New Core Engine Slice | 01 | blocked | - |
       ```
     - **Stage III: Verification & Delivery (Evaluation Pipeline)**: Phases 5-7.
     - **Stage IV: Retrospective**: Phase 8.
   - **Mermaid DAG Layout Pruning ([MOD-COCKPIT-01])**:
     The bulky and layout-sensitive Mermaid `graph TD` code fence (with `subgraph S_RESOLVED`, `subgraph S_IN_PROGRESS`, `subgraph S_FRONTIER`, `subgraph S_BLOCKED`) is pruned by default from task graph artifacts to conserve context window budget and guarantee zero-glitch terminal readability. Interactive Mermaid `graph TD` diagrams remain supported when explicitly requested via `--render-dashboard --mermaid`.
   - **Strict Prohibition on Prompt Code Blocks in Artifacts**:
     - Do NOT duplicate or output raw starter prompt code blocks in the task graph artifact.
     - Eliminate all fenced `/implement` prompt blocks or `## Ready-to-Run Starter Prompt` sections from artifacts. Artifacts serve purely as high-level visual progress dashboards.
3. **Review Granularity**:
   Confirm with the user using `ask_question` or prompt review:
   - Is the granularity right? (Neither too coarse nor too micro).
   - Are the blocking edges minimal and accurate?

### Step 4: Publish to Configured Tracker
Consult `docs/agents/issue-tracker.md`:

#### A. Local Markdown Tracker (`.scratch/`)
Write each ticket as a separate file under `.scratch/<feature-slug>/issues/<NN>-<slug>.md` (numbered from `01` in dependency order):
- Follow [Local Ticket Template](./resources/ticket-template-local.md).
- *Never combine tickets into a single monolithic file.*
- **Command Center Session Anchor Persistence ([ANCH-01])**:
  When task tickets are deconstructed and written to `.scratch/<feature-slug>/issues/`, the engine MUST persist `.scratch/<feature-slug>/session.json` containing:
  - `feature`: Set to `<feature-slug>`.
  - `createdAt`: ISO-8601 UTC timestamp.
  - `activePhase`: Set to `"implementation"` initially, updated to `"code-review"`, `"security-audit"`, or `"pr"` across phase transitions ([STATE-01]).
  - `fixLoopCount`: Initialized to `0`, tracking fix loops per phase ([STATE-01]).
  - `reviewedCommits`: Initialized to `[]`, tracking reviewed commit SHAs ([STATE-01]).
  *Individual ticket markdown files must remain clean domain specifications without hardcoded conversation identifiers.*
- **Canonical On-Disk Task Graph Persistence ([DISK-01], [DISK-02], [BAN-01])**:
  When task tickets are deconstructed and written to `.scratch/<feature-slug>/issues/`, the engine MUST persist the initial Modular Four-Stage Task Graph Cockpit directly and exclusively to `.scratch/<feature-slug>/task-graph.md` on the workspace filesystem with zero Brain UI Artifact mirroring. This establishes the on-disk file as the single source of truth across all independent session tabs. The initial cockpit marks Stage I (Phase 1, Phase 2, and Phase 3 as `✅ completed`), Stage II (Phase 4 as `🟡 in-progress (0/N resolved)`), and downstream review phases (Stage III & Stage IV) as `⬜ pending`. Worker sessions running in separate tabs treat `.scratch/<feature-slug>/task-graph.md` as the authoritative persistence target.
- **Enforce Execution Contract Metadata ([UP-01], [OWN-01])**:
  - `Context`: Anchored spec reference (`spec.md#Lxx-Lyy`).
  - `Seam`: Concrete file path and exported symbol/handler (`path/to/file.ts#symbol_or_handler`). Canonical owned-file (`Owns`) declaration (100% backward-compatible with collision detection). Broad directories strictly prohibited.
  - `Must Not Touch`: Physical file paths owned by sibling active-frontier tickets to prevent boundary collisions during concurrent execution, or default to `None (sole active frontier ticket — restrict edits strictly to declared Seam and its corresponding test file)` ([OWN-01], [EDGE-OWN-01]).
  - `Verification`: Targeted test runner command isolating the test file or scenario tag (`npm test -- <file> -t "<tag>" --bail 1` or `pytest <file> -k "<tag>" --maxfail=1`). Broad repository test suites strictly prohibited.
  - `Guardrails`: Core TDD, compiler, and behavioral invariants.
- **Enforce Scenario Ceiling ([UP-02])**: Ensure the ticket contains at most 2 Given/When/Then scenarios under `## Acceptance Criteria`.
- **Enforce Completion Protocol ([UP-03])**:
  - Every generated ticket file MUST conclude with `## Completion Protocol` specifying:
    1. Targeted verification asserting clean exit code 0 (`Verification` command).
    2. Static typing and compiler integrity with zero errors.
    3. Commit verified slice to Git HEAD (`git commit -m "feat(<scope>): <description>"`).
    4. Resolve ticket on disk by executing the resilient script resolution command cascade (`[ -f "./scripts/resolve-ticket.sh" ] && ./scripts/resolve-ticket.sh <ticket-id> <commit-sha> || .agents/plugins/agy-matt/scripts/resolve-ticket.sh <ticket-id> <commit-sha>`), which atomically updates ticket frontmatter to `Status: resolved`, records verified commit SHA, and synchronizes `.scratch/<feature-slug>/task-graph.md` on disk (manual markdown edits strictly prohibited).
    5. Conclude turn with Recommend-and-Stop: emit a concise 2-line completion confirmation and advise the operator to report back to the Command Center (CC).
- **Prohibition on Legacy Ticket Cloning ([CLONE-01])**:
  - The ticket synthesizer is **strictly prohibited** from reading or copying markdown structures from legacy or arbitrary issue files across `.scratch/`.
  - The ticket synthesizer **MUST ALWAYS** read and follow the canonical template in [`skills/to-tickets/resources/ticket-template-local.md`](./resources/ticket-template-local.md) (or `ticket-template-github.md`).

#### B. GitHub Issues
Publish each ticket as an issue using the `gh` CLI:
- Follow [GitHub Ticket Template](./resources/ticket-template-github.md).
- Link as a sub-issue of the parent spec issue (`gh issue create --parent <parent-number> ...`).
- Set blocking dependencies (`gh api repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by ...`).
- Tag with `ready-for-agent`.
- Enforce concrete seam anchors (`path/to/file.ts#symbol_or_handler`), `Must Not Touch` declarations, targeted verification commands, and the maximum 2 scenarios ceiling ([UP-01], [UP-02], [OWN-01]).

### Step 5: Handoff to Implementation & The Report-Back Loop
Enforce the **Zero-Click Push Invariant** and ADR 0015 lean flow ergonomics by outputting minimal, copy-pasteable execution commands directly in chat at the end of your response:

- **Dedicated Feature Branch Verification & Scaffolding ([DISK-01])**:
  Before emitting `/implement` execution commands or launching worker sessions, the Command Center MUST verify that the active git branch matches `feat/<feature-slug>`. If currently on `main` or an unrelated legacy feature branch, the engine automatically prompts or executes `git checkout -b feat/<feature-slug>` to eliminate branch pollution.
- **Code Block Prompt Ergonomics ([DISK-01])**:
  When emitting `/implement` execution commands in chat handoffs, each command prompt MUST be labeled with its ticket title (e.g. `**Tiket 02: Topological DAG Sort & Cycle Detection Engine**`) and enclosed in a dedicated single-line markdown code block:
  ```bash
  /implement .scratch/<feature-slug>/issues/02-<title>.md
  ```
  rather than inline backticks or plain bullets, enabling 1-click copy ergonomics in modern chat interfaces.

- **Single-agent execution (Worker Sessions) [DASH-02] [DASH-03]**:
  - **Dynamic On-Disk Frontier Filtering [DASH-03]**:
    - **On-Disk Inspection**: The Command Center dynamically inspects on-disk ticket files in `.scratch/<feature-slug>/issues/` to read ticket frontmatter `Status:` (`ready-for-agent`, `in-progress`, `resolved`).
    - **Visual Progress Table Reflection**: In the task graph artifact's status progress table, display active tickets currently undergoing execution with `🟡 in-progress`.
    - **Chat Recommendation Filtering**: Strictly exclude tickets with `Status: in-progress` or `Status: resolved` from the copy-pasteable 1-line execution recommendations in chat. Only unblocked tickets with `Status: ready-for-agent` are emitted as executable `/implement <NN>` commands.
    - **Standby Notification**: If ALL active frontier tickets are currently `in-progress`, the Command Center must NOT emit duplicate `/implement` commands; instead, it outputs a standby notification awaiting worker completion:
      `> ⏳ Standby: All active frontier tickets are currently in-progress. Awaiting worker completion before calculating downstream unblocked tickets.`
  - **Multi-Frontier Handoff [DASH-02]**: Format the Command Center chat handoff recommendations as minimal, copy-pasteable 1-line execution commands using the explicit ticket path for ALL unblocked frontier tickets (e.g., `/implement .scratch/<feature-slug>/issues/01-<title>.md`). Emitting explicit relative paths is mandatory to prevent ticket collisions when multiple Command Center sessions or feature tracks are concurrently open in `.scratch/`. (Shorthand `/implement 01` is retained solely as a backward-compatible single-track fallback). If multiple frontier tickets are unblocked, emit the 1-line command for each active frontier ticket simultaneously so the developer can launch parallel worker sessions immediately.
  - **Strict Prohibition on Multi-Line Prompt Blocks in Chat**: Explicitly prohibit printing multi-line prompt blocks with redundant Context, Seam, Verification, or Guardrails lines in chat. Downstream `/implement` autonomously ingests all execution metadata from ticket key-values.
  - Instruct the developer to open a fresh conversation tab (Worker Session) for isolated TDD execution of any frontier ticket.
  - **The Report-Back Loop & Session Anchor Resolution ([ANCH-01], [STATE-01])**: Worker sessions read `.scratch/<feature-slug>/session.json` to inspect feature state, keeping individual ticket definitions completely decoupled from ephemeral session IDs. When transitioning between SDLC phases, the Command Center updates `activePhase`, `fixLoopCount`, and `reviewedCommits` in `.scratch/<feature-slug>/session.json` immediately on disk ([STATE-01]). Explicitly instruct the developer that they may also return to this Command Center session once ticket(s) are completed to report progress (e.g., *"tickets 01 and 02 completed"*). This session will update the DAG state and provide the next 1-line handoff command(s) for newly unblocked frontier tickets (or the Structured Session Brief for `/code-review` when all tickets are finished).
  - **Macro Phase Synchronization ([SYNC-01])**: The Command Center decouples micro-level ticket resolution on disk (`Status: resolved`) from macro-level feature phase progression (`implementation` $\to$ `code-review` $\to$ `security-audit` $\to$ `pr`). Individual ticket markdown files in `.scratch/<feature-slug>/issues/*.md` remain locked at `Status: resolved` without mass status mutations or resetting across downstream review phases, while the Command Center exclusively updates `activePhase` in `.scratch/<feature-slug>/session.json` to coordinate phase progression ([SYNC-01]).
  - **Command Center Autonomous Reaction, On-Disk Task Dashboard Refresh & Lean Chat Handoff ([REACT-01], [REACT-02], [REFRESH-01], [REFRESH-02], [BRIEF-01], [SUMM-01], [SUMM-02])**:
    - **In-Place On-Disk Task Graph Refresh upon Operator Input ([REACT-01], [REFRESH-01], [BAN-01])**:
      - Whenever the user or worker indicates ticket completion, or when an operator returns to the Command Center session tab after executing a ticket in a worker session and provides input (or sends an update message/prompt), the Command Center agent MUST immediately autonomously re-scan `.scratch/<feature-slug>/task-graph.md` and `.scratch/<feature-slug>/issues/` on disk via `rescan_and_refresh_dashboard` ([REFRESH-01]).
      - The agent updates `.scratch/<feature-slug>/task-graph.md` directly on the workspace filesystem in-place with zero Brain UI Artifact mirroring ([REFRESH-01], [BAN-01]).
      - The refreshed on-disk task graph immediately reflects newly resolved tickets, updated active stage progress, and recalculated unblocked frontier tickets ([REFRESH-01]).
    - **In-Place Task Dashboard Update ([REACT-01])**: Updates the Task Dashboard file (`task-graph.md`) in place via `rescan_and_refresh_dashboard` (or `python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>`):
      - Marks the completed ticket as `✅ resolved` with its verified commit SHA in the status progress table.
      - Updates the active frontier list and active stage indicators.
      - Recalculates the active unblocked frontier tickets based on resolved blockers.
    - **Dynamic Frontier Handoff & Lean 3-Line Summary Protocol ([REACT-02], [REFRESH-02], [BRIEF-01], [SUMM-01], [SUMM-02])**:
      - Recalculates unblocked active frontier tickets from the refreshed on-disk state ([REFRESH-02]).
      - Emits the standardized Lean 3-Line Summary handoff directly in chat ([SUMM-01]):
        ```markdown
        📊 **Progress**: `X/N resolved` *(Phase: <Phase Name>)*
        🎯 **Active Frontier**: `/implement .scratch/<slug>/issues/<NN>-<name>.md`
        📁 **Task Graph**: [`.scratch/<slug>/task-graph.md`](file:///path/to/.scratch/<slug>/task-graph.md)
        ```
      - If unblocked active frontier tickets exist, emits copy-pasteable 1-line execution commands (`/implement <ticket-path>`) for all active frontier tickets simultaneously ([DASH-02], [REFRESH-02]).
      - If all active frontier tickets are currently in-progress, emits the standby notification awaiting worker completion:
        `> ⏳ Standby: All active frontier tickets are currently in-progress. Awaiting worker completion before calculating downstream unblocked tickets.` ([DASH-03], [REFRESH-02]).
      - **Strict Prohibition on Transcript Diagram Dumps ([SUMM-02])**: Chat handoff and reaction outputs are strictly prohibited from dumping raw Markdown status progress tables or Mermaid graph code blocks into chat transcripts. All visual diagrams and status tables reside exclusively within `.scratch/<feature-slug>/task-graph.md` ([SUMM-02]).
      - If all tickets in the task DAG have `Status: resolved`, updates `.scratch/<feature-slug>/task-graph.md` on disk to reflect Phase 4 as `✅ completed` and Phase 5 (`Two-Axis Code Review`) as `🟡 in-progress`, transitions `activePhase: "code-review"` in `.scratch/<feature-slug>/session.json` immediately on disk ([STATE-01], [REFRESH-02]), renders a completion milestone celebration (100% complete), and generates a complete Structured Session Brief for `/code-review` ([BRIEF-01], [REFRESH-02]):
        - Includes target spec line references (`Spec: docs/specs/...#Lxx-Lyy`), delta spec path (`Delta: .scratch/<feature-slug>/spec.md`), reviewed commit SHAs with branch name (`Commits: <sha1> <sha2> (branch: <branch>)`), architectural seams (`Seam: <seam>`), and terminal reporting directives (`Reporting: ./scripts/report-phase.sh code-review <verdict> --summary "<summary>" (conclude with Recommend-and-Stop)`), directing the subagent or operator to conclude turn with Recommend-and-Stop without ConnectRPC signaling.
        - Strictly prohibits emitting a bare 1-line command without context pointers ([BRIEF-01]).
        - Example Structured Session Brief block rendered in chat:
          ````markdown
          /code-review
          Spec:       docs/specs/<domain>/spec.md#Lxx-Lyy
          Delta:      .scratch/<feature-slug>/spec.md
          Commits:    <sha1> <sha2> (branch: <branch-name>)
          Seam:       <path/to/seam.md#Section>
          Reporting:  ./scripts/report-phase.sh code-review <verdict> --summary "<summary>" (conclude with Recommend-and-Stop)

          ```
          CODE_REVIEW_RESULT
          verdict: PASS | FAIL
          axis_standards: PASS | FAIL
          axis_spec: PASS | FAIL
          findings: <bulleted summary or "none">
          commits_reviewed: <sha1> <sha2>
          ```
          ````

  - **Phase Routing State Machine & Dual-Domain Security Audit Gate ([ROUTE-01], [BRIEF-02], [ROUTE-03], [ROUTE-04])**:
    - **Inbound Verdict Signal Ingestion & Explicit Manual Override ([ROUTE-04])**:
      When the Command Center receives an evaluation report or inspects results from `./scripts/report-phase.sh`, the Command Center parses the `verdict:` field (`PASS` or `FAIL`).
      If the inbound review payload specifies `audit_required: true` OR the Command Center is invoked with `--audit` or `--force-audit`, Trigger H evaluation unconditionally sets `trigger_matched = True` regardless of pattern matching.
    - **Dual-Domain Attack Surface Matrix Evaluation ([ROUTE-01])**:
      On `verdict: PASS`, the Command Center evaluates the committed diff against the Dual-Domain Attack Surface Matrix:
      - **Domain A (Web & Application Endpoints)**: `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or files declaring `'use server'`.
      - **Domain B (CLI, Tooling & Platform Infrastructure)**: Shell scripts (`scripts/**/*.sh`), internal execution scripts (`scripts/internal/**/*.py`), process execution helpers (`subprocess`, `os.system`), SQLite database queries (`sqlite3`), and lifecycle hooks (`hooks.json`, `hooks/**/*.sh`).
    - **Security Decision Audit Trail ([ROUTE-03])**:
      The Command Center outputs an explicit single-line log blockquote to chat during post-code-review phase routing, declaring whether the security audit phase was activated or bypassed along with exact file matches or clean evaluation reason, eliminating silent phase jumps:
      - Bypassed: `> 🛡️ Security Gate: Bypassed (0 attack surface files detected in diff). Advancing directly to /pr.`
      - Activated: `> 🛡️ Security Gate: Trigger H Activated (Attack surfaces detected: <file-list>). Advancing to /security-audit.`
    - **Deterministic Phase Routing ([ROUTE-01])**:
      - **Attack Surface Modified or Override $\to$ Security Audit**: If any modified files match Domain A or Domain B, or manual override is active, the Command Center transitions `activePhase: "security-audit"` in `.scratch/<feature-slug>/session.json` immediately on disk, and generates a Structured Session Brief for `/security-audit` ([BRIEF-02]).
      - **No Attack Surface Modified $\to$ PR**: If modified files are strictly confined to non-attack surfaces (documentation, living specs, ADRs, glossary, skills, or pure test files), the Command Center transitions `activePhase: "pr"` in `.scratch/<feature-slug>/session.json` immediately on disk, and generates a Structured Session Brief for `/pr` ([ROUTE-01]).
    - **Ultra-Lean Security Audit Command Generation ([BRIEF-02], [LEAN-EVAL-01])**:
      Per ADR 0047, the Command Center strictly emits a minimal, copy-pasteable 1-line execution command enclosed in a 4-backtick bash block, barring multi-line narrative boilerplate and schema dump blocks:
      ````markdown
      ````bash
      /security-audit --fix
      ````
      ````

  - **Automated Fix Loop & Fallback Verdict Parser ([ROUTE-02], [FIX-01])**:
    - **Fallback Verdict Signal Parsing ([ROUTE-02])**:
      - When an inbound review or audit signal deviates from standard key-value formatting (e.g. non-standard markdown or dictionary keys), the Command Center executes a regex fallback scanner to identify `PASS` or `FAIL` tokens.
      - If the verdict remains unresolved after fallback scanning (e.g. pending status or ambiguous text), the Command Center presents the raw report to the human operator for 1-click confirmation (`[Confirm PASS]` or `[Confirm FAIL]`) without crashing the session.
    - **Automated Fix Brief Synthesis on Failure ([FIX-01])**:
      - When an inbound review or audit signal reports `verdict: FAIL` (or if either review axis reports `FAIL`), the Command Center increments `fixLoopCount` in `.scratch/<feature-slug>/session.json` and updates `activePhase: "fix"` immediately on disk.
      - Synthesizes a structured Fix Brief containing review findings formatted as Given/When/Then acceptance criteria, the failing commit SHA, the target architectural seam, and terminal completion directives enforcing Recommend-and-Stop without ConnectRPC signaling.
      - Emits a minimal 1-line handoff command for a fresh worker session in a 4-backtick bash block per ADR 0047:
        ````markdown
        ````bash
        /implement fix
        ````
        ````

  - **Fix Loop Circuit Breaker Escalation ([FIX-02])**:
    - **Threshold Evaluation**:
      - The Command Center tracks `fixLoopCount` per evaluation phase in `.scratch/<feature-slug>/session.json`.
      - When an inbound review or audit signal reports `verdict: FAIL`, the Command Center evaluates the circuit breaker threshold (`max_loops = 2`).
      - If `fixLoopCount <= 2`, automated fix loop dispatch proceeds normally, generating a targeted Fix Brief and 1-line `/implement fix` handoff command ([FIX-01]).
      - If `fixLoopCount > 2` (i.e. 3 or more attempts) for the same evaluation phase, the Command Center trips the circuit breaker:
        - Halts automated fix loop dispatch, strictly prohibiting emitting `/implement fix` or `/implement <NN>` commands.
        - Transitions `activePhase: "escalation"` in `.scratch/<feature-slug>/session.json` immediately on disk.
        - Emits a high-priority diagnostic alert in chat requesting operator intervention:
          ```markdown
          > [!CAUTION] Circuit Breaker Tripped: Maximum Fix Loops Exceeded
          > 
          > Automated fix loop dispatch has been halted after reaching <count> fix attempts (threshold: 2).
          > Continuous failure detected during evaluation phase: `<failing-phase>`.
          > 
          > **Diagnostic Summary**:
          > - Phase: `<failing-phase>`
          > - Fix Loop Count: <count> (max allowed: 2)
          > - Failing Commits: `<failing-commits>`
          > - Findings: <findings>
          > 
          > Operator intervention is required. Please inspect the workspace, resolve the underlying regression or test flakiness, and manually re-trigger `/code-review` or `/implement`.
          ```

  - **PR Phase Handoff & Ultra-Lean Command Generation (`build_pr_brief`, [ROUTE-01], [LEAN-EVAL-01])**:
    - **Final Quality Gate Resolution**:
      - When all post-implementation quality gates pass (either code review PASS without attack surface modifications, or security audit PASS), the Command Center transitions `activePhase: "pr"` in `.scratch/<feature-slug>/session.json` immediately on disk.
    - **Ultra-Lean PR Starter Command Generation (`build_pr_brief`)**:
      - Per ADR 0047, the Command Center strictly emits a minimal, copy-pasteable 1-line execution command enclosed in a 4-backtick bash block, barring multi-line narrative prompts, verification summary transcript echo, and schema dumps:
        ````markdown
        ````bash
        /pr
        ````
        ````

- **Dual-Engine Multi-Ticket DAG Routing Matrix ([DUAL-ENG-01], [DUAL-ENG-02], [EDGE-DUAL-ENG-01])**:
  - **Frontier Size `1`** (Single Ticket) $\rightarrow$ Route to `/implement <ticket-path>` (1-turn `invoke_subagent` micro-swarm).
  - **Parallel Multi-Ticket Wave (`>= 2` orthogonal tickets)** $\rightarrow$ Route to **Native `/swarm` (`workspace: "share"`)** as the **primary engine** for parallel waves, providing isolated Git worktrees per `@author`, live Swarm UI observability, dynamic model switching, and sibling fault isolation (preserving Lazy Verifier Activation `[SWARM-COMP-01]`: no Turn 1 `swarm{action: "add"}` for `@verifier` wasting ~16,000 tokens; 1 `@verifier` per 2–4 `@author` workers).
  - **Standalone Sidebar Tabs / Shared Working Tree** $\rightarrow$ Route to hardened [`/implement-spawn`](../implement-spawn/SKILL.md) (`agy-matt spawn --feature <slug> --frontier --auto`) with safe default `concurrency=1` (`--allow-shared-tree` opt-in for `> 1`), in-process multi-wave auto-chaining (`--frontier --auto` / `--native-watch`, `--single-wave` opt-in), and `[PROGRESS]` inactivity observability (`stall_timeout=600s`):
    ````markdown
    ```bash
    /implement-spawn --feature <feature-slug> --frontier --auto
    ```
    ````
  - **`run_workflow` (Strictly Read-Only Discovery & Evaluation Fan-Outs)** $\rightarrow$ Scoped solely to read-only research and evaluation fan-outs (e.g., parallel codebase research, 2-axis code review + security audit aggregation). Runtime constraints: workflow agents cannot prompt users for ungranted approvals (calls are denied), and any single failure inside `parallel()` cancels all sibling agents. Mutable multi-ticket implementation waves MUST NOT be routed to `run_workflow`.

