---
name: code-review
description: >-
  Perform a rigorous two-axis review of code changes (HEAD vs fixed point) along
  Standards (coding standards & Fowler smell baseline) and Spec (originating issue/spec).
  Dispatches parallel isolated subagents to prevent context contamination and reports
  findings side-by-side without blending verdicts. Use when reviewing code changes along
  Standards and Spec, inspecting staged diffs, or auditing PRs.
---

# Code-Review: Two-Axis Review Engine (Antigravity Edition)

Conduct a strict, two-axis review of changes between `HEAD` and a specified fixed point (branch, commit SHA, tag, or merge-base).

---

## The Two Independent Axes

| Axis | Core Question | Source of Truth |
| :--- | :--- | :--- |
| **1. Standards** | Does the code conform to documented repository standards and clean architecture? | `rules/AGENTS.md`, `CODING_STANDARDS.md`, plus [Fowler Smell Baseline](./resources/fowler-smells.md) |
| **2. Spec** | Does the code faithfully and completely implement the requirements without scope creep? Evaluated via the Tripartite Spec Audit (ADDED scenarios covered, MODIFIED behaviors preserving baseline, REMOVED requirements fully excised). | Originating ticket, `spec.md`, Delta Spec, or issue referenced in commits |

> **Operational Invariant: Never Blend or Rerank Across Axes**
> A change can pass Standards and fail Spec (perfect code that builds the wrong thing), or pass Spec and fail Standards (working feature that introduces spaghetti). Reporting them separately prevents a passing axis from obscuring a failing one. The review concludes with the worst issue *per axis*, never a blended single winner.

---

## Execution Runbook

### Step 1: Pin and Validate the Fixed Point
1. Identify the fixed point passed by the user (e.g., `main`, `HEAD~1`, commit SHA, tag). If omitted, prompt the user for it.
2. Verify that the git reference resolves and the diff is not empty before dispatching subagents:
   ```bash
   git rev-parse --verify <fixed-point>
   git diff <fixed-point>...HEAD --stat
   ```
   *If the ref is invalid or diff is empty, halt immediately with an explanatory error.*

### Step 2: Locate the Originating Spec
Search for the source specification in this priority order:
1. Issue references in commit messages (`#123`, `Closes #45`), fetched via `docs/agents/issue-tracker.md`.
2. Path passed directly in user arguments.
3. Matching spec files under `specs/`, `docs/`, or `.scratch/<feature-slug>/spec.md`.
4. If no spec exists, inform the user; the Spec axis will report "No spec available".

### Step 3: Identify Repository Standards & Baseline Smells
1. Locate repository standards: `rules/AGENTS.md`, `CODING_STANDARDS.md`, `CONTRIBUTING.md`.
2. Load the [Fowler Smell Baseline](./resources/fowler-smells.md) (12 canonical code smells).
   *Rule*: Documented repository standards always override the baseline. Tool-enforced rules (linters/compilers) are skipped.

### Step 4: Dispatch Parallel Subagents via `invoke_subagent`
Spawn both reviews in parallel using Antigravity's native `invoke_subagent` with the bundled reviewer agent (`agents/code-reviewer.md`):

```json
{
  "Subagents": [
    {
      "TypeName": "code-reviewer",
      "Role": "Standards Reviewer",
      "Model": "flash",
      "Prompt": "Review git diff <fixed-point>...HEAD against repo standards and the Fowler smell baseline. Report hard standard violations and smell judgement calls with file paths and hunks. Limit to 400 words."
    },
    {
      "TypeName": "code-reviewer",
      "Role": "Spec Conformance Reviewer",
      "Model": "flash",
      "Prompt": "Review git diff <fixed-point>...HEAD against the spec (<spec_path_or_content>). Execute the Tripartite Spec Audit: 1. Were all ADDED scenarios covered by passing behavior tests at public seams? 2. Were all MODIFIED behaviors verified without breaking preserved baseline scenarios? 3. Were all REMOVED requirements completely excised with zero lingering call sites? Quote spec lines and scenario tags. Limit to 400 words."
    }
  ]
}
```

*Note*: If no spec was located, dispatch only the Standards reviewer.

