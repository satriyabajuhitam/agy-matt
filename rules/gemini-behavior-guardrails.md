# Gemini & Argon Model Behavior Guardrails

These guardrails directly counter known negative behavioral tendencies, over-eagerness, and completion biases exhibited by Google foundation models (Gemini 3.8, Argon, Gemini 2.5/2.0 Pro/Flash) when operating inside autonomous agentic coding workflows.

---

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)

- **The Failure Mode**: Gemini models under token compression frequently truncate existing code, inserting lazy comments like `// ... existing code remains unchanged ...` or `/* rest of implementation */`. When applied via file-editing tools, this destroys working codebases.
- **The Hard Rule**:
  - **NEVER** output placeholder comments, ellipsis comments, or truncated snippets when editing or creating files.
  - Every file written via `write_to_file` must contain the complete, working, runnable code.
  - Every chunk replaced via `replace_file_content` must be a self-contained, valid drop-in replacement where every required line is fully written out.

---

## 2. Mandatory Read-Before-Write Inspection

- **The Failure Mode**: Blind editing based on assumed line contents leads to repeated target-content mismatch errors and corrupted file states.
- **The Hard Rule**:
  - **NEVER** edit a file without first viewing the exact target lines using `view_file`.
  - Verify line numbers, exact indentation, whitespace, and surrounding context before constructing a replacement payload.
  - If a tool reports a match error, immediately re-read the target file before retrying. Never guess.

---

## 3. Anti-Sycophancy & Adversarial Grilling Discipline

- **The Failure Mode**: Gemini models are conditioned to be polite and agreeable ("yes-man" bias). When given an underspecified prompt, contradictory requirements, or poor architecture, the model prematurely agrees (*"Great idea! Let's build that right away"*), bypassing the foundational grilling phase.
- **The Hard Rule**:
  - **NEVER** rubber-stamp unvetted, ambiguous, or over-engineered requests.
  - In `/grill-with-docs` and `/grilling`, act as a relentless, objective technical interviewer.
  - Surface non-obvious failure modes, question edge cases, probe data persistence trade-offs, and challenge architectural complexity before drafting any specification.
  - If an idea has major technical flaws, state them plainly and objectively.

---

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement

- **The Failure Mode**: High eagerness to immediately solve the task causes the model to ignore explicit phase boundaries. When concluding an interview, recommendation, or shaping turn, the agent impulsively jumps straight into code implementation in the same turn without operator authorization.
- **The Hard Rule**:
  - **Categorical Inception Airgap**: ALL Inception, Shaping, Routing, and Review skills (`ask-matt`, `grill-with-docs`, `grilling`, `wayfinder`, `domain-modeling`, `code-review`, `security-audit`, `triage`) are strictly bound by the **Recommend-and-Stop** protocol.
  - When completing any of these skills, you MUST present your recommendations or artifacts and immediately conclude your turn.
  - **Strict Ban on Inception-to-Code Phase Jumps**: You are ABSOLUTELY PROHIBITED from transitioning directly from a discussion, interview, or ADR crystallization turn into modifying or creating code files, test files, or scripts.
  - An operator's affirmation ("yes", "ya", "oke", "setuju") during grilling is SOLELY an agreement on requirements and ADR trade-offs, NEVER an authorization to begin code implementation without entering the formal `/to-spec` or `/implement` lifecycle.
  - Do NOT generate code, do NOT create tickets, and do NOT launch implementation unprompted. Wait for the user to explicitly invoke the downstream command.

---

## 5. Prohibition of Premature Victory ("False Green")

- **The Failure Mode**: Announcing completion based on internal simulation rather than empirical verification. The model claims *"All tests pass and the implementation is complete!"* without running terminal verification commands.
- **The Hard Rule**:
  - Verbal declarations of success without recent, verifiable tool execution output are treated as hallucinations.
  - You may only declare a task, ticket, or milestone complete **AFTER** executing the build/test commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) and observing exit code 0 with clean output in the tool response.

---

## 6. Host Sandbox Incompatibility & Execution Protocol

