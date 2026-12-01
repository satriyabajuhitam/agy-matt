---
name: tdd
description: >-
  Test-driven development engine driving the red-green-refactor loop. Enforces vertical slicing,
  testing strictly at public seams, empirical test failure verification, and integration with
  Antigravity lifecycle hooks. Use when driving the red-green-refactor loop, writing behavior tests
  before code, or verifying seams.
---

# Test-Driven Development (Antigravity Edition)

TDD is the fundamental **red → green execution loop** that powers both single-ticket implementation (`/implement`) and multi-ticket DAG orchestration (`/implement-spawn` / native `/swarm`).

This skill guarantees that every test written is an enduring behavioral contract rather than a fragile snapshot of internal implementation details.

---

## Core Invariants

### 1. Test Only at Agreed Seams
A **seam** is the public boundary where observable behavior is verified without reaching inside. Tests live strictly at public interfaces, never against internal private methods or hidden data structures.
- Before writing tests, propose and agree upon the seams using the [Seam Proposal Template](resources/seam-proposal-template.md).
- If the interface shape, modularity, or adapter layer is ambiguous, consult `codebase-design` terminology before writing tests.

### 2. Red Before Green (Empirical Verification)
Write the failing test first, then run the test runner via `run_command`.
- You MUST verify that the test **actually fails for the intended reason** (e.g. assertion mismatch or missing method).
- A test that fails due to a compilation typo, broken import, or syntax error is NOT a valid red test.

### 3. Vertical Slices (Never Horizontal Slicing)
- **Anti-Pattern**: Writing 10 tests up front, then attempting to make all 10 pass simultaneously.
- **Rule**: Work in tight tracer-bullet vertical slices: **One seam → One test → Minimal implementation → Green**. Each slice incorporates what was learned in the previous cycle.

### 4. Refactoring is NOT Part of the Red-Green Loop
**Do not refactor adjacent code or restructure modules while inside the red-green loop.**
- The red-green loop has one single objective: make the failing test pass cleanly.
- Refactoring, eliminating Fowler code smells, and modular deepening belong strictly to the audit phase in [`/code-review`](../code-review/SKILL.md).

### 5. Dual-Layer Polyglot Verification
Every green cycle requires two verified checks matched to the repository's ecosystem:
1. **Behavioral assertions**: Targeted test runner passes (`npx vitest run <file>`, `python3 -m unittest <file>` / `pytest <file>`, `go test ./...`, or `cargo test`).
2. **Static / Compiler proof**: Static analyzer passes with 0 errors (`npx tsc --noEmit`, `python3 -m mypy --strict`, `go vet ./...`, or `cargo check`).

---

## The TDD Execution Loop

```mermaid
flowchart TD
    S0["Phase 0: Seam Agreement<br/>(Confirm public interface & boundaries)"] --> S1["Phase 1: Red Slice<br/>(Write 1 behavioral test)"]
    S1 --> S2["Run Test Suite<br/>(Verify failure matches expected reason)"]
    S2 --> S3["Phase 2: Green Slice<br/>(Minimal production code to pass)"]
    S3 --> S4["Run Test & Static Checks<br/>(Verify test passes & tsc/mypy/go vet/cargo check succeeds)"]
    S4 --> COND{"More slices in ticket?"}
    COND -- Yes --> S1
    COND -- No --> S5["Phase 3: Hand-off to /code-review<br/>(Audit smells & refactor)"]
```

---

## Detailed Phases

### Phase 0: Seam Agreement
1. Read `GLOSSARY.md` (if present) to align test names and domain terms with the ubiquitous language.
2. Inspect any applicable ADRs in `docs/adr/`.
3. Present the proposed seams to the user or record them in the ticket:
   - What is the public boundary under test?
   - What critical user journeys or failure modes does it catch?
   - What does it deliberately miss (delegated to integration/e2e)?
   - See [Seam Proposal Template](resources/seam-proposal-template.md).

### Phase 1: The Red Slice
1. Create or open the test file adjacent to the implementation or in `tests/`.
2. Write a single behavioral test verifying the interface:
   - Focus on WHAT the system does, not HOW.
   - Use known literals or independent specifications for expected values.
   - **Type-Safe Fixtures**: When testing domain models or composite entities, import type-safe factory functions from `tests/factories/` (generated via [`/scenario`](../scenario/SKILL.md)) to compose deterministic, strongly-typed fixtures (`buildUser()`, `createScenario()`) instead of hand-crafting brittle object literals or using blind type assertions.
3. Run the targeted test command via `run_command`:
   ```bash
   # TypeScript / Python / Go / Rust examples:
   npx vitest run path/to/target.test.ts || python3 -m unittest tests/test_target.py -v || go test ./... || cargo test <test_name>
   ```
