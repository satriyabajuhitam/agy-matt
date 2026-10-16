# Test-Driven Development & Empirical Verification Standards

These rules enforce strict empirical verification and the canonical Red-Green-Refactor loop across all implementation tasks within the `agy-matt` plugin.

---

## 1. The Red-Green-Refactor Invariant

- **No Production Code Without a Failing Test**: Never write, modify, or extend production code before a focused behavior test exists that fails for the expected reason.
- **The Three Immutable Phases**:
  1. **Red**: Write a minimal, readable behavior test exercising the ticket's criteria at an architectural seam. Run the test runner in the terminal and verify that it fails.
  2. **Green**: Write the simplest, cleanest implementation code required to turn the failing test green.
  3. **Refactor**: Clean up the implementation. Eliminate duplication, deepen module boundaries, tighten types, and confirm all tests continue to pass.

---

## 2. Test at the Highest Architectural Seam

- **Observable Behavior Over Implementation Details**: Assert on what the module or system *does* through its public API, not *how* it does it internally.
- **Strict Ban on Mocking Internals**: Never mock internal helper functions, private variables, or private methods. Mocking internal details ties tests to implementation mechanics and prevents fearless refactoring.
- **Where Mocking is Legitimate**: Only stub or mock boundaries to external third-party network services, cloud APIs, or non-deterministic OS dependencies.

---

## 3. Terminal Output as Ground Truth

- **Empirical Execution Invariant**: Mental simulations and assumed behavior are strictly forbidden as proof. You may never conclude a ticket by saying *"This should now work"*.
- **The Proof Contract**:
  - A test is only proven passing when the test runner command outputs a green exit status in the terminal.
  - Type safety is only proven when `tsc --noEmit` exits with status code 0.
  - If a test fails, do not guess: read the exact stack trace, locate the failing line, and inspect the actual vs. expected mismatch.

---

## 4. Tight Feedback Loops for Bug Fixes

When investigating bugs, regressions, or flaky failures (as in `/diagnosing-bugs`):
1. **Red-Capable Signal First**: Before hypothesizing fixes or modifying source code, establish a single deterministic command (e.g., `npm test -- path/to/repro.test.ts`) that reliably reproduces the failure.
2. **Regression Test Lock**: Every bug fix must leave behind a permanent, automated regression test ensuring the bug can never silently return.