### Step 5: Aggregate into Antigravity Review Artifact
Synthesize the subagent reports side-by-side using the [Review Artifact Template](./resources/review-artifact-template.md):
- Present `## Standards Review` and `## Spec Review` under distinct headers.
- For Axis B (Spec Review), report the tripartite audit findings explicitly:
  1. **ADDED Requirements**: Confirmed that new Given/When/Then scenarios have 100% passing test coverage at public seams.
  2. **MODIFIED Requirements**: Confirmed that updated behaviors pass without breaking or altering preserved baseline scenarios.
  3. **REMOVED Requirements**: Confirmed that deprecated requirements are completely excised with zero lingering call sites or dead code.
- Quote affected code hunks and specific requirements/scenario tags.
- Conclude with the worst issue *within each axis*.
- **Storage & Git Invariant**: Render the authoritative review artifact in the session artifact directory (`<conversation-artifacts>/code-review-<id>.md`). Note that `.scratch/` is intentionally git-ignored for ephemeral workspace working state; never attempt to stage `.scratch/` via `git add`.

### Step 6: Post-Review Delivery Handoff (Zero-Click Push)
Enforce the **Zero-Click Push Invariant** upon concluding the review:
- If either axis yields `FAIL` or blocking non-conformance:
  Instruct the user to address violations in an active ticket or revision session before re-reviewing.
- If both axes yield `PASS` / `CONFORMANT`:
  Automatically output the **Ready-to-Run Starter Prompts** for security gating and PR creation directly in chat:

  1. **Pre-PR Security Gate** (mandatory if attack surfaces `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/auth/**` were modified):
     ````markdown
     ```markdown
     /security-audit --staged
     Branch: <current-branch>
     Target: Staged changes against 5 full-stack threat vectors
     Verification: Ensure zero Critical/High vulnerabilities before PR generation
     ```
     ````

  2. **Pull Request Synthesis**:
     ````markdown
     ```markdown
     /pr
     Branch: <current-branch>
     Base: <base-ref>
     Pre-PR Gate: Run /security-audit --staged if attack surfaces were modified.
     Instructions: Synthesize evidence-driven PR description with visual architecture summary and merge danger assessment.
     ```
     ````

---

## Common Rationalizations

Reviewing models often rationalize blending findings or skipping verification. Enforce strict two-axis discipline against these rationalizations:

| Rationalization | Rebuttal / Hard Invariant |
| :--- | :--- |
| *"The code works and meets the spec, so we can overlook minor standard violations."* | **Never blend axes.** Standards and Spec are completely orthogonal. A change can be functionally correct while degrading architectural maintainability. Report violations on both axes independently. |
| *"I can visually inspect the files without running `git diff` or verifying the ref."* | **Visual inspection is hallucination-prone.** You must verify the git reference (`git rev-parse`) and inspect the exact empirical diff hunks (`git diff <ref>...HEAD`). Assumptions do not substitute for diff evidence. |
| *"There is only one minor smell, so I'll emit a single overall PASS verdict."* | **No blended verdicts.** Each axis must render an isolated verdict based on its own source of truth. The review concludes with the worst issue per axis. |
| *"This is just a prototype/draft, so Fowler code smells don't apply."* | **Smells compound rapidly.** Flagging smells (Primitive Obsession, Shotgun Surgery, etc.) early prevents architecture rot before code reaches production branches. |
| *"The developer explained their intent in the PR description, so I don't need to check the spec."* | **The spec is the single source of truth.** PR descriptions can misrepresent or omit requirements. Verify line-by-line conformance against the originating issue or specification document. |
| *"We modified an existing requirement, but didn't verify baseline scenarios because the ticket only touched one edge case."* | **Anti-Scenario-Loss Discipline.** Modifying a requirement must never silently break or omit baseline scenarios. Reviewer subagents must verify that all preserved scenarios remain green under the Tripartite Spec Audit. |

---

## Red Flags

Reject review artifacts and re-dispatch subagents if any of these conditions occur:

- Blending Standards and Spec findings into a unified score or single combined verdict.
- Concluding a review without quoting exact line numbers and code hunks from `git diff`.
- Passing diffs on the Spec axis without executing the Tripartite Audit (failing to verify ADDED coverage, baseline preservation for MODIFIED, or full excision for REMOVED).
- Overriding documented repository standards in `rules/AGENTS.md` with subjective reviewer preference.
- Silently passing diffs that introduce `any`, `@ts-ignore`, or blind type assertions without flagging them as hard standard violations.
- Reviewing diffs in the primary orchestrator session instead of delegating to isolated subagents (`agents/code-reviewer.md`), creating context contamination.

