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
      "Prompt": "<original_task>\nReview git diff <fixed-point>...HEAD\n</original_task>\n<context_pointers>\nRepository standards: rules/AGENTS.md and workspace rules/*.md\nFowler baseline: skills/code-review/resources/fowler-smells.md\n</context_pointers>\n<instructions>\nReport hard standard violations and smell judgement calls with file paths and hunks. Limit to 400 words.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
    },
    {
      "TypeName": "code-reviewer",
      "Role": "Spec Conformance Reviewer",
      "Model": "inherit",
      "Prompt": "<original_task>\nReview git diff <fixed-point>...HEAD\n</original_task>\n<context_pointers>\nOriginating specification: <spec_path_or_content>\n</context_pointers>\n<instructions>\nExecute the Tripartite Spec Audit: 1. Were all ADDED scenarios covered by passing behavior tests at public seams? 2. Were all MODIFIED behaviors verified without breaking preserved baseline scenarios? 3. Were all REMOVED requirements completely excised with zero lingering call sites? Quote spec lines and scenario tags. Limit to 400 words.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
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
| **Standards** | PASS | 0 hard violations, 0 smell concerns |
| **Spec** | PASS | Tripartite audit clean: ADDED (verified), MODIFIED (preserved), REMOVED (excised) |

📁 **Review Report**: [`.scratch/<feature-slug>/code-review.md`](file:///path/to/.scratch/<feature-slug>/code-review.md)
```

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

---

## Complete Review Red Flags Catalogue

Reject review reports and re-dispatch subagents if any occur:
- Blending Standards and Spec findings into a unified score or single combined verdict.
- Concluding a review without quoting exact line numbers and code hunks from `git diff`.
- Passing diffs on the Spec axis without executing the Tripartite Audit (`ADDED` coverage, `MODIFIED` baseline preservation, `REMOVED` full excision).
- Overriding documented repository standards in `rules/AGENTS.md` with subjective reviewer preference.
- Silently passing diffs that introduce `any`, `@ts-ignore`, or blind type assertions without flagging them as hard violations.
- Reviewing diffs in the primary orchestrator session instead of delegating to isolated subagents (`agents/code-reviewer.md`).
