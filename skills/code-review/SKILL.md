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
| **1. Standards** | Does the code conform to documented repository standards and clean architecture? | `rules/AGENTS.md`, workspace `rules/*.md`, plus [Fowler Smell Baseline](./resources/fowler-smells.md) |
| **2. Spec** | Does the code faithfully and completely implement the requirements without scope creep? Evaluated via the Tripartite Spec Audit (`ADDED` scenarios covered, `MODIFIED` behaviors preserving baseline, `REMOVED` requirements excised). | Originating ticket, `spec.md`, Delta Spec, or issue referenced in commits |

> **Operational Invariant: Never Blend or Rerank Across Axes**
> A change can pass Standards and fail Spec, or pass Spec and fail Standards. Report both axes independently and conclude with the worst issue *per axis*, never a blended single winner.

---

## Execution Runbook

### Step 1: Pin and Validate Fixed Point & Claim Phase Start ([PHASE-START-01], [REPT-01])
1. **Autonomous Base Determination ([AUTO-01])**: When invoked without arguments, determine the base fixed point via `git merge-base main HEAD` (or default branch) without prompting. If an explicit fixed point was passed, use it.
2. Verify the git ref resolves and the diff is non-empty before dispatching subagents:
   ```bash
   git rev-parse --verify <fixed-point>
   git diff <fixed-point>...HEAD --stat
   ```
   *If invalid or empty, halt immediately with an explanatory error.*
3. **Phase Start Claim Protocol ([PHASE-START-01], [REPT-01])**:
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt report code-review --start --feature <feature-slug>
   ```
   Validates Phase 4 tickets are 100% resolved, sets `activePhase: "code-review"` in `.scratch/<feature-slug>/state.json`, and updates `.scratch/<feature-slug>/task-graph.md` to `🟡 in-progress`.

### Step 2: Locate Originating Spec
Autonomously resolve the active spec without prompting ([AUTO-01]) in order:
1. Path passed in arguments.
2. `.scratch/<feature-slug>/spec.md` or `docs/specs/`.
3. Issue references in commits (`#123`, `Closes #45`) via `docs/agents/issue-tracker.md`.
4. If none exists, the Spec axis reports `"No spec available"`.

### Step 3: Identify Repository Standards & Baseline Smells
Load `rules/AGENTS.md` (and workspace `rules/*.md`) alongside [Fowler Smell Baseline](./resources/fowler-smells.md). Documented repository standards always override the baseline; skip checks already enforced by linters/compilers.

### Step 4: Dispatch Parallel Subagents via `invoke_subagent` ([EVLP-01], [ERR-TRIAGE-01])
Spawn both axes in parallel using `agents/code-reviewer.md` (or Standards-only if no spec was located). Enforce the Three-Tag Contract (`<original_task>`, `<context_pointers>`, `<instructions>`) plus `<strict_guardrails>` (`[SANDBOX-01]`, `[EDGE-SANDBOX-01]`). Full JSON dispatch template: [Subagent Payloads & Rationalizations](./references/subagent-prompts-and-rationalizations.md).

- **Failed-Reviewer Guard (`NOT_RUN != PASS`, [ERR-TRIAGE-01])**: If a `code-reviewer` subagent times out, errors, or returns empty output, retry at most once (`max_retries = 1`) for that axis. On a second failure, halt further retries, record that axis explicitly as `NOT_RUN` (never `PASS` or `0` findings) in `.scratch/<feature-slug>/code-review.md`, and pass `--reviewer-status NOT_RUN` along with `--axis-standards NOT_RUN` and/or `--axis-spec NOT_RUN` to `agy-matt report code-review FAIL`, hard-blocking `PASS` until a valid audit succeeds.

**Native Progress Telemetry (ADR 0063)**:
- Call `invoke_subagent` silently alongside `update_steps` (2–6 word plain imperative titles strictly free of `"Stage 1"`, `"Stage 2"`, or `"Step N:"` prefixes) and `update_focus`, relying exclusively on Antigravity's native `Started <Role>` cards with zero manual progress blockquotes or standalone `"Standing by..."` narration-only turns.

