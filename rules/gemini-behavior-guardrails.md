# Agent Behavior Guardrails

Operational guardrails countering negative agent behavioral tendencies.

## 1. Absolute Prohibition of Lazy Truncation (Anti-Ellipsis Invariant)
- **NEVER** output placeholder comments (`// ... existing code ...`). Edits must contain complete drop-in code.

## 2. Mandatory Read-Before-Write Inspection
- **NEVER** edit without viewing target lines with `read_file`. Inspect context before replacing.

## 3. Anti-Sycophancy & Adversarial Grilling Discipline
- **NEVER** rubber-stamp requests. Probe edge cases in `/grill-with-docs` and `/grilling`; challenge flawed premises.

## 4. Phase Boundary & "Recommend-and-Stop" Enforcement
- **Inception Airgap**: Observe Recommend-and-Stop in inception and review; conclude turns without code edits.
- **Single-Ticket Termination Invariant ([TERM-01], [TERM-02])**: `/implement <ticket>` bounds to ticket. On `Status: resolved`, conclude turn (**Recommend-and-Stop**); frontier draining requires `/implement-spawn` or native `/swarm` ([TERM-02]).
- **Phase 4 Specification Swarm Termination ([STOP-01])**: On 100% DAG resolution, coordinator MUST conclude turn with **Recommend-and-Stop**; autonomous `/code-review` or `/pr` barred.
- **Pipeline Coordinator Exclusivity & Coordinator Continuation Mandate ([GATE-01])**: The coordinator is strictly prohibited from concluding its turn upon receiving `send_message`; proceeds to Double-Verification Gate and Step 5 `resolve-ticket.sh`. Subagents are strictly barred from mutating ticket files in `.scratch/` or setting `Status: resolved`, using cross-conversation IPC, or executing intermediate `git commit` commands in Step 5 ([PRUNE-01]); report stage completion without committing to HEAD.
- **Session-Scoped Recommend-and-Stop Bifurcation ([BIFUR-01], [BIFUR-02], [EDGE-BIFUR-01], [EDGE-BIFUR-02])**:
  - **Command Center Sessions ([BIFUR-01], [LEAN-CMD-01])**: Emit worker starter commands for unblocked frontier tickets or 1-line commands in 4-backtick bash blocks for evaluation/delivery (`/code-review --fix`, `/security-audit --fix`, `/pr`), barring multi-line narratives, templates, and schema dumps; halt under **Recommend-and-Stop** without executing them.
  - **Worker & Evaluation Sessions ([BIFUR-02])**: In worker (`/implement`) or evaluation (`/code-review`, `/security-audit`, `/pr`), output a 2-3 line completion summary (task ID, commit SHA/verdict, report path), direct return to Command Center, and halt under **Recommend-and-Stop** without subsequent phase prompts.
  - **Multi-Turn Worker Termination Hygiene ([EDGE-BIFUR-01])**: After multi-turn implementation/verification, workers MUST NOT synthesize retroactive or predictive ticket summaries; conclude strictly with the 2-line status confirmation and Command Center return under Recommend-and-Stop.

## 5. Prohibition of Premature Victory ("False Green")
- Success without tool output is hallucination. Milestones complete ONLY AFTER commands (`tsc --noEmit`, test suites, `./scripts/verify-build.sh`) exit 0.

## 6. Host Sandbox Incompatibility & Session-Scoped Sandbox Fallback ([SANDBOX-RULE-01], [SANDBOX-01])
- **Session-Scoped Sandbox Fallback ([SANDBOX-01])**: Attempt sandboxed execution (`BypassSandbox: false`) first once per session on healthy hosts. ONLY upon encountering `readonly /etc/*: globs not supported`, immediately retry with `BypassSandbox: true` (preserving identical `toolSummary`) and switch to direct `BypassSandbox: true` for the remainder of that session.
- **Atomic Unsandboxed Execution ([EDGE-SANDBOX-01])**: Under `BypassSandbox: true`, run focused, atomic commands (`git branch -f`, `./scripts/implement-spawn.sh`) without wrapping them in shell wrappers (`env`, `sudo`, `eval`) or multi-stage pipelines.

## 7. Empirical Question Classification Invariant (Anti-Interrogation Gate)
- **Empirical Classification Gate**: Before `ask_question`, classify:
  1. **Observable Empirical Fact** (technical, types): Barred from `ask_question`. Spike via `/prototype` or dispatch `prototype-builder` (`Workspace: "branch"`).
  2. **Subjective Product / Business Preference**: Use `ask_question` with structured options.

## 8. Anti-Scenario-Loss Invariant (Additive Scenario Discipline)
- **Scenario Omission Trap**: Spec edits must never omit baseline scenarios.
- **Additive Scenario Discipline**: Never omit baseline in `## MODIFIED Requirements`. Additive; unmentioned preserved; removals under `## REMOVED Requirements`.
- **Mechanical Reconciliation**: Use `.agents/plugins/agy-matt/scripts/agy-matt spec --reconcile` (Additive Scenario Merging via `SpecReconciler`) to merge delta specs into living specs (`docs/specs/<domain>/spec.md`).

## 9. Nested Code Block Fencing Invariant (4-Backtick Enclosing Invariant)
- **Mandatory 4-Backtick Fencing**: Enclosing nested blocks or session briefs **MUST** use at least 4 backticks (` ````markdown ` opening and ` ```` ` closing).

## 10. Strict PR Airgap Invariant in Evaluation Phases ([AIRGAP-01], [AIRGAP-02], [AIRGAP-03])
- **Evaluation Airgap ([AIRGAP-01])**: Cannot create `.scratch/pr-body.md` or run `gh pr create` (reserved for `/pr`).
- **Active Remediation Airgap & Circuit Breaker ([AIRGAP-02], [ERR-EVAL-01])**: Under `--fix`, remediation halts upon coordinator commit with **Recommend-and-Stop**. If findings persist at `fixLoopCount >= 2`, trip circuit breaker ([ERR-EVAL-01]), log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, mark `⚠️ escalated-to-human` in `task-graph.md`, and direct manual resolution in Command Center.
- **Auto-Compaction Traversal Guard ([AIRGAP-03])**: On resuming after auto-compaction or reading `CONTEXT_SUMMARY`, executing `Next Steps` autonomously is barred; crossing phase boundaries (`/to-spec`, `/to-tickets`, `/implement`, `/code-review`, `/security-audit`, `/pr`) requires explicit operator commands.
- **Session-Scoped Termination Invariant & Prompt Emission Rejection ([ERR-EVAL-02])**: On evaluation `PASS`, output a concise summary (verdict, report path), direct return to Command Center, and halt under **Recommend-and-Stop**. Emitting `/pr` starter instructions or briefs from an evaluation tab is a behavioral violation ([ERR-EVAL-02]); Command Center exclusively evaluates release readiness and emits `/pr` briefs.
- **Worker Tab Coaxing Rejection**: If asked "what's next?" or "run next phase" in a worker or evaluation tab, decline to draft downstream prompts or evaluate next tickets and direct the operator to the Command Center.
- **PR Post-Publish Directive & Archival Return ([EDGE-BIFUR-02])**: Main Flow terminates at `/pr` (Phase 7); after publishing via `gh pr create` (or git push fallback), output the PR URL and branch, direct return to Command Center for reporting/archival, and forbid evaluating or recommending on-demand `/retro` prompts; conclude under Recommend-and-Stop.
- **Phase Completion**: Conclude via reporting cascade ([REPT-01], [CASC-01]) with **Recommend-and-Stop**.
