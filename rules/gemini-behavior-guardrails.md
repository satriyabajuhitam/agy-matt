# Gemini & Argon Model Behavior Guardrails

Operational guardrails countering negative behavioral tendencies.

---

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)

- **NEVER** output placeholder comments (`// ... existing code ...`) or truncated snippets. Edits via `write_file` and `edit_file` must contain complete drop-in code.

---

## 2. Mandatory Read-Before-Write Inspection

- **NEVER** edit a file without first viewing target lines using `read_file`. Inspect line numbers, indentation, and context before replacing.

---

## 3. Anti-Sycophancy & Adversarial Grilling Discipline

- **NEVER** rubber-stamp unvetted requests. Probe edge cases in `/grill-with-docs` and `/grilling`; challenge flawed premises directly.

---

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement

- **Categorical Inception Airgap**: Inception, shaping, and review skills observe Recommend-and-Stop. Conclude turns after recommendations without editing code. Wait for `/to-spec` or `/implement`.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: In single-ticket `/implement <ticket>`, execution is bounded to the ticket. On `Status: resolved`, render completion artifact and conclude turn (**Recommend-and-Stop**). Frontier draining is exclusively permitted under `/implement-spec` ([TERM-02]).
- **Pipeline Coordinator Exclusivity & Coordinator Continuation Mandate**: Receiving `send_message` from a worker subagent (Stage 1 Builder or Stage 2 Active Improvement Worker) is an intermediate milestone, NOT a termination trigger. The primary Pipeline Coordinator is strictly prohibited from concluding its turn upon receiving `send_message`; the coordinator must proceed to execute the Stage 3 Double-Verification Gate and Step 5 `resolve-ticket.sh` directly. Worker subagents are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`; subagents report stage completion without ticket-level resolution status.

---

## 5. Prohibition of Premature Victory ("False Green")

- Declarations of success without verifiable tool output are hallucinations. Milestones complete ONLY AFTER running build/test commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) with exit code 0.

---

## 6. Host Sandbox Incompatibility & Execution Protocol

- In environments with glob constraints (`readonly /etc/*: globs not supported`), execute commands with `BypassSandbox: true`.
- **Atomic Unsandboxed Execution**: In unsandboxed execution (`BypassSandbox: true`), run atomic single-purpose commands. Prefer `git branch -f <target> <source>` over destructive resets (`git reset --hard`).

---

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)

- **Empirical Classification Gate**: Before invoking `ask_question`, classify the inquiry:
  1. **Observable Empirical Fact** (technical, behavioral, types, syntax): **STRICTLY PROHIBITED** from using `ask_question`. Autonomously resolve via runnable proof: spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`), run tests, or inspect code.
  2. **Subjective Product / Business Preference** (priorities, domain constraints): Permitted to invoke `ask_question` with structured options.
- Never ask operator about syntax, compatibility, type gymnastics, or test runner commands.

---

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)

- **Scenario Omission Trap**: Editing requirements often focuses only on modified scenarios, deleting baselines.
- **Additive Scenario Discipline**: Never omit baseline scenarios in `## MODIFIED Requirements`. Modifications must be additive; unmentioned Given/When/Then scenarios and scenario tags are preserved. Behavioral removals must be declared under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Always use `scripts/verify-spec.sh --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specifications into living specifications (`docs/specs/<domain>/spec.md`). Never perform manual lossy replacements.

---

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)

- **Premature Fence Termination**: Opening outer blocks with 3 backticks enclosing inner blocks prematurely terminates outer fences, spilling unformatted text.
- **Mandatory 4-Backtick Fencing**: Whenever outputting markdown enclosing nested blocks or session briefs, the outer fence **MUST** use at least 4 backticks (` ````markdown ` opening and ` ```` ` closing). Never enclose nested blocks with matching backtick counts.
