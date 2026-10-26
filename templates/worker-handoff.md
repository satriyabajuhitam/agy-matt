# Three-Tag Worker Handoff Template

Standardized prompt enclosure template for state transitions between sequential pipeline subagents (Stage 1 Builder -> Stage 2 Active Improvement Worker).

State handoff encapsulates the original ticket requirements, prior implementation deliverables, and active break-and-fix directives in three semantic tags, strictly prohibiting raw execution log dumps, verbose compiler transcripts, or unconstrained conversational histories.

---

````markdown
<original_task>
{The assigned ticket requirements verbatim, including Context, Seam, Verification, Guardrails, and Acceptance Criteria}
</original_task>

<prior_attempt>
{Structured completion summary report from Stage 1:
- Builder completion summary and verification status
- Modified files and staged diff pointers on disk
- Skepticism Disclaimer and 3-Tier Verification Record (Deep, Shallow, Unverified)}
</prior_attempt>

<instructions>
A prior worker attempted this task. Its code changes are already present on disk, and its report is provided in the <prior_attempt> tag. Follow your Step 1–4 workflow:
1. Understand independently: Comprehend the required public seam behavior from <original_task> without assuming the prior attempt is correct.
2. Break the prior attempt: Actively formulate falsifiable failure vectors and write reproduction test cases exposing edge-case failures, unhandled conditions, type flaws (`any`, loose casts), or Fowler code smells.
3. Fix all defects in-place on the active workspace (Workspace: "inherit").
4. Re-verify: Re-execute the test suite and compiler checks (`./scripts/verify-build.sh` or `tsc --noEmit && npm test`) to confirm green exit status before reporting back.

Handoff Constraints:
- Pass only structured markdown summaries and file pointers.
- Strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs.
</instructions>
````

---

## Authoring Rules & Guidelines

1. **Three-Tag Semantic Enclosure ([TAG-01])**:
   - The coordinator MUST encapsulate all handoff state into `<original_task>`, `<prior_attempt>`, and `<instructions>`.
   - `<original_task>` contains the exact, verbatim ticket requirements to ensure the Stage 2 worker forms an independent mental model.
   - `<prior_attempt>` provides the builder's structured completion summary, list of modified files, and Skepticism Disclaimer.
   - `<instructions>` directs the worker to break the prior attempt, patch defects in-place, and re-verify.

2. **Prohibition of Raw Logs & Verbose Compiler Transcripts ([TAG-02])**:
   - The coordinator passes only structured markdown summaries and file pointers.
   - The coordinator is strictly prohibited from dumping raw terminal test runner outputs or verbose compiler logs into the subagent prompt.
