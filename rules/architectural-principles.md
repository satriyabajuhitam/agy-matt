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

## 3. Domain Vocabulary & Architectural Decisions (ADR)

- **Ubiquitous Language**: Strictly observe terms recorded in `GLOSSARY.md`. Do not invent ad-hoc synonyms or alter settled domain concepts.
- **ADR Respect**: Architectural decisions stored in `docs/adr/` represent historical consensus and engineering constraints.
  - Never contradict or subvert an accepted ADR without explicitly alerting the user.
  - Evaluate significant new architectural forks against the 3 mandatory ADR gates:
    1. *Reversibility Gate*: Is this a one-way door decision?
    2. *Blast Radius Gate*: How many modules does this decision impact?
    3. *Precedent Gate*: Does this set a conflicting precedent for other modules?

---

## 4. Operational Invariant: Never Reopen Settled Plans

- **The Boundary Rule**: When entering `/implement` or `/implement-spec`, the planning and design phases are sealed.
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
  - Only the explicit invocation of `/implement` or `/implement-spec` by the user unseals the implementation phase under strict TDD discipline.

