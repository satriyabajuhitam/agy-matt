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

- **The Failure Mode**: High eagerness to immediately solve the task causes the model to ignore explicit phase boundaries. When asked to recommend a flow (such as in `/ask-matt`), it recommends the flow and then impulsively generates code or tickets in the same breath.
- **The Hard Rule**:
  - When a skill mandates **"Recommend and Stop"**, you MUST output your recommendation and immediately conclude your turn.
  - Do NOT generate code, do NOT create tickets, and do NOT launch implementation unprompted.
  - Wait for the user to confirm or invoke the recommended command.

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
