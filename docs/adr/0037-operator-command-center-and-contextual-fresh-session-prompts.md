# ADR 0037: Operator Command Center & Contextual Fresh Session Prompts

## Status
Accepted (Extends and refines [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md) and [ADR 0035](./0035-lean-on-disk-task-graph-and-brain-mirroring-deprecation.md))

## Context
In [ADR 0030](./0030-return-to-manual-operator-controlled-main-flow.md), we decommissioned cross-conversation ConnectRPC background IPC and restored the Manual Operator-Controlled Main Flow. While this eliminated non-deterministic socket dropouts and preserved operator agency, real-world operation identified opportunities to significantly optimize the operator experience and clean session context hygiene:

1. **Role Confusion between Primary Session and Worker Sessions**:
   Previously, the implementation worker session (`/implement <ticket>`) was expected to draft downstream ticket recommendations. This caused context confusion: workers attempted to predict downstream frontier state without possessing the full DAG context, or sometimes stopped prematurely without clear handoff.
2. **Context Window Degradation in Monolithic Sessions**:
   Attempting to run Inception, Spec, Tickets, and multiple implementation tickets inside a single long conversation degrades the LLM's reasoning capabilities as token count climbs past 150k tokens.
3. **The Blank-Canvas Burden in Fresh Sessions**:
   When opening a fresh session for a ticket, code review, or security audit, the operator had to manually craft or remember the context, file paths, spec references, and guardrails, leading to inconsistent worker behavior or forgotten parameters.
4. **Desynchronization Hazards**:
   If an implementation or evaluation session exited cleanly with verified Git commits but forgot to mark frontmatter or refresh the task graph, the operator was forced to perform manual markdown maintenance.

We require an ergonomically refined, role-segregated operating model that anchors the primary session as the authoritative Command Center while furnishing self-contained, contextual prompts for disposable, fresh worker sessions.

---

## Decision

