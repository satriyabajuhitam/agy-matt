# ADR 0034: Two-Stage Ephemeral Spec Swarm, Physical Seam Verification & Adversarial Scenario Quota

## Status
Accepted

## Context
Technical specification authoring under the `/to-spec` skill is a critical gateway in the SDLC Main Flow (`/grill-with-docs` $\to$ `/to-spec` $\to$ `/to-tickets`). However, single-session monolithic specification synthesis suffers from four compounding architectural vulnerabilities:

1. **Happy-Path Specification Bias**:
   Language models instinctively generate positive-outcome Given/When/Then scenarios (nominal inputs, successful database writes, clean 200 OK responses), systematically neglecting error scenarios, schema validation rejections, network timeouts, partial failure states, and concurrency races. Downstream TDD workers subsequently build fragile systems lacking resilience against real-world edge cases.
2. **Hallucinated Testing Seams**:
   When synthesizing specifications from conversational context alone without active codebase inspection, agents frequently hallucinate testing boundaries—referencing non-existent source files, unexported internal functions, or unsupported test runners. Downstream workers on `/implement` are then forced to compromise architectural contracts or refactor mid-flight.
3. **Primary Session Context Bloat**:
   Synthesizing and reviewing a complete multi-requirement specification directly in the primary conversation thread pollutes the context window with thousands of tokens of markdown tables and scenario text, triggering premature Antigravity auto-compaction and memory loss during subsequent ticket decomposition.
4. **Silent Scenario Loss in Brownfield Specifications**:
   When modifying existing living system specifications (`docs/specs/<domain>/spec.md`) via `--delta`, single-turn synthesis frequently omits baseline scenarios or silently rewrites established requirements, violating the Anti-Scenario-Loss Invariant.

To eliminate these vulnerabilities, we adapt the Three-Tier Ephemeral Swarm and Adversarial Improvement paradigms established in [ADR 0031](./0031-three-tier-swarm-and-ephemeral-context-hygiene.md) and [ADR 0032](./0032-evaluation-phase-resilience-and-ephemeral-remediation.md) directly into the specification synthesis lifecycle.

---

## Decision

We formally decide to establish the **Two-Stage Ephemeral Spec Swarm**, **Physical Seam Verification Protocol**, and **Adversarial Scenario Quota** within `/to-spec`:

```mermaid
flowchart TD
    Coord["Pipeline Coordinator (Primary Session)<br/>- Zero Monolithic Authoring Invariant<br/>- Preserves Lean Context Window (< 15k tokens)"]

    Coord -->|Stage 1: invoke_subagent| Drafter["Stage 1: Spec Drafter Worker (TypeName: 'self')<br/>- Workspace: inherit<br/>- Synthesizes initial draft to disk (.scratch/<slug>/spec.md)<br/>- Aligned with GLOSSARY.md & ADRs"]

    Drafter -->|Draft Spec on Disk & Handoff Summary| Coord

    Coord -->|Stage 2: invoke_subagent (NEW CONTEXT)| Auditor["Stage 2: Adversarial Spec Auditor (TypeName: 'self')<br/>- Pristine Context Window (Three-Tag Contract)<br/>- Mandatory Physical Seam Inspection via read_file<br/>- In-Place Injection of Adversarial Scenario Quota<br/>- Mechanical Baseline Diff Check (--delta)"]

    Auditor -->|Enriched Spec on Disk & Audit Report| Coord

    Coord --> Gate["Double-Verification Gate<br/>- verify-spec.sh --validate <spec> --strict<br/>- Seam File Existence Check<br/>- Bounded Output (<= 15 lines in chat)"]

    Gate --> Sync["Task Graph Cockpit Sync<br/>- Mark Phase 2 as completed in task-graph.md<br/>- Recommend /to-tickets & Stop"]
```

### 1. Two-Stage Ephemeral Spec Swarm Topology
- **Pipeline Coordinator Exclusivity**: The primary session acts strictly as the Pipeline Coordinator. Inline authoring of multi-requirement specifications directly in the primary session is prohibited.
- **Stage 1 (Spec Drafter Worker)**:
  - Dispatched via `invoke_subagent` (`TypeName: "self"`, `Role: "Spec Drafter"`, `Workspace: "inherit"`).
  - Translates conversational agreements, `GLOSSARY.md`, and relevant `docs/adr/` records into an initial specification draft written directly to `.scratch/<feature-slug>/spec.md`.
  - Reports completion with a concise markdown summary (total requirements, proposed seams, and initial scenario count).
