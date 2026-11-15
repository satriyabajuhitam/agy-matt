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
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: `/implement <ticket>` bounds to ticket. On `Status: resolved`, conclude turn (**Recommend-and-Stop**); frontier draining requires `/implement-spec` ([TERM-02]).
- **Phase 4 Specification Swarm Termination ([STOP-01])**: On 100% DAG resolution, coordinator MUST conclude turn with **Recommend-and-Stop**; autonomous `/code-review` or `/pr` barred.
- **Pipeline Coordinator Exclusivity & Coordinator Continuation Mandate ([GATE-01])**: The coordinator is strictly prohibited from concluding its turn upon receiving `send_message`; proceeds to Double-Verification Gate and Step 5 `resolve-ticket.sh`. Subagents are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`, using cross-conversation IPC, or executing intermediate `git commit` commands in Step 5 ([PRUNE-01]); report stage completion without committing to HEAD.
- **Session-Scoped Recommend-and-Stop Bifurcation ([BIFUR-01], [BIFUR-02], [EDGE-BIFUR-01], [EDGE-BIFUR-02])**:
  - **Command Center Sessions ([BIFUR-01], [LEAN-CMD-01])**: Emit worker starter commands for unblocked frontier tickets or ultra-lean 1-line execution commands in 4-backtick bash blocks for downstream evaluation/delivery phases (`/code-review --fix`, `/security-audit --fix`, `/pr`); multi-line narrative blocks, conversational templates, and schema dumps are strictly barred; halt under **Recommend-and-Stop** without executing generated prompts.
  - **Worker & Evaluation Sessions ([BIFUR-02])**: In worker (`/implement`) or evaluation (`/code-review`, `/security-audit`, `/pr`), output 2-3 line completion summary (task identity, commit SHA or verdict, report path), instruct return to the Command Center, and halt under **Recommend-and-Stop** without subsequent phase prompts.
  - **Multi-Turn Worker Termination Hygiene ([EDGE-BIFUR-01])**: Worker sessions undergoing multiple turns during implementation and verification MUST NOT synthesize retroactive or predictive summaries of subsequent tickets, and MUST conclude strictly with the 2-line status confirmation and Command Center return instruction under Recommend-and-Stop.

## 5. Prohibition of Premature Victory ("False Green")
- Success without tool output is hallucination. Milestones complete ONLY AFTER commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) exit 0.

## 6. Host Sandbox Incompatibility & Execution Protocol ([SANDBOX-RULE-01])
- **Linux Sandbox Glob Error Protocol**: When a command fails with sandbox configuration error `readonly /etc/*: globs not supported`, immediately retry the command with `BypassSandbox: true` preserving the identical `toolSummary`.
- **Pre-Emptive Bypass for Shell Scripts on Linux Hosts**: On Linux hosts where `/etc/*` globs are restricted, invocations of multi-step workspace shell scripts (`./scripts/*.sh`, `./tests/*.sh`, `./hooks/*.sh`) that require standard binary or system path resolution may run with `BypassSandbox: true` directly to avoid aborted tool turns.
- **Atomic Unsandboxed Execution**: Under `BypassSandbox: true`, run focused, atomic commands (`git branch -f`, `./scripts/implement-spawn.sh`).

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)
- **Empirical Classification Gate**: Before `ask_question`, classify:
  1. **Observable Empirical Fact** (technical, types): Barred from `ask_question`. Spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`).
  2. **Subjective Product / Business Preference**: Use `ask_question` with structured options.

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)
- **Scenario Omission Trap**: Spec edits must never omit baseline scenarios.
- **Additive Scenario Discipline**: Never omit baseline in `## MODIFIED Requirements`. Additive; unmentioned preserved; removals under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Use `scripts/verify-spec.sh --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specs into living specs (`docs/specs/<domain>/spec.md`).

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)
- **Mandatory 4-Backtick Fencing**: Enclosing nested blocks or session briefs **MUST** use at least 4 backticks (` ````markdown ` opening and ` ```` ` closing).

## 10. Strict PR Airgap Invariant in Evaluation Phases ([AIRGAP-01], [AIRGAP-02], [AIRGAP-03])
- **Evaluation Airgap ([AIRGAP-01])**: Cannot create `.scratch/pr-body.md` or execute `gh pr create` (reserved for `/pr`).
- **Active Remediation Airgap & Remediation Circuit Breaker ([AIRGAP-02], [ERR-EVAL-01])**: Under `--fix`, active remediation terminates immediately upon coordinator commit with **Recommend-and-Stop**. If findings persist after two successive remediation attempts (`fixLoopCount >= 2`), activate the remediation circuit breaker ([ERR-EVAL-01]), halt automated fixes, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, mark `⚠️ escalated-to-human` in `task-graph.md`, and direct the operator to resolve the defect manually in the Command Center.
- **Auto-Compaction Traversal Guard ([AIRGAP-03])**: On resuming after auto-compaction or reading `CONTEXT_SUMMARY`, executing items under `Next Steps` autonomously is barred. Roadmap items are informational only; crossing phase boundaries (`/to-spec`, `/to-tickets`, `/implement`, `/code-review`, `/security-audit`, `/pr`) requires explicit operator commands.
- **Session-Scoped Termination Invariant & Prompt Emission Rejection ([ERR-EVAL-02])**: When an evaluation phase completes (`PASS`), the session MUST output a concise summary (verdict, report path), direct the operator back to the Command Center, and halt under **Recommend-and-Stop**. Outputting `/pr` starter instructions or drafting `/pr` briefs from an evaluation tab is a behavioral invariant violation ([ERR-EVAL-02]). The Command Center exclusively evaluates release readiness and synthesizes the `/pr` starter brief.
- **Worker Tab Coaxing Rejection**: When the operator asks "what's next?" or "run next phase" in a worker or evaluation tab, decline to draft downstream phase prompts or evaluate next-frontier tickets, and direct the operator to the Command Center session to obtain the next phase brief.
- **PR Post-Publish Directive & Archival Return ([EDGE-BIFUR-02])**: In `/pr`, after publishing the pull request via `gh pr create` (or direct git push fallback), the session MUST output the published PR URL and branch name, direct the operator to return to the Command Center session to report PR publication or proceed with workflow archival, and strictly forbid autonomously evaluating or recommending Phase 8 (`/retro`) starter prompts. Conclude immediately under Recommend-and-Stop.
- **Phase Completion**: Conclude via reporting cascade ([REPT-01], [CASC-01]) with **Recommend-and-Stop**.
