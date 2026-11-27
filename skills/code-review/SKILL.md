---
name: code-review
description: >-
  Perform a rigorous two-axis review of staged diffs and code changes along
  Standards (Total TypeScript standards and 13 Fowler code smells) and Spec conformance.
  Dispatches parallel isolated subagents to prevent context contamination.
  Use when evaluating staged diffs, auditing pull requests, or reviewing Total TypeScript standards.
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

### Step 1: Pin and Validate the Fixed Point & Claim Phase Start ([PHASE-START-01], [REPT-01])
1. **Autonomous Base Determination ([AUTO-01])**: When invoked without arguments, autonomously determine the base fixed point using `git merge-base main HEAD` (or default branch) without prompting the user. If an explicit fixed point was passed (e.g., `main`, `HEAD~1`, commit SHA, tag), use that instead.
2. Verify that the git reference resolves and the diff is not empty before dispatching subagents:
   ```bash
   git rev-parse --verify <fixed-point>
   git diff <fixed-point>...HEAD --stat
   ```
   *If the ref is invalid or diff is empty, halt immediately with an explanatory error.*
3. **Phase Start Claim Protocol ([PHASE-START-01], [REPT-01])**:
   Before dispatching subagents, claim active execution of the code review phase to transition the phase status from `⏳ ready-for-review` to `🟡 in-progress` in `.scratch/<feature-slug>/task-graph.md` on disk (using `.agents/plugins/agy-matt/scripts/agy-matt` in consumer workspaces without `PATH` symlink):
   ```bash
   agy-matt report code-review --start --feature <feature-slug>
   ```
   *Note*: This validates that Phase 4 tickets are 100% resolved, sets `activePhase: "code-review"` in `.scratch/<feature-slug>/session.json`, and atomically updates `.scratch/<feature-slug>/task-graph.md` to `🟡 in-progress` without network IPC.

### Step 2: Locate the Originating Spec
Autonomously resolve the active spec file from `.scratch/<feature-slug>/spec.md` or `docs/specs/` without prompting the user ([AUTO-01]). Search in this priority order:
1. Path passed directly in user arguments (if provided).
2. Matching spec files under `.scratch/<feature-slug>/spec.md` or `docs/specs/`.
3. Issue references in commit messages (`#123`, `Closes #45`), fetched via `docs/agents/issue-tracker.md`.
4. If no spec exists after autonomous discovery, inform the user; the Spec axis will report "No spec available".

### Step 3: Identify Repository Standards & Baseline Smells
1. Locate repository standards: `rules/AGENTS.md`, `CODING_STANDARDS.md`, `CONTRIBUTING.md`.
2. Load the [Fowler Smell Baseline](./resources/fowler-smells.md) (12 canonical code smells).
   *Rule*: Documented repository standards always override the baseline. Tool-enforced rules (linters/compilers) are skipped.

### Step 4: Dispatch Parallel Subagents via `invoke_subagent` ([EVLP-01])
Spawn both reviews in parallel using Antigravity's native `invoke_subagent` with the bundled reviewer agent (`agents/code-reviewer.md`).

**Ephemeral Reviewer Prompting Invariant ([EVLP-01], [SANDBOX-01])**:
Prompts dispatched to `code-reviewer` MUST enforce the standardized Three-Tag Contract (`<original_task>`, `<context_pointers>`, `<instructions>`) along with `<strict_guardrails>`:
- `<original_task>`: Encloses target diff boundaries (e.g. `git diff <fixed-point>...HEAD`).
- `<context_pointers>`: Encloses rules, repository standards (`rules/AGENTS.md`, `CODING_STANDARDS.md`), the Fowler smell baseline (`resources/fowler-smells.md`), or originating spec pointers (`<spec_path_or_content>`).
- `<instructions>`: Encloses review and reporting directives (e.g. hard standard violations, Tripartite Spec Audit, concise limits).
- `<strict_guardrails>`: Encloses mandatory execution constraints: Session-Scoped Sandbox Fallback ([SANDBOX-01]) attempting `BypassSandbox: false` first once per session on healthy hosts, and ONLY upon observing "readonly /etc/*: globs not supported", immediately retrying with `BypassSandbox: true` (preserving identical `toolSummary`) and switching to direct `BypassSandbox: true` with atomic commands ([EDGE-SANDBOX-01], without wrapping in `env`, `sudo`, `eval` or multi-stage pipelines) for the remainder of that session.