- **Stage 2 (Adversarial Spec Auditor)**:
  - Dispatched via `invoke_subagent` (`TypeName: "self"`, `Role: "Adversarial Spec Auditor"`, `Workspace: "inherit"`) with a **pristine context window** (zero prior conversational tokens).
  - Receives state via the **Three-Tag Worker Handoff Contract** (`<original_task>`, `<prior_attempt>`, `<instructions>`).
  - Executes active adversarial red-teaming directly against the draft on disk.

### 2. Mandatory Physical Testing Seam Verification
- The Stage 2 Auditor **MUST physically inspect referenced source files, exported interfaces, and test configuration files using `read_file`**.
- The auditor must verify:
  1. The target module or entrypoint physically exists or is explicitly declared under a new module contract.
  2. The seam is tested at the highest feasible public boundary (public API, CLI command, or service handler) rather than private internal helpers.
  3. The test runner and environment (e.g. `npm test`, `pytest`, `cargo test`) declared in the specification physically exist in the project configuration.
- Any hallucinated file paths or unexported signatures must be corrected in-place in the specification.

### 3. Adversarial Scenario Quota (Anti-Happy-Path Bias)
- Every requirement in the specification must satisfy the **Adversarial Scenario Quota**:
  - At least one negative error scenario (`[ERR-xx]`) or boundary scenario (`[EDGE-xx]`) per requirement.
  - Across the entire specification, adversarial scenarios must probe at least three risk categories:
    1. *Boundary & Schema Validation Failure*: Malformed payloads, out-of-range parameters, missing required fields.
    2. *External Dependency & IO Failure*: Network timeouts, unhandled promise rejections, disk/database errors.
    3. *State Conflicts & Concurrency*: Idempotency violations, race conditions, expired credentials, or conflicting updates.
- If the Stage 1 draft lacks sufficient negative scenarios, the Stage 2 Auditor **MUST inject them directly into `.scratch/<feature-slug>/spec.md` in-place**.

### 4. Mechanical Baseline Diff Check (Anti-Scenario-Loss Gate)
- For brownfield delta specifications (`--delta`), the Stage 2 Auditor must compare the delta draft against the living system specification (`docs/specs/<domain>/spec.md`).
- The auditor enforces Additive Scenario Discipline: all baseline scenarios not explicitly declared under `## REMOVED Requirements` must remain intact upon reconciliation. If any baseline scenario is missing or silently altered, the auditor restores it in-place.

### 5. Double-Verification Gate & Bounded Output
- Upon receiving completion from the Stage 2 Auditor, the primary Pipeline Coordinator executes the mechanical Double-Verification Gate:
  ```bash
  ./scripts/verify-spec.sh --validate .scratch/<feature-slug>/spec.md --strict
  ```
- **Bounded Verification Output Invariant**: The coordinator strictly limits chat transcript output to $\le 15$ lines, presenting a high-level summary table (requirements, happy vs adversarial scenario count, verified physical seams) while full specification text remains on disk.
- **Task Graph Cockpit Sync**: Updates Layer 1 Phase 2 in `.scratch/<feature-slug>/task-graph.md` to `✅ completed`.
- **Recommend-and-Stop**: Emits copy-pasteable execution command for the next phase (`/to-tickets .scratch/<feature-slug>/spec.md`) and immediately concludes the turn without executing further commands.

### 6. The `--direct` Escape Hatch
- For trivial single-requirement spec updates, minor docstring corrections, or single-scenario amendments, the operator may pass `--direct` (`/to-spec --direct` or `/to-spec --delta <domain> --direct`).
- Under `--direct`, the primary coordinator synthesizes the specification directly in the current session, bypassing subagent spawning, and advances directly to the Double-Verification Gate.

---

## Consequences

### Positive
- **Guaranteed Robustness**: Eliminates happy-path bias by enforcing mandatory negative and boundary scenarios across all requirements.
- **Zero Hallucinated Seams**: Grounded in physical source code inspection before ticket generation, preventing downstream TDD blocking.
- **Context Isolation**: Encapsulates large markdown specification text inside ephemeral worker sessions, keeping the primary coordinator lean (< 15,000 tokens).
- **Living Spec Integrity**: Protects living system specifications from accidental scenario omission during brownfield delta authoring.

### Negative
- **Subagent Latency**: Two-stage subagent dispatch introduces additional turnaround time (~60–90s) for greenfield/multi-requirement specifications (mitigated by the `--direct` escape hatch for trivial updates).
