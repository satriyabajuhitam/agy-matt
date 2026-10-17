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
4. **Phase Boundary Transition (Report-Back Hygiene)**:
   - Update the ticket status in the tracker to `resolved` / close issue.
   - Output a clean completion summary (verified criteria, test command results, commit SHA).
   - **Report-Back Instruction**: Advise the developer to return to the **Command Center session** (the original `/to-tickets` conversation) to report completion and receive the next unblocked ticket prompt or code-review handoff:
     > *"✅ Ticket `<NN>` completed and verified. Return to your Command Center session (`/to-tickets`) and report: `Ticket <NN> completed` to proceed."*
   - **No Downstream Prompt Generation**: Do NOT attempt to generate downstream ticket prompts or `/code-review` prompts from within this worker session. This preserves worker context window hygiene and ensures all subsequent prompts are synthesized by the Command Center agent holding complete architectural inception context.

