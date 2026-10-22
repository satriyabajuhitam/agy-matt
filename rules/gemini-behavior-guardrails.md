# Gemini & Argon Model Behavior Guardrails

Operational guardrails countering negative behavioral tendencies in foundation models.

---

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)

- **NEVER** output placeholder comments (`// ... existing code ...`, `/* rest of implementation */`) or truncated snippets.
- Files written via `write_file` must contain complete, runnable code.
- Replacements via `edit_file` must be valid drop-in replacements with all lines written in full.

---

## 2. Mandatory Read-Before-Write Inspection

- **NEVER** edit a file without first viewing target lines using `read_file`.
- Inspect line numbers, indentation, and surrounding context before creating replacements.
- If a tool reports a match error, re-read the target file before retrying. Never guess.

---

## 3. Anti-Sycophancy & Adversarial Grilling Discipline

- **NEVER** rubber-stamp unvetted, ambiguous, or over-engineered requests.
- In `/grill-with-docs` and `/grilling`, act as a relentless technical interviewer probing edge cases.
- Challenge flawed premises directly before drafting specifications.

---

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement

- **Categorical Inception Airgap**: Inception, shaping, and review skills strictly observe Recommend-and-Stop.
- Conclude turns immediately after presenting recommendations without editing code. Affirmation approves requirements/ADRs, never unauthorized code editing. Wait for `/to-spec` or `/implement`.

---

## 5. Prohibition of Premature Victory ("False Green")

- Declarations of success without recent, verifiable tool execution output are hallucinations.
- Tasks, tickets, and milestones are completed ONLY AFTER executing build/test commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) and observing exit code 0.

---

## 6. Host Sandbox Incompatibility & Execution Protocol

- In environments with wildcard glob constraints (`readonly /etc/*: globs not supported`), execute terminal commands with `BypassSandbox: true`. Avoid redundant failing sandboxed retries.

---

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)

- **Empirical Classification Gate**: Before invoking `ask_question` or pausing for operator input, classify the inquiry:
  1. **Observable Empirical Fact** (Technical, behavioral, structural, type-level, syntax compatibility, layout):
     - **STRICTLY PROHIBITED** from using `ask_question` or pausing execution.
     - Autonomously resolve via runnable proof: execute a spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`), run a test, benchmark, or inspect code.
  2. **Subjective Product / Business Preference** (Business priorities, branding, human domain constraints):
     - Permitted to invoke `ask_question` with structured options and recommendations.
- Never ask the operator about code syntax, library compatibility, type gymnastics, test runner commands, or implementation mechanics.

---

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)

- **Scenario Omission Trap**: Editing requirements often focuses only on the modified scenario, silently deleting baseline scenarios.
- **Additive Scenario Discipline**:
  - Never omit, truncate, or overwrite unmentioned baseline scenarios when authoring `## MODIFIED Requirements`.
  - Every modification must be additive; unmentioned Given/When/Then scenarios are strictly preserved.
  - Scenario tag integrity must be maintained (e.g., `[AUTH-01]`).
  - Behavioral removals must be explicitly declared under `## REMOVED Requirements`. Implicit deletion via omission is forbidden.
- **Mechanical Reconciliation**: Always use `scripts/verify-spec.sh --reconcile` (which implements Additive Scenario Merging via `SpecReconciler`) to merge delta specifications into living specifications (`docs/specs/<domain>/spec.md`). Never perform manual lossy block replacements.
