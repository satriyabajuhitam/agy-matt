# Architectural Principles & Deep Module Standards

These rules enforce deep modularity, domain terminology consistency, and architectural stability across all workflows within the `agy-matt` plugin.

---

## 1. Deep Modules Over Shallow Sprawl

- **The Core Metric**: A module's value is the ratio of the complexity it hides to the complexity of its interface.
- **Deep Modules (The Goal)**:
  - Offer a simple, compact, intuitive public interface.
  - Encapsulate substantial logic, validation, persistence, or data transformations behind that simple interface.
  - Shields consumers from internal mechanics, reducing cognitive load across the entire codebase.
- **Shallow Modules (The Anti-Pattern)**:
  - Avoid proliferating tiny 1-line helper functions across multiple files whose interfaces are as complex as their implementations.
  - Avoid passthrough classes or wrapper functions that merely forward arguments without adding leverage or safety.

---

## 2. The Deletion Test

- **Architecture Health Metric**: A well-designed feature must pass the Deletion Test.
- **The Invariant**: You should be able to cleanly delete a feature by removing its dedicated module directory and removing 1 to 2 integration call sites (e.g., a router mount or event listener), with zero lingering dead code or cascading compilation breakage across unrelated modules.
- **Dependency Cleanliness**: Respect the 4 dependency categories (Foundational, Domain Logic, Application Services, Edge Adapters). Higher-level modules depend on lower-level abstractions, never the reverse.

---

## 3. The 3-Tier Knowledge Hierarchy (Glossary, ADR, Living Specs)

The repository organizes architectural and behavioral knowledge into three authoritative tiers:

### Tier 1: Canonical Vocabulary (`GLOSSARY.md`)
- **Ubiquitous Language**: Strictly observe terms recorded in `GLOSSARY.md`. Do not invent ad-hoc synonyms or alter settled domain concepts.

### Tier 2: Architectural Decision Records (`docs/adr/`)
- **ADR Respect**: Architectural decisions stored in `docs/adr/` represent historical consensus and engineering constraints.
  - Never contradict or subvert an accepted ADR without explicitly alerting the user.
  - Evaluate significant new architectural forks against the 3 mandatory ADR gates:
    1. *Reversibility Gate*: Is this a one-way door decision?
    2. *Blast Radius Gate*: How many modules does this decision impact?
    3. *Precedent Gate*: Does this set a conflicting precedent for other modules?

### Tier 3: Living System Specifications (`docs/specs/<domain>/spec.md`)
- **Permanent Behavioral Contracts**: Living specifications in `docs/specs/<domain>/spec.md` constitute the permanent, executable behavioral contracts of the system. Every requirement is bound to explicit Given/When/Then scenarios defining observable behavior at public seams.
- **The Immutability Invariant**: Agents and developers MUST treat existing living specifications as binding behavioral contracts. You may NEVER silently alter, ignore, or delete existing requirements or scenarios without an explicit Delta Specification.
- **Delta Specification Mandate**:
  - Any modification, addition, or removal of domain behavior requires an explicit Delta Specification (`# Spec Delta:` in `.scratch/<feature-slug>/spec.md`).
  - New behavior must be declared in `## ADDED Requirements`.
  - Changed behavior must be declared in `## MODIFIED Requirements` (protected by Additive Scenario Merging; unmentioned baseline scenarios remain intact).
  - Deprecated behavior must be declared in `## REMOVED Requirements` (triggering Ticket 01 `[PRUNE]`).
- **No Transient Spec Loss**: Specifications must never remain stranded in ephemeral scratch directories (`.scratch/`); they must be reconciled into `docs/specs/<domain>/spec.md` via `./scripts/verify-spec.sh --reconcile` and committed to version control during `/pr`.

---

## 4. Operational Invariant: Never Reopen Settled Plans

- **The Boundary Rule**: When entering `/implement`, `/implement-spawn`, or native `/swarm`, the planning and design phases are sealed.
- **Strict Execution Discipline**:
  - Do NOT re-interview the user regarding alternative architectures.
  - Do NOT unilaterally rewrite the schema, switch libraries, or propose alternative frameworks during ticket execution.
  - Transform the agreed specification into clean, tested, committed code. If a genuine blocker arises, stop execution and present a concise blocker notice.

---

## 5. Operational Invariant: Never Implement During Design

- **The Forward Invariant**: Just as `/implement` must never reopen settled plans backwards, Shaping, Grilling, and Specification skills (`/grill-with-docs`, `/grilling`, `/wayfinder`, `/to-spec`) must NEVER jump forward into code modifications.
- **Strict Inception Airgap**:
  - The implementation phase is sealed shut during design and interview sessions.
  - Do NOT create or edit production source files, scripts, or test suites.
  - Only the explicit invocation of `/implement`, `/implement-spawn`, or native `/swarm` by the user unseals the implementation phase under strict TDD discipline.

---

## 6. Physical Seam Mutual Exclusion Invariant ([SEAM-MUTEX-01])

- **Resource Contention Awareness**: DAG task graphs must evaluate physical file contention across candidate tickets.
- **The Same-File Frontier Ban**: Two or more tickets declaring the same physical source file path in their `**Seam:**` metadata MUST NEVER occupy the active unblocked frontier simultaneously.
- **Mandatory Serialization**: If multiple tickets modify the same source file, downstream tickets MUST declare explicit `Blocked by:` dependencies on upstream tickets, serializing execution to prevent working tree thrashing, test pollution, and `.git/index.lock` collisions. Parallel worker execution is strictly reserved for orthogonal, distinct file seams.


