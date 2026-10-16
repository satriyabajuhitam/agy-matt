# Design It Twice

When exploring alternative interface designs for a deepening candidate, execute the **Design It Twice** pattern. Based on John Ousterhout's principle: *your first design idea is rarely your best*.

This pattern leverages parallel Antigravity subagents (`invoke_subagent`) to independently explore contrasting architectural trade-offs simultaneously.

---

## The 3-Step Execution Workflow

```mermaid
flowchart TD
    FRAME["Step 1: Frame the Problem Space<br/>(Constraints, dependency category, grounding sketch)"] --> SPAWN["Step 2: Dispatch Parallel Subagent Swarm<br/>(3+ radically different design briefs via invoke_subagent)"]
    SPAWN --> SA1["Subagent 1: Minimalist<br/>(1-3 entry points, max leverage)"]
    SPAWN --> SA2["Subagent 2: Extensible<br/>(Fluent builder / plugin points)"]
    SPAWN --> SA3["Subagent 3: Common-Path<br/>(Zero-config for 90% of callers)"]
    SA1 --> COMPARE["Step 3: Present, Contrast & Recommend<br/>(Evaluate Depth, Locality, and Seam Placement)"]
    SA2 --> COMPARE
    SA3 --> COMPARE
    COMPARE --> DECIDE["Interactive Decision Gate via ask_question<br/>(Select winning design or hybrid)"]
```

---

## Step 1: Frame the Problem Space

Before spawning subagents, formulate a concise, user-facing summary of the problem space:
1. **Core Constraints**: Invariants, ordering requirements, performance constraints, and error modes the new interface must satisfy.
2. **Dependency Category**: Classify dependencies according to [DEEPENING.md](DEEPENING.md) (*in-process*, *local-substitutable*, *remote-owned*, or *true external*).
3. **Grounding Code Sketch**: Provide an illustrative code snippet demonstrating the problem space (to ground constraints, not as a concrete proposal).

Share this framing with the developer, then immediately proceed to Step 2 without blocking.

---

## Step 2: Spawn Parallel Subagents

Invoke 3 or more subagents in parallel using `invoke_subagent`. Each subagent receives an independent technical brief with a **radically different design constraint**:

### Subagent Brief Profiles:
- **Agent 1 (Minimalist Interface)**:
  > *"Design an ultra-minimalist interface with 1 to 3 entry points maximum. Maximize leverage per entry point. Hide all internal configuration, state transitions, and coordination behind the seam."*
- **Agent 2 (Extensible / Fluent Architecture)**:
  > *"Design for maximum flexibility and ergonomics. Support composable pipelines, custom middleware hooks, or fluent builders so callers can adapt the module to uncommon use cases without editing internals."*
- **Agent 3 (Common-Path Zero-Config)**:
  > *"Optimize for the most common caller. Make the standard 90% use case a single-function call with zero mandatory configuration. Provide sensible defaults for everything."*
- **Agent 4 (Ports & Adapters - when network/I/O boundaries exist)**:
  > *"Design strictly around Ports and Adapters. Decouple domain logic from I/O transport. Provide an in-memory test adapter and a production transport adapter."*

### Standard Deliverables Required from Each Subagent:
Every subagent must return:
1. **The Interface**: Complete TypeScript types, function signatures, parameters, invariants, ordering constraints, and error modes.
2. **Caller Usage Example**: Code showing how standard call sites use the interface.
3. **Behind the Seam**: What complexity the implementation hides from the caller.
4. **Adapter Strategy**: How dependencies across the seam are satisfied in test vs production.
5. **Trade-offs**: Where leverage is exceptional, and where trade-offs or limitations arise.

---

## Step 3: Present, Contrast & Recommend

Present the candidates sequentially so the developer can absorb each perspective, then synthesize a direct comparison:

### Evaluation Criteria:
1. **Depth**: How much behavior and complexity does the caller get relative to the interface surface they must learn?
2. **Locality**: Do changes, bugs, and invariants concentrate cleanly inside the module, or do they leak into callers?
3. **Seam Placement**: Is the seam positioned at a stable architectural junction, or does it slice across unstable internals?

### Deliver an Opinionated Recommendation:
Do not merely present a cafeteria menu. Provide a firm architectural verdict:
- Name the design that offers the greatest long-term leverage and testability.
- If elements from different designs complement each other (e.g. Agent 3's zero-config default entry point layered over Agent 1's deep engine), propose a concrete **hybrid model**.
- Solicit developer approval or adjustments using `ask_question`.