### Step 5: Aggregate into On-Disk Review Report & Bounded Output ([REV-01], [REV-02], [ERR-REV-01], [EVLP-02], [BND-01], [BND-02], [TRIAGE-01], [ERR-TRIAGE-01])
Synthesize findings side-by-side using [Review Artifact Template](./resources/review-artifact-template.md):
- Present `## Standards Review` and `## Spec Review` under distinct headers, explicitly detailing the Tripartite Spec Audit (`ADDED`, `MODIFIED`, `REMOVED`), quoting code hunks and scenario tags, and naming the worst issue *within each axis*.
- **Four-Category Review Triage ([TRIAGE-01])**: Classify every finding from both axes and any lingering bare `[⏳ ACK]` diff marker into strictly one category:
  - `PROPOSE FIX`: Validated defect (including any lingering bare `[⏳ ACK]` marker whose scheduled empirical test has not yet been implemented and verified passing) requiring a concrete patch.
  - `CONTEST`: Disputed finding — MUST cite checkable file path + symbol/line range or terminal command output evidence (bare "intentional" claims are rejected and reclassified as `PROPOSE FIX` or `ESCALATE`).
  - `ESCALATE`: Finding requiring out-of-band or verbal human context — MUST block `verdict: PASS` auto-clearance and halt for human decision.
  - `DECLINE`: Non-blocking Nit with brief justification.
- **Exclusive Workspace Disk Persistence ([REV-01], [ERR-REV-01])**: Write the complete report via `write_file` (without `ArtifactMetadata`) exclusively to `.scratch/<feature-slug>/code-review.md` (fallback outside a feature branch: `.scratch/reports/code-review-<timestamp>.md`). Brain UI Artifact cards (`<appDataDir>/brain/`) are deprecated and prohibited. Never `git add .scratch/`.
- **Lean Chat Summary ([REV-02], [BND-01], [BND-02])**: Emit at most 15 lines in chat showing axis verdicts (`PASS`, `FAIL`, or `NOT_RUN`), triage counts, and a clickable `file://` link to `.scratch/<feature-slug>/code-review.md` (example in [Subagent Payloads & Rationalizations](./references/subagent-prompts-and-rationalizations.md)). Dumping raw diff hunks or full reports into chat is prohibited.

### Step 6: Phase Reporting, Remediation Window & PASS Sealing ([REMED-01], [REMED-02], [ERR-REMED-01], [EDGE-REMED-01], [REMD-01], [REMD-02], [REPT-01], [AIRGAP-01], [AIRGAP-02], [CASC-01], [CASC-02], [ERR-TRIAGE-01], [EDGE-TRIAGE-01])

1. **PASS Sealing Protocol ([REMED-02], [EDGE-REMED-01])**:
   When both axes achieve `PASS` / `CONFORMANT` on initial audit with zero `NOT_RUN` axes and zero open `ESCALATE` or `PROPOSE FIX` findings, bypass `--fix` completely, seal the remediation window, output the 2-line confirmation, direct the operator to Command Center, and conclude immediately with **Recommend-and-Stop**:
   ```markdown
   ✅ Code review complete: verdict PASS
   📁 Report: .scratch/<feature-slug>/code-review.md
   ```