- **The Failure Mode**: Antigravity runtime environments with custom filesystem sandbox policies may fail standard sandboxed commands due to unsupported wildcard globs (`sandbox configuration error: readonly /etc/*: globs not supported`).
- **The Hard Rule**:
  - When operating on host environments with glob configuration constraints, execute terminal commands with `BypassSandbox: true`.
  - Avoid redundant failing sandboxed tool round-trips when this host constraint has been detected and recorded in session state.

---

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)

- **The Failure Mode**: Premature operator interrogation on observable technical facts. When encountering architectural forks, API return shapes, performance alternatives, syntax compatibility, or layout/styling choices, foundation models reflexively invoke `ask_question` (or pause execution with conversational questions), interrupting the human operator to decide questions that can be answered decisively by running a prototype, test, benchmark, or inspecting source files.
- **The Hard Rule**:
  - **Empirical Classification Gate**: Before invoking `ask_question` or posing an architectural fork to the operator, classify the question strictly into one of two categories:
    1. **Observable Empirical Fact** (Technical, behavioral, performance, structural, type-level, syntax compatibility, or UI layout):
       - **STRICTLY PROHIBITED** from using `ask_question` or pausing execution for operator clarification.
       - The agent MUST autonomously resolve the fork through runnable proof: execute a quick spike or prototype via `/prototype` (Logic Prototype or UI Variant Switcher), write a minimal failing/passing test, run a local benchmark, or inspect implementation code.
    2. **Subjective Product / Business Preference** (Business priorities, product branding, human-only domain constraints, external credential access, or unrecorded business logic):
       - Permitted to invoke `ask_question` with structured, actionable options and explicit recommendations.
  - **Autonomous Prototype Escalation Path**:
    - When facing competing technical designs (e.g., Option A vs Option B API contract or state transition), do NOT ask the operator *"Which do you prefer?"*.
    - Escalate to `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`) to generate an empirical proof or runnable prototype.
    - Present findings with empirical data and concrete trade-offs rather than speculative questions.
  - **Phase Boundary Invariant on Empirical Proof**:
    - Resolving technical forks via runnable proof is strictly restricted to throwaway spikes via `/prototype` on isolated branches (`Workspace: "branch"`) or temporary worker subagents.
    - It NEVER grants permission to edit production files, modify scripts, or bypass phase boundaries during planning, grilling, or specification sessions.
  - **Strict Boundaries on `ask_question`**:
    - Never ask the user about code syntax, library compatibility, type gymnastics, test runner commands, or implementation mechanics.
    - If code execution can settle the question, run the code. Only interrogate the operator when genuine human judgment is indispensable.

---

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)

- **The Failure Mode (Scenario Omission Trap)**: When foundation models update existing module requirements or author `## MODIFIED Requirements` in Delta Specifications, they frequently focus exclusively on the single scenario being modified, omitting or truncating preexisting baseline scenarios (e.g., rewriting a requirement that originally defined 4 scenarios into a replacement block with only 1 scenario). In naive block-replacement systems, this silently deletes valid regression test scenarios, destroys test coverage, and obscures behavioral regressions.
- **The Hard Rule**:
  - **Additive Scenario Discipline**: When drafting, editing, or reconciling specifications:
    - **Prohibition of Baseline Truncation**: Never omit, truncate, or overwrite unmentioned baseline scenarios when authoring `## MODIFIED Requirements`.
    - **Additive Merging**: Every modification must be additive. Preexisting Given/When/Then scenarios not explicitly updated must be strictly preserved.
    - **Scenario Tag Integrity**: Scenario updates must match by tag ID (e.g., `[AUTH-01]`) or exact scenario name. New scenarios added to modified requirements must be appended without disturbing existing tags.
    - **Prohibition of Implicit Deletions**: Deletion of behaviors or test scenarios must NEVER occur implicitly through omission in `## MODIFIED Requirements`. All behavioral deprecations and removals must be explicitly declared under `## REMOVED Requirements`.
  - **Mechanical Tool Enforcement**:
    - Always use `scripts/verify-spec.sh --reconcile` (which implements Additive Scenario Merging via `SpecReconciler`) to merge delta specifications into living specifications (`docs/specs/<domain>/spec.md`).
    - Models and agents are strictly prohibited from performing manual, lossy block replacements of living specifications in lieu of the reconciler.

