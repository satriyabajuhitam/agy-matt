# Gemini & Argon Model Behavior Guardrails

Operational guardrails countering negative behavioral tendencies.

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)
- **NEVER** output placeholder comments (`// ... existing code ...`) or truncated snippets. Edits must contain complete drop-in code.

## 2. Mandatory Read-Before-Write Inspection
- **NEVER** edit a file without viewing target lines with `read_file`. Inspect line numbers and context before replacing.

## 3. Anti-Sycophancy & Adversarial Grilling Discipline
- **NEVER** rubber-stamp requests. Probe edge cases in `/grill-with-docs` and `/grilling`; challenge flawed premises.

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement
- **Inception Airgap**: Observe Recommend-and-Stop in inception and review; conclude turns without code edits.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: `/implement <ticket>` bounds to the ticket. On `Status: resolved`, conclude turn (**Recommend-and-Stop**). Frontier draining requires `/implement-spec` ([TERM-02]).
- **Phase 4 Specification Swarm Termination ([STOP-01])**: Upon completing 100% of tickets in a specification DAG, the Pipeline Coordinator MUST conclude the turn immediately with **Recommend-and-Stop**. Autonomous dispatch or progression into `/code-review` or `/pr` without an explicit operator prompt is strictly prohibited.
- **Pipeline Coordinator Exclusivity & Coordinator Continuation Mandate ([GATE-01])**: Subagent `send_message` is an intermediate milestone. The primary Pipeline Coordinator is strictly barred from concluding its turn upon receiving `send_message`; the coordinator proceeds directly to Double-Verification Gate and Step 5 `resolve-ticket.sh`. Subagents are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`, barred from attempting cross-conversation ConnectRPC signaling, and barred from intermediate `git commit` commands in Step 5 ([PRUNE-01]); subagents report stage completion without committing to HEAD.

## 5. Prohibition of Premature Victory ("False Green")
- Declarations of success without tool output are hallucinations. Milestones complete ONLY AFTER commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) exit 0.

## 6. Host Sandbox Incompatibility & Execution Protocol
- Under Linux host environments where glob limitations produce `sandbox configuration error: readonly /etc/*: globs not supported`, execute commands with `BypassSandbox: true` while preserving identical `toolSummary` across attempts.
- **Atomic Unsandboxed Execution**: Under `BypassSandbox: true`, run atomic commands (`git branch -f`).

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)
- **Empirical Classification Gate**: Before `ask_question`, classify:
  1. **Observable Empirical Fact** (technical, syntax, types): **STRICTLY PROHIBITED** from using `ask_question`. Spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`), run tests, or inspect code.
  2. **Subjective Product / Business Preference**: Invoke `ask_question` with structured options.

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)
- **Scenario Omission Trap**: Spec edits must never omit baseline scenarios.
- **Additive Scenario Discipline**: Never omit baseline scenarios in `## MODIFIED Requirements`. Modifications are additive; unmentioned scenarios are preserved. Removals are declared under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Use `scripts/verify-spec.sh --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specs into living specifications (`docs/specs/<domain>/spec.md`).

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)
- **Mandatory 4-Backtick Fencing**: Enclosing nested blocks or session briefs **MUST** use at least 4 backticks (` ````markdown ` opening and ` ```` ` closing).

## 10. Strict PR Airgap Invariant in Evaluation Phases ([AIRGAP-01], [AIRGAP-02])
- **Evaluation Airgap ([AIRGAP-01])**: `/code-review` and `/security-audit` cannot create `.scratch/pr-body.md` or execute `gh pr create` (reserved for `/pr`).
- **Active Remediation Airgap ([AIRGAP-02])**: Under `--fix`, active remediation terminates immediately upon coordinator commit with **Recommend-and-Stop**.
- **Phase Completion**: Conclude via reporting cascade ([REPT-01], [CASC-01]) with **Recommend-and-Stop**.
