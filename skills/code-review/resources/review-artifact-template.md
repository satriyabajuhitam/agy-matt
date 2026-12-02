# Code Review On-Disk Report Template

Write two-axis code review reports directly to `.scratch/<feature-slug>/code-review.md` via `write_file` without `ArtifactMetadata` (fallback: `.scratch/reports/code-review-<timestamp>.md`). Brain UI Artifact cards and `ArtifactMetadata` are deprecated.

---

````markdown
# Two-Axis Code Review: {Commit/Branch Ref}

> **Fixed Point**: `{fixed_point_ref}`  
> **Diff Range**: `{fixed_point}...HEAD`  
> **Commits Reviewed**: `{count} commits`

---

## 1. Standards Review Axis

> [!NOTE]
> Evaluates adherence to documented project rules (`rules/AGENTS.md` and workspace language rules) and the 13 Fowler Code Smells.

### Documented Standards Findings
- **Status**: {Compliant | Violations Detected}
- {List each hard violation citing the rule and file/hunk, e.g.:}
  - `src/user/service.ts:45`: Uses `any` type assertion without narrowing, violating `rules/AGENTS.md`.

### Fowler Smell Baseline Findings (Judgement Calls)
- **Heuristic**: {Name of Smell, e.g. Data Clumps}
- **Location**: `{file_path}:{line_range}`
- **Observation**: `{Quote hunk and explain why it fits the smell}`
- **Suggested Remedy**: `{Concrete refactoring step}`

**Worst Issue (Standards Axis)**: `{Single most impactful standard/smell issue, or 'None'}`

---

## 2. Spec Conformance Axis

> [!NOTE]
> Evaluates whether the diff faithfully satisfies the originating requirements without omission or unrequested scope creep.

- **Originating Spec**: `{Link to ticket or spec path}`
- **Tripartite Spec Conformance Audit**:
  - **ADDED Requirements**:
    - [x] {Fully implemented Given/When/Then scenario verified with public seam coverage}
  - **MODIFIED Requirements**:
    - [x] {Preserved baseline scenarios verified without regression}
  - **REMOVED Requirements**:
    - [x] {Deprecated behavior cleanly excised with zero dead code}
- **Missing or Partial Requirements**:
  - {List any requirement from the spec not found in the diff}
- **Unrequested Scope Creep**:
  - {List any behavior added that was not requested in the spec}

**Worst Issue (Spec Axis)**: `{Single most impactful spec divergence, or 'None'}`

---

## 3. Executive Review Summary & Triage Matrix

| Review Axis | Verdict | Primary Action |
| :--- | :--- | :--- |
| **Standards** | {PASS / FAIL / NOT_RUN} | {Summary of standards remediation or NOT_RUN blocker} |
| **Spec** | {PASS / FAIL / NOT_RUN} | {Summary of spec remediation or NOT_RUN blocker} |

### Four-Category Review Triage
| ID | Axis | Category | Location / Evidence | Summary & Action |
| :--- | :--- | :--- | :--- | :--- |
| CR-01 | Standards | {PROPOSE FIX \| CONTEST \| ESCALATE \| DECLINE} | `{file_path}:{line_range}` / `{terminal_output}` | {Defect patch, checkable CONTEST evidence, ESCALATE human decision blocker, or DECLINE nit rationale} |

- **Triage Gate Invariants**:
  - `PROPOSE FIX`: Validated defect (including lingering bare `[⏳ ACK]` markers without a passing scheduled empirical test) requiring a concrete patch.
  - `CONTEST`: Disputed finding citing checkable file path + symbol/line range or terminal output (bare "intentional" claims are rejected and reclassified as `PROPOSE FIX` or `ESCALATE`).
  - `ESCALATE`: Requires out-of-band or verbal human context; hard-blocks `verdict: PASS` auto-clearance until resolved by a human.
  - `DECLINE`: Non-blocking Nit with brief justification.
  - `NOT_RUN`: Any axis whose subagent timed out, errored, or returned empty output after `max_retries = 1` MUST be recorded as `NOT_RUN` (never `PASS` or `0` findings) and hard-blocks `PASS`.

> [!IMPORTANT]
> Both axes are reported independently without blending verdicts. A pass on Standards does not forgive an incomplete Spec, and `NOT_RUN` or open `ESCALATE` items hard-block `PASS`.
````
