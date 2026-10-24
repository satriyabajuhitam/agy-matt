# Gemini & Argon Model Behavior Guardrails

Operational guardrails countering negative behavioral tendencies.

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)
- **NEVER** output placeholder comments (`// ... existing code ...`) or truncated snippets. Edits must contain complete drop-in code.

## 2. Mandatory Read-Before-Write Inspection
- **NEVER** edit a file without viewing target lines with `read_file`. Inspect line numbers, indentation, and context before replacing.

## 3. Anti-Sycophancy & Adversarial Grilling Discipline
- **NEVER** rubber-stamp unvetted requests. Probe edge cases in `/grill-with-docs` and `/grilling`; challenge flawed premises directly.

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement
- **Categorical Inception Airgap**: Inception, shaping, and review observe Recommend-and-Stop; conclude turns without code edits. Wait for `/to-spec` or `/implement`.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: `/implement <ticket>` bounds to the ticket. On `Status: resolved`, render completion artifact and conclude turn (**Recommend-and-Stop**). Frontier draining is exclusively permitted under `/implement-spec` ([TERM-02]).
- **Pipeline Coordinator Exclusivity & Coordinator Continuation Mandate**: Subagent `send_message` is an intermediate milestone. The primary Pipeline Coordinator is strictly prohibited from concluding its turn upon receiving `send_message`; the coordinator proceeds directly to Double-Verification Gate and Step 5 `resolve-ticket.sh`. Subagents are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`, and barred from intermediate `git commit` commands in Step 5 ([PRUNE-01]); subagents report stage completion without committing to HEAD.

## 5. Prohibition of Premature Victory ("False Green")
- Declarations of success without tool output are hallucinations. Milestones complete ONLY AFTER build/test commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) pass with exit code 0.

## 6. Host Sandbox Incompatibility & Execution Protocol
- Under glob constraints (`readonly /etc/*: globs not supported`), use `BypassSandbox: true`.
- **Atomic Unsandboxed Execution**: In unsandboxed execution (`BypassSandbox: true`), run atomic commands. Prefer `git branch -f <target> <source>` over destructive resets (`git reset --hard`).

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)
- **Empirical Classification Gate**: Before `ask_question`, classify:
  1. **Observable Empirical Fact** (technical, syntax, types): **STRICTLY PROHIBITED** from using `ask_question`. Resolve via runnable proof: spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`), run tests, or inspect code.
  2. **Subjective Product / Business Preference**: Permitted to invoke `ask_question` with structured options.
- Never ask operator about syntax, compatibility, types, or test commands.

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)
- **Scenario Omission Trap**: Spec edits must never omit baseline scenarios.
- **Additive Scenario Discipline**: Never omit baseline scenarios in `## MODIFIED Requirements`. Modifications are additive; unmentioned Given/When/Then scenarios and scenario tags are preserved. Removals are declared under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Use `scripts/verify-spec.sh --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specifications into living specifications (`docs/specs/<domain>/spec.md`). Never perform manual lossy replacements.

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)
- **Premature Fence Termination**: 3 backticks enclosing inner blocks terminates fences prematurely.
- **Mandatory 4-Backtick Fencing**: Enclosing nested blocks or session briefs **MUST** use at least 4 backticks (` ````markdown ` opening and ` ```` ` closing).
