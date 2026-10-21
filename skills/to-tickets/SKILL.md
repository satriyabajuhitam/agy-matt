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
- **Verification Gate**: Ticket 01 has a strict verification gate: `tsc --noEmit` and the existing test suite must pass with 0 errors on the cleaner, reduced baseline without any new feature logic introduced yet.

### 4. Agent-Ready By Construction
Tickets produced by `/to-tickets` are already fully specified and tagged with `ready-for-agent`. **Never run `/triage` on them**—triage is reserved exclusively for raw incoming bug reports and external requests.

### 5. The Zero-Click Push Invariant
- **No Confirmation Round-Trips**: Never ask *"Would you like me to generate the starter prompt?"* or require opt-in permission before displaying executable commands.
- **Immediate Actionability**: Automatically output self-contained, copy-pasteable ready-to-run starter prompts for all unblocked frontier tickets in both the conversation response and the DAG markdown artifact.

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
2. Explicitly declare **`Blocked by`** dependencies for each ticket (downstream feature tickets are blocked by `[PRUNE]`).
3. Identify **The Frontier**: Tickets with no blockers (or whose blockers are already resolved). These are immediately executable.

### Step 3: Interactive Validation via Antigravity Artifacts
1. **Render DAG Visualization & Full-Graph Starter Prompts**:
   Create a markdown artifact containing an interactive Mermaid DAG diagram (`graph TD`) mapping all tickets, dependencies, and highlighting the active frontier:
   ```mermaid
   graph TD
     T01["01: [PRUNE] Eliminate Legacy Wrappers (Frontier)"] --> T02["02: New Core Engine Slice"]
     T01 --> T03["03: Secondary Feature Slice"]
     T02 --> T04["04: End-to-End Integration"]
     T03 --> T04
   ```
   **Zero-Click Push Invariant**: Beneath the Mermaid diagram, render the **Ready-to-Run Starter Prompt** block for **EVERY ticket in the task graph (01 through N)**. This equips the Command Center session with all execution prompts upfront, authored with complete architectural inception context.
2. **Review Granularity**:
   Confirm with the user using `ask_question` or prompt review:
   - Is the granularity right? (Neither too coarse nor too micro).
   - Are the blocking edges minimal and accurate?

### Step 4: Publish to Configured Tracker
Consult `docs/agents/issue-tracker.md`:

#### A. Local Markdown Tracker (`.scratch/`)
Write each ticket as a separate file under `.scratch/<feature-slug>/issues/<NN>-<slug>.md` (numbered from `01` in dependency order):
- Follow [Local Ticket Template](./resources/ticket-template-local.md).
- *Never combine tickets into a single monolithic file.*

#### B. GitHub Issues
Publish each ticket as an issue using the `gh` CLI:
- Follow [GitHub Ticket Template](./resources/ticket-template-github.md).
- Link as a sub-issue of the parent spec issue (`gh issue create --parent <parent-number> ...`).
- Set blocking dependencies (`gh api repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by ...`).
- Tag with `ready-for-agent`.

### Step 5: Handoff to Implementation & The Report-Back Loop
Enforce the **Zero-Click Push Invariant** by outputting the ready-to-run starter prompts directly in chat at the end of your response, so the developer can immediately copy-paste them without prompting:

- **Single-agent execution (Worker Sessions)**:
  - Output the fenced starter prompts for the tickets on the active frontier (and provide the full set in the artifact).
  - Instruct the developer to open a fresh conversation tab (Worker Session) for isolated TDD execution.
  - **The Report-Back Loop**: Explicitly instruct the developer to return to this Command Center session once ticket(s) are completed to report progress (e.g. *"tickets 01 and 02 completed"*). This session will update the DAG state and provide the next handoff prompt (such as `/code-review` when all tickets are finished).

- **Parallel multi-agent execution (Swarm)** $\rightarrow$ Output the fenced starter prompt for [`/implement-spec`](../implement-spec/SKILL.md):
  ````markdown
  ```markdown
  /implement-spec .scratch/<feature-slug>/spec.md
  Tracker: .scratch/<feature-slug>/issues/
  Mode: Parallel Worktree Swarm (Git worktree 'share')
  Verification: <Deterministic Test / Typecheck Command>
  ```
  ````

