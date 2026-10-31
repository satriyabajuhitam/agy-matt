# ADR 0040: Deterministic Task Graph Initialization & Clustered Subgraph Cockpit

## Status
Accepted

## Context
The Dual-Layer Task Graph Cockpit ([ADR 0033](./0033-dual-layer-task-graph-and-cross-session-synchronization.md)) and its canonical on-disk persistence protocol ([ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md)) established `.scratch/<feature-slug>/task-graph.md` as the physical single source of truth across independent Command Center and Worker sessions.

However, empirical usage across complex feature tracks revealed three persistent structural and ergonomic failure modes:

1. **LLM Free-Text Markdown Drafting & Structural Hallucination in `/to-tickets`**:
   While individual issues are safeguarded by strict templates (`ticket-template-local.md`), the creation of the initial on-disk `task-graph.md` during `/to-tickets` ticket deconstruction was left to free-text LLM generation driven by prose skill instructions. As a result:
   - LLMs routinely hallucinated table column schemas (e.g. inventing `| Phase | Description | Status | Active Tool / Skill | Output Target |` instead of canonical `| # | Phase | Status | Command | Deliverable |`).
   - LLMs literally copied ambiguous instruction headers (such as inventing a forbidden `## Layer 3: Active Frontier & Next Action Handoff` section containing `/implement` code blocks), directly violating the visual-only dashboard invariant (`[DASH-01]`, `[SUMM-02]`) and failing schema validation (`validate_task_graph_schema`).
   - Upstream skill assets lacked a concrete, authoritative `skills/to-tickets/resources/task-graph-template.md` reference file.

2. **Mermaid Visual Clustering Degradation vs CSS Brittleness**:
   Earlier task graphs attempted to color nodes using Mermaid CSS classes (`classDef frontier fill:#0E8A16...`). This proved fragile:
   - Automated regex updates during ticket claiming and resolution caused class stacking syntax errors (e.g., `T01:::frontier:::resolved`), breaking diagram parsing (`[ERR-DASH-01]`).
   - Hardcoded hex colors caused severe contrast and readability failures when developers toggled between Light and Dark IDE themes.
   To prevent regex corruption, ADR 0033 adopted flat plaintext label suffixes (`(Resolved)`, `(Frontier)`). While mutation-safe, this eliminated visual state distinction: large DAGs with 10+ tickets became monotonous walls of identical rectangular nodes lacking visual clustering.

3. **Absence of Topological Cycle & Deadlock Detection**:
   When decomposing complex specifications into tracer bullets with intricate blocking dependencies, LLMs can inadvertently introduce circular blocking edges (e.g., Ticket 02 blocked by Ticket 03, and Ticket 03 blocked by Ticket 02) or references to non-existent blocker IDs. In the absence of an automated topological sort gate, circular dependencies create permanent deadlocks in the DAG frontier, halting autonomous multi-agent execution.

---

## Decision

We formally decide to establish the **Deterministic Task Graph Initialization Protocol** and the **Clustered Subgraph Cockpit**:

```mermaid
flowchart TD
    subgraph Deconstruction["Phase 3: /to-tickets Deconstruction"]
        SPEC["spec.md"] --> WRITE_ISSUES["1. LLM Writes Tickets to Disk<br/>.scratch/<slug>/issues/*.md"]
        WRITE_ISSUES --> CLI_INIT["2. Mandatory CLI Scaffolding<br/>python3 scripts/internal/resolve_ticket.py<br/>--render-dashboard .scratch/<slug>"]
    end

    subgraph DeterministicEngine["Python Scaffolding Engine (resolve_ticket.py)"]
        CLI_INIT --> SCAN["3. Scan issues/*.md Frontmatter"]
        SCAN --> TOPO_GATE["4. Topological DAG Integrity Gate<br/>Kahn's Algorithm (Cycle & Deadlock Check)"]
        TOPO_GATE -->|Cycle Detected| REJECT["[ERR-DAG-CYCLE] Exit 1<br/>Reject & Require Blocker Fix"]
        TOPO_GATE -->|Acyclic Valid| PARTITION["5. Partition Tickets into Semantic Clusters<br/>S_RESOLVED, S_IN_PROGRESS, S_FRONTIER, S_BLOCKED"]
        PARTITION --> RENDER["6. Deterministic Dual-Layer Cockpit Render<br/>Layer 1 Lifecycle + Clustered Subgraph DAG + Table"]
        RENDER --> ATOMIC_WRITE["7. Atomic Write to Disk<br/>.scratch/<slug>/task-graph.md"]
    end

    subgraph DownstreamLifecycle["Phase 4: Ticket Claim & Resolution"]
        ATOMIC_WRITE --> CLAIM["scripts/claim-ticket.sh <id><br/>Migrates node to S_IN_PROGRESS"]
        CLAIM --> RESOLVE["scripts/resolve-ticket.sh <id> <sha><br/>Migrates node to S_RESOLVED & updates Frontier"]
    end
```

