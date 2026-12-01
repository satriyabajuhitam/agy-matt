---
name: pr
description: >-
  Author evidence-driven pull request bodies with visual architecture summaries (diagrams, trees, diffs),
  empirical before/after evidence, and merge danger assessments.
  Use when authoring evidence-driven pull request descriptions with visual architecture summaries and merge danger assessments.
---

# PR (Antigravity Edition)

An engineering discipline for authoring high-density, evidence-driven Pull Request descriptions that reviewers can parse and verify in seconds.

Skip all generic preambles ("This PR implements...", "As per ticket..."). Keep prose brief, dense, and anchored strictly in `GLOSSARY.md` domain language.

---

## Canonical PR Body Structure

Every pull request must conform to the full template in [pr-template-and-publishing.md](references/pr-template-and-publishing.md):
- `## Summary`: `<diagram, diff-sketch, or tree>`
- `## Specification Delta`: Domain slug (`docs/specs/<domain>/spec.md`) + `ADDED` / `MODIFIED` / `REMOVED` requirement counts/lists
- `## Evidence`: Before/After empirical outputs
- `## Ship Decision: GO | NO-GO`: Code Review (Axis A + Axis B), Security Audit (5 vectors), Verdict, and mandatory `### Rollback Plan` (`Trigger Conditions`, `Rollback Procedure`, `Estimated RTO`) for `GO`
- `## Merge Danger`: `**Door:**` (`one-way` or `two-way`) + `**Blast Radius:**` (`isolated` | `subsystem` | `critical-path` | `breaking-change`)

---

## High-Level Execution Workflow

```mermaid
flowchart TD
    DIFF["Verified Code Diff / Branch Ready"] --> RECON["Pre-PR Living Spec Reconciliation<br/>(.agents/plugins/agy-matt/scripts/agy-matt spec reconcile & git add docs/specs/)"]
    RECON --> HARVEST_EVAL["Harvest On-Disk Reports<br/>(.scratch/<feature-slug>/code-review.md & security-audit.md)"]
    HARVEST_EVAL --> EVAL_CHECK{"Reports Found & Valid?"}
    EVAL_CHECK -- "Yes (Main Flow Pipeline)" --> SYNTH["Synthesize Ship Decision<br/>(Ingest on-disk Code Review & Security Audit)"]
    EVAL_CHECK -- "No (Standalone /ship Mode)" --> FANOUT["Pre-Release Fan-Out Gate<br/>(Dispatch parallel code-reviewer & security-auditor)"]
    FANOUT --> SYNTH
    SYNTH --> VERDICT{"Ship Decision Gate"}
    VERDICT -- "NO-GO (Critical/High Findings or Spec Gaps)" --> BLOCK["HALT PR Generation<br/>(Demand resolution with remediation diffs)"]
    VERDICT -- "GO (All Clear + Rollback Plan)" --> HARVEST["Harvest Empirical Evidence<br/>(Capture test outputs, type checks, before/after metrics)"]
    HARVEST --> VISUAL["Select Smallest Visual<br/>(Pseudocode, call tree, component tree, file tree, Mermaid, diff)"]
    HARVEST --> SPEC["Inject Specification Delta<br/>(Summarize ADDED, MODIFIED, REMOVED deltas)"]
    VISUAL --> RISK["Assess Merge Danger<br/>(One-way vs Two-way Door, Blast Radius)"]
    SPEC --> DRAFT
    RISK --> DRAFT["Synthesize PR Body<br/>(Write to .scratch/pr-body.md conforming to template)"]
    DRAFT --> GATE["Interactive Gate via ask_question<br/>(Review summary visual, evidence, ship decision & risk)"]
    GATE --> PUBLISH["Publish Pull Request<br/>(Execute gh pr create with title and verified body)"]
```

---

## Autonomous Context Resolution & Pre-PR Synthesis ([AUTO-03])

