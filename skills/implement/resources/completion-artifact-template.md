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
- **Static Analysis & Typecheck**: Pass (0 errors via `tsc --noEmit` / `mypy` / `cargo check` / `go vet` per ecosystem)
- **Unit & Integration Tests**: `{N} tests passed, 0 failures`
- **Code Review**: Two-axis review passed (Standards + Spec conformance) [or Fast Path bypass [ADAPT-01] / `ESCALATION_BYPASSED_TIMEOUT` with explicit risk advisory [ESC-01]]

---

## 4. Resolution Confirmation & Command Center Return Directive
- Resolved on disk via `.agents/plugins/agy-matt/scripts/agy-matt resolve` (Task Graph Cockpit updated: Stage II counter incremented and commit `{commit_sha}` verified).
- **Command Center Report Directive**: Return to the Command Center (CC) session to report ticket completion (`"tiket {ticket_id} selesai"` or `"semua tiket selesai"` if this is the final DAG ticket).
- **Single-Ticket Frontier Boundary Protection [ERR-EXCL-01] [EDGE-EXCL-01]**: Worker sessions must restrict completion output exclusively to local ticket resolution and suppress all downstream phase commands (`/implement <next-ticket>`, `/code-review`). Even when completing the final remaining ticket in the DAG, the worker tab MUST NOT synthesize `/code-review` briefs or initiate review workflows. Conclude turn immediately under Recommend-and-Stop.
```