**Single-Notification Stream Invariant ([ADR 0017](../../docs/adr/0017-swarm-ux-and-single-notification-stream.md))**:
- **Turn 1 (Silent Dispatch)**: Execute `invoke_subagent` silently without pre-call chat announcements or speculative commentary.
- **Turn 2 (Post-Dispatch Milestone)**: Once `invoke_subagent` returns the confirmed subagent IDs, emit exactly one concise single-line blockquote notification:
  ```markdown
  > 🔍 **Code Review**: Subagents active in background. Standing by for audit...
  ```
- **Ban on Conversational Preambles**: Conversational introductions or verbose status preambles are strictly prohibited. Conclude the turn immediately in reactive standby.

```json
{
  "Subagents": [
    {
      "TypeName": "code-reviewer",
      "Role": "Standards Reviewer",
      "Model": "inherit",
      "Prompt": "<original_task>\nReview git diff <fixed-point>...HEAD\n</original_task>\n<context_pointers>\nRepository standards: rules/AGENTS.md, CODING_STANDARDS.md\nFowler baseline: skills/code-review/resources/fowler-smells.md\n</context_pointers>\n<instructions>\nReport hard standard violations and smell judgement calls with file paths and hunks. Limit to 400 words.\n</instructions>\n<strict_guardrails>\nSession-Scoped Sandbox Fallback [SANDBOX-01]: attempt BypassSandbox: false first once per session on healthy hosts; ONLY upon encountering 'readonly /etc/*: globs not supported', immediately retry with BypassSandbox: true (preserving identical toolSummary) and switch to direct BypassSandbox: true with atomic commands ([EDGE-SANDBOX-01], without wrapping in env, sudo, eval) for the remainder of that session.\n</strict_guardrails>"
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

*Note*: If no spec was located, dispatch only the Standards reviewer.

### Step 5: Completion & Reporting — Aggregate into On-Disk Review Report & Bounded Output ([REV-01], [REV-02], [ERR-REV-01], [EVLP-02], [BND-01], [BND-02])
Synthesize the subagent reports side-by-side using the [Review Artifact Template](./resources/review-artifact-template.md):
- Present `## Standards Review` and `## Spec Review` under distinct headers.
- For Axis B (Spec Review), report the tripartite audit findings explicitly:
  1. **ADDED Requirements**: Confirmed that new Given/When/Then scenarios have 100% passing test coverage at public seams.
  2. **MODIFIED Requirements**: Confirmed that updated behaviors pass without breaking or altering preserved baseline scenarios.
  3. **REMOVED Requirements**: Confirmed that deprecated requirements are completely excised with zero lingering call sites or dead code.
- Quote affected code hunks and specific requirements/scenario tags.
- Conclude with the worst issue *within each axis*.
- **Authoritative On-Disk Persistence & Brain Artifact Deprecation ([REV-01], [ERR-REV-01], [EVLP-02], [BND-01], [BND-02])**:
  1. **Exclusive Workspace Disk Persistence ([REV-01])**:
     - Render the authoritative detailed review report directly and exclusively to `.scratch/<feature-slug>/code-review.md` on the workspace filesystem using `write_file` without `ArtifactMetadata`.
     - The agent is **strictly prohibited** from writing or mirroring the report into the Antigravity Brain UI Artifact directory (`<appDataDir>/brain/<conversation-id>/`).
     - Zero Antigravity Brain UI Artifact cards are created for code review reports. Legacy `<conversation-artifacts>/code-review-<id>.md` or `<artifact-dir>/code-review-<id>.md` Brain UI cards are permanently deprecated. Note that `.scratch/` is intentionally git-ignored for ephemeral workspace working state; never attempt to stage `.scratch/` via `git add`.
  2. **Resilient Fallback Resolution for Standalone Reviews ([ERR-REV-01])**:
     - When a review is executed outside of an active feature branch or where `.scratch/<feature-slug>/` cannot be resolved, the engine writes the report to `.scratch/reports/code-review-<timestamp>.md` on the workspace filesystem using `write_file` without `ArtifactMetadata`.
     - The agent emits a valid clickable `file://` link to the fallback report path without writing to `<appDataDir>/brain/`.
  3. **Lean Chat Transcript Summary with Direct File Link ([REV-02], [EVLP-02], [BND-01], [BND-02])**:
     - In the conversational chat transcript, emit a concise, token-bounded summary displaying the axis verdicts, summary of findings, and a clickable `file://` link pointing directly to `.scratch/<feature-slug>/code-review.md` (or the fallback path).
     - Bound the chat summary strictly to 15 lines or fewer.
     - The agent is **strictly prohibited** from dumping the full multi-page code review report, raw diff hunks, or verbose traces into the conversational chat transcript. The primary coordinator context window remains protected from raw hunk flooding.

