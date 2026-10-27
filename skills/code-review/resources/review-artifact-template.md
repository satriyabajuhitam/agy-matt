# Code Review On-Disk Report Template

Authoritative on-disk report template for synthesizing two-axis code review findings directly to disk.
In accordance with ADR 0035, Antigravity Brain UI Artifact cards (`<appDataDir>/brain/<conversation-id>/code-review.md`) and `ArtifactMetadata` are permanently deprecated. Detailed review reports are written directly and exclusively to `.scratch/<feature-slug>/code-review.md` on the workspace filesystem using `write_file` without `ArtifactMetadata` (or fallback `.scratch/reports/code-review-<timestamp>.md` if `.scratch/<feature-slug>/` cannot be resolved).

---

````markdown
# Two-Axis Code Review: {Commit/Branch Ref}

> **Fixed Point**: `{fixed_point_ref}`  
> **Diff Range**: `{fixed_point}...HEAD`  
> **Commits Reviewed**: `{count} commits`

---

## 1. Standards Review Axis

> [!NOTE]
> Evaluates adherence to documented project rules (`rules/AGENTS.md`, `CODING_STANDARDS.md`) and the 13 Fowler Code Smells.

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

## 3. Executive Review Summary

| Review Axis | Verdict | Primary Action |
| :--- | :--- | :--- |
| **Standards** | {Pass / Action Required} | {Summary of standards remediation} |
| **Spec** | {Pass / Action Required} | {Summary of spec remediation} |

> [!IMPORTANT]
> Both axes are reported independently without blending verdicts. A pass on Standards does not forgive an incomplete Spec, and vice versa.
````