We formally establish the **Operator Command Center & Contextual Fresh Session Handoff Architecture**:

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Bang Ben (Operator)
    participant CC as 🧭 Command Center (Primary Session)
    participant Disk as 💾 Filesystem (.scratch/ & Git HEAD)
    participant Worker as 🛠️ Fresh Worker Session (New Tab)
    participant Reviewer as 🔍 Fresh Review/Audit Session (New Tab)

    Note over CC: Phase 1: /grill-with-docs<br/>Phase 2: /to-spec<br/>Phase 3: /to-tickets
    CC->>Disk: Persist task-graph.md & issues/*.md
    Note over CC: Transisi Resmi ke Status COMMAND CENTER (CC)
    CC->>User: Emit Self-Contained Starter Prompts for Active Frontier Tickets
    
    User->>Worker: Open Fresh Tab & Paste Ticket Prompt
    Worker->>Disk: Two-Stage TDD Swarm + Double-Verification Gate
    Worker->>Disk: git commit & update issue frontmatter / task-graph.md
    Worker->>User: Concise Confirmation & Recommend Report Back to CC (STOPS)
    
    User->>CC: "tiket 1 selesai dikerjakan"
    CC->>Disk: Verify Git commit & issue state (Self-Healing reconcile if needed)
    CC->>Disk: In-place update task-graph.md
    CC->>User: Emit Starter Prompts for Next Unblocked Frontier Tickets
    
    Note over User,CC: Repeat until 100% DAG Tickets Resolved
    
    User->>CC: "semua tiket selesai"
    CC->>Disk: Validate 100% resolution on disk
    CC->>User: Emit Contextual Review Brief (/code-review + spec path + git range)
    
    User->>Reviewer: Open Fresh Tab & Paste Review Prompt
    Reviewer->>Disk: Audit diff against Standards & Spec
    opt Findings Detected (FAIL)
        Reviewer->>Reviewer: Run /code-review --fix until PASS
    end
    Reviewer->>Disk: Persist code-review.md & update task-graph.md
    Reviewer->>User: Confirm Review PASS & Recommend Report Back to CC (STOPS)
    
    User->>CC: "code review selesai"
    CC->>Disk: Validate code-review.md
    CC->>User: Emit Contextual Security Brief (/security-audit + attack surface pointers)
    
    Note over User,CC: Subsequent Fresh Tab for /security-audit & /pr
```

### 1. The Command Center (CC) Session Lifecycle
- The initial conversation session executes **Phase 1 (`/grill-with-docs`)**, **Phase 2 (`/to-spec`)**, and **Phase 3 (`/to-tickets`)**.
- Upon completion of Phase 3 and generation of tickets under `.scratch/<feature-slug>/issues/`, this session **officially transitions into the Command Center (CC)**.
- **Responsibilities of the CC Agent**:
  - Serves as the central guardian of the DAG task graph (`.scratch/<feature-slug>/task-graph.md`).
  - Evaluates topological dependencies and identifies all currently unblocked tickets on the active frontier.
  - Generates ready-to-run **Self-Contained Worker Starter Briefs** for the operator to copy into fresh conversation tabs.
  - Validates physical Git commits and ticket frontmatter upon receiving operator report-backs.
  - Executes **Self-Healing Reconciliation**: if a worker session committed valid code but failed to update `task-graph.md` or ticket status, CC executes `./scripts/resolve-ticket.sh <NN>` automatically to repair the state.
  - Generates enriched **Contextual Evaluation Briefs** for downstream phases (`/code-review`, `/security-audit`, `/pr`).

### 2. The Worker Session Contract (Single-Ticket Execution)
- Worker sessions are launched in **fresh conversation tabs** (0 token overhead, pristine context window) by pasting the CC's prompt.
- **Responsibilities of the Worker Agent**:
  - Operates as a Pipeline Coordinator driving the Two-Stage Micro-Swarm (`spec-implementer` Builder + `code-reviewer` Active Improvement Worker).
  - Enforces the physical Double-Verification Gate (`tsc --noEmit` + test suite exit code 0).
  - Creates atomic commits on Git HEAD and updates issue frontmatter to `Status: resolved`.
  - Updates `.scratch/<feature-slug>/task-graph.md` in-place.
- **Strict Worker Termination Protocol**:
  - The worker agent is **strictly prohibited** from drafting downstream ticket starter prompts.
  - Upon clean verification and commit, the worker emits a concise 2-line completion confirmation, advises the operator to report back to the Command Center, and **IMMEDIATELY STOPS** (**Recommend-and-Stop**).

### 3. Multi-Frontier Provisioning
- When the active DAG frontier contains multiple independent, unblocked tickets (e.g., Ticket 02 and Ticket 03):
  - CC does not bottleneck execution to a single ticket.
  - CC outputs distinct copy-pasteable starter prompts for each unblocked ticket.
  - The operator retains complete agency to execute them in parallel across multiple fresh tabs or sequentially in a single tab.

### 4. Self-Contained Worker Starter Brief Template
The starter prompt generated by CC for a fresh implementation tab strictly follows this self-contained structure:

````markdown
```markdown
Saya ingin menyelesaikan tiket berikut menggunakan metodologi agy-matt:

Target Ticket: .scratch/<feature-slug>/issues/<NN>-<ticket-slug>.md
Architectural Seam: <seam-path-or-public-interface>
Spec Scenario Tags: <// Scenario: [TAG-xx]>
Verification Gate: <npm test ... / tsc --noEmit>

Instruksi Pengerjaan:
1. Jalankan /implement .scratch/<feature-slug>/issues/<NN>-<ticket-slug>.md
2. Terapkan TDD Red-Green-Refactor dan pastikan skenario spec tercakup.
3. Jalankan Double-Verification Gate hingga exit code 0.
4. Lakukan atomic commit ke HEAD dan update frontmatter tiket ke Status: resolved serta perbarui .scratch/<feature-slug>/task-graph.md.
5. PENTING: Jangan membuat prompt untuk tiket selanjutnya. Cukup konfirmasi bahwa tiket telah selesai dan rekomendasikan saya untuk melapor kembali ke sesi Command Center (CC).
```
````

### 5. Contextual Evaluation Briefs (`/code-review` & `/security-audit`)
When all implementation tickets are verified complete:
1. **Code Review Prompt**: CC provides a fresh tab prompt containing:
   - Target spec: `docs/specs/<domain>/spec.md`
   - Git diff range: `main...HEAD` (or feature branch range)
   - Command: `/code-review`
   - In-session remediation instruction: *"Jika hasil audit FAIL, jalankan `/code-review --fix` di sesi ini hingga PASS, perbarui task graph, lalu arahkan user untuk lapor kembali ke CC."*
2. **Security Audit Prompt**: After review PASS, CC provides a fresh tab prompt containing:
   - Changed attack surfaces (auth, API endpoints, database queries, server actions)
   - Command: `/security-audit`
   - In-session remediation instruction: *"Jika FAIL, jalankan `/security-audit --fix` hingga PASS, perbarui task graph, lalu arahkan user untuk lapor kembali ke CC."*
3. **Pull Request Prompt**: After security clearance, CC provides the final fresh tab prompt for `/pr` including living spec reconciliation directives.

---

## Consequences

### Positive
- **Maximum Context Hygiene**: Every implementation and evaluation task runs in a pristine conversation tab with zero prior-session token baggage.
- **Frictionless Operator Experience**: The operator never writes prompts from scratch; every action is a simple copy-paste from CC.
- **Robust Self-Healing State**: CC guarantees that git commit truth and `task-graph.md` never diverge even if a worker tab exits prematurely.
- **Deterministic Separation of Concerns**: CC plans and tracks; Workers build and verify; Reviewers audit and remediate.

### Negative
- **Manual Tab Switching**: Requires the operator to copy prompts and switch between the CC tab and worker tabs. (This is an intentional design choice providing superior visibility and control over silent auto-pilot mechanisms).