Example Lean Chat Summary:
```markdown
## Two-Axis Code Review Complete

| Review Axis | Verdict | Findings |
| :--- | :--- | :--- |
| **Standards** | PASS | 0 hard violations, 0 smell concerns |
| **Spec** | PASS | Tripartite audit clean: ADDED (verified), MODIFIED (preserved), REMOVED (excised) |

📁 **Review Report**: [`.scratch/<feature-slug>/code-review.md`](file:///path/to/.scratch/<feature-slug>/code-review.md)
```

### Step 6: Phase Reporting, In-Session Remediation Window & PASS Sealing Protocol ([REMED-01], [REMED-02], [ERR-REMED-01], [EDGE-REMED-01], [REMD-01], [REMD-02], [REPT-01], [AIRGAP-01], [AIRGAP-02], [CASC-01], [CASC-02])
Upon synthesizing the on-disk review report and rendering verdicts across both axes:

1. **Evaluation In-Session Remediation Window and PASS Sealing Protocol ([REMED-01], [REMED-02], [EDGE-REMED-01])**:
   - **In-Session Remediation Window Activation on FAIL ([REMED-01])**:
     When the evaluation report detects blocking findings on either axis (`verdict: FAIL`), the agent MUST advise the operator to invoke in-session auto-remediation (`/code-review --fix`) within the same session tab. The session MUST remain within the remediation loop until clean verification is attained or the circuit breaker triggers.
   - **Immediate Remediation Window Sealing on PASS ([REMED-02], [EDGE-REMED-01])**:
     When the evaluation session achieves a clean `verdict: PASS` on its initial audit (zero findings detected in diff), the remediation loop is completely bypassed without executing `--fix` ([EDGE-REMED-01]). The evaluation remediation window MUST immediately seal directly. The agent MUST output a concise 2-line confirmation displaying the phase verdict and report path:
     ```markdown
     ✅ Code review complete: verdict PASS
     📁 Report: .scratch/<feature-slug>/code-review.md
     ```
     The agent MUST emit the conspicuous STOP TURN banner, direct the operator to return to the Command Center to report the `PASS` result, and conclude immediately with Recommend-and-Stop. The agent MUST NOT evaluate subsequent attack surfaces or emit downstream Main Flow commands (`/security-audit`, `/pr`) or on-demand `/retro` from the review session.

2. **Opt-In Active Remediation Mode (`--fix`) ([REMD-01], [REMD-02])**:
   - By default, `/code-review` is a pure read-only evaluation gate concluding with Recommend-and-Stop.
   - When invoked with the explicit `--fix` flag (e.g. `/code-review --fix`) and blocking violations are detected on either axis (Standards violations or Spec non-conformance):
     1. **Ephemeral Remediation Worker Dispatch ([REMD-01])**:
        The primary coordinator dispatches a freshly spawned Ephemeral Remediation Worker with clean context in `Workspace: "inherit"`.
        The worker applies code patches in-place and adds regression tests covering the fixed behavior.
        The worker verifies all test suites and compiler checks pass cleanly with exit code 0 (`BUILDER_GREEN`).
     2. **Coordinator Double-Verification Gate & Atomic Commit ([REMD-02])**:
        The coordinator verifies exit code 0 at the Double-Verification Gate (`tsc --noEmit` and test suites exit 0).
        The coordinator creates an atomic git commit on HEAD:
        ```bash
        git commit -m "fix(review): remediate standards and spec review findings"
        ```
     3. **Canonical Phase Reporting & Session Anchor Sync ([REMD-02])**:
        The coordinator executes canonical `agy-matt report` with `--remediated` and `--commit-sha` (or `.agents/plugins/agy-matt/scripts/agy-matt report` in consumer workspaces without `PATH` symlink):
        ```bash
        agy-matt report code-review PASS --summary "Remediated review violations" --remediated --commit-sha "$(git rev-parse --short HEAD)" --feature <feature-slug>
        ```
        This updates `.scratch/<feature-slug>/session.json` recording `remediated: true`, `commitSha`, and appends the commit to `reviewedCommits`.
     4. **Recommend-and-Stop Protocol ([AIRGAP-01], [AIRGAP-02], [REMED-02])**:
        The coordinator concludes the turn immediately with **Recommend-and-Stop** upon seeing the conspicuous STOP TURN banner without authoring pull request descriptions, creating `.scratch/pr-body.md`, or calling `gh pr create` ([AIRGAP-02]). The remediation window immediately seals; the agent outputs the concise 2-line confirmation displaying the verdict and report path, directs the operator to return to the Command Center, and MUST NOT evaluate subsequent attack surfaces or emit downstream Main Flow commands (`/security-audit`, `/pr`) or on-demand `/retro` ([REMED-02]).