2. **Opt-In Active Remediation (`--fix`) ([REMD-01], [REMD-02], [ERR-EVAL-01], [EDGE-TRIAGE-01])**:
   When `--fix` is passed and `PROPOSE FIX` findings exist (if `ESCALATE` or `NOT_RUN` is present, halt for human decision or re-audit before attempting `PASS` clearance):
   - Track **Settled-vs-Fixed** findings across remediation attempts versus newly introduced findings so previously settled/fixed items are never silently reopened.
   - Dispatch a fresh Ephemeral Remediation Worker (`Workspace: "inherit"`) to apply patches and regression tests (`BUILDER_GREEN`).
   - Run Coordinator Double-Verification Gate (`[POLY-01]`, `[TYPE-01]`, test suites exit 0) and commit:
     ```bash
     git commit -m "fix(review): remediate standards and spec review findings"
     ```
   - Report remediation and sync `.scratch/<feature-slug>/state.json` (`remediated: true`, `commitSha`, `reviewedCommits`):
     ```bash
     .agents/plugins/agy-matt/scripts/agy-matt report code-review PASS --summary "Remediated review violations" --remediated --commit-sha "$(git rev-parse --short HEAD)" --feature <feature-slug>
     ```
   - **Circuit Breaker & Churn Detection ([ERR-EVAL-01], [EDGE-TRIAGE-01])**: If findings persist, a previously settled/fixed finding re-opens without new factual evidence, or edits oscillate across attempts within `fixLoopCount >= 2`, halt automated patching immediately, log `ESCALATION_CIRCUIT_BREAKER_TRIGGERED`, invoke `.agents/plugins/agy-matt/scripts/agy-matt report code-review FAIL --summary "ESCALATION_CIRCUIT_BREAKER_TRIGGERED: remediation churn or persistent findings" --feature <feature-slug>` to mark `⚠️ escalated-to-human` in `task-graph.md`, and direct manual resolution in Command Center.
3. **Default Canonical Phase Reporting ([CASC-01], [CASC-02], [ERR-TRIAGE-01])**:
   Without `--fix`, update `.scratch/<feature-slug>/state.json` and emit the STOP TURN banner (passing `--reviewer-status NOT_RUN` and `--axis-standards NOT_RUN` / `--axis-spec NOT_RUN` whenever an axis failed after retry, which hard-blocks `PASS`):
   ```bash
   .agents/plugins/agy-matt/scripts/agy-matt report code-review PASS --summary "Standards and Spec conformant" --feature <feature-slug>
   # or on findings / ESCALATE:
   .agents/plugins/agy-matt/scripts/agy-matt report code-review FAIL --summary "Violations or ESCALATE items detected on <Standards/Spec> axis" --feature <feature-slug>
   # or on Failed-Reviewer Guard (NOT_RUN != PASS):
   .agents/plugins/agy-matt/scripts/agy-matt report code-review FAIL --reviewer-status NOT_RUN --axis-standards NOT_RUN --summary "Reviewer execution failed after retry (NOT_RUN)" --feature <feature-slug>
   ```
4. **Strict PR Airgap & Prompt Emission Rejection ([AIRGAP-01], [AIRGAP-02], [ERR-EVAL-02])**:
   - Strictly barred from creating `.scratch/pr-body.md`, running `gh pr create`, evaluating downstream attack surfaces (`/security-audit`), drafting `/pr` briefs, or recommending `/retro`.
   - On `FAIL`, advise `/code-review --fix` in-session and stop; on `PASS`, direct operator return to Command Center and conclude immediately with **Recommend-and-Stop**.

---

## Common Rationalizations

- *"The code works, so overlook minor standard violations."* — **Never blend axes.** Report Standards and Spec independently with the worst issue per axis.
- *"I can skip `git diff` or baseline checks on modified requirements."* — **Empirical diff & Anti-Scenario-Loss required.** Verify `git rev-parse`, `git diff <ref>...HEAD`, and Tripartite Spec conformance.

## Red Flags

- Blending Standards and Spec verdicts, overriding `rules/AGENTS.md`, or silently passing `any` / blind assertions.
- Reviewing diffs in the primary session instead of `agents/code-reviewer.md`, or skipping Tripartite Audit (`ADDED`/`MODIFIED`/`REMOVED`).

Full tables in [Subagent Payloads & Rationalizations](./references/subagent-prompts-and-rationalizations.md).

---

## References
- [Subagent Payloads & Rationalizations](./references/subagent-prompts-and-rationalizations.md): JSON dispatch payload, lean chat summary example, common rationalizations, and red flags.
- [Fowler Smell Baseline](./resources/fowler-smells.md): Canonical code smell catalogue.
- [Review Artifact Template](./resources/review-artifact-template.md): On-disk report template.
