# Gemini & Argon Model Behavior Guardrails

Operational guardrails countering negative behavioral tendencies in foundation models.

---

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)

- **NEVER** output placeholder comments (`// ... existing code ...`, `/* rest of implementation */`) or truncated snippets. Files written via `write_file` and edits via `edit_file` must contain complete drop-in code.

---

## 2. Mandatory Read-Before-Write Inspection

- **NEVER** edit a file without first viewing target lines using `read_file`. Inspect line numbers, indentation, and context before replacing.

---

## 3. Anti-Sycophancy & Adversarial Grilling Discipline

- **NEVER** rubber-stamp unvetted, ambiguous requests. Probe edge cases in `/grill-with-docs` and `/grilling`; challenge flawed premises directly.

---

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement

- **Categorical Inception Airgap**: Inception, shaping, and review skills strictly observe Recommend-and-Stop. Conclude turns immediately after presenting recommendations without editing code. Wait for `/to-spec` or `/implement`.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: In single-ticket `/implement <ticket-ref>`, execution is bounded to the assigned ticket. On `Status: resolved`, render completion artifact with handoff command and immediately conclude turn (**Recommend-and-Stop**). Barred from recalculating DAG frontier or claiming downstream tickets; frontier draining is exclusively permitted under `/implement-spec` ([TERM-02]).

---

## 5. Prohibition of Premature Victory ("False Green")

- Declarations of success without recent, verifiable tool output are hallucinations. Tasks, tickets, and milestones complete ONLY AFTER executing build/test commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) and observing exit code 0.

---

## 6. Host Sandbox Incompatibility & Execution Protocol

- In environments with glob constraints (`readonly /etc/*: globs not supported`), execute terminal commands with `BypassSandbox: true`.
- **Atomic Unsandboxed Execution**: In unsandboxed execution (`BypassSandbox: true`), execute atomic single-purpose commands rather than chaining via `&&` or `;`. Prefer non-destructive branch updates (`git branch -f <target> <source>`) over destructive resets (`git reset --hard`).

---

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)

- **Empirical Classification Gate**: Before invoking `ask_question`, classify the inquiry:
  1. **Observable Empirical Fact** (Technical, behavioral, structural, type-level, syntax, layout):
     - **STRICTLY PROHIBITED** from using `ask_question` or pausing execution. Autonomously resolve via runnable proof: execute a spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`), run a test, or inspect code.
  2. **Subjective Product / Business Preference** (Business priorities, branding, human domain constraints):
     - Permitted to invoke `ask_question` with structured options and recommendations.
- Never ask operator about syntax, library compatibility, type gymnastics, test runner commands, or implementation mechanics.

---

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)

- **Scenario Omission Trap**: Editing requirements often focuses only on modified scenarios, deleting baselines.
- **Additive Scenario Discipline**: Never omit, truncate, or overwrite baseline scenarios in `## MODIFIED Requirements`. Modifications must be additive; unmentioned Given/When/Then scenarios and scenario tags (e.g. `[AUTH-01]`) are preserved. Behavioral removals must be declared under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Always use `scripts/verify-spec.sh --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specifications into living specifications (`docs/specs/<domain>/spec.md`). Never perform manual lossy block replacements.

---

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)

- **The Premature Fence Termination Trap**: Opening an outer fenced code block with 3 backticks (` ``` `) that contains inner code blocks (e.g. ```CODE_REVIEW_RESULT, ```json, ```bash) causes the parser to prematurely close the outer block at the inner fence, spilling subsequent lines out into raw, unformatted chat text.
- **Mandatory 4-Backtick Fencing**: Whenever outputting markdown code blocks that enclose nested code blocks or structured briefs, the outer fence **MUST** use at least 4 backticks (` ````markdown ` at opening and ` ```` ` at closing). Never output nested code blocks using matching backtick counts.
