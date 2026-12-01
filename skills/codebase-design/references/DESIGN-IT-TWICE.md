# Design It Twice

When exploring alternative interface designs for a deepening candidate, execute the **Design It Twice** pattern. Based on John Ousterhout's principle: *your first design idea is rarely your best*.

This pattern leverages parallel Antigravity subagents (`invoke_subagent`) to independently explore contrasting architectural trade-offs simultaneously.

---

## The 4-Step Execution Workflow

```mermaid
flowchart TD
    FRAME["Step 1: Frame the Problem Space<br/>(Constraints, dependency category, grounding sketch)"] --> SPAWN["Step 2: Dispatch Parallel Subagent Swarm (Pass 1)<br/>(3+ radically different design briefs via invoke_subagent)"]
    SPAWN --> SA1["Subagent 1: Minimalist<br/>(1-3 entry points, max leverage)"]
    SPAWN --> SA2["Subagent 2: Extensible<br/>(Fluent builder / plugin points)"]
    SPAWN --> SA3["Subagent 3: Common-Path<br/>(Zero-config for 90% of callers)"]
    SA1 --> CROSS["Step 3: Adversarial Interrogation Protocol (Pass 2)<br/>(Cross-critique rival proposals via send_message)"]
    SA2 --> CROSS
    SA3 --> CROSS
    CROSS --> COMPARE["Step 4: Synthesize Debate Matrix & Recommend<br/>(Evaluate Depth, Locality, Seam Placement & Trade-offs)"]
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

## Step 2: Spawn Parallel Subagents (Pass 1: Concurrent Generation)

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
1. **The Interface**: Complete typed interfaces/protocols/traits, function signatures, parameters, invariants, ordering constraints, and error modes in the project's primary language (TypeScript, Python, Go, or Rust).
2. **Caller Usage Example**: Code showing how standard call sites use the interface.
3. **Behind the Seam**: What complexity the implementation hides from the caller.
4. **Adapter Strategy**: How dependencies across the seam are satisfied in test vs production.
5. **Trade-offs**: Where leverage is exceptional, and where trade-offs or limitations arise.

---

## Step 3: Adversarial Interrogation Protocol (Pass 2: Cross-Critique)

Do **NOT** present Pass 1 proposals directly to the developer. Single-agent proposals frequently mask edge-case flaws, leak abstraction boundaries, or impose hidden cognitive costs that only a competing perspective will uncover.

Execute the **Adversarial Interrogation Protocol**:
1. When Pass 1 proposals arrive via `send_message`, cross-dispatch each proposal to rival subagent(s).
2. Instruct each subagent to conduct an adversarial review and articulate **2 to 3 concrete technical criticisms** along three vulnerability axes:
   - **Edge-Case Vulnerabilities & Unhandled Failure Modes**: Where does the interface break under unexpected inputs, concurrent mutations, or network failures?
   - **Hidden Cognitive Load & Friction at Call Sites**: Does the abstraction force callers to manage synthetic ceremony, excessive options, or unintuitive parameter shapes?
   - **Leaky Abstractions & Seam Fragility**: Does the design leak implementation details across the seam, violating the Deletion Test or Two-Adapter Law?
3. Require each reviewing subagent to propose a potential **counter-defense or hybrid synthesis** (e.g. how the rival's strength could be incorporated into a unified architecture).

---

## Step 4: Synthesize Debate Matrix, Contrast & Recommend

Collate the independent proposals and adversarial cross-critiques into a structured **Cross-Examination Debate Matrix**:

| Dimension / Criterion | Minimalist (Agent 1) | Extensible (Agent 2) | Common-Path (Agent 3) |
| :--- | :--- | :--- | :--- |
| **Interface Surface** | 1-2 entry points | Fluent builder / Pipeline | 1 function + options |
| **Hidden Complexity** | Maximum | Configurable / Delegated | High (opinionated defaults) |
| **Adversarial Critique** | Rigid when edge cases emerge | Steep cognitive load for basic callers | Leaks when defaults fail |
| **Counter-Defense / Synthesis** | Wrap with convenience helper | Layer on minimalist core | Sits on top of Agent 1 engine |

### Evaluation Criteria:
1. **Depth**: How much behavior and complexity does the caller get relative to the interface surface they must learn?
2. **Locality**: Do changes, bugs, and invariants concentrate cleanly inside the module, or do they leak into callers?
3. **Seam Placement**: Is the seam positioned at a stable architectural junction, or does it slice across unstable internals?

### Deliver an Opinionated Recommendation:
Do not merely present a cafeteria menu. Provide a firm architectural verdict:
- Name the design that offers the greatest long-term leverage and testability.
- If elements from different designs complement each other (e.g. Agent 3's zero-config default entry point layered over Agent 1's deep engine), propose a concrete **hybrid model**.
- Solicit developer approval or adjustments using `ask_question`.