3. **Default Canonical Phase Reporting ([CASC-01], [CASC-02])**:
   When `--fix` is not passed, execute canonical `agy-matt report` (or `.agents/plugins/agy-matt/scripts/agy-matt report` in consumer workspaces) to update `.scratch/<feature-slug>/session.json` (`activePhase: "code-review"`) and output the conspicuous STOP TURN banner, providing prefix-approvable invocation across both plugin checkouts and consumer workspaces:
   ```bash
   # If both axes yield PASS / CONFORMANT:
   agy-matt report code-review PASS --summary "Standards and Spec conformant" --feature <feature-slug>

   # If either axis yields FAIL or blocking non-conformance:
   agy-matt report code-review FAIL --summary "Violations detected on <Standards/Spec> axis" --feature <feature-slug>
   ```

4. **Strict PR Airgap Invariant ([AIRGAP-01], [AIRGAP-02])**:
   - The `/code-review` session is an evaluation gate and is **strictly barred from drafting PR bodies** or outputting pull request descriptions.
   - Even when executing with `--fix`, the agent is **strictly prohibited from creating or modifying `.scratch/pr-body.md`** and **strictly prohibited from executing `gh pr create`** ([AIRGAP-02]). Pull request authoring and submission are reserved exclusively for the dedicated `/pr` skill session.

5. **Lean Delivery Handoff & Recommend-and-Stop ([REMED-01], [REMED-02], [ERR-REMED-01], [EDGE-REMED-01], [EXCL-01], [EXCL-02], [BIFUR-02])**:
   - If either axis yields `FAIL`:
     Advise the operator to invoke in-session auto-remediation (`/code-review --fix`) within the same session tab, remaining within the remediation loop until clean verification is attained or the circuit breaker triggers ([REMED-01], [ERR-EVAL-01]). If evaluation findings persist after two successive remediation attempts (`fixLoopCount >= 2`), the session MUST activate the remediation circuit breaker ([ERR-EVAL-01]), halt automated remediation, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, mark status as `⚠️ escalated-to-human` in `task-graph.md`, and direct the operator to resolve the defect manually in the Command Center. Conclude the turn immediately with **Recommend-and-Stop**.
   - If both axes yield `PASS` / `CONFORMANT`:
     The evaluation remediation window is immediately sealed directly, completely bypassing the remediation loop without executing `--fix` ([EDGE-REMED-01]). The agent outputs a concise 2-line confirmation displaying the phase verdict and report path:
     ```markdown
     ✅ Code review complete: verdict PASS
     📁 Report: .scratch/<feature-slug>/code-review.md
     ```
     Under Command Center Prompt Exclusivity ([EXCL-01], [EXCL-02], [BIFUR-02], [ERR-EVAL-02]), the review session chat output MUST be strictly restricted to the Command Center return instruction. The agent MUST NOT output execution handoff commands advancing to `/security-audit` or `/pr`, MUST NOT draft or emit the contextual `/pr` starter brief, and any attempt to autonomously evaluate Domain A/B attack surfaces or draft PR descriptions in the review tab MUST be strictly rejected ([ERR-REMED-01], [ERR-EVAL-02]). The agent MUST instruct the operator to return to the Command Center so that CC can evaluate release readiness and synthesize the `/pr` starter brief ([ERR-EVAL-02]). The agent MUST emit the conspicuous STOP TURN banner, explicitly direct the operator to return to the Command Center, and conclude immediately with **Recommend-and-Stop** ([EDGE-REMED-01]).

6. **STOP YOUR TURN IMMEDIATELY**:
   Conclude turn immediately with **Recommend-and-Stop** upon observing the conspicuous STOP TURN banner emitted by the phase reporter. Do NOT proceed with unprompted code modifications, patch application, or PR drafting.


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

Reject review reports and re-dispatch subagents if any of these conditions occur:

- Blending Standards and Spec findings into a unified score or single combined verdict.
- Concluding a review without quoting exact line numbers and code hunks from `git diff`.
- Passing diffs on the Spec axis without executing the Tripartite Audit (failing to verify ADDED coverage, baseline preservation for MODIFIED, or full excision for REMOVED).
- Overriding documented repository standards in `rules/AGENTS.md` with subjective reviewer preference.
- Silently passing diffs that introduce `any`, `@ts-ignore`, or blind type assertions without flagging them as hard standard violations.
- Reviewing diffs in the primary orchestrator session instead of delegating to isolated subagents (`agents/code-reviewer.md`), creating context contamination.

