# Gemini & Argon Model Behavior Guardrails

Operational guardrails countering negative behavioral tendencies.

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)
- **NEVER** output placeholder comments (`// ... existing code ...`). Edits must contain complete drop-in code.

## 2. Mandatory Read-Before-Write Inspection
- **NEVER** edit without viewing target lines with `read_file`. Inspect context before replacing.

## 3. Anti-Sycophancy & Adversarial Grilling Discipline
- **NEVER** rubber-stamp requests. Probe edge cases in `/grill-with-docs` and `/grilling`; challenge flawed premises.

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement
- **Inception Airgap**: Observe Recommend-and-Stop in inception and review; conclude turns without code edits.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: `/implement <ticket>` bounds to the ticket. On `Status: resolved`, conclude turn (**Recommend-and-Stop**). Frontier draining requires `/implement-spec` ([TERM-02]).
- **Phase 4 Specification Swarm Termination ([STOP-01])**: On 100% DAG resolution, coordinator MUST conclude turn with **Recommend-and-Stop**; autonomous `/code-review` or `/pr` barred.
- **Pipeline Coordinator Exclusivity & Coordinator Continuation Mandate ([GATE-01])**: Primary coordinator is strictly barred from concluding its turn upon receiving `send_message`; proceeds to Double-Verification Gate and Step 5 `resolve-ticket.sh`. Subagents are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`, barred from cross-conversation IPC, and barred from intermediate `git commit` commands in Step 5 ([PRUNE-01]); report stage completion without committing to HEAD.

## 5. Prohibition of Premature Victory ("False Green")
- Success without tool output is hallucination. Milestones complete ONLY AFTER commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) exit 0.

## 6. Host Sandbox Incompatibility & Execution Protocol
- On Linux sandbox glob errors (`readonly /etc/*: globs not supported`), use `BypassSandbox: true` with identical `toolSummary`.
- **Atomic Unsandboxed Execution**: Under `BypassSandbox: true`, run atomic commands (`git branch -f`).

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)
- **Empirical Classification Gate**: Before `ask_question`, classify:
  1. **Observable Empirical Fact** (technical, types): **STRICTLY PROHIBITED** from using `ask_question`. Spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`).
  2. **Subjective Product / Business Preference**: Invoke `ask_question` with structured options.

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)
- **Scenario Omission Trap**: Spec edits must never omit baseline scenarios.
- **Additive Scenario Discipline**: Never omit baseline in `## MODIFIED Requirements`. Additive; unmentioned preserved; removals under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Use `scripts/verify-spec.sh --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specs into living specifications (`docs/specs/<domain>/spec.md`).

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)
- **Mandatory 4-Backtick Fencing**: Enclosing nested blocks or session briefs **MUST** use at least 4 backticks (` ````markdown ` opening and ` ```` ` closing).

## 10. Strict PR Airgap Invariant in Evaluation Phases ([AIRGAP-01], [AIRGAP-02], [AIRGAP-03])
- **Evaluation Airgap ([AIRGAP-01])**: Cannot create `.scratch/pr-body.md` or execute `gh pr create` (reserved for `/pr`).
- **Active Remediation Airgap ([AIRGAP-02])**: Under `--fix`, active remediation terminates immediately upon coordinator commit with **Recommend-and-Stop**.
- **Auto-Compaction Traversal Guard ([AIRGAP-03])**: Upon resuming after context auto-compaction (or when reading a system-generated `CONTEXT_SUMMARY`), the agent is **strictly prohibited from executing items listed under `Next Steps` autonomously**. Roadmap items are informational only. Crossing any phase boundary (`/to-spec`, `/to-tickets`, `/implement`, `/code-review`, `/security-audit`, `/pr`) requires explicit operator commands.
- **New Session Mandate for Delivery Phases**: When an evaluation phase completes (`PASS`), the coordinator MUST conclude its turn with **Recommend-and-Stop** and instruct the operator to execute `/pr` in a dedicated clean session. Transitioning into `/pr` in the same thread is strictly barred.
- **Phase Completion**: Conclude via reporting cascade ([REPT-01], [CASC-01]) with **Recommend-and-Stop**.
