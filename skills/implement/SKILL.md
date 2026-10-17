---
name: implement
description: >-
  Execute and deliver a piece of work based on an assigned ticket, specification, or settled plan.
  Drives test-driven development (TDD) at verified seams, enforces regular compiler checks,
  runs two-axis code review, and commits verifiable work to the branch.
---

# Implement: The Execution Engine (Antigravity Edition)

Execute and deliver the work described in a ticket, specification, or conversation.

> **Operational Invariant: Never Reopen the Plan**
> When `/implement` is invoked, the planning phase is sealed. Do not interview the user, reopen settled architecture decisions, or propose alternative designs. Turn the upstream requirements into clean, committed, verified code.

---

## When to Reach for `/implement`

| Work State | Action |
| :--- | :--- |
| **A ticket on the issue tracker** | **Run `/implement <ticket_ref>` (one ticket per session, `/clear` between tickets)** |
| A spec whose build spans multiple sessions | Run `/to-tickets` first, then `/implement` per ticket |
| A spec or plan that fits in a single session | Run `/implement` directly against the spec |
| Unsettled idea or fuzzy requirements | Run `/grill-with-docs` first |
| Need a test-first slice without a full spec | Run `/tdd` directly |
| Code already written, needs quality audit | Run `/code-review` directly |

---

## The 5-Step Execution Loop

```mermaid
flowchart TD
    S1["1. Read Ticket / Spec & Establish Seams"] --> S2["2. Drive /tdd (Red-Green-Refactor)"]
    S2 --> S3["3. Continuous Compiler & Type Checks (tsc)"]
    S3 --> S4["4. Full Test Suite Verification (Green)"]
    S4 --> S5["5. Two-Axis /code-review & Git Commit"]
```

### Step 1: Ingest Ticket & Confirm Seam
1. Read the ticket from the issue tracker (`docs/agents/issue-tracker.md`) or spec.
2. State the ticket title and acceptance criteria explicitly before modifying any file.
3. Verify that you are working on the intended branch (`git branch --show-current`).

### Step 2: Drive TDD at the Seam
1. Apply the [TDD Skill](../tdd/SKILL.md) at the pre-agreed architectural seam.
2. Write a minimal, failing behavior-level test first (**Red**).
3. Write the minimal implementation to pass (**Green**).
4. Refactor for ergonomics, strict typing, and deep modularity (**Refactor**).

### Step 3: Regular Typechecking & Fast Feedback
- Run `tsc --noEmit` regularly throughout implementation.
- Run the single focused test file continuously during edits.
- *Strict Rule*: Do not suppress compiler errors using `any` or blind `as` casts. Use narrowing or schema validation.

### Step 4: Verification Gate
Before declaring the implementation complete:
1. Run the project's full test suite once (`npm test`, `vitest run`, etc.).
2. You can execute `./scripts/verify-build.sh` if provided to verify typechecking and tests deterministically.
3. Every test must pass and the compiler must report 0 errors.

### Step 5: Code Review & Commit
1. Execute `/code-review` to inspect the staged diff along two axes:
   - **Standards Axis**: Matt Pocock TypeScript standards, anti-`any`, clean seams.
   - **Spec Axis**: 100% conformance with ticket acceptance criteria.
2. Render the [Completion Artifact](./resources/completion-artifact-template.md) for the user.
3. Commit the changes to the current branch:
   ```bash
   git commit -m "feat(<scope>): <concise description of verified slice>"
   ```
   *Note*: `.scratch/` is intentionally git-ignored for local issue tracking and scratch work; do not attempt to stage `.scratch/` files. Only stage tracked repository code, tests, and configurations.
4. **Phase Boundary Transition (Zero-Click Push)**:
   - Update the ticket status in the tracker to `resolved` / close issue.
   - **Next Frontier Ticket Handoff**: If more tickets remain in the spec/feature DAG, identify the newly unblocked ticket on the active frontier and output its **Ready-to-Run Starter Prompt**:
     ````markdown
     ```markdown
     /implement .scratch/<feature-slug>/issues/<NN>-<slug>.md
     Context: .scratch/<feature-slug>/spec.md#Lxx-Lyy
     Seam: <Target Public Architectural Seam>
     Verification: <Deterministic Test / Typecheck Command>
     Guardrails: Follow TDD Red-Green-Refactor, zero any, preserve settled architecture, no lazy truncation.
     ```
     ````
     Advise the user to clear the context (`/clear`) to start the next unblocked ticket on the frontier with a fresh, sharp context window.
   - **Final Spec Completion Handoff**: If all tickets in the spec/feature are now resolved, output the ready-to-run starter prompt for [`/code-review`](../code-review/SKILL.md):
     ````markdown
     ```markdown
     /code-review <base-ref> --spec .scratch/<feature-slug>/spec.md
     Branch: <current-branch>
     Context: Spec User Stories at .scratch/<feature-slug>/spec.md
     Instructions:
     1. Audit Axis A (Standards against Fowler smells & Total TypeScript rigor).
     2. Audit Axis B (Spec Conformance against User Stories US1-USNN).
     3. Report findings side-by-side without blending verdicts.
     ```
     ````
     Instruct the user to clear context (`/clear`) or open a new conversation tab to run the review in an unpolluted context.
