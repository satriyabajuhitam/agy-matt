# Retrospective Artifact Template

Render this artifact to present retrospective candidates and environment improvement proposals to the user.

---

```markdown
# Session Retrospective: Environment Audit

> **Target Session**: `{session_id_or_current}`  
> **Commits Produced**: `{commit_count}`  
> **Primary Friction Areas**: `{comma_separated_friction_types}`

---

## 1. High-Impact Candidates (Ranked by Severity)

### [Candidate 1] {Title, e.g. Missing Compiler Stop Gate}
- **Category**: `Automated Checks` | `Navigation` | `Coding Standards` | `Tool Economy`
- **Observed Friction**: `{Describe turn where agent struggled or failed to catch an issue}`
- **Evidence**: `{Quote transcript line or terminal output}`
- **Classification**: `Mechanical (Deterministic Check)` vs `Judgement Call (Reviewer Rule)`
- **Proposed Environment Fix**:
  ```json
  {Hook or Linter Configuration Snippet}
  ```
- **Target File**: `{hooks.json | CODING_STANDARDS.md | AGENTS.md}`

---

### [Candidate 2] {Title, e.g. Hidden Module Dependency}
- **Category**: `Navigation`
- **Observed Friction**: `{Agent executed 6 grep searches across wrong directories}`
- **Proposed Environment Fix**:
  Add navigation pointer to `AGENTS.md`:
  > _"For billing entity resolvers, see `src/billing/resolvers/index.ts`."_

---

## 2. No-Op Cleanup Candidates
- [ ] `{Propose deletion of any rule or instruction that has zero observable effect on agent behavior}`

---

## 3. Recommended Actions & User Approval

| ID | Category | Type | Remediation | Action |
| :--- | :--- | :--- | :--- | :--- |
| **C1** | Automated Check | Mechanical | Install `Stop` quality gate for `tsc` | `Approve / Skip` |
| **C2** | Navigation | Pointer | Add billing resolver pointer to `AGENTS.md` | `Approve / Skip` |

> [!IMPORTANT]
> In accordance with the human-in-the-loop principle, no files, hooks, or rules will be modified until you explicitly approve the candidates above.
```