4. **Examine the error output**:
   - Ensure the failure is an assertion failure (e.g., `Expected: "confirmed", Received: undefined`).
   - If it failed due to a missing import or syntax error, fix the test setup until it fails purely on logic.

### Phase 2: The Green Slice
1. Write the **minimal code** necessary to satisfy the test:
   - Do NOT add anticipatory configuration, extra helper flags, or unrequested parameters.
   - Implement the direct logic required by the assertion.
2. Re-run the targeted test runner and ecosystem static/compiler check:
   ```bash
   # TypeScript: npx vitest run path/to/target.test.ts && npx tsc --noEmit
   # Python:     python3 -m unittest tests/test_target.py -v && python3 -m mypy --strict src/
   # Go:         go test ./... && go vet ./...
   # Rust:       cargo test <test_name> && cargo check
   ```
3. Confirm both pass with exit code `0`.

### Phase 3: Loop Repeat or Hand-Off
- If the ticket or acceptance criteria has remaining behaviors: move to the next vertical slice (Phase 1).
- If all behaviors for the ticket are implemented and passing:
  - Stop making code modifications.
  - Run the full repository verification cascade (`./scripts/verify-plugin-integrity.sh`, `./scripts/verify-build.sh`, `.agents/matt-gate.json`, or `npm test && npx tsc --noEmit` / `python3 -m unittest && python3 -m mypy` / `go test ./... && go vet ./...` / `cargo test && cargo check`).
  - Hand off to [`/code-review`](../code-review/SKILL.md) to evaluate code smells, architectural alignment, and spec fidelity.

---

## Common Rationalizations

Autonomous agents and developers often rationalize taking shortcuts during the TDD cycle. Recognize these rationalizations and adhere strictly to the empirical protocol:

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"This feature is too simple to need a test first."* | **No feature is too simple.** If the feature is simple, writing the behavioral test takes under 30 seconds. Skipping TDD on "simple" code is the #1 origin of silent regressions. |
| *"I'll write the implementation first, then add tests to verify it works."* | **Strict prohibition.** Tests written after implementation are inherently biased to pass and reflect the concrete implementation rather than verifying public seam behavioral contracts. |
| *"I know what the code should do, so I don't need to see it fail red."* | **False green hazard.** A test that has never been observed failing cannot prove that the implementation is what made it pass. Seeing empirical red with expected failure reason is non-negotiable. |
| *"Writing tests first slows down initial feature velocity."* | **Empirical inversion.** Writing tests first eliminates hours of interactive manual debugging, prevents context drift, and provides an immediate automated regression shield for subagents. |
| *"I can mock this internal helper to test the logic faster."* | **Mocking internals is broken.** Mocking internal details binds tests to ephemeral implementation structure. Test strictly at public seams through observable outputs. |

---

## Red Flags

If any of the following patterns appear during a TDD cycle, pause execution immediately and reset to the Red phase:

- Writing production code before observing a failing test command in the terminal.
- A test failure caused by syntax errors, broken imports, or missing dependencies rather than expected behavioral assertion failure.
- Creating multiple tests simultaneously (horizontal slicing) instead of driving one seam per vertical tracer-bullet cycle.
- Modifying test assertions to match incorrect implementation output instead of fixing production logic.
- Mocking private functions, internal helpers, or database schema rows directly instead of exercising the public module interface.
- Declaring victory without executing the test runner command and verifying an exit code of `0`.

---

## Anti-Patterns to Avoid

| Anti-Pattern | Description | Antidote |
| :--- | :--- | :--- |
| **Implementation-Coupled** | Mocking internal collaborators, testing private methods, or checking database rows directly. | Test only through the public API. If internal refactoring breaks the test without behavior changing, the test was coupled. |
| **Tautological Assertions** | Computing the expected value with the same logic used in the implementation (e.g., `expect(add(a,b)).toBe(a+b)`). | Expected values must come from an independent source of truth (hardcoded literals, spec fixtures, known-good examples). |
| **Horizontal Slicing** | Authoring all tests first before writing any implementation. | Write one test, make it green, then write the next test based on the actual concrete surface. |
| **Mid-Loop Refactoring** | Getting distracted redesigning module architecture while fixing a test. | Keep implementation minimal. Let `/code-review` guide deliberate refactoring. |

---

## Supporting References & Resources

- [Good vs Bad Tests Guide](references/tests.md): Concrete examples comparing integration-style public tests against implementation-detail tests.
- [Mocking Guidelines](references/mocking.md): System boundary definitions, Dependency Injection patterns, and SDK-style interfaces.
- [Seam Proposal Template](resources/seam-proposal-template.md): Reusable markdown structure for proposing and recording testing seams.
- [Type-Safe Scenario Fixtures (`/scenario`)](../scenario/SKILL.md): Type-safe in-memory and database seeder factory generator.