Conforming to **"If on Disk or in Git, Never Ask"**, when `/pr` is invoked without arguments it MUST autonomously synthesize the PR description without requesting manual prose input:
0. **Phase Boundary Precondition Validation ([ERR-EXCL-02])**: When invoked in a fresh tab without prior phase completion recorded in the task graph, verify prerequisites via `.agents/plugins/agy-matt/scripts/agy-matt resolve --validate-phase-prerequisites pr --feature <feature-slug>`. If Phase 4, 5, and 6 clearance is absent, halt immediately and direct the operator back to the Command Center.
1. **Gather Completed Tickets**: Extract ticket titles, status, and acceptance criteria from `.scratch/<feature-slug>/issues/` (or the configured tracker).
2. **Extract Specification Delta**: Read `.scratch/<feature-slug>/spec.md` (or `docs/specs/<domain>/spec.md`) for `ADDED`, `MODIFIED`, and `REMOVED` deltas.
3. **Compile Canonical PR Body**: Harvest empirical test/build outputs, import verdicts from `.scratch/<feature-slug>/code-review.md`, `.scratch/<feature-slug>/security-audit.md`, or `.scratch/<feature-slug>/state.json`, select the smallest visual, and write `.scratch/pr-body.md`.

---

## Pre-PR Living Spec Reconciliation Gate

1. **Delta Detection**: Check if `.scratch/<feature-slug>/spec.md` is a Delta Specification (`spec_type: delta` or `## ADDED/MODIFIED/REMOVED Requirements`).
2. **Additive Reconciliation Execution**:
   - Run `.agents/plugins/agy-matt/scripts/agy-matt spec reconcile .scratch/<feature-slug>/spec.md` to merge deltas into `docs/specs/<domain>/spec.md` via Additive Scenario Merging.
   - Stage the reconciled spec (`git add docs/specs/<domain>/spec.md`) so it ships in the PR diff.
   - Inject delta statistics into `## Specification Delta`.

---

## Pre-PR Attack Surface Security Gate (Trigger H)

1. **Detection Pattern Matching**: Inspect modified files against `**/api/**`, `**/routes/**`, `**/server-actions/**`, `**/*.action.ts`, `**/middleware.ts`, `**/auth/**`, or `'use server'`.
2. **Zero-Overhead Bypass**: Non-security diffs (UI styling, copy, docs, unit tests) bypass Trigger H immediately.
3. **Subagent Dispatch & Artifact Convention**:
   - Reuse `.scratch/<feature-slug>/security-audit.md` (or `.scratch/security/security-audit-<sha>.md` / `.scratch/security/audit-<sha>.md`) if already generated for HEAD.
   - Otherwise dispatch `security-auditor` in read-only mode (`Workspace: "inherit"`) covering the 5 full-stack threat vectors and Domain B vectors.
4. **Severity Gate Enforcement**:
   - **Critical / High Findings**: **HALT PR generation** immediately; surface remediation patch diffs with: `🛑 SECURITY GATE BLOCK: Found [N] Critical/High vulnerabilities in modified attack surface. Resolution is required prior to PR creation.`
   - **Medium / Low Findings**: Proceed and append advisory recommendations under `## Merge Danger (Blast Radius)`.

---

## Pre-Release Fan-Out Gate (/ship Pattern & Main Flow Ingestion)

In Main Flow, [`/code-review`](../code-review/SKILL.md) and [`/security-audit`](../security-audit/SKILL.md) persist reports to `.scratch/<feature-slug>/code-review.md` and `security-audit.md`, which `/pr` ingests directly. Under standalone `/ship` (absent prior reports):
1. **Parallel 1-Turn Fan-Out**: Dispatch `code-reviewer` (Axis A Standards + Axis B Spec) and `security-auditor` (5 full-stack threat vectors) in parallel.
2. **Unified Ship Decision**: `GO` requires both to pass with zero Critical/High findings and 100% spec conformance; `NO-GO` halts PR creation.
3. **Mandatory Rollback Plan (Inflexible for `GO`)**: Specify `Trigger Conditions` (e.g., error rate > 1%, p99 > 500ms), `Rollback Procedure` (`git revert <sha> -m 1`), and `Estimated RTO` (e.g., `< 2 minutes`).

