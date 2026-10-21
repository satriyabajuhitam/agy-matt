---
name: implement
description: >-
  Execute and deliver a piece of work based on an assigned ticket, specification, or settled plan.
  Drives test-driven development (TDD) at verified seams, enforces regular compiler checks,
  runs two-axis code review, and commits verifiable work to the branch. Use when executing an
  assigned ticket, single-ticket task, or settled implementation slice with strict TDD.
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
4. **Empirical Gate Pre-Flight**: Confirm that all technical, behavioral, and structural forks in the ticket are settled by runnable proof or verified specifications. Under the **Empirical Question Classification Invariant**, never interrupt the operator via `ask_question` for observable technical choices; resolve empirical ambiguities autonomously through spike tests, `/prototype`, or direct code inspection.
5. **Dead-Code & Prune Verification (`[PRUNE]` / `[SUBTRACT]` Tickets)**: When executing a ticket designated with `[PRUNE]` or `[SUBTRACT]`:
   - Strictly scope changes to eliminating dead code, unreferenced exports, obsolete wrapper functions, and unused dependencies. Do NOT introduce new feature logic or speculative abstractions.
   - Verify dead code elimination: check that deleted exports, obsolete symbols, or pruned imports have zero active call sites across the codebase (`grep` or symbol references).
   - Prune obsolete or dead tests associated with deleted legacy wrappers, preserving test coverage for remaining active behavior.
   - Enforce the **Reduced Baseline Invariant**: verify that `tsc --noEmit` reports 0 errors and the existing test suite passes with 100% green exit code on the cleaner, reduced baseline before concluding the ticket.

### Step 2: Drive TDD at the Seam
1. Apply the [TDD Skill](../tdd/SKILL.md) at the pre-agreed architectural seam.
2. **Given/When/Then Scenario Binding (Red Phase)**: When implementing requirements backed by Living or Delta Specifications containing BDD scenarios (`#### Scenario: [TAG-ID] <Scenario Name>`):
   - Bind Given/When/Then scenarios directly to public seam test assertions during the TDD Red phase.
   - **GIVEN**: Translates into test preconditions, fixtures, or state setup at the public seam.
   - **WHEN**: Translates into the public seam operation, function invocation, or endpoint request.
   - **THEN** (and **AND**): Translates directly into observable public seam assertions (returned values, state changes, emitted events, or raised errors).
   - **Anti-Invention Invariant**: Worker subagents are strictly prohibited from inventing arbitrary or unaligned test cases when Given/When/Then scenarios are provided in the ticket or specification. Every scenario tagged in the ticket MUST map 1:1 to an automated behavior test.
3. Write a minimal, failing behavior-level test first (**Red**) bound to the scenario.
4. Write the minimal implementation to pass (**Green**).
5. Refactor for ergonomics, strict typing, and deep modularity (**Refactor**).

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

---

## Common Rationalizations

When executing assigned tickets, models and agents frequently rationalize shortcuts that compromise system integrity. Recognize these rationalizations and reject them:

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"I'll use `as any` temporarily to unblock implementation and fix types later."* | **Zero tolerance on `any`.** Temporary `any` annotations are forgotten debt. Use `unknown` with runtime type narrowing, schema parsing, or generic constraints immediately. |
| *"The plan in the spec is sub-optimal; I should redesign the architecture now."* | **The plan is sealed.** `/implement` exists to deliver settled decisions. Reopening architectural debates mid-ticket destabilizes multi-ticket DAG execution. Deliver the agreed seam or report a blocker. |
| *"Running compiler checks after every change is slow; I'll run `tsc` at the end."* | **Compound error cascade.** Delaying compiler checks accumulates compounding type mismatches that become exponentially harder to isolate. Check types frequently (`tsc --noEmit`). |
| *"This ticket is minor, so we can skip the two-axis code review."* | **Every commit requires review.** Two-axis review ensures both Standards and Spec conformance. Unreviewed changes silently introduce code smells and scope drift. |
| *"I don't need to run the full test suite since my new test passes."* | **Cross-module regression risk.** Local green does not guarantee global green. Always verify the full test suite before committing changes to the branch. |
| *"I should ask the operator which API return shape or component style they prefer before writing code."* | **Empirical Question Gate.** Strictly prohibited from using `ask_question` for observable technical forks. Resolve empirical ambiguity through rapid prototyping (`/prototype`), test spikes, or benchmarks. Reserve user questioning solely for genuine business/product preferences. |
| *"I can just leave obsolete wrappers and dead code in place while adding new module layers to save time."* | **Subtract-Before-Add Invariant.** Never pile new abstractions over dead code. When executing a `[PRUNE]` or refactoring ticket, eliminating unreferenced exports and obsolete wrappers first prevents cognitive bloat, eliminates downstream confusion, and ensures a clean, verifiable baseline. |
| *"I can invent my own unit test cases rather than binding directly to the Given/When/Then scenarios in the spec."* | **Direct Scenario Binding.** Specification scenarios represent negotiated behavioral contracts. Inventing disconnected unit tests leaves public seam guarantees unverified and causes spec drift. Bind each scenario 1:1 to a failing behavior test first. |

---

## Red Flags

Halt implementation immediately if any of these red flags are detected:

- Introducing `any`, double-casting (`as unknown as T`), or blind assertions to silence the TypeScript compiler.
- Unilaterally altering settled schemas, domain terms, or architectural patterns defined in `spec.md` or `GLOSSARY.md`.
- Failing to bind Given/When/Then specification scenarios into TDD Red-phase tests at the public seam, or inventing arbitrary disconnected test cases.
- Staging code without executing both the focused test command and the full project verification suite.
- Committing code while `tsc --noEmit` reports diagnostic warnings or compiler errors.
- Attempting to stage files inside `.scratch/` (ephemeral local state must remain git-ignored).
- Generating downstream ticket prompts or continuing to subsequent tickets from within an isolated worker session.
- Invoking `ask_question` for technical, behavioral, or performance decisions that could be resolved empirically through prototyping or test execution.
- Introducing new abstractions, feature logic, or speculative wrappers during a `[PRUNE]` or `[SUBTRACT]` ticket before achieving a verified, green reduced baseline.