### 1. Mandatory Deterministic CLI Task Graph Scaffolding
- LLM agents executing `/to-tickets` are **strictly prohibited from synthesizing `task-graph.md` via free-text markdown drafting**.
- Once issue files are written to `.scratch/<feature-slug>/issues/`, the agent MUST invoke the deterministic CLI runner:
  ```bash
  python3 scripts/internal/resolve_ticket.py --render-dashboard .scratch/<feature-slug>
  ```
- The Python engine scans ticket frontmatter directly from disk, computes dependencies, and writes a guaranteed 100% schema-compliant `task-graph.md`.
- We author `skills/to-tickets/resources/task-graph-template.md` as the authoritative on-disk contract and remove contradictory "Layer 3" instructions from [`skills/to-tickets/SKILL.md`](file:///srv/agy-workspaces/booster/agy-matt/skills/to-tickets/SKILL.md).

### 2. Clustered Subgraph Cockpit in Mermaid (`graph TD`)
Instead of fragile CSS `classDef` rules or flat unclustered graphs, the engine groups ticket nodes into native Mermaid **`subgraph`** visual clusters:

```mermaid
graph TD
  subgraph S_RESOLVED["✅ Completed & Verified"]
    T01["01: Core Architecture Validator (Resolved)"]
    T02["02: Three-Stage Ephemeral Pipeline (Resolved)"]
  end

  subgraph S_IN_PROGRESS["🟡 In Progress"]
    T03["03: Adversarial Cross-Critique & Synthesis (In Progress)"]
  end

  subgraph S_FRONTIER["🎯 Active Frontier (Ready to Start)"]
    T04["04: Architecture Workspace Contract (Frontier)"]
    T05["05: Dual Execution Scopes & Scoping (Frontier)"]
  end

  subgraph S_BLOCKED["⏳ Blocked (Waiting Dependencies)"]
    T06["06: Caller Blast Radius Scanner"]
    T07["07: Four-Tier Double-Verification Gate"]
    T08["08: Downstream Phase Routing"]
  end

  T01 --> T02
  T02 --> T03
  T01 --> T04
  T02 --> T05
  T03 --> T06
  T04 --> T07
  T06 --> T07
  T05 --> T08
  T07 --> T08
```

- **Visual Clarity Across Themes**: Supported natively by Mermaid in all Light and Dark IDE themes with clean container borders and background shading without hex color clashes.
- **Dynamic Node Migration**: As tickets transition (`ready-for-agent` $\to$ `in-progress` $\to$ `resolved`), the CLI migrates node declarations between subgraphs deterministically. Empty subgraphs contain clean comment markers (`%% None`).
- **Plaintext Redundancy**: Node labels retain explicit plaintext suffixes `(Resolved)`, `(In Progress)`, `(Frontier)` for complete clarity when viewed in terminal pagers or raw git diffs.

### 3. Topological DAG Integrity Gate (Kahn's Algorithm)
- Before writing `task-graph.md`, `resolve_ticket.py` executes topological sort validation on the parsed ticket graph.
- If circular dependencies (`T02 --> T03 --> T02`) or self-blocking edges are detected:
  - The CLI aborts with exit code 1:
    `[ERR-DAG-CYCLE] Deadlock detected: Circular dependency detected involving ticket(s): 02, 03. Please resolve blockers.`
  - Prevents committing or activating deadlocked task graphs.

### 4. Seamless In-Place Upgrade on Next Rescan
- When `resolve_ticket.py --render-dashboard` or `--recover-dashboard` is executed on legacy task graphs containing flat Mermaid DAGs, the parser automatically upgrades the diagram to the Clustered Subgraph format without data loss or resetting verified commit SHAs.

---

## Consequences

### Positive
- **Zero Structural Hallucination**: Eliminates 100% of LLM table schema drift and accidental `/implement` code block injections into task graph artifacts.
- **Superior Ergonomics & Visual Contrast**: Developers immediately see ticket states grouped into intuitive visual containers in IDE Markdown previews without CSS color crashes.
- **Deadlock Immunity**: Circular blocking edges are caught immediately at ticket generation time rather than during worker execution.
- **Deterministic Maintenance**: All mutations (claiming, resolving, dashboard healing) are managed by tested Python routines.

### Negative / Trade-Offs
- The Python script `resolve_ticket.py` must maintain topological sorting logic and subgraph partitioning routines.
- Ticket claiming (`claim-ticket.sh`) and resolution (`resolve-ticket.sh`) regex parsers must support migrating node declarations across Mermaid `subgraph` blocks.
