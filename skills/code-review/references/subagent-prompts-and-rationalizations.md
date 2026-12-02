# Code Review: Subagent Payloads & Rationalizations Reference

[← Back to code-review SKILL.md](../SKILL.md)

Detailed parallel `invoke_subagent` payload templates, lean chat transcript formatting, common rationalizations, and red flags for `/code-review`.

---

## Parallel Subagent Dispatch Payload

```json
{
  "Subagents": [
    {
      "TypeName": "code-reviewer",
      "Role": "Standards Reviewer",
      "Model": "inherit",
      "Prompt": "<original_task>\nReview git diff <fixed-point>...HEAD\n</original_task>\n<context_pointers>\nRepository standards: rules/AGENTS.md and workspace rules/*.md\nFowler baseline: skills/code-review/resources/fowler-smells.md\n</context_pointers>\n<instructions>\nReport hard standard violations, lingering bare [⏳ ACK] markers lacking scheduled empirical tests, and smell judgement calls with file paths and hunks. Classify findings under Four-Category Review Triage (PROPOSE FIX, CONTEST, ESCALATE, DECLINE). Limit to 400 words.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
    },
    {
      "TypeName": "code-reviewer",
      "Role": "Spec Conformance Reviewer",
      "Model": "inherit",
      "Prompt": "<original_task>\nReview git diff <fixed-point>...HEAD\n</original_task>\n<context_pointers>\nOriginating specification: <spec_path_or_content>\n</context_pointers>\n<instructions>\nExecute the Tripartite Spec Audit: 1. Were all ADDED scenarios covered by passing behavior tests at public seams? 2. Were all MODIFIED behaviors verified without breaking preserved baseline scenarios? 3. Were all REMOVED requirements completely excised with zero lingering call sites? Quote spec lines and scenario tags, flag any lingering bare [⏳ ACK] markers lacking passing scheduled empirical tests, and classify findings under Four-Category Review Triage (PROPOSE FIX, CONTEST, ESCALATE, DECLINE). Limit to 400 words.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
    }
  ]
}
```

---

## Lean Chat Summary Example (15 Lines Max)

```markdown
## Two-Axis Code Review Complete

| Review Axis | Verdict | Findings |
| :--- | :--- | :--- |
| **Standards** | PASS (or FAIL / NOT_RUN) | 0 hard violations, 0 smell concerns |
| **Spec** | PASS (or FAIL / NOT_RUN) | Tripartite audit clean: ADDED (verified), MODIFIED (preserved), REMOVED (excised) |

**Triage**: `PROPOSE FIX`: 0 | `CONTEST`: 0 | `ESCALATE`: 0 | `DECLINE`: 0
📁 **Review Report**: [`.scratch/<feature-slug>/code-review.md`](file:///path/to/.scratch/<feature-slug>/code-review.md)
```

---

## Four-Category Review Triage, Failed-Reviewer Guard & Churn Rules

- **Four-Category Review Triage (`[TRIAGE-01]`)**:
  - `PROPOSE FIX`: Validated defect (including lingering bare `[⏳ ACK]` markers without a passing scheduled empirical test) requiring a concrete patch.
  - `CONTEST`: Disputed finding — MUST cite checkable file path + symbol/line range or terminal command output evidence; bare "intentional" claims are rejected and reclassified as `PROPOSE FIX` or `ESCALATE`.
  - `ESCALATE`: Requires out-of-band or verbal human context — MUST block `verdict: PASS` auto-clearance and halt for human decision.
  - `DECLINE`: Non-blocking Nit with brief justification.
- **Failed-Reviewer Guard (`[ERR-TRIAGE-01]`)**: On `code-reviewer` timeout, error, or empty output, cap retries at `max_retries = 1`. On second failure, record the axis explicitly as `NOT_RUN` (never `PASS` or `0` findings) and pass `--reviewer-status NOT_RUN` plus `--axis-standards NOT_RUN` and/or `--axis-spec NOT_RUN` to `agy-matt report code-review FAIL`.
- **Settled-vs-Fixed + Churn Detection (`[EDGE-TRIAGE-01]`)**: Track previously settled/fixed findings separately from newly introduced defects during `--fix`; re-opening a settled/fixed finding without new factual evidence or oscillating edits within `fixLoopCount >= 2` halts patching, logs `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, and marks `⚠️ escalated-to-human`.

---

## Complete Review Rationalizations Catalogue

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"The code works and meets the spec, so we can overlook minor standard violations."* | **Never blend axes.** Standards and Spec are orthogonal. Report violations on both axes independently. |
| *"I can visually inspect the files without running `git diff` or verifying the ref."* | **Visual inspection is hallucination-prone.** Verify `git rev-parse` and inspect empirical diff hunks (`git diff <ref>...HEAD`). |
| *"There is only one minor smell, so I'll emit a single overall PASS verdict."* | **No blended verdicts.** Each axis renders an isolated verdict concluding with the worst issue per axis. |
| *"This is just a prototype/draft, so Fowler code smells don't apply."* | **Smells compound rapidly.** Flagging smells early prevents architecture rot before production. |
| *"The developer explained their intent in the PR description, so I don't need to check the spec."* | **The spec is the single source of truth.** Verify line-by-line conformance against the originating spec or issue. |
| *"We modified an existing requirement, but didn't verify baseline scenarios because the ticket only touched one edge case."* | **Anti-Scenario-Loss Discipline.** Verify all preserved baseline scenarios remain green under the Tripartite Spec Audit. |
| *"The reviewer subagent timed out, so there must be 0 findings."* | **Failed-Reviewer Guard (`NOT_RUN != PASS`).** Retry at most once (`max_retries = 1`); on second failure record `NOT_RUN` and block `PASS`. |
| *"The author says that edge case is intentional, so I'll drop the finding."* | **Evidence-backed `CONTEST` or `ESCALATE`.** Reject bare "intentional" claims without file/symbol/terminal evidence; escalate out-of-band rules to human decision. |
| *"That `[⏳ ACK]` comment in the diff is harmless for now."* | **Lingering `[⏳ ACK]` Diff Audit.** Flag bare `[⏳ ACK]` markers until their scheduled empirical test is implemented and verified passing. |

---

## Complete Review Red Flags Catalogue

Reject review reports and re-dispatch subagents if any occur:
- Blending Standards and Spec findings into a unified score or single combined verdict.
- Concluding a review without quoting exact line numbers and code hunks from `git diff`.
- Passing diffs on the Spec axis without executing the Tripartite Audit (`ADDED` coverage, `MODIFIED` baseline preservation, `REMOVED` full excision).
- Overriding documented repository standards in `rules/AGENTS.md` with subjective reviewer preference.
- Silently passing diffs that introduce `any`, `@ts-ignore`, blind type assertions, or lingering bare `[⏳ ACK]` markers without flagging them as hard violations.
- Treating a timed-out or empty `code-reviewer` response as `PASS` / `0` findings instead of `NOT_RUN`, or accepting unverified `CONTEST` claims lacking file/symbol/terminal evidence.
- Reviewing diffs in the primary orchestrator session instead of delegating to isolated subagents (`agents/code-reviewer.md`).