---

## Section 1: Summary (The Visual Menu)

Pick the **smallest visual view** from the 7 archetypes in [VISUAL-MENU.md](references/VISUAL-MENU.md):
1. **Pseudocode** (algorithms, state transitions)
2. **Call Tree** (runtime control flow)
3. **Component Tree** (UI hierarchy and props)
4. **Shallow File Tree** (module renames/splits)
5. **Mermaid Diagram** (multi-actor message passing)
6. **Semantic Diff** (focused layout/state delta)
7. **Full Target Block** (brand-new exports/ownership)

Keep to 1–2 visuals max, placed next to concise prose using `GLOSSARY.md` terms.

---

## Section 2: Evidence (Empirical Verification)

| Tier | Format | When to Use |
| :--- | :--- | :--- |
| **S-Tier** | **Screenshots / Visual Artifacts** | Mandatory for UI changes, layout shifts, or front-end interactions. |
| **A-Tier** | **Execution-Based Logs & Test Diffs** | Standard for backend logic, CLIs, parsers, and libraries (Before fail vs After pass). |

See [pr-template-and-publishing.md](references/pr-template-and-publishing.md) for the exact Before/After snippet.

---

## Section 3: Merge Danger (Risk Assessment)

1. **Door Classification**:
   - **Two-way door**: Clean `git revert` with zero persistent corruption or side-effects.
   - **One-way door**: Schema migrations, dropped columns, cloud cutovers, or token format changes.
2. **Blast Radius**: `isolated` | `subsystem` | `critical-path` | `breaking-change`, plus 1–2 sentences on consumer/performance/data impact and any Trigger H Medium/Low advisories.

---

## Publishing with GitHub CLI (`gh pr create`)

1. **Upstream Sync & Base Verification**: `git fetch origin <base-branch>` and verify no duplicate/squashed upstream divergence (`git merge-base origin/<base-branch> HEAD` check in [pr-template-and-publishing.md](references/pr-template-and-publishing.md)); rebase if needed before drafting PR evidence.
2. **Pre-PR Living Spec Reconciliation & Staging**: Reconcile `.scratch/<feature-slug>/spec.md` via `.agents/plugins/agy-matt/scripts/agy-matt spec reconcile`, `git add docs/specs/<domain>/spec.md`, and inject `## Specification Delta`.
3. **Pre-flight Hygiene**: Verify clean working tree (`git status --porcelain`), push branch (`git push -u origin HEAD`), confirm target branch.
4. **Interactive Gate**: Surface PR title, summary visual, and merge danger to the developer via `ask_question`.
5. **Command Execution & Fast Timeout Fallback**: Probe `timeout 2s gh auth status`; if blocked, fall back to `git push -u origin HEAD` + one-click PR URL, otherwise execute `gh pr create --title ... --body-file .scratch/pr-body.md --base main` (snippet in [pr-template-and-publishing.md](references/pr-template-and-publishing.md)).
6. **Post-Publish Directive & Command Center Return ([EDGE-BIFUR-02], [BIFUR-02])**:
   - Clean up `.scratch/pr-body.md` and output the published PR URL and branch name.
   - Instruct the operator to return to the Command Center to report PR publication / archival.
   - **Strict Prohibition of Autonomous `/retro` Prompts**: Main Flow ends at Phase 7 (`/pr`). Strictly barred from evaluating or recommending `/retro` or downstream commands in the PR tab.
   - Conclude turn immediately under **Recommend-and-Stop**.

---

## Reference Guides
- [pr-template-and-publishing.md](references/pr-template-and-publishing.md): Full canonical PR template, Evidence example, and Git/GitHub CLI bash snippets.
- [VISUAL-MENU.md](references/VISUAL-MENU.md): Comprehensive syntax reference for all 7 visual archetypes.
- [CREDITS.md](references/CREDITS.md): Attribution to Dex Horthy and Humanlayer.
