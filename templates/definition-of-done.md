# Definition of Done (DoD)

A standing, project-wide quality contract that every increment, ticket, and pull request must satisfy before it can be considered complete.

Unlike task-specific acceptance criteria—which answer *"did we build the right thing?"*—the Definition of Done applies universally across every slice of work to answer *"is this engineered to our standard?"*.

---

## Acceptance Criteria vs. Definition of Done

| Dimension | Acceptance Criteria | Definition of Done |
| :--- | :--- | :--- |
| **Scope** | Specific to a single ticket, spec, or user story | Universal across all changes in the repository |
| **Variance** | Unique to each feature or task | Fixed, persistent, and non-negotiable |
| **Question** | *"Did we fulfill this ticket's specific behavior?"* | *"Is this change clean, verified, and ship-ready?"* |
| **Owner** | Defined during `/to-spec` or `/to-tickets` planning | Defined project-wide in this standing contract |
| **Example** | *"User can reset password with signed JWT link"* | *"Tests pass, 0 compiler errors, docs updated"* |

> **Operational Invariant**: A task is only done when **both** its specific acceptance criteria are verified **and** the standing Definition of Done is fully satisfied.

---

## The Standing Checklist by SDLC Phase

### 1. Correctness
- [ ] **Behavioral Verification**: All ticket acceptance criteria are verified at runtime or through deterministic test executions.
- [ ] **Red-Green-Refactor Proof**: New behavior is backed by behavior-level tests that failed prior to implementation and pass cleanly afterwards.
- [ ] **Zero Regressions**: The entire repository test suite passes with exit code 0; existing functionality remains unbroken.
- [ ] **Edge Cases & Error Paths**: Boundary conditions, network timeouts, invalid inputs, and error states are explicitly handled.

### 2. Quality & Maintainability
- [ ] **Self-Documenting Code**: Variable, function, and type names clearly express intent without verbose inline comments explaining *what* the code does.
- [ ] **Total TypeScript Standards**: Zero unconstrained `any`, no blind `as` casts, and type inference is preferred over annotation clutter.
- [ ] **Code Hygiene**: Zero dead code, no commented-out blocks, no temporary `console.log` statements, and no unfinished stubs.
- [ ] **Bounded Blast Radius**: Changes are strictly scoped to the assigned ticket; opportunistic, unrelated refactors are avoided.
- [ ] **Linter & Formatter Conformance**: Linter (`npm run lint`, `eslint`) and formatter checks pass cleanly with 0 errors.

### 3. Integration & Seams
- [ ] **Public Seam Testing**: Tests assert on module public contracts and observable side effects, never on private helper methods or internal state.
- [ ] **Database & Environment**: Migrations, configuration updates, and environment variable requirements (`.env.example`) are synchronized.
- [ ] **Backward Compatibility**: Public APIs, contract schemas, and storage layouts remain compatible with upstream and downstream callers.

### 4. Documentation & Domain Language
- [ ] **Ubiquitous Language**: Terminology adheres strictly to `GLOSSARY.md`; no ad-hoc synonyms or conflicting naming conventions.
- [ ] **Architectural Decision Records**: Significant architectural shifts, new dependency categories, or irreversible trade-offs are documented in `docs/adr/`.
- [ ] **Context Pointers & Runbooks**: Public APIs, CLI commands, and skill runbooks reflect current production state in timeless language.

### 5. Ship-Readiness & Security Gate
- [ ] **Security Defense-in-Depth**: Staged changes satisfy the 5 semantic security vectors (IDOR/tenancy, unauthenticated server actions, schema parsing, mass assignment prevention, client secret leakage).
- [ ] **Rollback Strategy**: High-impact or breaking changes include a documented, low-friction rollback or feature-flag mitigation path.
- [ ] **Observability & Logging**: Critical paths, failure conditions, and state transitions emit structured diagnostic logs.
- [ ] **Review Verification**: The change has passed two-axis review (Standards + Spec) and has received peer approval.

---

## Application by Scope

- **Per Ticket / Micro-Slice**: Verify **Correctness** and **Quality** sections before concluding the turn or committing.
- **Per Feature / Spec**: Verify **Integration** and **Documentation** before merging the integration branch.
- **Per Release / PR**: The complete 5-phase checklist must be cleared before merging to `main` or deploying.

---

## Anti-Rationalization Red Flags

- ❌ *"It's done, I just haven't run the tests yet"* $\to$ Unverified code is never done.
- ❌ *"Tests pass, so we can skip updating documentation"* $\to$ Undocumented contracts cause immediate agent regression.
- ❌ *"I'll add the tests in a follow-up ticket"* $\to$ Violates the Red-Green-Refactor invariant.
- ❌ *"We can relax the lint rule just for this file"* $\to$ Suppressions mask underlying architectural smells.
