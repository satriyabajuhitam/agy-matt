# Implementation Completion Artifact Template

Render this artifact to the user upon completing a ticket in `/implement`.

---

```markdown
# Ticket Delivery: {Ticket Title}

> **Status**: Verified & Committed  
> **Branch**: `{branch_name}`  
> **Commit**: `{commit_sha}`

---

## 1. Scope & Verification Seam
- **Primary Seam**: `{Tested architectural boundary}`
- **Source Ticket**: `{Link to ticket on tracker or .scratch/ path}`

---

## 2. Acceptance Criteria Checklist
- [x] {Criterion 1 verified by automated test}
- [x] {Criterion 2 verified by automated test}
- [x] {Criterion 3 verified by automated test}

---

## 3. Verification Proofs
- **TypeScript Compiler (`tsc --noEmit`)**: Pass (0 errors)
- **Unit & Integration Tests**: `{N} tests passed, 0 failures`
- **Code Review**: Two-axis review passed (Standards + Spec conformance) [or Fast Path bypass [ADAPT-01] / `ESCALATION_BYPASSED_TIMEOUT` with explicit risk advisory [ESC-01]]

---

## 4. Next Frontier Actions
- Marked ticket `{Ticket Number}` as `resolved`.
- **Newly Unblocked Tickets**: `{List tickets in DAG now unblocked}`
- **Phase Transition**: Recommended to `/clear` context before picking up the next ticket.
```
