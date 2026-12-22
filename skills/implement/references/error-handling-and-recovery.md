# Implement: Error Handling and Recovery Reference

<a id="navigation_anchors"></a>
[← Back to implement SKILL.md](../SKILL.md)

This reference document details complex error recovery cascades, retry matrices, and fallback procedures for `/implement` orchestration.

---

## 1. Pre-Flight Ticket Rejection Recovery

When a ticket fails the Deterministic Pre-Flight Ticket Rejection Gate ([REJ-01], [REJ-02]):
- **Missing line range anchors**: The `**Context:**` key lacks `#Lxx-Lyy`. Halt immediately and direct the user to regenerate the ticket via `/to-tickets`.
- **Ambiguous Seam**: The `**Seam:**` key does not point to an exact file and symbol (`path/to/file.ts#symbol_or_handler`). Halt immediately without exploring codebase.
- **Untargeted Verification**: Broad test suites without scenario or file scoping are rejected. Require targeted flags (`-k`, `-t`).
- **Missing BDD Scenarios**: Rejects tickets lacking Given/When/Then scenarios.
- **Missing Completion Protocol**: Rejects tickets lacking the `## Completion Protocol` section.

Diagnostic response format:
```markdown
🛑 HALT: Pre-Flight Ticket Rejection Gate Failed
Violations:
- [ERR-REJ-01] Missing line range anchors (#Lxx-Lyy) in Context pointer
Action: Run /to-tickets to regenerate ticket with valid pre-flight contracts.
```

---

## 2. Adaptive Review Escalation Matrix

The Pipeline Coordinator autonomously routes intermediate builder results based on empirical risk signals:

| Risk Signal | Fast Path (~80% Leaf Tickets) | Escalation Path (Stage 2 Improvement) |
| :--- | :--- | :--- |
| **Deep Verification** | 100% Deep Verification reported | Any Unverified warnings or mock boundaries |
| **Retry Count** | `<= 1` retry cycle | `>= 2` retry cycles |
| **Attack Surface** | Zero auth/tenancy, public attack surface, or schema mutations/migrations | Touches `**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`, or schema mutations/migrations |
| **Serial Chain Position** | Clean leaf or non-final intermediate slice in a serial single-file (`[SEAM-MUTEX-01]`) chain (**Intermediate Serial Fast Path**, `[ADAPT-01]`) | **Final slice** of a serial single-file chain (holistic review before Phase 5 `/code-review`) |
| **Action** | Skip Stage 2; proceed directly to Step 4 (defer holistic cross-slice review to final slice and Phase 5 `/code-review`) | Dispatch Stage 2 Active Improvement Worker (`[ADAPT-02]`, `TypeName: "self"`, `code-reviewer`) |

> **Strict Risk-Trigger Floor (`[ADAPT-02]`)**: Intermediate Serial Fast Path (`[ADAPT-01]`) applies ONLY when every Fast Path condition holds. Any slice—including non-final intermediate serial slices—exhibiting `>= 2` retry cycles, any `Unverified` warnings or mock boundaries, auth/tenancy or public attack-surface edits (`**/api/**`, `**/routes/**`, `'use server'`, `auth.ts`), or schema mutations/migrations MUST escalate to Stage 2 Active Improvement Worker (`[ADAPT-02]`) without exception. The **final slice** of a serial single-file chain stays outside the intermediate-slice Fast Path exemption so holistic review occurs before Phase 5 `/code-review`.

---

## 2b. Missing or Empty Stage 1 Report Rejection ([ERR-ZCOPY-01])

When Stage 1 Builder reports completion via `send_message` with `BUILDER_GREEN`:
1. **Physical Artifact Validation**: The Pipeline Coordinator inspects `.scratch/<feature-slug>/stage1-<ticket-id>.md` on disk before evaluating Adaptive Review Gate routing or Stage 2 escalation.
2. **Detection of Missing or Zero-Byte Files**: If the coordinator detects a missing or zero-byte empty `.scratch/<feature-slug>/stage1-<ticket-id>.md` artifact on disk, the coordinator immediately flags the anomaly (`[ERR-ZCOPY-01]`).
3. **Dispatch Halt & Remediation**: The coordinator halts blind Stage 2 dispatch and requires Stage 1 artifact persistence. If the builder repeatedly fails to persist the report on disk, the coordinator halts and escalates via the failure circuit breaker (Section 4) with structured diagnostics.

---

## 3. Fail-Safe Escalation Degradation Protocol ([ESC-01])

When Stage 2 Active Review subagent dispatch encounters an IPC timeout, rate limit error, or model quota exhaustion:
1. **Degradation Status**: Mark the escalation status as `ESCALATION_BYPASSED_TIMEOUT`.
2. **Explicit Risk Advisory**: Append an explicit risk advisory to the ticket completion record and summary:
   > ⚠️ **Risk Advisory**: Stage 2 adversarial review was bypassed due to dispatch timeout / quota exhaustion (`ESCALATION_BYPASSED_TIMEOUT`). Implementation relies exclusively on Stage 1 builder verification and primary terminal double-verification.
3. **Direct Advancement**: Advance directly to Stage 3 Double-Verification Gate in the primary terminal without deadlocking the pipeline.
4. **Anti-Thrash & Model Invariants**: The coordinator operates without looping retries and without downgrading to low-reasoning models (`flash`).

---

## 4. Circuit Breaker Activation Protocol

If the builder subagent experiences 2 consecutive failing test cycles or an insurmountable architectural contradiction:
- **Immediate Halt**: Halt retries immediately (Attack the Premise).
- **Failure Diagnostic**: Return `<shared_premise>` and `<falsification_test>` blocks to the orchestrator for developer consultation:
  ```markdown
  <shared_premise>
  [Underlying assumption common to both failed attempts]
  </shared_premise>
  <falsification_test>
  [Assertion proving or disproving premise]
  </falsification_test>
  ```
- **Operator Escalation**: Prompt developer via `ask_question` with empirical findings rather than making speculative third attempts.

---

## 5. Double-Verification Gate Diagnostics & Remediation

When targeted double-verification commands fail during Step 4:
- **Non-Zero Exit Status**: Do NOT declare completion or update ticket status on disk.
- **Diagnostic Capture**: Capture the exact failing assertions, stack traces, and compiler diagnostics.
- **Targeted Remediation Dispatch**: If the failure is a localized bug, dispatch a targeted remediation subagent with the exact failure output and `<instructions>` to fix in-place.
- **Architectural Contradiction**: If the failure indicates an unresolvable contradiction with upstream specifications, halt and escalate to the operator.

---

## 6. Runbook Resolution Recovery & Idempotency

When executing Step 5 ticket resolution:
- **Canonical CLI Invocation**: Use `.agents/plugins/agy-matt/scripts/agy-matt resolve <ticket-id> <commit-sha> --feature <feature-slug>`.
- **Commit-Based Idempotency**: If `commit-sha` is already recorded in `reviewedCommits`, `agy-matt resolve` outputs an idempotent confirmation message with exit code 0.
- **State Teardown Recovery**: If `execution-state.json` is missing or corrupted, `agy-matt resolve` logs a warning and reconstructs minimal state from git commits.

---

[← Back to implement SKILL.md](../SKILL.md)
