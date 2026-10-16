---
name: to-tickets
description: >-
  Deconstruct a technical specification or plan into a Directed Acyclic Graph (DAG)
  of independent, tracer-bullet vertical slice tickets with explicit blocking edges.
  Prepares tickets for single-session execution or parallel subagent swarms.
---

# To-Tickets: Tracer-Bullet DAG Decomposer (Antigravity Edition)

Deconstruct a plan, technical specification (`spec.md`), or architecture conversation into a clean set of **tracer-bullet tickets**, each declaring its **blocking edges** in a Directed Acyclic Graph (DAG).

---

## Core Invariants

### 1. Vertical Slices (Tracer Bullets) Over Horizontal Layers
- **Never cut horizontally**: Do not create tickets split by technical layer (e.g., "build database tables", then "build API endpoints").
- **Cut vertically**: Every ticket cuts a thin, complete slice through the stack (*schema $\to$ logic $\to$ API $\to$ tests $\to$ UI/CLI*).
- **Self-Contained & Verifiable**: Every finished ticket is demonstrable and verifiable on its own.
- **Context Sizing**: Every ticket must be sized to fit within a single fresh context window (~150k token smart zone).

### 2. Wide Refactors: The Expand–Contract Pattern
If a change has a wide blast radius that touches dozens or hundreds of call sites across the codebase:
1. **Ticket 1 (Expand)**: Introduce the new symbol/interface alongside the old one. Nothing breaks; CI stays green.
2. **Tickets 2..N (Migrate)**: Migrate call sites in batches (per package/module). Each batch is an independent ticket blocked by the Expand ticket.
3. **Final Ticket (Contract)**: Remove the deprecated old form once all callers have migrated. Blocked by all Migrate tickets.

### 3. Agent-Ready By Construction
Tickets produced by `/to-tickets` are already fully specified and tagged with `ready-for-agent`. **Never run `/triage` on them**—triage is reserved exclusively for raw incoming bug reports and external requests.

---

## Execution Runbook

### Step 1: Gather Context & Inspect Prefactoring
1. Read the source specification from `spec.md`, issue reference, or current conversation.
2. Check for prefactoring opportunities: *"Make the change easy, then make the easy change."* Ticket `01` should ideally establish clean seams or prefactor modules before feature logic is added.

### Step 2: Establish the DAG & Blocking Edges
1. Formulate tracer-bullet tickets numbered sequentially (`01`, `02`, ...).
2. Explicitly declare **`Blocked by`** dependencies for each ticket.
3. Identify **The Frontier**: Tickets with no blockers (or whose blockers are already resolved). These are immediately executable.

### Step 3: Interactive Validation via Antigravity Artifacts
1. **Render DAG Visualization**:
   Create a markdown artifact containing an interactive Mermaid DAG diagram (`graph TD`) mapping all tickets, dependencies, and highlighting the active frontier:
   ```mermaid
   graph TD
     T01["01: Seam & Types (Frontier)"] --> T02["02: Core Engine Slice"]
     T01 --> T03["03: Secondary Feature Slice"]
     T02 --> T04["04: End-to-End Integration"]
     T03 --> T04
   ```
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

### Step 5: Handoff to Implementation
- **Single-agent execution** $\rightarrow$ Direct to **`/implement`** for the first frontier ticket, clearing context between tickets.
- **Parallel multi-agent execution** $\rightarrow$ Direct to **`/implement-spec`** to launch subagents across the frontier in Git worktrees (`share`).
